use serde::{Deserialize, Serialize};
use std::{
    env,
    io::{BufRead, BufReader, Read, Write},
    path::{Path, PathBuf},
    process::{Child, ChildStdin, Command, Stdio},
    sync::{mpsc, Arc, Mutex},
    thread,
    time::{Duration, Instant},
};
use uuid::Uuid;

const STARTUP_TIMEOUT: Duration = Duration::from_secs(15);
const SHUTDOWN_TIMEOUT: Duration = Duration::from_secs(3);

#[derive(Clone, Copy, Debug, PartialEq, Serialize)]
#[serde(rename_all = "snake_case")]
pub enum EngineError {
    InterpreterUnavailable,
    LaunchFailed,
    StartupTimeout,
    StartupProtocol,
    Exited,
}

#[derive(Serialize)]
#[serde(tag = "status", rename_all = "snake_case")]
pub enum ConnectionState {
    Starting,
    Ready { port: u16, token: String },
    Unavailable { reason: EngineError },
}

struct EngineProcess {
    child: Child,
    input: Option<ChildStdin>,
}

impl Drop for EngineProcess {
    fn drop(&mut self) {
        self.input.take();
        let limit = Instant::now() + SHUTDOWN_TIMEOUT;
        while Instant::now() < limit {
            match self.child.try_wait() {
                Ok(Some(_)) => return,
                Ok(None) => thread::sleep(Duration::from_millis(25)),
                Err(_) => break,
            }
        }
        let _ = self.child.kill();
        let _ = self.child.wait();
    }
}

enum SupervisorState {
    Starting,
    Ready {
        process: EngineProcess,
        port: u16,
        token: String,
    },
    Failed(EngineError),
    Stopping,
}

#[derive(Clone)]
pub struct EngineSupervisor {
    state: Arc<Mutex<SupervisorState>>,
    workspace: Arc<PathBuf>,
}

impl EngineSupervisor {
    pub fn new(workspace: PathBuf) -> Self {
        Self {
            state: Arc::new(Mutex::new(SupervisorState::Starting)),
            workspace: Arc::new(workspace),
        }
    }

    pub fn start(&self) {
        let supervisor = self.clone();
        tauri::async_runtime::spawn_blocking(move || {
            let next = match start_engine(&supervisor.workspace) {
                Ok((process, port, token)) => SupervisorState::Ready {
                    process,
                    port,
                    token,
                },
                Err(error) => SupervisorState::Failed(error),
            };
            let mut state = supervisor.state.lock().expect("engine supervisor state");
            if matches!(*state, SupervisorState::Starting) {
                *state = next;
            }
        });
    }

    pub fn connection(&self) -> ConnectionState {
        let mut state = self.state.lock().expect("engine supervisor state");
        match &mut *state {
            SupervisorState::Ready {
                process,
                port,
                token,
            } => {
                if matches!(process.child.try_wait(), Ok(None)) {
                    return ConnectionState::Ready {
                        port: *port,
                        token: token.clone(),
                    };
                }
                *state = SupervisorState::Failed(EngineError::Exited);
                ConnectionState::Unavailable {
                    reason: EngineError::Exited,
                }
            }
            SupervisorState::Starting => ConnectionState::Starting,
            SupervisorState::Failed(reason) => ConnectionState::Unavailable { reason: *reason },
            SupervisorState::Stopping => ConnectionState::Unavailable {
                reason: EngineError::Exited,
            },
        }
    }

    pub fn recover(&self) {
        {
            let mut state = self.state.lock().expect("engine supervisor state");
            if !matches!(*state, SupervisorState::Failed(_)) {
                return;
            }
            *state = SupervisorState::Starting;
        }
        self.start();
    }

    pub fn stop(&self) {
        let old = {
            let mut state = self.state.lock().expect("engine supervisor state");
            std::mem::replace(&mut *state, SupervisorState::Stopping)
        };
        drop(old);
    }
}

#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
struct ReadyMessage {
    port: u16,
}

fn parse_ready(reader: impl Read) -> Result<u16, EngineError> {
    let mut line = Vec::new();
    BufReader::new(reader)
        .take(129)
        .read_until(b'\n', &mut line)
        .map_err(|_| EngineError::StartupProtocol)?;
    if line.len() > 128 || !line.ends_with(b"\n") {
        return Err(EngineError::StartupProtocol);
    }
    serde_json::from_slice::<ReadyMessage>(&line)
        .ok()
        .map(|message| message.port)
        .filter(|port| *port != 0)
        .ok_or(EngineError::StartupProtocol)
}

fn app_origin() -> &'static str {
    if !cfg!(feature = "custom-protocol") {
        "http://127.0.0.1:1420"
    } else if cfg!(target_os = "windows") {
        "http://tauri.localhost"
    } else {
        "tauri://localhost"
    }
}

fn start_engine(workspace: &Path) -> Result<(EngineProcess, u16, String), EngineError> {
    let bundled_layout = if cfg!(windows) {
        "runtime/Scripts/python.exe"
    } else {
        "runtime/bin/python"
    };
    let python = env::var_os("HODOS_ENGINE_PYTHON")
        .map(PathBuf::from)
        .unwrap_or_else(|| workspace.join(bundled_layout));
    if !python.is_absolute() || !python.is_file() {
        return Err(EngineError::InterpreterUnavailable);
    }
    std::fs::create_dir_all(workspace).map_err(|_| EngineError::LaunchFailed)?;
    let token = format!("{}{}", Uuid::new_v4().simple(), Uuid::new_v4().simple());

    let mut command = Command::new(python);
    command
        .args(["-I", "-u", "-m", "hodos", "serve"])
        .current_dir(workspace)
        .env("HODOS_WORKSPACE", workspace)
        .stdin(Stdio::piped())
        .stdout(Stdio::piped())
        .stderr(Stdio::inherit());
    #[cfg(windows)]
    {
        use std::os::windows::process::CommandExt;
        // Suppress a console window for the engine child process.
        command.creation_flags(0x0800_0000);
    }
    let mut child = command.spawn().map_err(|_| EngineError::LaunchFailed)?;
    let output = child.stdout.take();
    let mut process = EngineProcess {
        input: child.stdin.take(),
        child,
    };
    let input = process.input.as_mut().ok_or(EngineError::StartupProtocol)?;
    let mut message =
        serde_json::to_vec(&serde_json::json!({ "token": token, "origin": app_origin() }))
            .map_err(|_| EngineError::StartupProtocol)?;
    message.push(b'\n');
    input
        .write_all(&message)
        .map_err(|_| EngineError::StartupProtocol)?;

    let output = output.ok_or(EngineError::StartupProtocol)?;
    let (send, receive) = mpsc::sync_channel(1);
    thread::spawn(move || {
        let _ = send.send(parse_ready(output));
    });
    let port = receive
        .recv_timeout(STARTUP_TIMEOUT)
        .map_err(|error| match error {
            mpsc::RecvTimeoutError::Timeout => EngineError::StartupTimeout,
            mpsc::RecvTimeoutError::Disconnected => EngineError::StartupProtocol,
        })??;
    Ok((process, port, token))
}

#[cfg(test)]
mod tests {
    use super::{parse_ready, EngineError};

    #[test]
    fn accepts_one_bounded_readiness_frame() {
        assert_eq!(parse_ready(b"{\"port\":49377}\n".as_slice()), Ok(49377));
    }

    #[test]
    fn rejects_invalid_readiness_frames() {
        for invalid in [
            b"{\"port\":0}\n".as_slice(),
            b"{\"port\":49377}",
            b"{\"port\":67777}\n",
            b"{\"port\":42,\"extra\":true}\n",
            &[b'x'; 130],
        ] {
            assert_eq!(parse_ready(invalid), Err(EngineError::StartupProtocol));
        }
    }
}

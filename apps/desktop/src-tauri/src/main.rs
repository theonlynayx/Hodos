#![cfg_attr(not(debug_assertions), windows_subsystem = "windows")]

mod engine;
mod project_picker;

use engine::{ConnectionState, EngineSupervisor};
use tauri::{Manager, RunEvent, State};

#[tauri::command]
fn engine_connection(supervisor: State<'_, EngineSupervisor>) -> ConnectionState {
    supervisor.connection()
}

#[tauri::command]
fn recover_engine(supervisor: State<'_, EngineSupervisor>) {
    supervisor.connection();
    supervisor.recover();
}

#[tauri::command]
async fn pick_project_path(
    window: tauri::WebviewWindow,
    kind: project_picker::ProjectPicker,
    label: String,
) -> Result<Vec<String>, String> {
    if label.len() > 240 || label.is_empty() || label.chars().any(char::is_control) {
        return Err("project_picker_failed".into());
    }
    #[cfg(windows)]
    {
        let owner = window.hwnd().map_err(|_| "project_picker_failed")?.0 as isize;
        tauri::async_runtime::spawn_blocking(move || project_picker::pick(owner, kind, &label))
            .await
            .map_err(|_| "project_picker_failed")?
    }
    #[cfg(not(windows))]
    {
        let _ = (window, kind, label);
        Err("project_picker_unavailable".into())
    }
}

#[tauri::command]
fn show_project_folder(path: String) -> Result<(), String> {
    #[cfg(windows)]
    {
        project_picker::show_project_folder(&path)
    }
    #[cfg(not(windows))]
    {
        let _ = path;
        Err("project_picker_unavailable".into())
    }
}

fn main() {
    let app = tauri::Builder::default()
        .setup(|app| {
            let workspace = std::env::var_os("HODOS_WORKSPACE")
                .map(std::path::PathBuf::from)
                .filter(|path| path.is_absolute())
                .unwrap_or(app.path().app_local_data_dir()?);
            app.manage(EngineSupervisor::new(workspace));
            app.state::<EngineSupervisor>().start();
            Ok(())
        })
        .invoke_handler(tauri::generate_handler![
            engine_connection,
            recover_engine,
            pick_project_path,
            show_project_folder
        ])
        .build(tauri::generate_context!())
        .expect("failed to initialize the Hodos desktop");

    app.run(|app, event| {
        if matches!(event, RunEvent::Exit) {
            app.state::<EngineSupervisor>().stop();
        }
    });
}

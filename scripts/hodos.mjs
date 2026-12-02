import { spawnSync } from 'node:child_process';
import { existsSync, statfsSync } from 'node:fs';
import { arch, availableParallelism, freemem, release, totalmem } from 'node:os';
import { join } from 'node:path';
import { fileURLToPath } from 'node:url';

const root = fileURLToPath(new URL('../', import.meta.url));
const windows = process.platform === 'win32';
const env = {
  ...process.env,
  UV_CACHE_DIR: join(root, 'cache', 'uv'),
  UV_PYTHON_INSTALL_DIR: join(root, 'cache', 'python'),
  CARGO_HOME: join(root, 'cache', 'cargo'),
  CARGO_TARGET_DIR: join(root, 'cache', 'tauri-target'),
  HODOS_WORKSPACE: root,
};
const bootstrapUv = join(root, 'cache', 'bootstrap', 'bin', 'uv.exe');
const uv = process.env.HODOS_UV ?? (windows && existsSync(bootstrapUv) ? bootstrapUv : 'uv');
const enginePython = join(root, 'engine/.venv', windows ? 'Scripts/python.exe' : 'bin/python');
const docsPython = join(root, 'cache/docs-venv', windows ? 'Scripts/python.exe' : 'bin/python');
const manifest = ['--manifest-path', 'apps/desktop/src-tauri/Cargo.toml'];
const [action, flag, ...extra] = process.argv.slice(2);

function run(command, args, { optional = false } = {}) {
  // pnpm is an installed .cmd shim on Windows. These arguments are fixed below.
  const processor = windows && command === 'pnpm';
  const executable = processor ? (process.env.ComSpec ?? 'cmd.exe') : command;
  const parameters = processor ? ['/d', '/s', '/c', ['pnpm', ...args].join(' ')] : args;
  const result = spawnSync(executable, parameters, { cwd: root, env, stdio: 'inherit' });
  if (result.error) console.error(`${command}: ${result.error.message}`);
  if (!optional && result.status !== 0) process.exit(result.status ?? 1);
  return result.status ?? 1;
}

const pnpm = (...args) => run('pnpm', ['--dir', 'apps/desktop', ...args]);
const cargo = (...args) => run('cargo', args);
const python = (...args) => run(enginePython, args);

if (action !== 'research' && (!['setup', 'dev', 'check', 'environment', 'gpu'].includes(action) ||
    (flag !== undefined && !(action === 'setup' && ['--cuda', '--training'].includes(flag))) || extra.length)) {
  console.error('Usage: node scripts/hodos.mjs setup [--cuda|--training] | dev | check | environment | gpu | research');
  process.exit(1);
}

switch (action) {
  case 'setup': {
    const requestedPython = process.env.HODOS_PYTHON ?? '3.12';
    const group = flag ? ['--group', flag.slice(2)] : [];
    run(uv, ['sync', '--project', 'engine', '--locked', '--python', requestedPython, ...group]);
    if (!existsSync(docsPython)) {
      run(uv, ['venv', 'cache/docs-venv', '--python', requestedPython]);
    }
    run(uv, ['pip', 'sync', '--python', docsPython, '--require-hashes', 'docs/requirements.lock']);
    pnpm('install', '--frozen-lockfile', '--store-dir', '../../cache/pnpm-store');
    break;
  }
  case 'dev':
    if (!existsSync(enginePython)) {
      console.error('Set up the Hodos engine first with: node scripts/hodos.mjs setup');
      process.exit(1);
    }
    env.HODOS_ENGINE_PYTHON = enginePython;
    pnpm('tauri', 'dev');
    break;
  case 'check':
    python('-m', 'ruff', 'format', '--check', 'engine');
    python('-m', 'ruff', 'check', 'engine');
    python('-m', 'pyright', '-p', 'engine/pyproject.toml', '--pythonpath', enginePython);
    python('-m', 'pytest', 'engine/tests');
    pnpm('format:check');
    pnpm('lint');
    pnpm('typecheck');
    pnpm('test');
    pnpm('build');
    cargo('fmt', ...manifest, '--check');
    cargo('clippy', ...manifest, '--locked', '--all-targets', '--', '-D', 'warnings');
    cargo('test', ...manifest, '--locked');
    cargo('build', ...manifest, '--locked', '--features', 'custom-protocol');
    run(docsPython, ['-m', 'mkdocs', 'build', '--strict']);
    break;
  case 'environment': {
    const gib = (bytes) => (bytes / 2 ** 30).toFixed(2);
    const volume = statfsSync(root);
    console.log(`${process.platform} ${release()}, ${arch()}, ${availableParallelism()} available threads`);
    console.log(`Memory: ${gib(freemem())} GiB free of ${gib(totalmem())} GiB`);
    console.log(`Workspace volume: ${gib(volume.bavail * volume.bsize)} GiB available`);
    console.log(`Node.js ${process.version}`);
    run('python', ['--version'], { optional: true });
    if (existsSync(enginePython)) run(enginePython, ['--version'], { optional: true });
    run(uv, ['--version'], { optional: true });
    run('pnpm', ['--version'], { optional: true });
    run('rustc', ['--version'], { optional: true });
    run('cargo', ['--version'], { optional: true });
    if (windows) {
      run('powershell.exe', ['-NoProfile', '-File', 'scripts/verify-windows.ps1'], { optional: true });
    }
    run('nvidia-smi', ['--query-gpu=name,driver_version,memory.total,memory.free,compute_cap',
      '--format=csv'], { optional: true });
    break;
  }
  case 'gpu':
    python('-m', 'hodos', 'capabilities');
    break;
  case 'research':
    python('-m', 'hodos', 'research', ...process.argv.slice(3));
    break;
}

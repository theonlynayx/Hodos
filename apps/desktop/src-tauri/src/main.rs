#![cfg_attr(not(debug_assertions), windows_subsystem = "windows")]

mod engine;

use engine::{ConnectionState, EngineSupervisor};
use tauri::{Manager, RunEvent, State};

#[tauri::command]
fn engine_connection(supervisor: State<'_, EngineSupervisor>) -> ConnectionState {
    supervisor.connection()
}

fn main() {
    let supervisor = EngineSupervisor::default();
    let app = tauri::Builder::default()
        .manage(supervisor)
        .setup(|app| {
            app.state::<EngineSupervisor>().start();
            Ok(())
        })
        .invoke_handler(tauri::generate_handler![engine_connection])
        .build(tauri::generate_context!())
        .expect("failed to initialize the Hodos desktop");

    app.run(|app, event| {
        if matches!(event, RunEvent::Exit) {
            app.state::<EngineSupervisor>().stop();
        }
    });
}

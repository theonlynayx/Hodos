fn main() {
    let attrs = tauri_build::Attributes::new()
        .app_manifest(tauri_build::AppManifest::new().commands(&["engine_connection"]));
    tauri_build::try_build(attrs).expect("failed to configure the Hodos desktop build");
}

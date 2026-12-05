#[derive(Clone, Copy, serde::Deserialize)]
#[serde(rename_all = "snake_case")]
pub enum ProjectPicker {
    Folder,
    Manifest,
    Archive,
    Media,
}

#[cfg(windows)]
pub fn pick(owner: isize, kind: ProjectPicker, label: &str) -> Result<Vec<String>, String> {
    use windows::{
        core::PCWSTR,
        Win32::{
            Foundation::{ERROR_CANCELLED, HWND},
            System::Com::{
                CoCreateInstance, CoInitializeEx, CoTaskMemFree, CoUninitialize,
                CLSCTX_INPROC_SERVER, COINIT_APARTMENTTHREADED,
            },
            UI::Shell::{
                Common::COMDLG_FILTERSPEC, FileOpenDialog, IFileOpenDialog, IShellItem,
                FOS_ALLOWMULTISELECT, FOS_DONTADDTORECENT, FOS_FILEMUSTEXIST, FOS_FORCEFILESYSTEM,
                FOS_NOCHANGEDIR, FOS_PATHMUSTEXIST, FOS_PICKFOLDERS, SIGDN_FILESYSPATH,
            },
        },
    };
    struct Apartment;
    impl Drop for Apartment {
        fn drop(&mut self) {
            // The guard is created only after initialization on this thread succeeds.
            unsafe { CoUninitialize() }
        }
    }
    let canceled = windows::core::HRESULT::from_win32(ERROR_CANCELLED.0);
    let filesystem_path = |item: IShellItem| -> windows::core::Result<String> {
        unsafe {
            let raw = item.GetDisplayName(SIGDN_FILESYSPATH)?;
            let path = raw.to_string();
            CoTaskMemFree(Some(raw.as_ptr().cast()));
            Ok(path?)
        }
    };
    let selection = || -> windows::core::Result<Vec<String>> {
        // The blocking worker keeps this apartment and the dialog on one thread.
        unsafe {
            CoInitializeEx(None, COINIT_APARTMENTTHREADED).ok()?;
            let _apartment = Apartment;
            let dialog: IFileOpenDialog =
                CoCreateInstance(&FileOpenDialog, None, CLSCTX_INPROC_SERVER)?;
            let mut options = dialog.GetOptions()?
                | FOS_FORCEFILESYSTEM
                | FOS_PATHMUSTEXIST
                | FOS_NOCHANGEDIR
                | FOS_DONTADDTORECENT;
            if matches!(kind, ProjectPicker::Folder) {
                options |= FOS_PICKFOLDERS;
                dialog.SetOptions(options)?;
            } else {
                let pattern = match kind {
                    ProjectPicker::Manifest => "project.hodos",
                    ProjectPicker::Archive => "*.hodos.zip;*.zip",
                    ProjectPicker::Media => {
                        "*.jpg;*.jpeg;*.png;*.webp;*.mp4;*.mov;*.avi;*.webm;*.ogv"
                    }
                    ProjectPicker::Folder => unreachable!(),
                };
                let name: Vec<u16> = label.encode_utf16().chain([0]).collect();
                let filter: Vec<u16> = pattern.encode_utf16().chain([0]).collect();
                if matches!(kind, ProjectPicker::Media) {
                    options |= FOS_ALLOWMULTISELECT;
                }
                dialog.SetOptions(options | FOS_FILEMUSTEXIST)?;
                dialog.SetFileTypes(&[COMDLG_FILTERSPEC {
                    pszName: PCWSTR::from_raw(name.as_ptr()),
                    pszSpec: PCWSTR::from_raw(filter.as_ptr()),
                }])?;
            }
            match dialog.Show(Some(HWND(owner as *mut _))) {
                Err(error) if error.code() == canceled => return Ok(Vec::new()),
                result => result?,
            }
            if !matches!(kind, ProjectPicker::Media) {
                return Ok(vec![filesystem_path(dialog.GetResult()?)?]);
            }
            let items = dialog.GetResults()?;
            let count = items.GetCount()?;
            if count > 250 {
                return Err(windows::core::Error::from_hresult(
                    windows::core::HRESULT::from_win32(87),
                ));
            }
            let mut paths = Vec::with_capacity(count as usize);
            for index in 0..count {
                paths.push(filesystem_path(items.GetItemAt(index)?)?);
            }
            Ok(paths)
        }
    };
    selection().map_err(|_| String::from("project_picker_failed"))
}

#[cfg(windows)]
pub fn show_project_folder(value: &str) -> Result<(), String> {
    use std::{os::windows::ffi::OsStrExt, path::Path};
    use windows::{
        core::{w, PCWSTR},
        Win32::UI::{Shell::ShellExecuteW, WindowsAndMessaging::SW_SHOWNORMAL},
    };
    let local = |path: &Path| {
        use std::path::{Component, Prefix};
        matches!(
            path.components().next(),
            Some(Component::Prefix(prefix))
                if matches!(prefix.kind(), Prefix::Disk(_) | Prefix::VerbatimDisk(_))
        ) && path.is_absolute()
    };
    let path = Path::new(value);
    if !local(path) || value.len() > 1024 || value.chars().any(char::is_control) {
        return Err("project_path".into());
    }
    let path = path.canonicalize().map_err(|_| "project_path")?;
    if !local(&path) || !path.is_dir() || !path.join("project.hodos").is_file() {
        return Err("project_path".into());
    }
    let encoded: Vec<u16> = path.as_os_str().encode_wide().chain([0]).collect();
    // Only a verified local project folder is passed to the shell, without arguments.
    let result = unsafe {
        ShellExecuteW(
            None,
            w!("open"),
            PCWSTR::from_raw(encoded.as_ptr()),
            PCWSTR::null(),
            PCWSTR::null(),
            SW_SHOWNORMAL,
        )
    };
    if result.0 as isize <= 32 {
        return Err("project_picker_failed".into());
    }
    Ok(())
}

# Windows installation

## Distribution status

The RC2 distribution uses an unsigned Windows x64 NSIS installer.

It contains the desktop application. The engine runtime, machine learning dependencies and approved model checkpoints are provisioned separately.

Installation on a previously unconfigured machine has not been verified.

## Prerequisites

- Windows 11 x64.
- Microsoft Edge WebView2 Runtime.
- Python 3.12 x64.
- uv Python package manager.
- Sufficient storage for the machine learning runtime.
- Compatible NVIDIA graphics hardware and drivers for CUDA.
- Approved operational checkpoints and registry records.

Internet access is required for a new dependency cache unless the necessary compatible wheels have already been acquired.

## Installation files

Keep the matching RC2 components together:

    Hodos_1.0.0-rc.2_x64-setup.exe
    hodos_engine-1.0.0rc2-py3-none-any.whl
    requirements-windows.txt
    provision-windows-engine.ps1

Only use packages obtained from a trusted source and verified against their published checksums.

## Desktop installation

Run the installer for a current-user installation.

The RC2 installer is unsigned. Windows may display a publisher or reputation warning. Verify its origin and checksum.

## Engine provisioning

Open PowerShell in the directory containing the matching engine wheel, requirements and provisioning script.

    ./provision-windows-engine.ps1 -Uv uv.exe -Python "C:/path/to/Python312/python.exe" -Wheel ./hodos_engine-1.0.0rc2-py3-none-any.whl -Requirements ./requirements-windows.txt

Replace the Python path with the actual local installation.

The provisioning script supports an Offline switch when the required compatible packages are already cached.

## Model provisioning

Obtain the approved operational checkpoints separately.

Preserve their registry-relative paths, model records, experiment provenance and scene detector preferences.

Do not silently replace missing operational models with unrelated pretrained checkpoints.

Verify model availability in Model Lab before starting analyses.

## First launch

1. Launch Hodos from the Windows Start menu.
2. Confirm that the local engine is ready.
3. Open Settings and check the CUDA diagnostic.
4. Create a project or open an existing permitted project.
5. Run a small representative analysis.
6. Confirm that results can be saved and reopened.

For offline use, disable optional online geographic acquisition and use available cached geographic context.

## Uninstallation

Uninstall the desktop application through Windows.

The verified RC2 uninstall preserved project files and the separately provisioned runtime.

Back up important research files before manually removing application-data directories or project folders.

## Known limitations

- The installer is not digitally signed.
- The package is not a self-contained machine learning runtime.
- Clean-machine installation remains unverified.
- Model and demonstration asset availability depends on applicable redistribution permissions.
- Linux graphical execution is not release-validated.

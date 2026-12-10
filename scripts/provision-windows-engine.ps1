[CmdletBinding()]
param(
    [Parameter(Mandatory)] [string] $Uv,
    [Parameter(Mandatory)] [string] $Python,
    [Parameter(Mandatory)] [string] $Wheel,
    [Parameter(Mandatory)] [string] $Requirements,
    [string] $Workspace = (Join-Path $env:LOCALAPPDATA 'org.hodos.desktop'),
    [switch] $Offline
)

$ErrorActionPreference = 'Stop'
$uvExecutable = (Get-Command $Uv -CommandType Application).Source
$interpreter = (Resolve-Path -LiteralPath $Python).Path
$wheelPath = (Resolve-Path -LiteralPath $Wheel).Path
$lockPath = (Resolve-Path -LiteralPath $Requirements).Path
if (!$Workspace -or $env:OS -ne 'Windows_NT') {
    throw 'Use a writable Windows application data directory.'
}
& $interpreter -I -c "import struct,sys; raise SystemExit(sys.version_info[:2] != (3, 12) or struct.calcsize('P') != 8)"
if ($LASTEXITCODE) { throw 'Hodos requires 64-bit Python 3.12.' }

$Workspace = [IO.Path]::GetFullPath($Workspace)
$runtime = Join-Path $Workspace 'runtime'
$targetPython = Join-Path $runtime 'Scripts/python.exe'
New-Item -ItemType Directory -Force $Workspace | Out-Null
$uvNetwork = @()
if ($Offline) { $uvNetwork += '--offline' }
if (!(Test-Path -LiteralPath $targetPython -PathType Leaf)) {
    & $uvExecutable venv --python $interpreter --no-python-downloads @uvNetwork $runtime
    if ($LASTEXITCODE) { throw 'Could not create the Hodos engine environment.' }
}
& $uvExecutable pip sync --python $targetPython --require-hashes --extra-index-url 'https://download.pytorch.org/whl/cu128' --index-strategy unsafe-best-match @uvNetwork $lockPath
if ($LASTEXITCODE) { throw 'Locked engine dependencies could not be installed.' }
& $uvExecutable pip install --python $targetPython --no-deps @uvNetwork $wheelPath
if ($LASTEXITCODE) { throw 'Could not install the Hodos engine wheel.' }
& $targetPython -I -c "from hodos import __version__; print('Hodos engine ' + __version__)"
if ($LASTEXITCODE) { throw 'The provisioned engine did not start.' }

$hodosWindows = Get-ItemProperty -LiteralPath 'HKLM:\SOFTWARE\Microsoft\Windows NT\CurrentVersion'
Write-Output "Windows $($hodosWindows.DisplayVersion) build $($hodosWindows.CurrentBuild).$($hodosWindows.UBR)"
if (Get-Command py -ErrorAction SilentlyContinue) {
    py -0p
}
$hodosVsWhere = Join-Path ${env:ProgramFiles(x86)} 'Microsoft Visual Studio\Installer\vswhere.exe'
if (Test-Path -LiteralPath $hodosVsWhere) {
    $hodosVs = & $hodosVsWhere -latest -products '*' -requires Microsoft.VisualStudio.Component.VC.Tools.x86.x64 -property installationPath
    if ($hodosVs) {
        Get-ChildItem -LiteralPath (Join-Path $hodosVs 'VC\Tools\MSVC') -Directory |
            ForEach-Object { Write-Output "MSVC $($_.Name)" }
    } else {
        Write-Output 'MSVC x64 tools were not located by vswhere.'
    }
}
$hodosWebView = Join-Path ${env:ProgramFiles(x86)} 'Microsoft\EdgeWebView\Application'
if (Test-Path -LiteralPath $hodosWebView) {
    Get-ChildItem -LiteralPath $hodosWebView -Directory |
        Where-Object Name -Match '^\d+(\.\d+){3}$' |
        ForEach-Object { Write-Output "WebView2 $($_.Name)" }
}

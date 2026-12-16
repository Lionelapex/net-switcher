# Build a standalone GUI. Elevation is requested only for network changes.
param([ValidateSet('NetSwitcher','NetSwitcher-2')][string]$Name = 'NetSwitcher')
$ErrorActionPreference = 'Stop'
Push-Location -LiteralPath $PSScriptRoot
try {
    if (-not (Test-Path -LiteralPath 'assets\NetSwitcher.ico') -or -not (Test-Path -LiteralPath 'assets\logo.png')) {
        python build_icon.py
        if ($LASTEXITCODE -ne 0) { throw 'Icon generation failed.' }
    }
    $arguments = @(
        '--noconfirm', '--clean', '--onefile', '--windowed',
        '--hidden-import', 'pystray._win32', '--name', $Name,
        '--icon', "$PSScriptRoot\assets\NetSwitcher.ico",
        '--add-data', "$PSScriptRoot\assets\NetSwitcher.ico;assets",
        '--add-data', "$PSScriptRoot\assets\logo.png;assets",
        '--collect-data', 'customtkinter', '--specpath', "$PSScriptRoot\build",
        "$PSScriptRoot\main.py"
    )
    python -m PyInstaller @arguments
    if ($LASTEXITCODE -ne 0) { throw 'PyInstaller failed.' }
    Get-Item -LiteralPath "dist\$Name.exe" | Select-Object FullName, Length
} finally {
    Pop-Location
}

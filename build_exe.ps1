# Rebuild NetSwitcher.exe (standalone Windows GUI executable with UAC admin manifest)
$ErrorActionPreference = 'Stop'
Set-Location $PSScriptRoot

python build_icon.py
python -m PyInstaller `
    --noconfirm `
    --clean `
    --onefile `
    --windowed `
    --uac-admin `
    --name NetSwitcher `
    --icon assets\NetSwitcher.ico `
    --add-data "assets\NetSwitcher.ico;assets" `
    --add-data "assets\logo.png;assets" `
    --collect-data customtkinter `
    main.py

Write-Host "Build complete: $PSScriptRoot\dist\NetSwitcher.exe" -ForegroundColor Green

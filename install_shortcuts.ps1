# Creates Desktop and Start Menu shortcuts pointing to dist\NetSwitcher.exe
$ErrorActionPreference = 'Stop'

$exePath = Join-Path $PSScriptRoot 'dist\NetSwitcher.exe'
$iconPath = Join-Path $PSScriptRoot 'assets\NetSwitcher.ico'

if (-not (Test-Path $exePath)) {
    throw "Executable not found at $exePath. Run build_exe.ps1 first."
}

$desktopDir = [Environment]::GetFolderPath('Desktop')
if ([string]::IsNullOrWhiteSpace($desktopDir)) {
    $desktopDir = Join-Path $env:USERPROFILE 'Desktop'
}

$startMenuDir = [Environment]::GetFolderPath('Programs')
if ([string]::IsNullOrWhiteSpace($startMenuDir)) {
    $startMenuDir = Join-Path $env:APPDATA 'Microsoft\Windows\Start Menu\Programs'
}

$shell = New-Object -ComObject WScript.Shell

function New-AppShortcut([string]$lnkPath) {
    $parent = Split-Path -Parent $lnkPath
    if (-not (Test-Path $parent)) {
        New-Item -ItemType Directory -Path $parent -Force | Out-Null
    }
    $sc = $shell.CreateShortcut($lnkPath)
    $sc.TargetPath = $exePath
    $sc.WorkingDirectory = Split-Path -Parent $exePath
    $sc.Description = 'NetSwitcher - Ethernet / Wi-Fi Switcher & Load-Balancing Proxy'
    if (Test-Path $iconPath) {
        $sc.IconLocation = "$iconPath,0"
    } else {
        $sc.IconLocation = "$exePath,0"
    }
    $sc.Save()
    Write-Host "Created shortcut: $lnkPath"
}

New-AppShortcut (Join-Path $desktopDir 'NetSwitcher.lnk')
New-AppShortcut (Join-Path $startMenuDir 'NetSwitcher.lnk')

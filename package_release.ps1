# Package only the tested executable, user guide and license.
param([string]$Executable = (Join-Path $PSScriptRoot 'dist\NetSwitcher.exe'))
$ErrorActionPreference = 'Stop'
$target = Join-Path $PSScriptRoot 'build\release'
New-Item -ItemType Directory -Path $target -Force | Out-Null
$exe = Join-Path $target 'NetSwitcher.exe'
$zip = Join-Path $target 'NetSwitcher-Windows-x64.zip'
$guide = Join-Path $PSScriptRoot 'docs\NetSwitcher-2.md'
$license = Join-Path $PSScriptRoot 'LICENSE'
if ((Get-Item -LiteralPath $Executable).Length -lt 1MB) { throw 'Missing or incomplete executable.' }
Copy-Item -LiteralPath $Executable -Destination $exe -Force
Compress-Archive -LiteralPath $exe, $guide, $license -DestinationPath $zip -Force
$lines = foreach ($file in @($exe, $zip)) {
    $digest = (Get-FileHash -Algorithm SHA256 -LiteralPath $file).Hash.ToLowerInvariant()
    "$digest  $([IO.Path]::GetFileName($file))"
}
$lines -join [char]10 | Set-Content -LiteralPath (Join-Path $target 'SHA256SUMS.txt') -Encoding ascii -NoNewline
$lines

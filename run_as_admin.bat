@echo off
REM Launches NetSwitcher with Windows Administrator privileges (required to change routing metrics / toggle adapters).
powershell -NoProfile -ExecutionPolicy Bypass -Command "Start-Process -FilePath 'pythonw.exe' -ArgumentList '\"%~dp0main.py\"' -Verb RunAs"

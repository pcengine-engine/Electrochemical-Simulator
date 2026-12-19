@echo off
cd /d "%~dp0.."
where py >nul 2>nul
if errorlevel 1 (
    python install_physimesh.py %*
) else (
    py -3.12 install_physimesh.py %*
)
if errorlevel 1 pause

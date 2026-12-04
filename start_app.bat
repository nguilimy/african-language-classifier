@echo off
rem Double-click to start the web app (creates the environment on first run).
cd /d "%~dp0"
powershell -ExecutionPolicy Bypass -File "%~dp0start_app.ps1"
pause

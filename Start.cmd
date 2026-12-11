@echo off
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (echo Run Setup.ps1 first & pause & exit /b 1)
if not exist "data\run\tracks.json" (echo Run Build.ps1 first & pause & exit /b 1)
.venv\Scripts\python.exe scripts\start.py
if errorlevel 1 pause

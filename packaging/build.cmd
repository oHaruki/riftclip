@echo off
rem Builds dist\riftclip\riftclip.exe
cd /d "%~dp0.."
if not exist .venv (python -m venv .venv || exit /b 1)
.venv\Scripts\python -m pip --version >nul 2>&1 || .venv\Scripts\python -m ensurepip >nul
.venv\Scripts\python -m pip install -q -e .[build] || exit /b 1
.venv\Scripts\python -m PyInstaller --noconfirm --clean packaging\riftclip.spec || exit /b 1
echo.
echo Done: dist\riftclip\riftclip.exe

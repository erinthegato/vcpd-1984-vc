@echo off
cd /d "%~dp0"
where python >nul 2>nul || (echo Python 3 is not installed. & pause & exit /b 1)
python install.py --uninstall

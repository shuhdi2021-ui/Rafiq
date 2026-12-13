@echo off
chcp 65001 >nul
cd /d "%~dp0"
py -m pip install --upgrade pyinstaller
py -m PyInstaller --noconfirm --clean --onefile --windowed --name Rafiq app.py
if exist "dist\Rafiq.exe" (echo Build complete: dist\Rafiq.exe) else (echo Build failed)
pause

@echo off
cd /d "%~dp0"
python -m pip install -q -r requirements.txt pyinstaller
python -m PyInstaller --noconfirm --onefile --windowed --name SelfService app.py
echo.
echo Pronto! O programa esta em dist\SelfService.exe
pause

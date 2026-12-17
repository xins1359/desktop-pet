@echo off
rem Build dist\vibe-pet.exe on Windows (uses an isolated venv in .build-venv)
setlocal
cd /d "%~dp0"

if not exist .build-venv\Scripts\python.exe (
    python -m venv .build-venv || goto :fail
)
set PY=.build-venv\Scripts\python.exe
%PY% -m pip install -r requirements.txt pyinstaller || goto :fail
%PY% make_icon.py || goto :fail
%PY% -m PyInstaller --noconfirm --clean --onefile --windowed --name vibe-pet ^
    --icon assets\icon.ico --add-data "assets\icon.png;assets" ^
    --hidden-import pynput.keyboard._win32 --hidden-import pynput.mouse._win32 ^
    pet.py || goto :fail

echo.
echo Done: dist\vibe-pet.exe
exit /b 0

:fail
echo Build failed.
exit /b 1

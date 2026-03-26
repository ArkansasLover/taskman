@echo off
REM Build script for TaskManager — run from the project root
REM Produces: dist\taskman\taskman.exe

echo Installing dependencies...
pip install -r requirements.txt

echo.
echo Building executable...
pyinstaller ^
    --name taskman ^
    --onedir ^
    --console ^
    --add-data "storage;storage" ^
    --add-data "core;core" ^
    --add-data "ui;ui" ^
    main.py

echo.
echo Done! Executable is at: dist\taskman\taskman.exe
echo The 'data' folder will be created next to the exe on first run.
pause

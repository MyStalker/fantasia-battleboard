@echo off
setlocal
cd /d "%~dp0"
title Fantasia Battleboard
where py.exe >nul 2>&1
if errorlevel 1 goto python_missing
py -3.10 --version >nul 2>&1
if errorlevel 1 goto python_missing

echo Keep this window open while using Battleboard. Press Ctrl+C to stop.
if exist "local-data\remote-mcp-demo.json" goto connected
if exist "local-data\remote-mcp-demo.json.bak" goto connected
echo Starting the offline editor at http://127.0.0.1:18866/
py -3.10 -u -m battleboard.editor --file local-data/encounter.json --port 18866 --open
goto finished

:connected
echo Starting the saved Battleboard at http://127.0.0.1:18866/
py -3.10 -u -m battleboard.editor --file local-data/remote-mcp-demo.json --port 18866 --bridge-port 18867 --bridge-key-file local-data/remote-mcp-demo.bridge-key --open

:finished
set "board_exit=%errorlevel%"
echo Battleboard exited with code %board_exit%.
if not "%board_exit%"=="0" echo If Battleboard is already running, open http://127.0.0.1:18866/ or stop its other launcher window first.
pause
exit /b %board_exit%

:python_missing
echo Battleboard's Windows launcher needs Python 3.10 and the Windows Python launcher ^(py.exe^).
echo Install Python 3.10 with the launcher enabled, then try again.
pause
exit /b 1

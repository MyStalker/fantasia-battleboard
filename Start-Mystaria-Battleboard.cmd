@echo off
setlocal
cd /d "%~dp0"
title Mystaria Battleboard - Manual Board
where py.exe >nul 2>&1
if errorlevel 1 goto python_missing
py -3.10 --version >nul 2>&1
if errorlevel 1 goto python_missing

echo Starting a dedicated offline Mystaria encounter at http://127.0.0.1:18876/
echo Keep this window open while using Battleboard. Press Ctrl+C to stop.
py -3.10 -u -m battleboard.editor --ruleset mystaria --file local-data/mystaria.json --port 18876 --open
set "board_exit=%errorlevel%"
if not "%board_exit%"=="0" echo Check the console error, or open the existing editor at http://127.0.0.1:18876/
pause
exit /b %board_exit%

:python_missing
echo Battleboard needs Python 3.10 and the Windows Python launcher.
pause
exit /b 1

@echo off
setlocal
cd /d "%~dp0"
if not exist "local-data\remote-mcp-demo.json" (
  echo The local Battleboard encounter could not be found.
  pause
  exit /b 1
)
title Fantasia Battleboard
echo Keep this window open while using the Battleboard. Press Ctrl+C to stop.
py -3.10 -u -m battleboard.editor --file local-data/remote-mcp-demo.json --port 18866 --bridge-port 18867 --bridge-key-file local-data/remote-mcp-demo.bridge-key --open
set "board_exit=%errorlevel%"
echo Battleboard exited with code %board_exit%.
pause
exit /b %board_exit%

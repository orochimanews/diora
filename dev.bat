@echo off
setlocal
cd /d "%~dp0"
title Diora

set "DIORA_DATA_DIR=%~dp0data"

if not exist "bin\mpv.exe" (
  echo [Diora] mpv.exe not found, downloading it...
  uv run python scripts/fetch_mpv.py
  if errorlevel 1 goto error
)

echo [Diora] Syncing dependencies...
uv sync
if errorlevel 1 goto error

echo [Diora] Starting Diora...
uv run python -m diora %*
if errorlevel 1 goto error
goto end

:error
echo.
echo [Diora] Something failed. Read the messages above.
pause

:end
endlocal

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

set "NEED_FFMPEG=0"
if not exist "bin\ffmpeg.exe" set "NEED_FFMPEG=1"
where ffmpeg >nul 2>nul
if not errorlevel 1 set "NEED_FFMPEG=0"
if "%NEED_FFMPEG%"=="1" (
  echo [Diora] ffmpeg.exe not found, downloading it...
  uv run python scripts/fetch_ffmpeg.py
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

@echo off
setlocal
cd /d "%~dp0"
title Diora deploy

set "DIORA_DATA_DIR=%~dp0data"

where uv >nul 2>nul
if errorlevel 1 goto no_uv

if not exist "bin\mpv.exe" (
  echo [Diora] Fetching mpv.exe...
  uv run python scripts/fetch_mpv.py
  if errorlevel 1 goto error
)

if not exist "bin\ffmpeg.exe" (
  echo [Diora] Fetching ffmpeg.exe...
  uv run python scripts/fetch_ffmpeg.py
  if errorlevel 1 goto error
)

if exist "uv.lock" (
  echo [Diora] Syncing dependencies from uv.lock...
  uv sync --frozen
) else (
  echo [Diora] Syncing dependencies...
  uv sync
)
if errorlevel 1 goto error

echo [Diora] Generating application icon...
uv run python scripts/make_icon.py
if errorlevel 1 goto error

echo [Diora] Building Diora.exe with PyInstaller...
uv run pyinstaller --noconfirm --clean build\diora.spec
if errorlevel 1 goto error

echo [Diora] Creating launcher shortcut...
uv run python scripts/make_shortcut.py
if errorlevel 1 goto error

echo.
echo [Diora] Build finished.
echo [Diora] Executable: dist\Diora\Diora.exe
echo [Diora] Shortcut:   Diora.lnk
echo [Diora] Data folder: %~dp0data
goto end

:no_uv
echo [Diora] uv was not found in PATH. Install it first: https://docs.astral.sh/uv/
pause
goto end

:error
echo.
echo [Diora] Deployment failed. Read the messages above.
pause

:end
endlocal

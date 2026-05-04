@echo off
setlocal
cd /d %~dp0
where python >nul 2>nul
if errorlevel 1 (
  echo Python was not found on PATH.
  exit /b 1
)
set PYTHONPATH=%CD%\src
python -m vid_splitter.gui

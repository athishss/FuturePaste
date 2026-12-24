@echo off
cd /d "%~dp0"
if exist ".venv\Scripts\python.exe" (
  ".venv\Scripts\python.exe" -m futurepaste --set-key
) else (
  python -m futurepaste --set-key
)
pause

@echo off
setlocal
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
  echo Lingkungan Python belum tersedia. Ikuti petunjuk instalasi README.md.
  pause
  exit /b 1
)
set DATHAFA_HOST=127.0.0.1
set DATHAFA_PORT=8000
".venv\Scripts\python.exe" app.py --buka
if errorlevel 1 (
  echo Jika server sudah aktif, buka http://127.0.0.1:8000
  pause
)

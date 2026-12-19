@echo off
setlocal
cd /d "%~dp0" || exit /b 1
title DathafaApps - Update Otomatis
if not exist ".venv\Scripts\python.exe" (
  echo Python proyek belum ditemukan. Jalankan berkas ini dari folder proyek DathafaApps di laptop.
  pause
  exit /b 1
)
if not exist "mobile\pythonanywhere\watch.py" (
  echo Program pembaruan belum ditemukan. Periksa folder mobile\pythonanywhere di proyek.
  pause
  exit /b 1
)
".venv\Scripts\python.exe" -X utf8 -u "mobile\pythonanywhere\watch.py"
set "result=%errorlevel%"
if not "%result%"=="0" echo Program berhenti. Baca pesan di atas sebelum mencoba lagi.
pause
exit /b %result%

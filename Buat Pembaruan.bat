@echo off
setlocal
cd /d "%~dp0"
".venv\Scripts\python.exe" mobile\release.py
if errorlevel 1 (
  echo Pembuatan gagal. Jangan unggah paket ini.
  pause
  exit /b 1
)
echo.
echo ZIP selesai dibuat di laptop. Situs belum diperbarui.
echo Untuk mengunggah otomatis, buka "Update Otomatis.bat" di folder ini.
echo Masukkan token hanya saat jendela itu meminta "Token API PythonAnywhere".
echo Untuk pemasangan pertama atau unggah manual, lihat dist\Akun-v3\Panduan-Flask-Gratis.md
echo Setelah terbit, bagikan https://dathafaapps.pythonanywhere.com/unduh
echo.
echo Tekan tombol apa saja untuk menutup jendela ini.
pause >nul

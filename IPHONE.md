# Uji login iPhone

Di iPhone, login admin dilaporkan gagal dengan pesan bahwa nomor HP, nama pengguna, atau kata sandi salah. Di Android, akun yang sama dilaporkan bisa masuk. Penyebabnya belum dikonfirmasi di perangkat fisik. QR admin tetap membuka formulir manual. QR pegawai memakai kode sekali pakai.

## Uji lokal

Gunakan Python 3.13, Google Chrome dan terminal di folder utama proyek. Chrome dipakai untuk membuat ikon saat build pertama. Buat lingkungan virtual dengan `python -m venv .venv`, lalu aktifkan dengan `.\.venv\Scripts\Activate.ps1` di PowerShell atau `source .venv/bin/activate` di macOS atau Linux. Bila perlu, gunakan `python3` untuk membuat lingkungan virtual.

```sh
python -m pip install -r mobile/deploy/requirements.txt "Pillow>=11,<13" playwright
python -m playwright install webkit
python mobile/buildweb.py
python mobile/testios.py webkit
```

Tes menjalankan Flask di komputer lokal dengan akun dan basis data sementara. Tes memakai profil iPhone 13 di WebKit, memblokir service worker, dan memeriksa login manual, kode QR, penyimpanan browser yang dibatasi, cookie yang ditolak, dan logout. Jalankan `python mobile/testios.py chromium` sebagai pembanding. Untuk menguji pembaruan web dan cache, jalankan `python mobile/testmobile.py chromium`.

## Telusuri kegagalan

1. Pada [formulir login](mobile/web/account.js), periksa `identity` dan `phoneDigits`. Perhatikan perubahan format nomor, isian otomatis dan tanda baca dari keyboard. Kata sandi harus tetap persis seperti saat dibuat.
2. Untuk login manual termasuk QR admin, cek status HTTP `POST /api/auth/login`. Respons 401 pada tahap ini menunjukkan kredensial ditolak. Periksa [pemeriksaan akun](mobile/accounts.py). Untuk QR pegawai, cek `POST /api/auth/qr` dan [alur QR](mobile/web/qr.js).
3. Jika login sukses, cek `GET /api/me` di [pengelolaan sesi](mobile/web/mobile.js). Respons 401 di tahap ini menunjukkan sesi tidak terbaca. Catat apakah aplikasi dibuka lewat Safari, ikon layar utama, atau browser dalam aplikasi.
4. Untuk percobaan baru pada rilis yang mendukungnya, pemilik akun admin utama dapat memeriksa **Log → Login** pada jam kejadian. Gunakan versi iOS, waktu, cara membuka aplikasi, dan status HTTP untuk membandingkan hasil.

Jangan unggah kata sandi, nomor pribadi, QR, cookie, basis data, atau rekaman jaringan mentah. Jika tes otomatis lulus tetapi masalah masih muncul, ulangi pada iPhone fisik dengan akun uji dan catat apakah formulir lama masih tersimpan di cache.

Edit sumber di `mobile/web/`, lalu jalankan kembali `python mobile/buildweb.py`. Folder `mobile/www/` dibuat otomatis. Kirim usulan perbaikan lewat branch terpisah dan pull request.

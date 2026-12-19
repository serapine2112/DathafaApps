# DathafaApps untuk Windows x64

Klik dua kali **DathafaApps.exe**. Jendela kecil akan membuka DathafaApps di browser utama. Jika halaman belum terlihat, klik **Buka di browser**. Alamat lokal menggunakan port yang tersedia dan bisa berubah saat aplikasi dibuka lagi.

- Biarkan jendela DathafaApps terbuka selama menggunakan aplikasi. Simpan laporan yang diperlukan, lalu klik **Tutup DathafaApps** untuk menghentikan server. Menutup tab browser saja tidak menghentikan proses.
- Gunakan rekap bulanan untuk melihat jumlah ayam sehat, sakit, dan mati menurut kandang. Unduh berkas Excel `.xls` untuk menyimpan salinan laporan.
- Untuk mencoba skrining, klik **Coba contoh**, lalu pilih **Analisis kasus**. Saat pertama kali digunakan, detektor dan model bahasa perlu dimuat ke memori. Tunggu hingga hasil muncul. Hindari membuka beberapa salinan sekaligus.
- Aplikasi memakai browser di laptop yang sama. Pengolahan foto dan pemilihan ringkasan jurnal berjalan lokal. Koneksi internet hanya diperlukan saat membuka artikel di situs penerbit. Gunakan versi sumber jika membutuhkan akses kamera HP melalui jaringan.
- Hasil analisis foto merupakan skrining awal dengan empat rujukan yang dikurasi. Konfirmasikan kondisi ayam ke dokter hewan.

## Pindah ke komputer lain

Gunakan **DathafaApps-Setup.exe** untuk memasang aplikasi beserta Python, pustaka, dan kedua model. Installer akan menawarkan Microsoft Visual C++ Redistributable x64 jika diperlukan. Buka aplikasi dari Start atau desktop. Hapus instalasi melalui Pengaturan Windows, bagian Aplikasi.

Untuk versi portabel, salin **seluruh folder DathafaApps** beserta folder `app` dan `runtime`. Aplikasi memerlukan Windows 10/11 x64, .NET Framework 4.8, dan [Microsoft Visual C++ Redistributable x64](https://aka.ms/vs/17/release/vc_redist.x64.exe). Gunakan folder dengan jalur pendek, misalnya `D:\DathafaApps`. Sediakan setidaknya 3 GB ruang kosong untuk aplikasi terpasang, di luar berkas installer.

Dokumentasi teknis dan rujukan ada di `app/README.md`. Kode aplikasi mendapat lisensi AGPL-3.0. Lihat `LICENSE`, `runtime/LICENSE.txt` untuk Python, `app/models/qwen/LICENSE` untuk Qwen, dan metadata lisensi setiap pustaka di `runtime/Lib/site-packages`.

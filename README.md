# DathafaApps

**Versi akun dan rekap bersama** ada di [panduan HP dan web](mobile/README.md). Gunakan berkas terbaru di **dist/Akun-v3**. Lihat [langkah pembaruan PythonAnywhere](mobile/pythonanywhere/README.md) sebelum memperbarui APK lama. Login membutuhkan internet. Bagian di bawah berlaku untuk aplikasi lokal Windows.

DathafaApps membantu pekerja mencatat kondisi **sekelompok ayam di satu kandang**. Aplikasi mencocokkan tanda dari foto dan pengamatan dengan empat artikel penelitian. Setiap kemungkinan disajikan dalam satu paragraf dengan tautan artikel dan lokasi bukti. Hasilnya untuk skrining awal. Diagnosis dan keputusan penanganan memerlukan pemeriksaan dokter hewan.

## Kandang dan rekap bulanan

Di **Rekap bulanan → Daftarkan kelompok**, masukkan populasi sehat awal sekali saja. Misalnya, daftarkan 100 ekor di kandang 01. Jika populasi lama sudah tercatat, jangan mendaftarkannya lagi. Tanpa populasi awal, rekap hanya mencakup jumlah yang dilaporkan.

1. Di **Skrining**, masukkan nomor kandang. Isi **Sakit baru** untuk ayam yang baru menunjukkan gejala yang sama dan masih hidup. Gunakan laporan terpisah untuk gejala berbeda. Kosongkan semua jumlah bila hanya ingin melihat hasil skrining.
2. Isi **Mati** untuk seluruh kematian baru. Jika dua ayam baru sakit dan satu ayam lain mati, isi 2 dan 1. Dari contoh 100 ekor tadi, hasilnya 97 sehat, 2 sakit, 1 mati dan 99 hidup.
3. Kalau satu dari dua ayam yang sudah tercatat sakit tadi kemudian mati, isi **Mati** dengan 1 dan isi pertanyaan **Dari jumlah yang mati, berapa yang sudah tercatat sakit?** dengan 1 juga. Kosongkan **Sakit baru**. Hasilnya 97 sehat, 1 sakit dan 2 mati. Untuk dua ayam yang langsung ditemukan mati tanpa pernah dilaporkan sakit, cukup isi **Mati** dengan 2.
4. Gunakan **Sembuh** untuk memindahkan ayam yang sudah sakit kembali ke jumlah sehat. **Tambahan sehat** hanya untuk ayam sehat yang baru masuk. Jangan mengisi jumlah seluruh populasi setiap kali mengirim laporan.
5. Pilih **Unduh XLS** setelah memilih bulan dan kandang. Ringkasan memuat jumlah sehat, sakit dan kematian bulan itu. Lembar **Status ayam** menunjukkan jumlah hidup per kandang. **Riwayat** memuat rincian setiap laporan. Jika seluruh data bulan itu berasal dari versi lama, Excel mempertahankan format lama.

Sistem meneruskan jumlah ayam hidup ke bulan berikutnya. Kematian hanya muncul di bulan kejadian. Perhitungan mengikuti tanggal WIB dan urutan penyimpanan untuk laporan pada tanggal yang sama. Tanpa identitas per ekor, sistem tidak bisa mengenali dua petugas yang melaporkan kelompok yang sama secara terpisah. Sepakati siapa yang melaporkan kejadian dan gunakan **Edit** di riwayat untuk memperbaiki kesalahan.

- Catatan kandang tersimpan di `%LOCALAPPDATA%\DathafaApps\kandang.sqlite3` pada akun Windows yang menjalankan server, terpisah dari instalasi. Data mencakup nomor kandang, tanggal, jumlah tiap kondisi, catatan teks, dan kode kasus bila terkait skrining. Gambar dan prediksi tidak disimpan di basis data. Untuk mencadangkan, tutup aplikasi dan salin berkas ini ke tempat aman. Jangan memakai basis data penelitian untuk mencoba data simulasi.

## Versi Windows siap pakai

Buka **dist\DathafaApps\DathafaApps.exe** untuk langsung menggunakan versi portabel. Biarkan folder `app` dan `runtime` di sebelah berkas EXE. Untuk memindahkan aplikasi lewat satu berkas, salin **dist\DathafaApps-Setup.exe**. Installer menyertakan kedua model dan Python. Keduanya menggunakan alamat lokal dengan port otomatis. Klik **Tutup DathafaApps** setelah laporan disimpan.

Panduan penggunaan versi Windows ada di [windows/README.md](windows/README.md). Gunakan perintah di bagian berikut jika menjalankan kode sumber dari Python, termasuk untuk akses melalui HP.

## Coba di laptop yang sudah disiapkan

Di `D:\Coding\DathafaApps`, klik dua kali **Mulai DathafaApps.bat**. Browser akan membuka [DathafaApps di laptop](http://127.0.0.1:8000). Jika server sudah aktif, langsung buka tautan itu. Tutup terminal yang menjalankan server atau tekan Ctrl+C untuk menghentikannya. Buka folder yang sama di VS Code agar perubahan masuk ke salinan di drive D.

1. Klik **Coba contoh** untuk memuat `contoh/ayam.jpg`. Tunggu hingga area yang diduga berkeropeng diberi kotak. Banyak kotak dengan tanda sama dihitung satu kali.
2. Untuk demonstrasi dengan **pengamatan simulasi**, ketik “Ayam sering bersin dan matanya berair sejak kemarin.” Klik **Cari gejala dari catatan**, lalu pilih kedua saran yang sesuai. Jangan gunakan jawaban simulasi pada kasus lapangan.
3. Klik **Analisis kasus**. Contoh ini mengarah ke tiga pembahasan berbeda, masing-masing dengan sumber jurnal. Klik judul rujukan di akhir paragraf untuk memeriksa penelitian. Klik **Ubah pengamatan** untuk mengecek perbedaan jika jawabannya diubah.
4. Periksa ringkasan sebelum memilih **Bagikan laporan**, **Cetak / PDF**, atau **Salin teks**. Browser atau sistem operasi menampilkan pilihan penerima bila fitur berbagi tersedia. Beberapa browser hanya mendukung teks. Gunakan PDF untuk menyertakan gambar.
5. **Unduh data untuk dokter hewan** membuat JSON terpisah dengan foto tanpa kotak yang sudah disesuaikan ukurannya, kode kasus, waktu, kandang, jumlah ayam, jawaban, dan catatan. Kolom `penilaian_dokter` masih kosong. Berkas ini tidak memuat hasil model. Hindari menuliskan dugaan model dalam catatan kepada penilai. Klik **Kasus baru** sebelum beralih ke ayam lain.

## Instalasi di komputer lain

Gunakan Python 64-bit. Proyek ini diuji dengan Python 3.14 di Windows. Perintah berikut dijalankan dari folder proyek dalam PowerShell. Instalasi pertama membutuhkan akses internet dan ruang untuk PyTorch serta bobot Qwen sekitar 1 GB. Untuk instalasi di komputer lain, buat ulang lingkungan virtual di komputer tersebut.

~~~powershell
py -3.14 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt -r requirements-llm.txt
.\.venv\Scripts\python.exe setupllm.py
.\.venv\Scripts\python.exe app.py
~~~

`setupllm.py` mengunduh [Qwen2.5-0.5B-Instruct](https://huggingface.co/Qwen/Qwen2.5-0.5B-Instruct) dari revisi tetap, lalu memeriksa SHA-256 bobot. Tidak perlu API key. Model dimuat ke RAM saat pertama kali dibutuhkan sehingga respons pertama bisa lebih lama. Untuk mode ringan cukup pasang `requirements.txt` dan jalankan `app.py`. Jika Qwen tidak tersedia, aplikasi menggunakan urutan ringkasan yang sudah disiapkan dan menyebutkan mode tersebut di laporan.

Untuk menjalankan dari VS Code dengan F5, pilih interpreter `.venv\Scripts\python.exe` melalui **Python: Select Interpreter**. Pastikan ekstensi Python dan Python Debugger tersedia. Jika terminal melaporkan port 8000 sedang digunakan, periksa apakah DathafaApps sudah aktif atau tetapkan `$env:DATHAFA_PORT="8001"` sebelum menjalankan `app.py`.

## Kamera HP dan privasi

- Pintasan Windows membuka server khusus laptop. Untuk akses HP di jaringan tepercaya, tetapkan `$env:DATHAFA_HOST="0.0.0.0"` di PowerShell lalu jalankan `.\.venv\Scripts\python.exe app.py` secara langsung di jaringan privat yang dipercaya. Mode ini mendengarkan semua antarmuka jaringan. Gunakan `ipconfig` untuk melihat IPv4 Wi-Fi laptop, lalu buka alamat seperti `http://192.168.1.23:8000` di HP dengan IP laptop yang benar. Periksa firewall jaringan privat jika HP tidak dapat menjangkau laptop.
- **Ambil foto** dan **Pilih dari galeri** memakai pemilih berkas ponsel. Gunakan JPEG, PNG, atau WebP. **Kamera langsung** memerlukan HTTPS atau localhost. Untuk Android lewat USB, aktifkan USB debugging dan jalankan dua perintah ini dari direktori Android SDK Platform-Tools.

~~~powershell
.\adb.exe devices
.\adb.exe reverse tcp:8000 tcp:8000
~~~

Buka `http://localhost:8000` di Chrome HP. Izinkan kamera dan pilih **Gunakan bingkai ini** saat gambar sudah sesuai. Browser iPhone dapat memakai pemilih berkas.

Foto dan data untuk analisis diproses di laptop. Catatan dikirim ke server lokal ketika tombol pencarian gejala digunakan. Aplikasi tidak memiliki akun, enkripsi HTTP, atau pengiriman otomatis. Jangan membuka port ke internet. Memuat ulang halaman menghapus isian yang belum disimpan. Catatan kandang yang sudah disimpan tetap tersedia. Semua orang yang dapat mengakses server dapat melihat, mengubah dan mengunduh catatan. Laporan yang diunduh dapat memuat gambar dan identitas ayam, jadi simpan sesuai persetujuan penelitian. Membuka artikel memerlukan internet.

## Cara kerja dan batas penelitian

1. Browser mengubah ukuran foto hingga sisi terpanjang 1280 piksel. Server memeriksa dimensi, pencahayaan, kontras, dan ketajaman secara heuristik. Pemeriksaan ini belum dapat memastikan objek benar-benar ayam atau satu ayam saja. Jika ditolak, ambil foto ulang.
2. YOLO11n berjalan di CPU pada ukuran inferensi 640 dan ambang skor 0,35. Detektor menggunakan lima kelas dari bobot yang tersedia. Persentase di bawah foto merupakan skor deteksi visual tertinggi per tanda. Tidak ada estimasi probabilitas penyakit.
3. Jawaban **Ya** menambah tanda. **Tidak tahu** tidak menghapus bukti foto. **Tidak** yang berlawanan dengan deteksi menimbulkan peringatan, lalu tanda dikeluarkan dari pencocokan. Catatan bebas dipindai dengan pola kata bahasa Indonesia untuk mengusulkan isian yang harus dikonfirmasi. Kalimat kompleks, negasi, dan istilah daerah dapat menyebabkan kekeliruan. Waktu awal perubahan dan jumlah ayam hanya dicatat untuk konteks.
4. Modul `evidence.py` mengambil artikel bila ada tanda pemicu, lalu mengurutkan hasil menurut jumlah tanda unik yang cocok. Lesu atau penurunan nafsu makan saja tidak memicu nama penyakit. Urutan seri mengikuti urutan pustaka. Hasil kosong tidak menjamin kesehatan ayam.
5. Modul `language.py` menggunakan LLM pralatih untuk memilih di antara ringkasan yang masing-masing mencakup seluruh tanda yang cocok dengan artikel itu, atau memilih pertanyaan lanjutan. Pemilihan dibatasi ke token opsi yang valid. Jika hanya ada satu pilihan, aplikasi langsung memakainya. URL, penulis, paragraf bukti, dan peringatan sudah ditetapkan di kode. Model tidak membuat sitasi bebas atau mencari artikel baru di internet.
6. Status konsultasi menggunakan aturan prototipe. Sulit bernapas, kelumpuhan, atau leher terpuntir menghasilkan peringatan segera, termasuk bila foto dan pengamatan bertentangan. Perilaku ini belum divalidasi oleh dokter hewan. Lihat [panduan mengenali tanda penyakit pada unggas](https://www.aphis.usda.gov/livestock-poultry-disease/avian/defend-the-flock/how-to-spot-sickness).

**Kaitan dengan proposal.** Prototipe ini menggabungkan tanda hasil deteksi dan jawaban dengan aturan. Eksperimen tiga model (foto, observasi, dan gabungan fitur sebelum klasifikasi) masih memerlukan dataset berpasangan, penilaian dokter hewan secara tersamar, dan persetujuan etik. Pisahkan data uji berdasarkan kelompok dan periode pengamatan untuk mencegah kebocoran data antarpartisi. Catat kasus meragukan terpisah. Tentukan ambang memakai data validasi pada target spesifisitas yang sama, lalu bandingkan sensitivitas dan kasus terlewat pada data uji. Uji pula dampak jawaban hilang. Jangan memakai foto contoh sebagai bukti akurasi atau memasukkan prediksi ke label dokter.

## Pustaka dan asal model

Empat studi primer dipilih secara manual untuk mendukung tanda luar yang relevan dengan ayam hidup. Cakupannya terbatas. Penanda halaman dan bagian tersedia juga di tab **Pustaka jurnal**.

| Kelompok | Tanda dan sumber |
| --- | --- |
| Tetelo | Leher terpuntir, kelumpuhan, lesu, nafsu makan menurun. [Etriwati dkk., Veterinary World, 2017, hlm. 1068](https://pmc.ncbi.nlm.nih.gov/articles/PMC5639105/) |
| Cacar unggas | Bintil dan keropeng kulit. [Elshwihdi dkk., Open Veterinary Journal, 2025, hlm. 2127 dan 2132](https://pmc.ncbi.nlm.nih.gov/articles/PMC12184477/) |
| Koriza infeksius | Wajah bengkak, cairan mata atau hidung, asupan pakan turun. [Guo dkk., Poultry Science, 2022, Tabel 1 dan Gambar 2](https://pmc.ncbi.nlm.nih.gov/articles/PMC8591499/) |
| Bronkitis infeksius | Batuk, bersin, gangguan napas, cairan mata atau hidung. [Khataby dkk., BMC Veterinary Research, 2016, hlm. 2](https://pmc.ncbi.nlm.nih.gov/articles/PMC4898447/) |

Detektor [Evet-Africa / YOLO11n](https://huggingface.co/Evet-Africa/poultry-disease-detector) menggunakan revisi `6c897e34d2faf5ca3dae5e3bd34fa4caa07a7f2a`. SHA-256 `model.pt` adalah `4fe84fa1aa3459a288ecc2408ad7da9218b629561b57eb4e38465500c5ce2fb6`. [Foto contoh](https://huggingface.co/datasets/Evet-Africa/poultry-disease-dataset/blob/main/images/fowlpox_1.jpg) berasal dari dataset pengembang detektor. Model sumber belum divalidasi untuk identifikasi koriza. Konfigurasi sumber menunjuk direktori yang sama untuk train dan val. Proyek, detektor dan contoh menggunakan AGPL-3.0 (lihat LICENSE). Lisensi Qwen tersedia di `models/qwen/LICENSE`.

## Pengujian

~~~powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
~~~

Uji browser opsional memerlukan Chrome, bobot asli, dan Playwright. Skrip membuat server sementara di loopback, memakai foto contoh untuk simulasi kamera, dan menyimpan tangkapan layar di `.venv`.

~~~powershell
.\.venv\Scripts\python.exe -m pip install playwright xlrd==2.0.2
.\.venv\Scripts\python.exe tests\browsersmoke.py
~~~

## Membangun ulang versi Windows

Gunakan PowerShell dari folder proyek, lingkungan Python 3.14 x64 yang berisi dependensi aplikasi, serta kompiler C# .NET Framework 4.8. Gunakan folder output baru jika isi pustaka berubah karena tahap penyalinan tidak menghapus berkas lama.

~~~powershell
.\windows\prepare.ps1
.\windows\compile.ps1
.\.venv\Scripts\python.exe windows\smoke.py
.\windows\installer.ps1
~~~

- Tahap pertama menyalin runtime, kode, dan model serta memeriksa SHA-256 kedua bobot. Tahap kedua mengompilasi peluncur. Skrip `windows/icon.py` dapat membuat ulang ikon dari logo aplikasi dengan Chrome dan Playwright.
- Uji integrasi membuka EXE dengan argumen `--uji` tanpa membuka browser. Uji memeriksa aset, pemrosesan foto, hasil Qwen, dan penutupan server.
- Tahap installer menggunakan [Inno Setup 7](https://jrsoftware.org/inno-setup/downloads) di `.venv\win-build\Inno\ISCC.exe` dan [Microsoft Visual C++ x64](https://aka.ms/vs/17/release/vc_redist.x64.exe) di `.venv\win-build\vc_redist.x64.exe`. Periksa tanda tangan penerbit berkas unduhan. Paket yang dibuat lokal belum ditandatangani dengan sertifikat pengembang.

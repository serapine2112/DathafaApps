# DathafaApps untuk petugas dan admin

Gunakan [DathafaApps](https://dathafaapps.pythonanywhere.com/app-v3) setelah pengelola memasang **DathafaApps-Akun.zip**. Panduan pengelola ada di **Panduan-Flask-Gratis.md**. Satu server melayani satu peternakan. Semua akun aktif dapat melihat rekap bersama.

## Sebelum beralih dari aplikasi lama

Unduh Excel setiap bulan yang ingin disimpan dari **mode pribadi** pada masing-masing HP. Data lama tanpa akun tetap di penyimpanan asal dan tidak otomatis dipindahkan. Server membuat cadangan rekap bersama ketika diperbarui. Entri yang tidak memiliki identitas pelapor ditandai **Data lama**.

## Cara membuka aplikasi

Bagikan [tautan unduhan DathafaApps](https://dathafaapps.pythonanywhere.com/unduh). Tautan yang sama tersedia lewat **Unduh aplikasi** di halaman masuk dan **Bagikan aplikasi** di menu akun. Pengguna boleh mengunduh sebelum masuk. Akses laporan tetap memerlukan akun aktif.

- **Android 12 ke atas**. Setelah server diperbarui, pasang **DathafaApps-Android.apk** versi 2.0.0. Untuk pengguna APK lama, pilih **Perbarui** tanpa menghapus aplikasi terlebih dahulu. Android Studio tidak diperlukan. Izinkan kamera hanya jika ingin mengambil foto.
- **iPhone**. Buka situs melalui Safari. Dari menu Bagikan pilih **Tambahkan ke Layar Utama** jika tersedia. Gunakan Safari atau iOS yang mendukung fitur web modern. Ketersediaan pemrosesan foto bergantung pada perangkat dan memori.
- **Laptop**. Buka tautan web atau klik **DathafaApps.url** di Windows. Versi EXE lokal lama memiliki penyimpanan tersendiri dan tidak terhubung ke akun web.

Akses akun memerlukan internet saat aplikasi dibuka. Pilih **Daftar**, isi nama lengkap, nomor HP Indonesia, nama pengguna (username) dan kata sandi 8–128 karakter, lalu ulangi kata sandi. Tunggu persetujuan admin. Untuk masuk, isi nomor HP, nama pengguna, dan kata sandi. Tidak ada OTP. Nama pengguna harus unik dan terdiri dari 3–30 huruf A–Z, angka, titik atau garis bawah. Huruf besar dan kecil dianggap sama. Jika akun lama sudah punya kata sandi tetapi belum punya nama pengguna, pilih nama pengguna saat masuk pertama kali setelah pembaruan. Nomor dengan awalan 08 dan +628 dikenali sebagai nomor yang sama.

**Ingat saya** mempertahankan sesi hingga 30 hari. Gunakan hanya di perangkat sendiri. Tanpa centang, sesi mengikuti tab atau sesi aplikasi dan dibatasi hingga 12 jam. Beralih aplikasi atau mematikan layar belum tentu menutup sesi. Di perangkat bersama gunakan **Keluar dari akun** setelah selesai dan pastikan terhubung ke internet. Jika keluar saat offline, buka kembali saat online untuk menyelesaikan pencabutan sesi.

## Pustaka jurnal dan bantuan masuk

Pada **Pustaka jurnal**, pilih **23 artikel pendukung dengan PDF** untuk melihat referensi tambahan, lalu ketuk judul untuk ringkasan atau **PDF** untuk membaca naskah di situs penerbit. Delapan bacaan terbaru membahas Computer Vision, misalnya pengenalan ciri wajah, deteksi pada cahaya redup, segmentasi, dan pelacakan perilaku ayam. Empat artikel yang digunakan untuk pencocokan tanda tetap berada di bagian awal. Referensi metode tidak ikut menentukan hasil skrining.

## Meninjau hasil Computer Vision

1. Buka **Skrining → Coba contoh**. YOLO11n mencari lima jenis tanda pada gambar, yaitu leher terpuntir, cairan mata atau hidung, wajah bengkak, bintil, dan keropeng. Di versi web dan HP, model ONNX dijalankan di perangkat. Analisis contoh tidak mengirim foto ke server.
2. Pilih panah di panel **Area**. Nomor setiap kotak menunjuk bagian foto yang terdeteksi. Bandingkan area yang dipilih dengan cuplikan aslinya. Beberapa kotak dapat menandai jenis tanda yang sama. Skor deteksi mengukur keyakinan model pada pola visual di kotak tersebut. Skor itu tidak mengukur peluang penyakit, jumlah ayam atau akurasi klinis.
3. Periksa pencahayaan, detail dan ukuran cuplikan. Petunjuk untuk mengambil ulang foto memakai aturan sederhana berdasarkan piksel dan posisi area. Coba foto yang lebih jelas bila objek kecil, buram atau terpotong. Jika model tidak menemukan pola, kondisi kesehatan ayam belum dapat disimpulkan.
4. Bandingkan foto dengan pengamatan langsung. Jawaban **Tidak** pada tanda yang terdeteksi memicu penandaan perbedaan dan mengeluarkan tanda tersebut dari pencocokan. Periksa kembali hasil dan sumber jurnal bersama dokter hewan. Versi HP mencocokkan tanda dengan ringkasan yang telah ditinjau menggunakan aturan. Tidak ada LLM generatif yang mendiagnosis foto.

Jika iPhone menolak login, pertahankan sesi di perangkat lama. Cocokkan nomor HP dan nama pengguna yang ditampilkan di menu akun. Di Safari buka [halaman masuk](https://dathafaapps.pythonanywhere.com/app-v3). Masukkan ulang kata sandi dengan memperhatikan huruf kapital dan spasi. Jangan menghapus data situs jika masih ada rekap pribadi yang belum disimpan.

## Laporan bulanan dan Excel

Di **Rekap bulanan → Daftarkan kelompok**, masukkan populasi sehat awal sekali saja. Misalnya, daftarkan 100 ekor di kandang 01. Jika populasi lama sudah tercatat, jangan mendaftarkannya lagi. Tanpa populasi awal, rekap hanya mencakup jumlah yang dilaporkan.

1. Di **Skrining**, masukkan nomor kandang. Isi **Sakit baru** untuk ayam yang baru menunjukkan gejala yang sama dan masih hidup. Gunakan laporan terpisah untuk gejala berbeda. Kosongkan semua jumlah bila hanya ingin melihat hasil skrining.
2. Isi **Mati** untuk seluruh kematian baru. Jika dua ayam baru sakit dan satu ayam lain mati, isi 2 dan 1. Dari contoh 100 ekor tadi, hasilnya 97 sehat, 2 sakit, 1 mati dan 99 hidup.
3. Kalau satu dari dua ayam yang sudah tercatat sakit tadi kemudian mati, isi **Mati** dengan 1 dan isi pertanyaan **Dari jumlah yang mati, berapa yang sudah tercatat sakit?** dengan 1 juga. Kosongkan **Sakit baru**. Hasilnya 97 sehat, 1 sakit dan 2 mati. Untuk dua ayam yang langsung ditemukan mati tanpa pernah dilaporkan sakit, cukup isi **Mati** dengan 2.
4. Gunakan **Sembuh** untuk memindahkan ayam yang sudah sakit kembali ke jumlah sehat. **Tambahan sehat** hanya untuk ayam sehat yang baru masuk. Jangan mengisi jumlah seluruh populasi setiap kali mengirim laporan.
5. Pilih **Unduh XLS** setelah memilih bulan dan kandang. Ringkasan memuat jumlah sehat, sakit dan kematian bulan itu. Lembar **Status ayam** menunjukkan jumlah hidup per kandang. **Riwayat** memuat rincian setiap laporan. Jika seluruh data bulan itu berasal dari versi lama, Excel mempertahankan format lama.

Sistem meneruskan jumlah ayam hidup ke bulan berikutnya. Kematian hanya muncul di bulan kejadian. Perhitungan mengikuti tanggal WIB dan urutan penyimpanan untuk laporan pada tanggal yang sama. Tanpa identitas per ekor, sistem tidak bisa mengenali dua petugas yang melaporkan kelompok yang sama secara terpisah. Sepakati siapa yang melaporkan kejadian dan gunakan **Edit** di riwayat untuk memperbaiki kesalahan.

**Bersama** adalah pilihan awal. Petugas dapat mengirim laporan lewat Skrining, melihat rekap dan mengunduh Excel. Admin dapat mendaftarkan populasi awal, melakukan koreksi dan menghapus laporan. Kolom **Pelapor** menyimpan nama pengirim asli dan **Dikoreksi oleh** menyimpan pengoreksi terakhir. Penghapusan juga menghapus bukti foto terkait. Tab rekap bersama memeriksa perubahan setiap 15 detik saat terbuka dan terhubung.

**Pribadi** menyimpan laporan per akun di perangkat dan browser yang sedang dipakai. Pilih mode ini saat masih online. Setelah masuk, rekap pribadi dapat digunakan saat koneksi terputus selama halaman tetap terbuka. Petugas tidak dapat mengoreksi riwayat lama. Admin tidak dapat melihat data pribadi petugas dari akunnya. Gunakan mode bersama untuk pekerjaan yang perlu ditinjau admin. Unduh arsip sebelum menghapus data aplikasi.

## Foto laporan di Google Drive

1. Masuk sebagai admin utama dari Safari atau Chrome dengan alamat [DathafaApps](https://dathafaapps.pythonanywhere.com/app-v3). Tekan **Bersama → Dashboard admin → Google Drive · Bukti foto**.
2. Di [Google Cloud](https://console.cloud.google.com/), pilih proyek dan aktifkan **Google Drive API**. Siapkan layar persetujuan Google Auth Platform. Jika proyek masih diuji, tambahkan akun pemilik Drive sebagai pengguna uji.
3. Di **Clients**, buat klien OAuth jenis **Web application**. Tempel `https://dathafaapps.pythonanywhere.com/drive/callback` di **Authorized redirect URIs** tanpa garis miring tambahan. [Panduan Google untuk klien web](https://developers.google.com/identity/protocols/oauth2/web-server).
4. Masukkan **Client ID** dan **Client Secret** di dashboard, lalu ketik kata sandi admin DathafaApps. Tekan **Lanjut ke Google**. Pilih akun yang memiliki ruang penyimpanan 1 TB dan setujui izin [drive.file](https://developers.google.com/workspace/drive/api/guides/api-specific-auth). Selesaikan di tab yang sama dalam 10 menit. Kata sandi Google hanya dimasukkan di halaman Google.
5. Kembali ke aplikasi. Periksa status **Unggahan aktif**. Kirim satu laporan Bersama dengan **Lampirkan bukti foto** dicentang. Periksa **Lihat foto** di rekap bulanan dan pastikan berkas ada di Drive. Folder harus tetap privat. Jangan memindahkan atau mengganti berkas secara manual.

Hanya salinan JPEG hingga 32 KB yang dikirim. Foto asli tetap di perangkat. Server memproses gambar lalu menyimpan referensi dan metadata. Jika unggahan gagal saat Drive aktif, laporan tetap tercatat tanpa foto. Simpan foto asli dan periksa pesan di aplikasi. Jika penghapusan tertunda, admin utama dapat memilih **Ulangi satu penghapusan tertunda**. Ulangi hingga jumlah tertunda nol.

**Jeda unggahan** mengembalikan penyimpanan lampiran baru ke server. Foto lama tetap di lokasi semula. Koneksi hanya dapat diputus jika tidak ada lagi foto yang tertaut atau menunggu penghapusan. Untuk memperbarui izin, gunakan akun dan proyek Google yang sama. Untuk proyek External berstatus Testing, [Google membatasi masa berlaku token penyegaran menjadi tujuh hari](https://developers.google.com/identity/protocols/oauth2#expiration).

Lindungi berkas konfigurasi `drive.json` dan `drive.pending.json` di folder data privat server. Simpan cadangan konfigurasi aktif secara terpisah dan aman. Cadangan SQLite tidak menyertakan isi foto Drive maupun kredensial Google. Jangan membagikan token atau rahasia klien melalui chat.

## Tema dan pemeriksaan login

Tema awal gelap. Tombol matahari atau bulan mengubah tema untuk perangkat ini. Preferensi diingat bila browser mengizinkan penyimpanan.

Untuk melacak penolakan login di iPhone, pertahankan sesi admin utama di Android. Coba masuk sekali di iPhone setelah server diperbarui, kemudian buka **Log → Login** di Android dan cocokkan waktu percobaan. Khusus admin utama, detail kegagalan yang baru dapat membedakan pasangan nomor HP dan nama pengguna yang tidak cocok dari sandi yang tidak cocok. Cek **Akun saya** untuk melihat nomor dan nama pengguna. Jika tidak ada percobaan baru, periksa alamat situs dan versi halaman. QR admin membuka formulir masuk manual. Pesan tentang cookie berarti browser tidak dapat mempertahankan sesi.

## Notifikasi WhatsApp untuk admin utama

Fitur ini mengirim pesan satu arah ke satu nomor WhatsApp Indonesia pilihan admin utama. Pesan dibuat setelah perubahan rekap **Bersama** tersimpan di server. Penambahan populasi, laporan petugas, catatan admin, koreksi dan penghapusan masing-masing menghasilkan satu pemberitahuan. Pesan memuat kandang, tanggal laporan, jenis perubahan, nomor catatan dan jumlah ayam. Foto, nama pelapor, catatan bebas, skrining tanpa penyimpanan dan rekap **Pribadi** tidak dikirim.

1. Siapkan akun [WhatsApp Business Platform](https://developers.facebook.com/documentation/business-messaging/whatsapp/overview), pengirim Cloud API dan token akses dengan izin **whatsapp_business_messaging**. Salin **Phone Number ID** dari pengaturan WhatsApp API di Meta. ID ini berbeda dari nomor telepon pengirim dan ID akun bisnis. Jika memakai pengirim uji, daftarkan nomor tujuan sebagai penerima uji di Meta.
2. Di WhatsApp Manager buat [templat pesan](https://www.postman.com/meta/whatsapp-business-platform/request/o65u5m5/send-message-template-text) bernama **dathafa_kandang** dalam bahasa Indonesia (**id**). Pilih parameter bernomor pada isi pesan. Gunakan tombol **Salin templat** di dashboard atau salin teks di bawah ini. Beri contoh isian **01**, **19/12/2026**, **Laporan baru #15**, **sakit baru 2, mati 1** dalam urutan tersebut. Tunggu persetujuan Meta.
   
   ```text
   Pembaruan kandang {{1}} · {{2}}
   Jenis perubahan – {{3}}
   Jumlah ayam – {{4}}
   Buka rekap bulanan DathafaApps untuk melihat rinciannya.
   ```

3. Buka DathafaApps lewat HTTPS, masuk sebagai admin utama, lalu pilih **Bersama → Dashboard admin → Notifikasi WhatsApp**. Jika sedang di mode Pribadi, tombol bagian atas bertuliskan **Pribadi**. Isi ID pengirim, nomor penerima, token akses dari Meta dan kata sandi admin aplikasi. Token PythonAnywhere tidak digunakan untuk WhatsApp. Jangan kirim token ke chat atau menyimpannya di berkas kode.
4. Pastikan [penerima menyetujui pemberitahuan](https://business.whatsapp.com/policy/) dan periksa [tarif Meta](https://business.whatsapp.com/products/platform-pricing/). Centang persetujuan dan tekan **Simpan pengaturan**. Klik **Kirim pesan uji**, periksa HP yang dituju, lalu tekan **Aktifkan** hanya jika pesannya sudah diterima. Saat memperbarui token, isi kembali pengaturan, lakukan pengujian dan aktifkan ulang.
5. Pantau **Riwayat pengiriman**. Jika API menolak atau koneksi terputus, laporan tetap tersimpan. Periksa WhatsApp sebelum memilih **Kirim ulang** untuk menghindari pesan ganda. Status **Diterima Meta** berarti API menerima permintaan. Pengantaran ke HP belum dikonfirmasi. Dashboard menampilkan maksimal 200 pesan dalam 30 hari. Gunakan **Jeda notifikasi** untuk berhenti. Perubahan selama jeda tidak dikirim setelah pengaktifan ulang.

Jika kode 190 muncul, perbarui token. Untuk 132001, periksa nama, bahasa dan persetujuan templat. Untuk 132000, periksa jumlah parameter. Jika terjadi masalah jaringan, periksa [daftar domain PythonAnywhere](https://www.pythonanywhere.com/whitelist/) untuk akses ke graph.facebook.com.

Pengaturan termasuk token tersimpan di **DathafaApps-data/whatsapp.json** pada server PythonAnywhere, di luar folder publik, ZIP rilis dan cadangan SQLite. Lindungi akses ke folder ini. Gunakan **Ubah pengaturan atau hapus koneksi** dan kata sandi admin untuk menghapusnya. Cabut token di Meta jika aksesnya sudah tidak diperlukan. Tidak perlu menjalankan bot atau komputer terpisah.

## Bukti foto di mode Bersama

1. Tambahkan foto ayam di **Skrining** atau ambil foto dengan kamera. Centang **Lampirkan bukti foto** sebelum mengirim. Kotak ini tidak dicentang secara bawaan. Foto contoh tidak dapat disimpan sebagai laporan.
2. HP memperkecil foto menjadi JPEG dengan sisi terpanjang hingga 480 piksel dan ukuran maksimal 32 KB. Hanya salinan ini yang disertakan saat laporan dikirim. Jika perlu arsip resolusi lebih tinggi, simpan foto asli di perangkat.
3. Pelapor dan admin dapat membuka **Lihat foto** di kolom Catatan. Petugas lain hanya melihat data laporannya. Foto tidak dimasukkan ke XLS dan tidak diunduh ketika membuka rekap.
4. Admin dapat melihat pemakaian kuota di bagian atas rekap. Batas awal foto di server 20 MB. Foto Google Drive menggunakan kuota Google milik admin. Jika kuota tidak cukup, laporan tetap disimpan dan pengguna diberi tahu bahwa fotonya tidak tersimpan. Tidak ada foto lama yang dihapus otomatis. Admin dapat memilih **Lihat foto → Hapus bukti foto** untuk mengosongkan kuota tanpa menghapus laporan. Salinan cadangan lama bisa tetap menyimpan foto tersebut.

Mode pribadi tidak mengunggah bukti foto. Untuk menyimpan salinan lokal beserta pengamatan, gunakan **Unduh data untuk dokter hewan** di hasil skrining.

## Dashboard admin

1. Masuk dengan akun admin, lalu tekan **Bersama** atau **Pribadi** di kanan atas → **Dashboard admin**.
2. Buka **Menunggu**, cocokkan nama dan nomor dengan petugas, lalu pilih **Setujui**. Gunakan **Nonaktifkan** untuk mencabut akses dan **Aktifkan** untuk memulihkannya. Jangan menyetujui nomor yang tidak dikenali.
3. Jika petugas lupa kata sandi, periksa dulu identitasnya. Cari akun aktif lalu pilih **Reset kata sandi**. Sampaikan kata sandi sementara secara pribadi. Kata sandi ini tampil sekali, berlaku 15 menit dan wajib diganti. Sesi lama dicabut. Admin tidak dapat membaca kata sandi pengguna.
4. Untuk mengubah artikel dan ringkasan yang sudah tersedia, buka **Pustaka jurnal → Ubah rujukan**. Periksa DOI, tautan, lokasi bukti dan ringkasan, lalu simpan. **Pulihkan versi sistem** mengembalikan rujukan bawaan. Petugas hanya dapat membaca. Perubahan tidak memerlukan APK baru.

## Log admin

Setelah masuk sebagai admin, buka **Log** di sebelah **Pustaka jurnal**. Pegawai hanya melihat **Skrining**, **Rekap bulanan** dan **Pustaka jurnal**. Server juga memeriksa hak admin saat menerima permintaan daftar perangkat dan riwayat.

### Perangkat yang masih masuk

- Setiap baris mewakili satu sesi masuk. Satu HP yang masuk dari dua browser bisa muncul dua kali. Periksa nama akun, peran, jenis perangkat, browser, waktu masuk dan waktu terakhir terhubung. Sesi yang sudah keluar, dicabut atau kedaluwarsa menghilang dari daftar.
- **Online** berarti server menerima kabar dalam dua menit terakhir. Aplikasi yang terbuka di layar mengirim kabar setiap menit saat terhubung. **Tidak aktif** berarti pengguna masih masuk tetapi perangkat belum mengirim kabar lagi, misalnya saat layar terkunci. Status ini tidak memastikan seseorang sedang menggunakan HP.
- Nama otomatis mengikuti model jika tersedia, atau jenis perangkat dan browser. Untuk membedakan dua HP sejenis, di HP masing-masing ketuk **Bersama** atau **Pribadi** lalu isi **Akun saya → Nama perangkat ini** dan tekan **Simpan**. Misalnya, gunakan **HP Kandang 02**. Kosongkan lalu simpan untuk kembali ke nama otomatis. Nama tersimpan per akun di browser tersebut dan tidak dapat digunakan sebagai bukti identitas.
- Pilih **Lihat log sesi** untuk memeriksa satu sesi. Setelah sesi berakhir, tekan nama perangkat yang bergaris bawah di **Riwayat aktivitas**. Pilih **Semua sesi** untuk melepas filter. Riwayat sebelum pembaruan tidak memiliki informasi perangkat. Sesi lama baru menampilkan keterangan perangkat setelah terhubung lagi.

### Riwayat aktivitas

Pilih kategori, peran, username atau tanggal WIB, lalu tekan **Tampilkan**. Gunakan panah di bawah daftar untuk berpindah halaman. Selama tab Log terlihat, daftar perangkat dan halaman pertama riwayat diperbarui setiap 30 detik. Tekan **Perbarui** untuk memeriksa sekarang.

- **Login** menampilkan masuk manual atau lewat QR serta keluar. Untuk percobaan yang gagal, username terdaftar yang cocok ditandai sebagai akun yang dicoba. Itu tidak membuktikan siapa yang mencoba masuk. Isian yang ditolak sebelum pemeriksaan akun dan pratinjau QR tidak dicatat.
- **Aktivitas** menampilkan pengiriman laporan bersama, perubahan rekap atau populasi, akses bukti foto, permintaan ekspor Excel, perubahan jurnal, serta pembuatan atau pencabutan QR pegawai. Permintaan ekspor dari perangkat tidak memastikan bahwa berkas selesai disimpan.
- **Username** memuat pendaftaran, penetapan username akun lama, persetujuan, perubahan status akun, dan peristiwa terkait kata sandi. Admin bisa mencari tindakan seseorang dan perubahan yang dilakukan admin lain terhadap akun tersebut.

Log hanya bisa dibaca oleh admin. Pencatatan dimulai setelah rilis aktif. Server menyimpan hingga 20.000 kejadian terbaru selama maksimal 90 hari di basis data akun. Log tidak berisi kata sandi, token, nomor HP akun, foto atau isi catatan, dan tidak merekam rekap pribadi. Cadangan basis data lama disimpan terpisah. Aktivitas aplikasi tidak mencakup proses penerbitan dari laptop.

## Unduhan dan bantuan masuk dengan QR

Admin utama adalah akun admin yang dibuat pertama kali pada basis data ini. Cari label **Admin utama** di **Dashboard admin**. Hanya akun ini yang mempunyai panel **Akses QR** dan tombol untuk menerbitkan atau mencabut QR pegawai. Akun admin kedua tidak otomatis menggantikannya jika admin utama dinonaktifkan.

- **QR unduhan** membuka halaman pemasangan Android dan iPhone. Bagikan langsung dari dashboard atau buka **Unduh aplikasi → Tampilkan QR unduhan → Simpan QR unduhan** di browser. Kode ini dapat dipasang di tempat umum.
- **QR admin** membuka formulir khusus admin. Nomor HP, nama pengguna dan kata sandi admin tetap harus diisi meskipun ada sesi tersimpan. Petugas tidak bisa masuk lewat formulir ini. Login berhasil langsung membuka dashboard. Di browser, gambar QR admin dapat disimpan untuk digunakan lagi.
- **QR pegawai** membantu pegawai yang kesulitan masuk. Pegawai tetap mendaftar sendiri. Admin menyetujui akun, lalu admin utama memeriksa identitas orangnya dan memilih **QR pegawai** pada baris yang sesuai. Akun harus aktif, punya nama pengguna dan sudah selesai mengganti kata sandi sementara. Kode hanya berlaku sekali selama lima menit sejak diterbitkan. QR baru menggantikan QR sebelumnya untuk akun yang sama.

Di HP atau laptop, buka **Masuk → Pindai QR**. Pilih **Buka kamera** atau **Pilih gambar QR**. Kamera bawaan HP juga dapat membuka tautan di browser. Pastikan nama pengguna yang muncul cocok sebelum memilih **Masuk dengan QR**. Perangkat memerlukan koneksi ke situs. Aplikasi membaca gambar di perangkat. Gunakan alamat situs yang sama saat membuat dan memindai QR.

Siapa pun yang memegang QR pegawai yang masih aktif dapat masuk sebagai pegawai tersebut. Tunjukkan secara pribadi, jangan kirim ke grup. Pilih **Cabut QR** di tampilan kode atau pada baris akun untuk membatalkan kode yang belum dipakai. Menutup tampilan saja tidak membatalkannya. Jika kode telanjur digunakan orang lain, pilih **Nonaktifkan** untuk menghentikan sesi akun itu. Masuk lewat QR tidak mengubah kata sandi atau mengaktifkan **Ingat saya**.

## Pembaruan

Situs dan APK versi 2 memeriksa pembaruan web saat dibuka, tersambung kembali dan setiap 5 menit selama aplikasi aktif. Jika ada isian yang belum disimpan, simpan pekerjaan dahulu lalu tekan **Muat ulang**. Untuk memeriksa lebih awal, buka tombol **Bersama** atau **Pribadi** lalu pilih **Periksa pembaruan**. Perangkat yang tidak mendukung pemeriksaan otomatis dapat memuat ulang halaman. Perubahan kode Android, izin, atau alamat server di dalam APK memerlukan versi APK baru dengan tanda tangan yang sama.

Untuk menerbitkan secara manual, unggah **DathafaApps-Akun.zip** ke folder utama di Files PythonAnywhere. Jalankan `python3.13 ~/DathafaApps-Akun.zip upgrade` di Bash lalu klik **Web → Reload** bila diminta. Untuk membuat ZIP terbaru tanpa mengunggahnya, gunakan **Buat Pembaruan.bat** di laptop. EXE lokal memakai salinan aplikasi tersendiri. Gunakan tautan web di Windows untuk menerima versi situs.

Untuk memilih penerbitan otomatis, buka **Update Otomatis.bat** dan tekan Enter untuk **CEK**. Tempel token saat diminta, lalu tekan Enter. Token tidak terlihat di layar. Setelah pemeriksaan berhasil, jalankan kembali dan ketik **MULAI** bila siap menerbitkan. Lihat persiapan satu kali di **Panduan-Flask-Gratis.md**.

## Pengaturan opsional untuk pengelola teknis

Tidak ada layanan SMS atau token yang diperlukan. Periksa identitas pemilik nomor sebelum menyetujui pendaftaran. Kuota 20 MB hanya menghitung isi lampiran aktif. Indeks basis data, ruang yang dapat dipakai kembali, arsip rilis dan cadangan juga menggunakan penyimpanan.

Paket **DathafaApps-Server.zip** tersedia untuk hosting Docker terpisah. Ekstrak, buat berkas **.env** berisi **DOMAIN=nama.domain** sesuai DNS server, lalu jalankan `docker compose run --rm app python mobile/teamserver.py admin` dan `docker compose up -d --build`. Data berada di volume **records**. APK yang disertakan tetap mengarah ke situs PythonAnywhere.

Analisis foto berlangsung di perangkat. Lampiran yang dipilih dikirim dengan laporan bersama. Tautan artikel dapat membuka situs lain. Simpan XLS dan cadangan akun di tempat terbatas. Kode sumber disediakan di **DathafaApps-Source.zip** dan **/source.zip**. Lisensi dan pemberitahuan dependensi disertakan.

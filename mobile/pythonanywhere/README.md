# Memperbarui DathafaApps di PythonAnywhere

Pakai panduan ini untuk situs **dathafaapps.pythonanywhere.com** yang sudah menjalankan DathafaApps. Siapkan berkas **DathafaApps-Akun.zip** dari folder **dist/Akun-v3** di laptop.

## Sebelum memperbarui

- Unduh rekap Excel **Pribadi** yang masih dibutuhkan dari setiap HP atau browser lama. Lakukan sebelum mengganti aplikasi. Data ini tidak memiliki identitas pemilik sehingga tidak dipindahkan ke akun baru. Simpan juga XLS bersama sebagai arsip.
- Jadwalkan saat petugas sedang tidak menambah laporan. Jangan menghapus **DathafaApps-Flask** atau **DathafaApps-data**. Pemasang mencadangkan basis data server ke folder baru sebelum menyiapkan rilis.
- Pastikan tersedia ruang untuk ZIP, satu folder rilis dan salinan basis data. Jika penyimpanan hampir penuh, unduh arsip lama ke tempat aman dahulu. Jangan hapus folder rilis yang namanya tercantum di **DathafaApps-Flask/active**.

## Memasang versi akun

1. Buka [Files](https://www.pythonanywhere.com/user/DathafaApps/files/) di PythonAnywhere. Di folder utama akun, unggah **DathafaApps-Akun.zip** dengan **Upload a file**. Biarkan berbentuk ZIP. Bila berkas bernama sama sudah ada, ganti ZIP tersebut dengan versi terbaru.
2. Di **Consoles → Your consoles**, buka **Bash console** yang sudah ada. Jalankan perintah berikut di sana.

   ```bash
   python3.13 ~/DathafaApps-Akun.zip upgrade
   ```

3. Saat pertama kali, masukkan nama, nama pengguna (username), nomor HP, kata sandi admin dan ulangi kata sandinya. Karakter kata sandi disembunyikan saat diketik. Buat sendiri di konsol. Jangan mengirim kata sandi, OTP atau token ke chat. Jika admin sudah ada, tahap ini dilewati. Akun lama yang belum memiliki username harus masuk kembali dan mengetik username pilihan sendiri pada formulir masuk. Gunakan 3–30 huruf A–Z, angka, titik atau garis bawah. Nomor HP dan kata sandi yang lama tetap dipakai.
4. Tunggu sampai pemasang memberi tahu bahwa versi sudah siap. Di **Web**, pilih situs DathafaApps, aktifkan **Force HTTPS**, kemudian klik **Reload** bila belum dilakukan otomatis. Konfigurasi WSGI lama yang dikenali tetap digunakan.
5. Tutup halaman aplikasi lama dan buka [halaman masuk versi akun](https://dathafaapps.pythonanywhere.com/app-v3). Masuk sebagai admin. Buka **Rekap bulanan** dan periksa satu bulan lama. Riwayat tanpa pelapor diberi keterangan **Data lama**.
6. Minta petugas memilih **Daftar**. Buka tombol **Bersama** atau **Pribadi** di bagian atas → **Dashboard admin** → **Menunggu**. Cocokkan nama, username, dan nomor HP, lalu klik **Setujui**. Kode petugas versi lama tidak berlaku lagi.

Pengguna APK versi 2 cukup membuka kembali aplikasi. Setelah halaman login dengan kolom nama pengguna muncul, bagikan APK versi 2 kepada pengguna Android yang masih memakai APK versi 1. Pengguna browser dan iPhone dapat membuka situs yang sama. Jika tampilan lama masih terlihat, tutup seluruh tab DathafaApps dan buka kembali tautan **/app-v3** saat online. Hindari menghapus data browser karena rekap pribadi juga tersimpan di sana.

## Memeriksa log setelah pembaruan

Masuk sebagai admin dan buka **Log** di sebelah **Pustaka jurnal**. Di HP lain, masuk sebagai pegawai. Pastikan pegawai hanya melihat **Skrining**, **Rekap bulanan** dan **Pustaka jurnal**. Di halaman Log admin, tekan **Perbarui**, cari username pegawai dan pilih **Lihat log sesi**. Setelah pegawai keluar, tekan **Perbarui** lagi. Sesi tersebut akan hilang dari daftar perangkat dan catatan keluarnya tetap ada di riwayat.

Jika dua HP memiliki jenis yang sama, masing-masing pengguna dapat membuka **Bersama** atau **Pribadi** di bagian atas, mengisi **Nama perangkat ini** dan memilih **Simpan**. Informasi perangkat untuk catatan sebelum pembaruan tidak tersedia.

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

## Satu tautan unduhan untuk petugas

Setelah rilis ini terpasang, buka [halaman unduhan](https://dathafaapps.pythonanywhere.com/unduh) tanpa login. Pilih **Bagikan** atau tunjukkan **QR-Unduh-DathafaApps.png** di folder **dist/Akun-v3**. APK yang sudah diperiksa ikut di dalam ZIP bersama halaman panduan iPhone. Tidak perlu mengunggahnya terpisah. Jika halaman masih belum ditemukan, periksa versi ZIP, langkah **upgrade** dan **Reload**.

Untuk login, pengguna perlu memiliki akun aktif. Buka **Akun saya** di perangkat yang masih masuk dan cocokkan nama pengguna serta nomor HP. Di Safari, buka **/app-v3** dan isikan data akun yang sama. Hindari memilih isian otomatis yang memakai nama lengkap sebagai nama pengguna. Kata sandi harus persis sama. Gunakan satu akun per orang agar pelapor di Excel dapat dibedakan.

## Mengaktifkan QR

Kode QR dibuat dan dibaca langsung di browser dengan pustaka yang disertakan dalam paket. Setelah pembaruan, buka situs HTTPS lalu masuk sebagai admin pertama. Di **Dashboard admin**, periksa label **Admin utama** dan tombol **QR admin** serta **QR unduhan**. Gunakan **QR pegawai** pada baris akun aktif setelah memastikan identitas pemiliknya. Hanya QR unduhan yang boleh dibagikan ke publik.

Pemindai tersedia di halaman masuk biasa. Di laptop atau HP, pilih **Pindai QR** lalu gunakan kamera atau gambar. QR admin tetap meminta login manual. QR pegawai berlaku satu kali selama lima menit dan menampilkan nama pengguna untuk dikonfirmasi. Proses ini tidak membutuhkan layanan OTP maupun API QR pihak ketiga.

## Terbit otomatis dari laptop

Di Windows tekan **Windows + E**, buka folder **D:\Coding\DathafaApps**, kemudian klik dua kali **Update Otomatis.bat**. Jika ekstensi disembunyikan, namanya tampil sebagai **Update Otomatis**. Jalankan di laptop. Bash di situs hanya dipakai untuk perintah pemasangan ZIP. **Buat Pembaruan.bat** hanya menyiapkan berkas lokal dan tidak meminta token.

1. Lakukan pemasangan ZIP di atas sekali dengan versi yang menyertakan **Update Otomatis.bat**. Pastikan situs berhasil dimuat. Jika tombol **Edit → Hapus** belum muncul, tutup dan buka kembali halaman saat online.
2. Di PythonAnywhere, buka **Account → API Token**. Gunakan token milik akun pemilik situs. [Dokumentasi API PythonAnywhere](https://help.pythonanywhere.com/pages/API/) menjelaskan token, unggahan berkas dan pemuatan ulang situs.
3. Buka **D:\Coding\DathafaApps\Update Otomatis.bat**. Akun tujuan sudah terisi. Tekan **Enter** untuk **CEK** tanpa mengunggah berkas. Saat muncul **Tempel API Token PythonAnywhere di sini**, tempel token dengan **Ctrl+V** atau klik kanan lalu tekan **Enter**. Tulisan dan tanda bintang tidak muncul. Program memakai token selama sesi ini dan tidak menyimpannya di proyek. Jangan masukkan token ke chat, kode atau dokumen.
4. Setelah muncul **Pemeriksaan berhasil**, buka kembali **Update Otomatis.bat**. Pilih **MULAI**, tekan **Enter** dan tempel token lagi ketika diminta. Untuk penerbitan selanjutnya, kamu dapat langsung memilih **MULAI**. Ketik **BATAL** untuk keluar sebelum memasukkan token.
5. Biarkan jendela tersebut terbuka saat ingin menerbitkan perubahan. Pemantau juga memeriksa perubahan yang sudah ada saat mulai. Setelah 20 detik tanpa penyuntingan, program memeriksa berkas proyek, membuat paket dan menjalankan pengujian. Setelah lulus, ZIP diunggah dan situs dimuat ulang. Tunggu pesan **Terbit** yang memuat nomor versi. Pengujian dan pengiriman memerlukan waktu tambahan. ZIP lengkap sekitar 37 MB per penerbitan.
6. Tekan **Ctrl+C** untuk menghentikan penerbitan berikutnya. Biarkan unggahan yang sudah berjalan selesai. Situs dan sinkronisasi rekap antar-HP tetap berjalan ketika laptop mati.

**Jika CEK belum berhasil**

- Jika muncul permintaan username sebagai langkah pertama, buka salinan terbaru dari folder proyek di atas. Nama pengguna admin aplikasi hanya dipakai di halaman masuk DathafaApps.
- Bila token ditolak (HTTP 401), salin lagi token akun pemilik situs dari **Account → API Token**. Jika akses ditolak (403) atau alamat situs tidak ditemukan (404), periksa bahwa **Web** menampilkan **dathafaapps.pythonanywhere.com** di **www.pythonanywhere.com**.
- Periksa ejaan nama akun lewat perintah **whoami** di Bash PythonAnywhere. [Nama folder membedakan huruf besar dan kecil](https://www.pythonanywhere.com/forums/topic/36202/). Di laptop pilih **AKUN**, tempel hasil **whoami** atau jalur seperti **/home/DathafaApps**, kemudian tekan **Enter** untuk **CEK**. Program juga menerima alamat situs tersebut. Tujuan unggahan tetap sama.
- Jika pemeriksaan alamat berhasil tetapi berkas rilis belum ditemukan, cocokkan dahulu ejaan folder **/home/**. Jika sudah sesuai, ikuti **Memasang versi akun** untuk pemasangan awal atau upgrade manual.

Hanya jalankan mode ini saat siap menerbitkan ke situs yang dipakai petugas. Gunakan satu pemantau untuk satu situs. Proyek dan berkas yang masuk **DathafaApps-Source.zip** dapat diunduh melalui situs. Hindari menaruh kunci, kredensial atau data petugas di dalam kode. Pemantau menggunakan daftar berkas di **mobile/pack.py → source_files**. Saat menambahkan berkas baru, daftarkan di paket yang sesuai dan mulai ulang pemantau. Perubahan APK asli tetap harus dibangun dan dipasang terpisah.

Jika pengujian gagal, perbaiki kode lalu simpan ulang. Jika terjadi masalah jaringan, token atau kuota, lihat pesan terminal dan periksa **Web → Error log**. Versi aktif hanya diganti setelah pemeriksaan ZIP dan halaman masuk berhasil. Jika versi belum terkonfirmasi, cek situs dahulu sebelum mencoba ulang. Tidak diperlukan endpoint unggah publik di aplikasi.

Saat penerbitan otomatis, pengelola server menyimpan dua versi kode otomatis dan dua cadangan otomatis terbaru. Arsip otomatis lebih lama dibersihkan setelah penerbitan berhasil. Rilis dan cadangan manual tetap disimpan. Pastikan tersedia ruang kosong untuk satu rilis tambahan sekitar 56 MB, salinan basis data beserta fotonya, dan ZIP di folder utama. Buat cadangan manual untuk arsip jangka panjang.

## Terbit manual

Di laptop ini, klik dua kali **Buat Pembaruan.bat** di folder proyek DathafaApps. Perintah ini menyusun web, mengemas ZIP dan menjalankan pemeriksaan lokal. Setelah berhasil, unggah **DathafaApps-Akun.zip** terbaru, ulangi perintah **upgrade**, lalu **Reload**. Perubahan di laptop belum terlihat sebelum diterbitkan. Pengguna cukup membuka aplikasi saat online. Perubahan pustaka melalui menu admin tersimpan di server tanpa membuat paket baru.

## Bantuan untuk pengelola

Jalankan salah satu perintah berikut dalam Bash sesuai kebutuhan.

| Keperluan | Perintah |
| --- | --- |
| Mengatur ulang kata sandi admin yang lupa | `python3.13 ~/DathafaApps-Akun.zip reset-admin` |
| Membuat akun admin tambahan | `python3.13 ~/DathafaApps-Akun.zip admin` |
| Membuat cadangan basis data | `python3.13 ~/DathafaApps-Akun.zip backup` |

Jika muncul pesan **WSGI DathafaApps tidak dikenali**, jangan menimpa situs. Periksa **Web → WSGI configuration file** dan pastikan situs memakai pemuat rilis DathafaApps yang membaca berkas **active**. Pada situs baru yang kosong saja, buat web app **Manual configuration** untuk Python 3.13 dan gunakan `python3.13 ~/DathafaApps-Akun.zip --manual`. Ikuti blok WSGI yang dicetak pemasang. Pastikan tidak ada pemetaan Static Files lama yang menimpa **/static/**.

Saat Google Drive belum aktif atau dijeda, lampiran baru tersimpan di basis data kandang. Batas 20 MB berlaku untuk isi foto aktif. Setiap salinan cadangan memakai ruang tambahan. Pantau kapasitas hosting dan simpan arsip lama secara aman di luar hosting.

Basis data server berada di **~/DathafaApps-data/**. Cadangan berisi informasi pribadi dan hash kata sandi. Simpan di tempat terbatas. Jangan unggah ke folder publik atau sertakan dalam kode sumber. Jika pemasangan gagal, simpan pesan kesalahan tanpa menyertakan rahasia. Periksa ruang kosong, versi Python di tab Web, dan **Error log**.

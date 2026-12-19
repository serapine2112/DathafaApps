from getpass import getpass, GetPassWarning
from hashlib import sha256
from io import BytesIO
from pathlib import Path
import os
import re
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
import time
import warnings
from zipfile import BadZipFile, ZipFile

from publishclient import ACCOUNT, SITE, Publisher, PublishError

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from pack import source_files, APK, APK_PATH

PACKAGE = 'DathafaApps-Akun.zip'
QUIET_SECONDS = 20


def file_stamp(path):
    try:
        stat = path.stat()
        return stat.st_ino, stat.st_size, stat.st_mtime_ns, stat.st_ctime_ns
    except OSError:
        return None


def build(root):
    env = {k:v for k,v in os.environ.items()
           if not any(word in k.upper() for word in ('TOKEN','SECRET','PASSWORD','API_KEY'))}
    subprocess.run([sys.executable, 'mobile/release.py'], cwd=root, env=env,
                   stdin=subprocess.DEVNULL, close_fds=True, check=True)


def verified_tag(package, dist, hashes):
    digest = sha256(package.read_bytes()).hexdigest()
    manifest = (dist / 'SHA256-Flask.txt').read_text(encoding='ascii').split()
    if manifest != [digest, PACKAGE]:
        raise ValueError('Checksum')
    source = (dist / 'DathafaApps-Source.zip').read_bytes()
    with ZipFile(BytesIO(source)) as archive:
        if sorted(archive.namelist()) != sorted(hashes):
            raise ValueError('Daftar sumber')
        for name, expected in hashes.items():
            if sha256(archive.read(name)).digest() != expected:
                raise ValueError('Isi sumber')
    with ZipFile(package) as archive:
        if archive.read('site/mobile/www/source.zip') != source:
            raise ValueError('Arsip sumber')
        apk = dist / APK.name
        entry = 'site/' + APK_PATH
        if apk.is_file() != (entry in archive.namelist()) or (apk.is_file() and archive.read(entry) != apk.read_bytes()):
            raise ValueError('APK unduhan')
    return digest[:16]


class Watcher:
    def __init__(self, root, publisher, active, token):
        self.root, self.publisher, self.active = root, publisher, active
        self.dist = root / 'dist' / 'Akun-v3'
        self.files = {name:root / name for name in source_files()}
        self._secret = token.encode()
        self.observed = self.deadline = self.attempted = None

    def stamps(self):
        return tuple(file_stamp(path) for path in self.files.values())

    def hashes(self):
        result = {}
        for name, path in self.files.items():
            if not path.is_relative_to(self.root) or path.resolve(strict=True) != path:
                raise ValueError('Lokasi sumber')
            content = path.read_bytes()
            if self._secret in content:
                raise ValueError('Rahasia pada sumber')
            result[name] = sha256(content).digest()
        return result

    def tick(self, now):
        state = self.stamps()
        if state != self.observed:
            self.observed, self.deadline = state, now + QUIET_SECONDS
            print('Menunggu 20 detik tanpa perubahan sebelum memeriksa sumber.', flush=True)
        if self.deadline is None or now < self.deadline:
            return
        self.deadline = None
        try:
            self.release(state)
        except subprocess.CalledProcessError:
            print('Pembuatan atau pengujian gagal. Perbaiki sumber untuk mencoba lagi.')
        except (OSError, ValueError, BadZipFile, KeyError):
            print('Unggahan dibatalkan. Periksa berkas sumber, rahasia, dan checksum. '
                  'Setelah memperbaiki paket atau daftar sumber, jalankan ulang pemantau.')

    def release(self, state):
        before = self.hashes()
        if before == self.attempted:
            return
        first = self.attempted is None
        self.attempted = before
        local = self.dist / PACKAGE
        if first:
            try:
                if verified_tag(local, self.dist, before) == self.active:
                    print('Situs sudah memakai versi ini. Menunggu suntingan baru.')
                    return
            except (OSError, ValueError, BadZipFile, KeyError):
                pass
        print('Membuat dan menguji paket sebelum mengunggah…', flush=True)
        build(self.root)
        if state != self.stamps():
            print('Sumber berubah saat pengujian. Paket ini dilewati.')
            return

        with TemporaryDirectory(prefix='dathafa-publish-') as tmp:
            package = Path(tmp) / PACKAGE
            shutil.copyfile(local, package)
            tag = verified_tag(package, self.dist, before)
            if before != self.hashes() or state != self.stamps():
                print('Sumber berubah sebelum pengunggahan. Paket ini dilewati.')
                return
            if tag != self.active:
                print('Mengunggah rilis teruji', tag, flush=True)
                self.publisher.publish(package)
                self.active = tag
                print('Terbit di https://dathafaapps.pythonanywhere.com/ •', tag, flush=True)
                print('Bagikan https://dathafaapps.pythonanywhere.com/unduh', flush=True)


def account_name(value):
    value = re.sub(r'[\u200b\u200e\u200f\ufeff]', '', value).strip()
    if not value:
        return ACCOUNT
    if not value.isascii():
        return None
    if re.fullmatch(rf'(?:https?://)?{re.escape(SITE)}(?:/[^\s\\]*)?', value, re.I):
        return ACCOUNT
    direct = value.removeprefix('@')
    if direct.lower() == ACCOUNT:
        return direct
    match = re.fullmatch(
        rf'(?:/home/|(?:https?://)?www\.pythonanywhere\.com/user/)({ACCOUNT})(?:/[^\s\\]*)?',
        value, re.I)
    return match[1] if match else None


def choose_action():
    username = ACCOUNT
    print('Gunakan token akun pemilik situs di PythonAnywhere. Tidak perlu mengetik login admin aplikasi.')
    print('CEK    Periksa akses dan kesiapan situs tanpa unggahan atau muat ulang.')
    print('MULAI  Uji dan terbitkan perubahan sekarang dan setiap kali kode disimpan.')
    print('AKUN   Opsional. Atur huruf besar dan kecil sesuai hasil whoami di Bash PythonAnywhere.')
    print('BATAL  Keluar.')
    while True:
        print(f'Akun PythonAnywhere yang akan diperiksa adalah {username}.')
        value = input('Pilih CEK / MULAI / AKUN / BATAL [Enter untuk CEK]: ').strip()
        action = value.upper() or 'CEK'
        if action in ('CEK', 'MULAI', 'BATAL'):
            return action, username
        if action == 'AKUN':
            value = input(f'Tempel hasil whoami atau /home/NamaAkun [Enter untuk {ACCOUNT}]: ')
            if value.strip().upper() == 'BATAL':
                return 'BATAL', username


        candidate = account_name(value)
        if candidate:
            username = candidate
        else:
            print(f'Pilihan atau akun tidak cocok dengan {SITE}. Untuk memeriksa token, tekan Enter saja.')


def main():
    print(f'DathafaApps - Pembaruan situs https://{SITE}/')
    try:
        action, username = choose_action()
        if action == 'BATAL':
            print('Penerbitan dibatalkan.')
            return 0
        if action == 'MULAI':
            print('Selama jendela terbuka, perubahan lama dan baru akan diterbitkan. Tekan Ctrl+C untuk berhenti.')
            print('Hanya dua versi otomatis dan dua cadangan otomatis terbaru yang dipertahankan. '
                  'Versi dan cadangan manual tetap disimpan.')
        print('Salin token dari PythonAnywhere > Account > API Token.')
        print('Tempel di baris berikut dengan Ctrl+V atau klik kanan, lalu tekan Enter.')
        print('Karakter dan tanda bintang sengaja disembunyikan. Token hanya dipakai selama sesi ini.', flush=True)
        with warnings.catch_warnings():
            warnings.simplefilter('error', GetPassWarning)
            token = getpass('Tempel API Token PythonAnywhere di sini: ').strip()
        if not token:
            print('Token kosong. Penerbitan dihentikan.')
            return 1
        publisher = Publisher(username, token)
        print('Memeriksa akun dan alamat situs di PythonAnywhere…', flush=True)
        owner = publisher.verify_site()
        print(f'Akses ke {SITE} berhasil. Memeriksa berkas di /home/{owner}…', flush=True)
        active = publisher.preflight()
        if action == 'CEK':
            print(f'Pemeriksaan berhasil. Versi aktif {active}. Tidak ada berkas yang diunggah.')
            print('Untuk menerbitkan, buka lagi Update Otomatis.bat lalu pilih MULAI.')
            return 0
        watcher = Watcher(ROOT, publisher, active, token)
        print('Pemantauan aktif. Tekan Ctrl+C untuk berhenti.', flush=True)
        while True:
            watcher.tick(time.monotonic())
            time.sleep(2)
    except KeyboardInterrupt:
        print('\nPemantauan dihentikan.')
        return 0
    except EOFError:
        print('Terminal tidak menerima ketikan. Klik dua kali Update Otomatis.bat di File Explorer Windows.')
    except GetPassWarning:
        print('Gunakan terminal interaktif agar token tidak terlihat.')
    except PublishError as exc:
        print('Penerbitan dihentikan.', str(exc).replace(token, '[disembunyikan]'))
    return 1


if __name__ == '__main__':
    sys.exit(main())

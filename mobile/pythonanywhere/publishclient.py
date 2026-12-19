from hashlib import sha256
from http.client import HTTPException
import json
from pathlib import Path
import re
import secrets
import time
from urllib.error import HTTPError
from urllib.request import build_opener, HTTPRedirectHandler, Request


SITE = "dathafaapps.pythonanywhere.com"
ACCOUNT = SITE.partition(".")[0]
WEBAPP = f"webapps/{SITE}/"
FOLDER = "DathafaApps-Flask"
ZIP = "DathafaApps-Akun.zip"
SETUP = (
    "Pemasangan awal pembaruan otomatis belum terdeteksi. Unggah DathafaApps-Akun.zip "
    "ke folder utama di Files, jalankan python3.13 ~/DathafaApps-Akun.zip upgrade di Bash, "
    "lalu klik Web > Reload."
)


class PublishError(Exception):
    pass


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


class Publisher:
    def __init__(self, username, token):
        if not isinstance(token, str) or not re.fullmatch(r"[!-~]+", token):
            raise PublishError("Tempel hanya nilai token dari halaman Account > API Token di PythonAnywhere.")
        self._set_account(username)
        self._reload = WEBAPP + "reload/"
        self._token = token
        self._http = build_opener(NoRedirect())

    def _set_account(self, username):
        if not isinstance(username, str) or not username.isascii() or username.lower() != ACCOUNT:
            raise PublishError("Gunakan akun PythonAnywhere pemilik DathafaApps.")
        self._username = username
        self._base = f"https://www.pythonanywhere.com/api/v0/user/{username}/"
        self._files = f"files/path/home/{username}/"

    def verify_site(self):
        try:
            info = json.loads(self._api(WEBAPP))
        except ValueError:
            raise PublishError("Balasan tab Web tidak terbaca. Periksa koneksi ke PythonAnywhere.") from None
        if not isinstance(info, dict) or str(info.get("domain_name", "")).lower() != SITE:
            raise PublishError(f"Alamat situs tidak cocok. Periksa {SITE} di tab Web PythonAnywhere.")


        owner = info.get("user")
        if isinstance(owner, str) and re.fullmatch(r"[A-Za-z][A-Za-z0-9_-]*", owner):
            self._set_account(owner)
        else:
            for key in ("working_directory", "source_directory"):
                match = re.match(r"/home/([A-Za-z0-9_-]+)(?:/|$)", str(info.get(key, "")))
                if match and match[1].lower() == ACCOUNT:
                    self._set_account(match[1])
                    break
        return self._username

    def _api(self, route, data=None, content_type=None):
        request = Request(self._base + route, data=data, headers={"Cache-Control":"no-cache"})
        request.add_unredirected_header("Authorization", "Token " + self._token)
        if content_type:
            request.add_header("Content-Type", content_type)
        try:
            with self._http.open(request, timeout=180 if content_type else 60) as response:
                payload = response.read(65536 if route == WEBAPP else 4096).strip()
        except HTTPError as exc:
            with exc:
                if exc.code == 404 and data is None and route.startswith(self._files):
                    raise PublishError(
                        f"Berkas rilis tidak ditemukan (HTTP 404). Cocokkan /home/{self._username} "
                        "dengan hasil whoami di Bash, termasuk huruf besar dan kecil. "
                        "Jika nama sudah sesuai, ikuti langkah berikut. " + SETUP
                    ) from None
                if exc.code == 409 and route == self._reload:

                    try:
                        if b"slow_startup_error" in exc.read(2048):
                            return
                    except (OSError, HTTPException):
                        pass
                tip = {
                    401: "Autentikasi API gagal. Salin ulang token dari Account > API Token milik pemilik situs.",
                    403: "Akses API ditolak. Periksa pemilik token dan ejaan nama akun dari whoami di Bash.",
                    404: f"Periksa nama akun dari whoami di Bash dan alamat {SITE} pada tab Web.",
                    413: "Berkas melebihi batas unggahan.",
                    429: "Tunggu beberapa menit sebelum mencoba lagi.",
                    507: "Periksa sisa ruang penyimpanan di Files.",
                }.get(exc.code, "Periksa Files, tab Web dan log kesalahan sebelum mencoba lagi.")
                raise PublishError(f"PythonAnywhere menolak permintaan (HTTP {exc.code}). {tip}") from None
        except (OSError, ValueError, HTTPException):
            raise PublishError("Koneksi ke PythonAnywhere gagal. Periksa jaringan, lalu cek versi aktif sebelum mencoba lagi.") from None
        if data is None:
            return payload
        if payload.startswith(b"<"):
            raise PublishError("Balasan API tidak dikenali. Periksa akun dan tab Web.")
        if payload.startswith(b"{"):
            try:
                result = json.loads(payload)
            except ValueError:
                raise PublishError("Balasan API PythonAnywhere tidak lengkap.") from None
            if result.get("status") == "ERROR" or result.get("error"):
                raise PublishError("Penerbitan ditolak. Periksa sisa ruang di Files dan log tab Web.")

    def _active(self):
        value = self._api(self._files + FOLDER + "/active")
        if not re.fullmatch(rb"[0-9a-f]{16}", value):
            raise PublishError(SETUP)
        return value.decode("ascii")

    def preflight(self):
        tag = self._active()
        marker = self._api(self._files + f"{FOLDER}/releases/{tag}/auto-v1")
        if marker != b"1":
            raise PublishError(SETUP)
        return tag

    def _upload(self, remote, content, mime):
        boundary = "Dathafa" + secrets.token_hex(20)
        filename = remote.rsplit("/", 1)[-1]
        prefix = (
            f'--{boundary}\r\nContent-Disposition: form-data; name="content"; filename="{filename}"\r\n'
            f"Content-Type: {mime}\r\n\r\n"
        ).encode("ascii")
        body = b"".join((prefix, content, f"\r\n--{boundary}--\r\n".encode("ascii")))
        self._api(self._files + remote, body, "multipart/form-data; boundary=" + boundary)

    def _verify(self, tag):

        deadline = time.monotonic() + 46
        for delay in (0, 2, 4, 7, 9, 11, 12):
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                break
            time.sleep(min(delay, max(0, remaining - 1)))
            request = Request(f"https://{SITE}/?check={secrets.token_hex(12)}",
                              headers={"Cache-Control":"no-cache, no-store", "Pragma":"no-cache"})
            try:
                with self._http.open(request, timeout=max(1, min(10, deadline-time.monotonic()))) as response:
                    if response.status == 200 and response.headers.get("X-Dathafa-Release", "").strip().lower() == tag:
                        return
            except HTTPError as exc:
                exc.close()
                if exc.code < 500 and exc.code not in (408, 429):
                    break
            except (OSError, HTTPException):
                pass
        raise PublishError(f"Situs belum mengonfirmasi versi {tag}. Periksa tab Web, Reload dan log kesalahan.")

    def publish(self, path: Path):
        previous = self.preflight()
        try:
            archive = Path(path).read_bytes()
        except OSError:
            raise PublishError("ZIP tidak bisa dibaca. Jalankan Buat Pembaruan.bat kembali.") from None
        if not archive:
            raise PublishError("ZIP kosong. Buat ulang paket pembaruan.")
        digest = sha256(archive).hexdigest()
        tag = digest[:16]
        if tag == previous:
            return tag
        self._upload(ZIP, archive, "application/zip")
        if self._active() != previous:
            raise PublishError("Versi aktif berubah saat unggahan berlangsung. Periksa situs sebelum menerbitkan lagi.")
        manifest = json.dumps({"previous":previous, "sha256":digest}).encode("ascii")
        self._upload(FOLDER + "/publish.json", manifest, "application/json")
        self._api(self._reload, b"")
        self._verify(tag)
        return tag

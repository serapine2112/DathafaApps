from http.client import HTTPException
import json
import re
import secrets
from urllib.error import HTTPError
from urllib.parse import urlencode, urlsplit
from urllib.request import build_opener, HTTPRedirectHandler, Request


AUTH = "https://accounts.google.com/o/oauth2/v2/auth"
TOKEN = "https://oauth2.googleapis.com/token"
SCOPE = "https://www.googleapis.com/auth/drive.file"
FILES = "https://www.googleapis.com/drive/v3/files"
UPLOAD = "https://www.googleapis.com/upload/drive/v3/files?uploadType=multipart&fields=id"
FOLDER = "application/vnd.google-apps.folder"
FIELDS = "id,mimeType,parents,ownedByMe,shared,trashed,appProperties"
FOLDER_TAG = "proof-folder-v1"
PHOTO_TAG = "proof-jpeg-v1"
MAX_BYTES = 32 * 1024


class DriveError(Exception):
    pass


class _Missing(DriveError):
    pass


class _NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def _required(value):
    if not isinstance(value, str) or not re.fullmatch(r"[\x21-\x7e]{1,8192}", value):
        raise DriveError("Data otorisasi Google tidak lengkap. Hubungkan ulang Google Drive.")
    return value


def _callback(uri):
    try:
        url = urlsplit(_required(uri))
        if (url.hostname and not url.username and not url.password and not url.fragment
                and (url.scheme == "https" or url.scheme == "http"
                     and url.hostname in ("localhost", "127.0.0.1", "::1"))):
            return uri
    except ValueError:
        pass
    raise DriveError("Gunakan alamat pengalihan HTTPS atau localhost untuk pengujian.")


def auth_url(client_id, redirect_uri, state):
    return AUTH + "?" + urlencode({
        "client_id": _required(client_id), "redirect_uri": _callback(redirect_uri),
        "response_type": "code", "scope": SCOPE, "access_type": "offline",
        "prompt": "consent", "state": _required(state)
    })


def _request(url, *, token=None, data=None, content_type=None, method=None, media=False):
    headers = {}
    if token:
        headers["Authorization"] = "Bearer " + _required(token)
    if content_type:
        headers["Content-Type"] = content_type
    limit = MAX_BYTES if media else 65536
    try:
        req = Request(url, data=data, headers=headers, method=method)
        with build_opener(_NoRedirect()).open(req, timeout=3) as response:
            raw = response.read(limit + 1)
        if len(raw) > limit:
            raise DriveError("Ukuran respons Google Drive melebihi batas.")
        if media:
            return _jpeg(raw)
        if method == "DELETE":
            return
        result = json.loads(raw)
        if not isinstance(result, dict) or "error" in result:
            raise ValueError
        return result
    except HTTPError as error:
        error.close()
        if error.code == 404 and token:
            raise _Missing("Berkas atau folder Google Drive tidak ditemukan.") from None
        if url == TOKEN and error.code in (400, 401):
            raise DriveError("Google menolak otorisasi. Periksa setelan OAuth lalu hubungkan ulang.") from None
        advice = {
            401: "Hubungkan ulang Google Drive.",
            403: "Periksa izin Drive API, sisa ruang Drive dan akses jaringan hosting.",
            429: "Tunggu sebentar sebelum mencoba lagi."
        }.get(error.code, "Coba lagi nanti.")
        raise DriveError(f"Google Drive menolak permintaan ({error.code}). {advice}") from None
    except (OSError, HTTPException):
        raise DriveError("Koneksi ke Google Drive terganggu. Coba lagi nanti.") from None
    except (ValueError, RecursionError):
        raise DriveError("Respons Google Drive tidak valid.") from None


def _token(client_id, client_secret, **params):
    params.update(client_id=_required(client_id), client_secret=_required(client_secret))
    result = _request(TOKEN, data=urlencode(params).encode("ascii"),
                      content_type="application/x-www-form-urlencoded")
    if result.get("scope", SCOPE) != SCOPE:
        raise DriveError("Izin Drive tidak sesuai. Hubungkan ulang dengan izin berkas aplikasi saja.")
    return result


def exchange(client_id, client_secret, redirect_uri, code):
    result = _token(client_id, client_secret, grant_type="authorization_code",
                    redirect_uri=_callback(redirect_uri), code=_required(code))
    return _required(result.get("refresh_token"))


def _access(config):
    if not isinstance(config, dict):
        raise DriveError("Google Drive belum terhubung.")
    result = _token(config.get("client_id"), config.get("client_secret"),
                    grant_type="refresh_token", refresh_token=_required(config.get("refresh_token")))
    return _required(result.get("access_token"))


def _id(value):
    if not isinstance(value, str) or not re.fullmatch(r"[a-zA-Z0-9_-]{1,200}", value):
        raise DriveError("ID berkas atau folder Google Drive tidak valid.")
    return value


def _check(info, *, expected=None, parent=None):
    mime, tag = ("image/jpeg", PHOTO_TAG) if parent else (FOLDER, FOLDER_TAG)
    if (not isinstance(info, dict) or info.get("mimeType") != mime
            or info.get("appProperties") != {"dathafa": tag}
            or info.get("ownedByMe") is not True or info.get("shared") is not False
            or info.get("trashed") is not False
            or expected and info.get("id") != expected
            or parent and info.get("parents") != [parent]):
        raise DriveError("Gunakan hanya berkas dan folder pribadi yang dibuat DathafaApps.")
    return _id(info.get("id"))


def _metadata(token, item_id, parent=None):
    info = _request(f"{FILES}/{_id(item_id)}?fields={FIELDS}", token=token)
    return _check(info, expected=item_id, parent=parent)


def folder(config):
    token = _access(config)
    if config.get("folder_id"):
        return _metadata(token, config["folder_id"])
    query = (f"trashed = false and mimeType = '{FOLDER}' and 'me' in owners "
             f"and appProperties has {{ key='dathafa' and value='{FOLDER_TAG}' }}")
    params = urlencode({"q": query, "spaces": "drive", "orderBy": "createdTime",
                        "pageSize": 1, "fields": f"nextPageToken,files({FIELDS})"})
    listing = _request(FILES + "?" + params, token=token)
    items = listing.get("files")
    if not isinstance(items, list) or not items and listing.get("nextPageToken"):
        raise DriveError("Daftar folder Google Drive belum lengkap. Coba lagi nanti.")
    if items:
        return _check(items[0])
    metadata = {"name": "DathafaApps - Bukti laporan", "mimeType": FOLDER,
                "appProperties": {"dathafa": FOLDER_TAG}}
    created = _request(FILES + "?fields=" + FIELDS, token=token,
                       data=json.dumps(metadata).encode("utf8"), content_type="application/json")
    return _check(created)


def _jpeg(raw):
    if (not isinstance(raw, bytes) or len(raw) > MAX_BYTES
            or not raw.startswith(b"\xff\xd8") or not raw.endswith(b"\xff\xd9")):
        raise DriveError("Foto bukti harus berupa JPEG hingga 32 KiB.")
    return raw


def upload(config, photo_bytes):
    _jpeg(photo_bytes)
    token = _access(config)
    parent = _metadata(token, config.get("folder_id"))
    metadata = {"name": "Bukti-" + secrets.token_hex(12) + ".jpg", "mimeType": "image/jpeg",
                "parents": [parent], "appProperties": {"dathafa": PHOTO_TAG}}
    boundary = secrets.token_hex(24)
    divider = b"--" + boundary.encode("ascii")
    body = b"\r\n".join((divider, b"Content-Type: application/json; charset=UTF-8", b"",
                         json.dumps(metadata).encode("utf8"), divider, b"Content-Type: image/jpeg",
                         b"", photo_bytes, divider + b"--", b""))
    result = _request(UPLOAD, token=token, data=body,
                      content_type=f"multipart/related; boundary={boundary}")
    return _id(result.get("id"))


def _photo(config, file_id):
    _id(file_id)
    token = _access(config)
    _metadata(token, file_id, parent=_id(config.get("folder_id")))
    return token


def download(config, file_id):
    token = _photo(config, file_id)
    return _request(f"{FILES}/{file_id}?alt=media", token=token, media=True)


def remove(config, file_id):
    try:
        token = _photo(config, file_id)
        _request(f"{FILES}/{file_id}", token=token, method="DELETE")
    except _Missing:
        return

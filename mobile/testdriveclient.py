import io
import json
import unittest
from email import policy
from email.parser import BytesParser
from unittest.mock import patch
from urllib.error import HTTPError, URLError
from urllib.parse import parse_qs, urlsplit

import driveclient as drive


CONFIG = dict(client_id="client", client_secret="test-only", refresh_token="offline",
              folder_id="folder_1")
CALLBACK = "https://example.org/api/admin/drive/callback"
TOKEN = {"access_token": "test-access", "scope": "https://www.googleapis.com/auth/drive.file"}
PRIVATE = dict(ownedByMe=True, shared=False, trashed=False)
FOLDER = dict(PRIVATE, id="folder_1", mimeType="application/vnd.google-apps.folder",
              appProperties={"dathafa": "proof-folder-v1"})
PHOTO = dict(PRIVATE, id="proof-1", mimeType="image/jpeg", parents=["folder_1"],
             appProperties={"dathafa": "proof-jpeg-v1"})
JPEG = b"\xff\xd8test\r\n\x00\xff\xd9"


def failure(code):
    return HTTPError("https://example.org", code, "private-error", {},
                     io.BytesIO(b'{"error":"private-error"}'))


class DriveTests(unittest.TestCase):
    def setUp(self):
        mock = patch.object(drive, "build_opener")
        self.opener = mock.start()
        self.addCleanup(mock.stop)
        self.request = self.opener.return_value.open

    def respond(self, *items):
        self.request.reset_mock()
        self.request.side_effect = [
            item if isinstance(item, Exception) else io.BytesIO(
                item if isinstance(item, bytes) else json.dumps(item).encode())
            for item in items
        ]

    def last(self):
        return self.request.call_args.args[0]

    def test_auth_consent_and_code_exchange(self):
        url = urlsplit(drive.auth_url("client", CALLBACK, "state+/="))
        self.assertEqual(url.geturl().split("?")[0], "https://accounts.google.com/o/oauth2/v2/auth")
        self.assertEqual(parse_qs(url.query), {
            "client_id": ["client"], "redirect_uri": [CALLBACK], "state": ["state+/="],
            "response_type": ["code"], "prompt": ["consent"], "access_type": ["offline"],
            "scope": ["https://www.googleapis.com/auth/drive.file"]
        })
        self.respond(dict(TOKEN, refresh_token="offline"))
        self.assertEqual(drive.exchange("client", "test-only", CALLBACK, "one+/="), "offline")
        req = self.last()
        self.assertEqual(req.full_url, "https://oauth2.googleapis.com/token")
        self.assertEqual(req.get_method(), "POST")
        self.assertEqual(parse_qs(req.data.decode()), {
            "code": ["one+/="], "grant_type": ["authorization_code"], "redirect_uri": [CALLBACK],
            "client_id": ["client"], "client_secret": ["test-only"]
        })

    def test_refuse_invalid_auth(self):
        for uri in ("http://example.org/", "javascript:foo", "https://[bad", "https://"):
            with self.assertRaises(drive.DriveError):
                drive.auth_url("client", uri, "state")
        with self.assertRaises(drive.DriveError):
            drive.auth_url("client", CALLBACK, "")
        self.request.assert_not_called()
        for bad in (TOKEN, {"refresh_token": "offline", "scope": "extra"}, {}, b"no-json"):
            self.respond(bad)
            with self.assertRaises(drive.DriveError):
                drive.exchange("client", "test-only", CALLBACK, "code")

    def test_reuse_private_folder(self):
        self.respond(TOKEN, {"files": [FOLDER]})
        self.assertEqual(drive.folder(dict(CONFIG, folder_id="")), "folder_1")
        self.assertEqual(self.request.call_count, 2)
        query = parse_qs(urlsplit(self.last().full_url).query)["q"][0]
        self.assertIn("appProperties", query)
        self.assertIn("'me' in owners", query)
        self.respond(TOKEN, FOLDER)
        self.assertEqual(drive.folder(CONFIG), "folder_1")
        self.assertIn("/files/folder_1?", self.last().full_url)

    def test_create_private_folder_only_if_missing(self):
        self.respond(TOKEN, {"files": []}, FOLDER)
        self.assertEqual(drive.folder(dict(CONFIG, folder_id=None)), "folder_1")
        self.assertEqual(self.last().get_method(), "POST")
        self.assertEqual(json.loads(self.last().data), {
            "name": "DathafaApps - Bukti laporan", "mimeType": FOLDER["mimeType"],
            "appProperties": FOLDER["appProperties"]
        })
        for bad in ({}, {"files": [], "nextPageToken": "more"}, {"files": [dict(FOLDER, shared=True)]}):
            self.respond(TOKEN, bad)
            with self.assertRaises(drive.DriveError):
                drive.folder(dict(CONFIG, folder_id=None))
            self.assertEqual(self.request.call_count, 2)

    def test_upload_metadata_and_binary(self):
        self.respond(TOKEN, FOLDER, {"id": "proof-1"})
        self.assertEqual(drive.upload(CONFIG, JPEG), "proof-1")
        refresh, check, send = self.request.call_args_list
        self.assertEqual(parse_qs(refresh.args[0].data.decode()), {
            "grant_type": ["refresh_token"], "refresh_token": ["offline"],
            "client_id": ["client"], "client_secret": ["test-only"]
        })
        self.assertEqual(check.args[0].get_method(), "GET")
        self.assertIn("/files/folder_1?", check.args[0].full_url)
        for call in (refresh, check, send):
            self.assertEqual(call.kwargs["timeout"], 3)
            self.assertNotIn("test-only", call.args[0].full_url)
            self.assertNotIn("offline", call.args[0].full_url)
        req = self.last()
        self.assertEqual(req.get_method(), "POST")
        self.assertEqual(req.get_header("Authorization"), "Bearer test-access")
        self.assertEqual(req.full_url,
                         "https://www.googleapis.com/upload/drive/v3/files?uploadType=multipart&fields=id")
        head = b"Content-Type: " + req.get_header("Content-type").encode() + b"\r\n\r\n"
        msg = BytesParser(policy=policy.default).parsebytes(head + req.data)
        self.assertEqual(msg.get_content_type(), "multipart/related")
        metadata, image = msg.iter_parts()
        info = json.loads(metadata.get_payload(decode=True))
        self.assertRegex(info.pop("name"), r"^Bukti-[0-9a-f]{24}\.jpg$")
        self.assertEqual(info, {"appProperties": PHOTO["appProperties"], "mimeType": "image/jpeg",
                                "parents": ["folder_1"]})
        self.assertEqual(image.get_content_type(), "image/jpeg")
        self.assertEqual(image.get_payload(decode=True), JPEG)

    def test_upload_never_sends_photo_to_shared_or_unmanaged_folder(self):
        for invalid in (dict(shared=True), dict(appProperties={}), dict(ownedByMe=False),
                        dict(id="wrong"), dict(mimeType="image/jpeg"), dict(trashed=True)):
            self.respond(TOKEN, dict(FOLDER, **invalid))
            with self.assertRaises(drive.DriveError):
                drive.upload(CONFIG, JPEG)
            self.assertEqual(self.request.call_count, 2)
            self.assertEqual(self.last().get_method(), "GET")

    def test_download_and_remove(self):
        self.respond(TOKEN, PHOTO, JPEG)
        self.assertEqual(drive.download(CONFIG, "proof-1"), JPEG)
        self.assertEqual(self.last().full_url, "https://www.googleapis.com/drive/v3/files/proof-1?alt=media")
        self.respond(TOKEN, PHOTO, b"")
        drive.remove(CONFIG, "proof-1")
        self.assertEqual(self.last().get_method(), "DELETE")
        self.assertEqual(self.last().full_url, "https://www.googleapis.com/drive/v3/files/proof-1")
        self.respond(TOKEN, failure(404))
        drive.remove(CONFIG, "proof-1")
        self.assertEqual(self.request.call_count, 2)
        self.respond(TOKEN, PHOTO, failure(404))
        drive.remove(CONFIG, "proof-1")
        self.assertEqual(self.request.call_count, 3)

    def test_read_and_delete_only_managed_private_photos(self):
        for operation in (drive.remove, drive.download):
            for key in ("", None, "../folder", "?alt=media", "https://example.org", "a/b"):
                self.respond()
                with self.assertRaises(drive.DriveError):
                    operation(CONFIG, key)
                self.request.assert_not_called()
            for bad in (FOLDER, {}, dict(PHOTO, id="other"), dict(PHOTO, appProperties={}),
                        dict(PHOTO, parents=["outside"]), dict(PHOTO, shared=True),
                        dict(PHOTO, ownedByMe=False), dict(PHOTO, trashed=True)):
                self.respond(TOKEN, bad)
                with self.assertRaises(drive.DriveError):
                    operation(CONFIG, "proof-1")
                self.assertEqual(self.request.call_count, 2)
                self.assertEqual(self.last().get_method(), "GET")

    def test_size_and_format(self):
        for bad in (b"not JPEG", b"\xff\xd8" + b"x" * 32765 + b"\xff\xd9"):
            self.respond()
            with self.assertRaises(drive.DriveError):
                drive.upload(CONFIG, bad)
            self.request.assert_not_called()
            self.respond(TOKEN, PHOTO, bad)
            with self.assertRaises(drive.DriveError):
                drive.download(CONFIG, "proof-1")

    def test_sanitized_errors_and_no_redirect(self):
        for bad in (failure(302), failure(400), failure(401), failure(403), failure(429),
                    failure(500), URLError("private-error"), TimeoutError("private-error"),
                    b"private-error", b"x"*65537):
            self.respond(bad)
            with self.assertRaises(drive.DriveError) as caught:
                drive.folder(CONFIG)
            self.assertNotRegex(str(caught.exception), "private-error|test-only|offline")
            self.assertEqual(self.request.call_count, 1)
        self.assertIsNone(self.opener.call_args.args[0].redirect_request(
            self.last(), None, 307, "", {}, "https://example.org/"))


if __name__ == "__main__":
    unittest.main()

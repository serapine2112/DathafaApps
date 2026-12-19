from email import policy
from email.parser import BytesParser
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit

sys.path.insert(0, str(Path(__file__).resolve().parent))
import publishclient as pc


USER = "DathafaApps"
TOKEN = "test-token-for-an-offline-simulation"
ROOT = f"https://www.pythonanywhere.com/api/v0/user/{USER}/"
HOME = ROOT + f"files/path/home/{USER}/"
SITE = "dathafaapps.pythonanywhere.com"
OLD = "a0" * 8
ZIP = b"PK\x03\x04offline-test\r\n\x00\xff"
DIGEST = sha256(ZIP).hexdigest()
TAG = DIGEST[:16]


class Response(BytesIO):
    def __init__(self, body=b"", release=""):
        super().__init__(body)
        self.status = 200
        self.headers = {"X-Dathafa-Release":release}


def error(code, body=b""):
    return HTTPError("https://example.invalid", code, TOKEN, {}, BytesIO(body))


class PublishTests(unittest.TestCase):
    def setUp(self):
        self.path = Path(self.enterContext(TemporaryDirectory())) / "test.zip"
        self.path.write_bytes(ZIP)
        self.opener = self.enterContext(patch.object(pc, "build_opener"))
        self.sleep = self.enterContext(patch.object(pc.time, "sleep"))
        self.open = self.opener.return_value.open
        self.client = pc.Publisher(USER, TOKEN)

    def calls(self):
        return [c.args[0] for c in self.open.call_args_list]

    def multipart(self, request, filename, mime):
        head = "Content-Type: " + request.get_header("Content-type") + "\r\n\r\n"
        message = BytesParser(policy=policy.default).parsebytes(head.encode("ascii") + request.data)
        self.assertEqual(message.get_content_type(), "multipart/form-data")
        field, = message.iter_parts()
        self.assertEqual(field.get_param("name", header="Content-Disposition"), "content")
        self.assertEqual(field.get_filename(), filename)
        self.assertEqual(field.get_content_type(), mime)
        return field.get_payload(decode=True)

    def responses(self):
        return [Response((OLD + "\n").encode()), Response(b" 1\n"), Response(), Response(OLD.encode()),
                Response(b'{"status":"OK"}'), Response(b'{"status":"OK"}')]

    def test_publish_fixed_targets_authenticated_uploads_and_public_verification(self):
        self.open.side_effect = self.responses() + [error(503), Response(release=OLD), Response(release=TAG.upper())]
        self.assertEqual(self.client.publish(self.path), TAG)
        requests = self.calls()
        self.assertEqual([(r.get_method(),r.full_url) for r in requests[:6]], [
            ("GET", HOME+"DathafaApps-Flask/active"),
            ("GET", HOME+f"DathafaApps-Flask/releases/{OLD}/auto-v1"),
            ("POST", HOME+"DathafaApps-Akun.zip"),
            ("GET", HOME+"DathafaApps-Flask/active"),
            ("POST", HOME+"DathafaApps-Flask/publish.json"),
            ("POST", ROOT+f"webapps/{SITE}/reload/"),
        ])
        for request in requests[:6]:
            self.assertEqual(request.get_header("Authorization"), "Token "+TOKEN)
            self.assertNotIn("Authorization", request.headers)
        self.assertEqual(self.multipart(requests[2],pc.ZIP,"application/zip"), ZIP)
        self.assertEqual(json.loads(self.multipart(requests[4],"publish.json","application/json")),
                         {"previous":OLD,"sha256":DIGEST})
        self.assertEqual(requests[5].data, b"")
        self.assertEqual(len({r.full_url for r in requests[6:]}), 3)
        for request in requests[6:]:
            url = urlsplit(request.full_url)
            self.assertEqual((url.scheme, url.netloc, url.path, request.get_method()), ("https", SITE, "/", "GET"))
            self.assertTrue(url.query)
            self.assertIn("no-cache", request.get_header("Cache-control"))
            self.assertFalse(request.has_header("Authorization"))
        for request in requests:
            self.assertNotIn(TOKEN, request.full_url)
            self.assertNotIn(TOKEN.encode(), request.data or b"")

    def test_only_expected_user_and_token(self):
        for user in ("other", "dathafaapps/", "DathafaAppſ", None):
            with self.assertRaises(pc.PublishError):
                pc.Publisher(user, TOKEN)
        for token in ("", None, "bad\r\nheader"):
            with self.assertRaises(pc.PublishError):
                pc.Publisher(USER, token)
        self.open.assert_not_called()

    def test_read_only_check_resolves_home_spelling_for_same_account(self):
        for details in ({"user":USER}, {"user":43,"working_directory":f"/home/{USER}"},
                        {"source_directory":f"/home/{USER}/mysite"}):
            self.open.reset_mock()
            client = pc.Publisher(USER.lower(), TOKEN)
            self.open.side_effect = [
                Response(json.dumps({"domain_name":SITE,**details}).encode()),
                Response(OLD.encode()), Response(b"1")]
            self.assertEqual(client.verify_site(), USER)
            self.assertEqual(client.preflight(), OLD)
            self.assertEqual([(r.get_method(), r.full_url) for r in self.calls()], [
                ("GET",ROOT.lower()+f"webapps/{SITE}/"),
                ("GET",HOME+"DathafaApps-Flask/active"),
                ("GET",HOME+f"DathafaApps-Flask/releases/{OLD}/auto-v1")])

    def test_read_only_check_distinguishes_site_token_access_and_network(self):
        for response, message in [(error(401), "API Token"),(error(403), "Akses API"),
                                  (error(404), "alamat"), (URLError(TOKEN), "jaringan"),
                                  (Response(b"<html>"), "tidak terbaca"),
                                  (Response(b'{"domain_name":"example.invalid"}'), "tidak cocok"),
                                  (Response(json.dumps({"domain_name":SITE,"user":"other"}).encode()), "pemilik")]:
            self.open.reset_mock()
            self.open.side_effect = [response]
            with self.assertRaisesRegex(pc.PublishError, message) as failure:
                self.client.verify_site()
            self.assertNotIn(TOKEN, str(failure.exception))
            self.assertNotIn("upgrade", str(failure.exception))
            self.assertEqual(self.open.call_count,1)
            self.assertEqual(self.calls()[0].get_method(),"GET")

    def test_ignored_untrusted_fields_cannot_retarget_file_requests(self):
        body = json.dumps({"user":"https://example.invalid", "domain_name":SITE,
                           "working_directory":"/home/other"}).encode()
        self.open.side_effect = [Response(body),Response(OLD.encode()),Response(b"1")]
        self.assertEqual(self.client.verify_site(), USER)
        self.assertEqual(self.client.preflight(), OLD)
        self.assertEqual(self.calls()[1].full_url, HOME+"DathafaApps-Flask/active")

    def test_setup_required_before_any_writes(self):
        for sequence in ([error(404)], [Response(b"../../other")], [Response(OLD.encode()),error(404)],
                         [Response(OLD.encode()),Response(b"0")]):
            self.open.side_effect = sequence
            with self.assertRaisesRegex(pc.PublishError, "python3.13 ~/DathafaApps-Akun.zip upgrade"):
                self.client.publish(self.path)
        self.assertTrue(all(r.get_method()=="GET" for r in self.calls()))

    def test_no_writes_if_same_hash(self):
        self.open.side_effect = [Response(TAG.encode()),Response(b"1")]
        self.assertEqual(self.client.publish(self.path), TAG)
        self.assertEqual(self.open.call_count, 2)

    def test_concurrent_publication_stops_before_manifest(self):
        self.open.side_effect = self.responses()[:3] + [Response(b"b"*16)]
        with self.assertRaisesRegex(pc.PublishError, "berubah"):
            self.client.publish(self.path)
        self.assertEqual(self.open.call_count, 4)

    def test_redirect_auth_failures_and_api_errors_never_print_secrets(self):
        redirect = self.opener.call_args.args[0]
        self.assertIsInstance(redirect, pc.HTTPRedirectHandler)
        self.assertIsNone(redirect.redirect_request(None, None, 302, "", {}, "https://example.invalid"))
        for failure in (error(302), error(401, TOKEN.encode()), error(403), URLError(TOKEN),
                        Response(json.dumps({"status":"ERROR","error":TOKEN}).encode()), Response(b"<html>")):
            self.open.reset_mock()
            self.open.side_effect = self.responses()[:2] + [failure]
            with self.assertRaises(pc.PublishError) as rejected:
                self.client.publish(self.path)
            self.assertNotIn(TOKEN, str(rejected.exception))
            self.assertEqual(self.open.call_count, 3)

    def test_reload_pending_and_version_timeout(self):
        self.open.side_effect = self.responses()[:5] + [error(409,b"slow_startup_error"),Response(release=TAG)]
        self.assertEqual(self.client.publish(self.path), TAG)
        self.open.reset_mock()
        self.sleep.reset_mock()
        self.open.side_effect = self.responses() + [Response(release=OLD) for _ in range(7)]
        with self.assertRaisesRegex(pc.PublishError,"belum mengonfirmasi"):
            self.client.publish(self.path)
        self.assertEqual(sum(call.args[0] for call in self.sleep.call_args_list), 45)
        self.assertTrue(all(not req.has_header("Authorization") for req in self.calls()[6:]))


if __name__ == "__main__":
    unittest.main()

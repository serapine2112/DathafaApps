from base64 import b64encode
from hmac import compare_digest
import json
import os
import re
import secrets
import time
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import build_opener, HTTPRedirectHandler, Request
from flask import jsonify, request

from accounts import _db, _digest, AccountError


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


def _send(path, fields):
    sid = os.environ.get("TWILIO_ACCOUNT_SID", "")
    secret = os.environ.get("TWILIO_AUTH_TOKEN", "")
    service = os.environ.get("TWILIO_VERIFY_SERVICE_SID", "")
    if not secret or not re.fullmatch(r"AC[a-f0-9A-F]{32}", sid) or not re.fullmatch(r"VA[a-f0-9A-F]{32}", service):
        raise AccountError("Verifikasi SMS belum dikonfigurasi. Hubungi pengelola.", 503)
    auth = b64encode((sid + ":" + secret).encode()).decode()
    req = Request(f"https://verify.twilio.com/v2/Services/{service}/{path}",
                  data=urlencode(fields).encode(), headers={"Authorization":"Basic " + auth})
    try:
        with build_opener(NoRedirect()).open(req, timeout=10) as res:
            result = json.load(res)
            if isinstance(result, dict):
                return result
    except HTTPError as exc:
        if path == 'VerificationCheck' and exc.code in (400, 404):
            return {}
        if exc.code == 429:
            raise AccountError("Batas SMS tercapai. Coba lagi nanti.",429) from None
    except (ValueError, TimeoutError, URLError, OSError):
        pass
    raise AccountError("Layanan SMS belum tersedia. Coba lagi nanti.",503)


def install_sms(app, folder):
    if os.getenv('DATHAFA_SMS_OTP') != '1':
        return
    with _db(folder, True) as db:
        db.execute("""CREATE TABLE IF NOT EXISTS otp_challenges(
            digest TEXT PRIMARY KEY, account_id INTEGER NOT NULL,
            created INTEGER NOT NULL, attempts INTEGER NOT NULL DEFAULT 0, remember INTEGER NOT NULL,
            password_tag TEXT NOT NULL, provider TEXT, spent INTEGER NOT NULL DEFAULT 0)""")

    def challenge(user_id, phone, remember, password_hash):
        now = int(time.time())
        key = secrets.token_urlsafe(32)
        with _db(folder,True) as db:
            db.execute("DELETE FROM otp_challenges WHERE created<=?",(now-86400,))
            sent = db.execute("SELECT count(*),max(created) FROM otp_challenges WHERE account_id=?", (user_id,)).fetchone()
            if sent[1] and sent[1] > now - 60:
                raise AccountError("SMS baru dapat dikirim lagi setelah satu menit.",429)
            if sent[0]>=10 or db.execute("SELECT count(*) FROM otp_challenges").fetchone()[0]>=100:
                raise AccountError("Batas pengiriman SMS hari ini tercapai.",429)
            db.execute("UPDATE otp_challenges SET spent=1 WHERE account_id=?", (user_id,))
            db.execute("""INSERT INTO otp_challenges(digest,account_id,created,remember,password_tag)
                         VALUES(?,?,?,?,?)""", (_digest(key),user_id,now,int(remember),_digest(password_hash)))
        result = _send("Verifications", {"To":phone, "Channel":"sms"})
        provider = result.get('sid','')
        if result.get('status')!='pending' or not re.fullmatch('VE[a-fA-F0-9]{32}',provider):
            raise AccountError("Pengiriman OTP belum berhasil.", 503)
        with _db(folder, True) as db:
            db.execute("UPDATE otp_challenges SET provider=? WHERE digest=?",(provider,_digest(key)))
        return jsonify(otp_required=True,challenge=key),202

    app.extensions['dathafa_challenge'] = challenge

    @app.post('/api/auth/otp')
    def verify():
        data = request.get_json()
        challenge,code = data.get('challenge'),data.get('code')
        invalid = AccountError("OTP salah atau kedaluwarsa. Silakan coba lagi.",401)
        if not isinstance(challenge,str) or not re.fullmatch(r'[A-Za-z0-9_-]{43}',challenge):
            raise invalid
        if not isinstance(code,str) or not re.fullmatch(r'[0-9]{4,10}',code):
            raise invalid
        digest = _digest(challenge)
        with _db(folder,True) as db:
            row = db.execute("""SELECT c.*,a.password_hash FROM otp_challenges c JOIN accounts a
                 ON c.account_id=a.id WHERE c.digest=? AND c.spent=0 AND c.attempts<5
                 AND c.provider IS NOT NULL AND c.created>? AND a.status='active'""",
                 (digest,int(time.time())-300)).fetchone()
            if not row or not compare_digest(row["password_tag"],_digest(row["password_hash"])):
                raise invalid
            db.execute("UPDATE otp_challenges SET attempts=attempts+1 WHERE digest=?",(digest,))
        result = _send("VerificationCheck", {"VerificationSid":row["provider"],"Code":code})
        if result.get("status")!='approved' or result.get("sid")!=row['provider']:
            raise invalid
        with _db(folder,True) as db:
            if not db.execute("UPDATE otp_challenges SET spent=1 WHERE digest=? AND spent=0 AND created>?",
                              (digest,int(time.time())-300)).rowcount:
                raise invalid
        return app.extensions['dathafa_issue_session'](row['account_id'], bool(row['remember']), row['password_hash'])

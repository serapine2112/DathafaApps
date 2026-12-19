import re
import secrets
import time
import unicodedata

from flask import request

ONLINE_SECONDS = 120
TOUCH_SECONDS = 30
PLATFORMS = {"Android", "iPhone", "iPad", "Windows", "macOS", "Linux", "ChromeOS"}
BROWSERS = {"Chrome", "Safari", "Firefox", "Edge", "Android WebView", "DathafaApps Android",
            "Samsung Internet", "Opera"}
PUBLIC_ID = re.compile(r"[0-9a-f]{24}")


def initialize(db):
    db.execute("""CREATE TABLE IF NOT EXISTS session_devices(
        session_digest TEXT NOT NULL PRIMARY KEY REFERENCES auth_sessions(digest) ON DELETE CASCADE,
        public_id TEXT NOT NULL UNIQUE, started INTEGER, last_seen INTEGER,
        platform TEXT NOT NULL DEFAULT '', browser TEXT NOT NULL DEFAULT '',
        model TEXT NOT NULL DEFAULT '', label TEXT NOT NULL DEFAULT ''
    )""")

    db.execute("DELETE FROM auth_sessions WHERE expires<=?", (int(time.time()),))
    db.execute("DELETE FROM session_devices WHERE NOT EXISTS "
               "(SELECT 1 FROM auth_sessions s WHERE s.digest=session_devices.session_digest)")
    db.execute("""INSERT INTO session_devices(session_digest,public_id)
        SELECT s.digest,lower(hex(randomblob(12))) FROM auth_sessions s
        WHERE NOT EXISTS (SELECT 1 FROM session_devices d WHERE s.digest=d.session_digest)""")


def clean_text(value):
    if not isinstance(value, str) or len(value) > 96:
        return ""
    name = " ".join(unicodedata.normalize("NFC", value).split())
    if (len(name) > 48 or not any(c.isalnum() for c in name)
            or any(not (c.isalnum() or c in " ._-'’()+") for c in name)
            or re.search(r"(?:\d[ ._()+-]*){9}|(?:\d{1,3}\.){3}\d{1,3}|[\w-]{32,}", name)):
        return ""
    return name


def _hints():

    ua = request.user_agent.string[:512]
    agent = ua.lower()
    android = request.headers.get("Origin") == "https://appassets.androidplatform.net"
    if android:
        return {"platform":"Android", "browser":"DathafaApps Android", "model":"", "label":""}
    platform = next((label for marker, label in (
        ("ipad", "iPad"), ("iphone", "iPhone"), ("android", "Android"), ("windows", "Windows"),
        ("cros ", "ChromeOS"), ("macintosh", "macOS"), ("linux", "Linux")) if marker in agent), "")
    browser = next((label for marker, label in (
        ("; wv", "Android WebView"), ("samsungbrowser/", "Samsung Internet"),
        ("edg/", "Edge"), ("edgios/", "Edge"), ("edga/", "Edge"), ("opr/", "Opera"),
        ("firefox/", "Firefox"), ("fxios/", "Firefox"), ("chrome/", "Chrome"),
        ("crios/", "Chrome"), ("safari/", "Safari")) if marker in agent), "")
    model = ""
    if platform == "Android":

        match = re.search(r";\s*(SM-[A-Z0-9-]{3,18}|Pixel [0-9][a-zA-Z0-9 ]{0,12})(?= Build/|[;)])", ua)
        if match:
            model = clean_text(match[1])
    return {"platform":platform, "browser":browser, "model":model, "label":""}


def description(data):
    return data["label"] or data["model"] or data["platform"] or data["browser"] or "Tidak dikenali"


def _metadata(payload, previous=None):
    values = {k:previous[k] for k in ("platform","browser","model","label")} if previous else _hints()
    if isinstance(payload, dict):
        for field, choices in (("platform", PLATFORMS), ("browser", BROWSERS)):
            value = payload.get(field)
            if isinstance(value, str) and value in choices:
                values[field] = value
        model = clean_text(payload.get("model"))
        if model and model.lower() not in ("k","unknown","generic"):
            values["model"] = model
        if "label" in payload:
            values["label"] = clean_text(payload["label"])
    return values


def register(db, digest, now, payload):
    info = _metadata(payload)
    public_id = secrets.token_hex(12)
    db.execute("""INSERT INTO session_devices(
        session_digest,public_id,started,last_seen,platform,browser,model,label)
        VALUES(:digest,:id,:now,:now,:platform,:browser,:model,:label)""",
        dict(info, digest=digest, id=public_id, now=now))
    return dict(info, id=public_id, device=description(info))


def touch(db, digest, now, payload=None):
    lookup = """SELECT public_id AS id,last_seen,platform,browser,model,label
        FROM session_devices WHERE session_digest=?"""
    previous = db.execute(lookup, (digest,)).fetchone()
    if previous is None:


        db.execute("""INSERT OR IGNORE INTO session_devices(session_digest,public_id)
            SELECT digest,lower(hex(randomblob(12))) FROM auth_sessions WHERE digest=? AND expires>?""",
            (digest, now))
        previous = db.execute(lookup, (digest,)).fetchone()
        if previous is None:
            return None
    old = None if previous["last_seen"] is None else previous
    info = _metadata(payload, old)
    if old is None or old["last_seen"] <= now - TOUCH_SECONDS or any(old[k] != v for k,v in info.items()):

        changed = [key for key in info if info[key] != previous[key]]
        columns = ["last_seen=MAX(COALESCE(last_seen,0),:now)"] + [f"{k}=:{k}" for k in changed]
        updated = db.execute("UPDATE session_devices SET "+",".join(columns)+" WHERE session_digest=:digest",
                             dict(info, digest=digest, now=now))
        if not updated.rowcount:
            return None
    return dict(info, id=previous["id"], device=description(info))


def active(db, digest, now):
    rows = db.execute("""SELECT d.public_id AS id,a.username,a.name,a.role,
            d.platform,d.browser,d.model,d.label,d.last_seen,d.started,
            s.expires, s.digest=? AS current
        FROM session_devices d JOIN auth_sessions s ON s.digest=d.session_digest
        JOIN accounts a ON a.id=s.account_id
        WHERE s.expires>? AND a.status='active' AND a.username IS NOT NULL
          AND (a.reset_until IS NULL OR a.reset_until>?)
        ORDER BY d.last_seen DESC, d.public_id""", (digest, now, now))
    return [dict(row, current=bool(row["current"]), device=description(row),
                 online=row["last_seen"] is not None and row["last_seen"] >= now-ONLINE_SECONDS)
            for row in rows]


def anonymous():
    return description(_hints())

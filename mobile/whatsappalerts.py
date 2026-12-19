from contextlib import closing, contextmanager
from datetime import datetime
import json
import os
import re
import secrets
import sqlite3
from tempfile import NamedTemporaryFile
import time
from urllib.error import HTTPError
from urllib.request import build_opener, HTTPRedirectHandler, Request

from flask import g, jsonify, request
from werkzeug.security import check_password_hash

import accounts
import activitylog
from accounts import AccountError
from flock import WIB

VERSION = "v25.0"
TEMPLATE = "dathafa_kandang"
ACTIONS = {"report":"Laporan baru", "add":"Catatan baru", "edit":"Koreksi",
           "delete":"Pembatalan", "population":"Penambahan populasi"}
FIELDS = (("healthy","sehat masuk"), ("sick","sakit baru"), ("dead","mati"),
          ("dead_sick","dari kematian tersebut sebelumnya sakit"), ("recovered","sembuh"))
ACCEPTED = "Diterima Meta. Periksa WhatsApp penerima."
UNCERTAIN = "Hasil belum diketahui. Periksa WhatsApp sebelum mencoba lagi."


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def send(config, parts):
    body = {"messaging_product":"whatsapp", "to":config["to"], "type":"template",
            "template":{"name":TEMPLATE, "language":{"code":"id"},
                        "components":[{"type":"body", "parameters":[
                            {"type":"text","text":str(x)} for x in parts]}]}}
    req = Request(f"https://graph.facebook.com/{VERSION}/{config['sender']}/messages",
                  data=json.dumps(body).encode("utf8"),
                  headers={"Authorization":"Bearer "+config["token"], "Content-Type":"application/json"})
    try:
        with build_opener(NoRedirect()).open(req, timeout=4) as result:
            response = json.loads(result.read(32768))
            if response["messages"][0]["id"].startswith("wamid."):
                return "accepted", ACCEPTED
    except HTTPError as error:
        with error:
            try:
                code = json.loads(error.read(16384))["error"]["code"]
            except (ValueError, TypeError, KeyError, OSError):
                code = None
        if type(code) is not int:
            code = error.code
        advice = {
            190:"Periksa masa berlaku token Meta.", 401:"Periksa token Meta.",
            403:"Periksa izin API dan akses jaringan hosting.",
            10:"Periksa izin pengiriman pesan.", 200:"Periksa izin pengiriman pesan.",
            132001:"Periksa nama, bahasa dan persetujuan templat.",
            132000:"Templat perlu empat parameter pada isi pesan.",
            131030:"Tambahkan penerima ke daftar uji Meta.",
            131026:"Periksa nomor WhatsApp penerima.",
            429:"Tunggu sebelum mengirim ulang."
        }.get(code,"Periksa pengaturan pengirim dan templat di Meta.")
        return "failed", f"Permintaan ditolak ({code}). {advice}"
    except (OSError, ValueError, TypeError, KeyError, IndexError, AttributeError):
        pass
    return "unknown", UNCERTAIN


def parameters(action, row):
    amounts = row.get("counts")
    if amounts:
        detail = ", ".join(f"{label} {amounts[key]}" for key, label in FIELDS if amounts.get(key))
    elif action == "population":
        detail = f"sehat masuk {row['count']}"
    else:
        detail = {"healthy":"sehat 1","sick":"sakit 1","dead":"mati 1"}[row["status"]]
    day = "/".join(reversed(row["date"].split("-")))
    reference = f" #{row['id']}" if row.get("id") else ""
    return [row["coop"], day, ACTIONS[action]+reference, detail]


def load_config(path):
    try:
        config = json.loads(path.read_text("utf8"))
    except FileNotFoundError:
        return None
    if not (isinstance(config,dict) and
            all(isinstance(config.get(f),str) and re.fullmatch(pattern,config[f]) for f,pattern in (
                ("sender",r"[1-9][0-9]{4,24}"), ("to",r"628[0-9]{8,11}"),
                ("token",r"[a-zA-Z0-9._~+/=-]{20,4096}"), ("revision",r"[0-9a-f]{24}"))) and
            type(config.get("active")) is bool and type(config.get("tested")) is bool):
        raise ValueError("invalid configuration")
    return config


def save_config(path, config):

    with NamedTemporaryFile("w", encoding="utf8", dir=path.parent, delete=False) as out:
        temp = out.name
        try:
            json.dump(config, out)
            out.close()
            os.replace(temp, path)
        finally:
            out.close()
            if os.path.exists(temp):
                os.unlink(temp)


def setup(db):
    db.execute("""CREATE TABLE IF NOT EXISTS wa_alerts(
        id INTEGER PRIMARY KEY AUTOINCREMENT, revision TEXT NOT NULL, created INTEGER NOT NULL,
        parts TEXT NOT NULL, state TEXT NOT NULL, updated INTEGER NOT NULL, message TEXT NOT NULL)""")


@contextmanager
def store(path):
    with closing(sqlite3.connect(path,timeout=3)) as db, db:
        db.row_factory = sqlite3.Row
        setup(db)
        yield db


def enqueue(path, db, action, row):
    try:
        config = load_config(path)
        if not config or not config["active"]:
            return
        now = int(time.time())
        parts = parameters(action, dict(row))
        setup(db)
        db.execute("""DELETE FROM wa_alerts WHERE created<? OR
                     id <= (SELECT max(id) FROM wa_alerts)-199""", (now-30*86400,))
        event = db.execute("""INSERT INTO wa_alerts(revision,created,parts,state,updated,message)
                    VALUES(?,?,?,'pending',?,'Menunggu pengiriman.')""",
                    (config["revision"],now,json.dumps(parts),now)).lastrowid
        g.wa_event = event
    except (OSError, ValueError, TypeError, sqlite3.Error, KeyError):

        from flask import current_app
        current_app.logger.warning("Notifikasi WhatsApp belum dapat dijadwalkan.")


def dispatch(path, dbfile, event, manual=False):
    config = load_config(path)
    if not config or not config["active"]:
        return False
    now = int(time.time())
    with store(dbfile) as db:
        db.execute("BEGIN IMMEDIATE")
        item = db.execute("SELECT * FROM wa_alerts WHERE id=? AND revision=?",
                          (event,config["revision"])).fetchone()
        if not item or item["created"] < now-30*86400:
            return False
        if manual:
            if item["state"] == "accepted" or (item["state"] in ("sending","pending")
                                                and item["updated"] > now-60):
                return False
        elif item["state"] != "pending":
            return False
        db.execute("UPDATE wa_alerts SET state='sending',updated=?,message='Mengirim…' WHERE id=?",
                   (now,event))

    try:
        state, detail = send(config,json.loads(item["parts"]))
    except Exception:
        state, detail = "unknown", UNCERTAIN
    with store(dbfile) as db:
        db.execute("UPDATE wa_alerts SET state=?,updated=?,message=? WHERE id=? AND updated=?",
                   (state,int(time.time()),detail,event,now))
    return True


def view(config, dbfile):
    result = dict(configured=bool(config), active=False, tested=False, events=[])
    if not config:
        return result
    result.update(active=config["active"],tested=config["tested"],recipient="•••• "+config["to"][-4:])
    with store(dbfile) as db:
        now = int(time.time())
        for item in db.execute("""SELECT * FROM wa_alerts WHERE revision=? AND created>=?
                ORDER BY id DESC LIMIT 200""", (config["revision"],now-30*86400)):
            stale = item["state"] in ("pending","sending") and item["updated"] <= now-60
            result["events"].append(dict(id=item["id"], at=item["created"], parts=json.loads(item["parts"]),
                                         message=UNCERTAIN if stale else item["message"],
                                         retry=stale or item["state"] in ("failed","unknown")))
    return result


def install_whatsapp(app,folder):
    config_path = folder / "whatsapp.json"
    dbfile = app.config["FLOCK_DB"]
    app.config["FLOCK_NOTIFY"] = lambda db,action,row: enqueue(config_path,db,action,row)

    @app.after_request
    def deliver(response):
        event = g.pop("wa_event", None)
        if event and 200 <= response.status_code < 300:
            try:
                dispatch(config_path,dbfile,event)
            except Exception:

                app.logger.warning("Pengiriman notifikasi belum terkonfirmasi. Periksa dashboard.")
        return response

    @app.route("/api/admin/whatsapp", methods=["GET","POST"])
    def whatsapp_dashboard():
        if not g.user.get("is_primary"):
            raise AccountError("Hanya admin utama yang dapat mengatur WhatsApp.",403)
        try:
            return manage()
        except (OSError,sqlite3.Error,ValueError) as error:
            if isinstance(error,AccountError):
                raise
            raise AccountError("Periksa berkas pengaturan WhatsApp dan izin penyimpanan server.",503) from None

    def manage():
        if request.method != "POST":
            return jsonify(view(load_config(config_path),dbfile))
        body = request.get_json()
        op = body.get("action")
        labels = {"save":"Simpan pengaturan", "enable":"Aktifkan notifikasi", "pause":"Jeda notifikasi",
                  "test":"Minta pesan uji", "retry":"Kirim ulang notifikasi", "remove":"Hapus pengaturan"}
        if not isinstance(op,str) or op not in labels:
            raise AccountError("Pilih tindakan WhatsApp yang tersedia.")
        if op in ("save","remove"):
            accounts._limit(folder,"whatsapp-settings")
            password = accounts._password(body.get("password"))
            with accounts._db(folder) as db:
                hashed = db.execute("SELECT password_hash FROM accounts WHERE id=?",(g.user["id"],)).fetchone()
            if not hashed or not check_password_hash(hashed[0],password):
                raise AccountError("Kata sandi admin salah.",403)
        if op in ("test","retry"):
            accounts._limit(folder,"whatsapp-send")
        with accounts._db(folder,True) as db:
            accounts._require_primary(db)
            config = load_config(config_path)
            if op == "save":
                if body.get("consent") is not True:
                    raise AccountError("Pastikan penerima bersedia menerima pemberitahuan.")
                recipient = accounts.normalize_phone(body.get("to"))[1:]
                sender, token = body.get("sender"), body.get("token")
                if not isinstance(sender,str) or not re.fullmatch(r"[1-9][0-9]{4,24}",sender):
                    raise AccountError("Masukkan Phone Number ID dari Meta.")
                if not isinstance(token,str) or not re.fullmatch(r"[a-zA-Z0-9._~+/=-]{20,4096}",token):
                    raise AccountError("Periksa token akses WhatsApp dari Meta.")

                revision = (config["revision"] if config and config["to"]==recipient
                            else secrets.token_hex(12))
                config = dict(token=token,sender=sender,to=recipient,revision=revision,active=False,tested=False)
                save_config(config_path,config)
            elif not config:
                raise AccountError("Atur WhatsApp terlebih dahulu.")
            elif op == "remove":
                config_path.unlink()
                config = None
            elif op in ("enable","pause"):
                if op == "enable" and (not config["tested"] or body.get("received") is not True):
                    raise AccountError("Pastikan pesan uji lebih dahulu diterima di WhatsApp.")
                config["active"] = op=="enable"
                save_config(config_path,config)
            elif op == "retry" and (type(body.get("id")) is not int or not 0 < body["id"] < 2**63):
                raise AccountError("Pilih pesan yang ingin dikirim ulang.")
            activitylog.record(db,"activity",labels[op]+" WhatsApp",actor=g.user["username"])
        feedback = ""
        if op == "test":
            today = datetime.now(WIB).strftime("%d/%m/%Y")
            state,feedback = send(config,["UJI",today,"Uji koneksi","contoh 2 sakit dan 1 mati"])
            if state == "accepted":
                with accounts._db(folder,True) as db:
                    current = load_config(config_path)
                    if not current or current != config:
                        raise AccountError("Pengaturan telah berubah. Periksa kembali nomor penerima.",409)
                    config["tested"] = True
                    save_config(config_path,config)
        if op == "retry" and not dispatch(config_path,dbfile,body["id"],manual=True):
            raise AccountError("Pesan sudah diproses atau notifikasi belum aktif.",409)
        return jsonify(**view(config,dbfile),feedback=feedback)

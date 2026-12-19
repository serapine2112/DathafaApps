import os
import re
import sqlite3
from contextlib import contextmanager
from datetime import date, datetime, timedelta, timezone
from io import BytesIO
from pathlib import Path

from flask import Blueprint, current_app, g, jsonify, request, send_file

from excelreport import make_xls

flock = Blueprint("flock", __name__, url_prefix="/api")
WIB = timezone(timedelta(hours=7))
DATA = Path(os.environ.get("LOCALAPPDATA") or Path.home()) / "DathafaApps"
STATES = ("healthy", "sick", "dead")
MOVEMENTS = (*STATES, "recovered", "dead_sick")
MAX_COUNT = 1_000_000
ATTRIBUTION = {"reporter": "TEXT", "reporter_id": "INTEGER",
               "corrected_by": "TEXT", "corrected_by_id": "INTEGER"}


def today():
    return datetime.now(WIB).date().isoformat()


def actor():
    user = g.get("user")
    if user is None:
        return "Desktop lokal", None
    return user["name"], user["id"]


def ensure_attribution(db):
    def columns():
        return {row["name"] for row in db.execute("PRAGMA table_info(records)")}

    if ATTRIBUTION.keys() <= columns():
        return

    db.execute("BEGIN IMMEDIATE")
    present = columns()
    for name, kind in ATTRIBUTION.items():
        if name not in present:
            db.execute(f"ALTER TABLE records ADD COLUMN {name} {kind}")
    db.commit()


@contextmanager
def database(write=False):
    path = Path(current_app.config.get("FLOCK_DB") or DATA / "kandang.sqlite3")
    path.parent.mkdir(exist_ok=True, parents=True)
    db = sqlite3.connect(path, timeout=10)
    db.row_factory = sqlite3.Row
    try:

        db.execute("PRAGMA foreign_keys=ON")
        db.executescript("""
            CREATE TABLE IF NOT EXISTS records (
                id INTEGER PRIMARY KEY,
                date TEXT NOT NULL,
                bird TEXT NOT NULL,
                coop TEXT NOT NULL,
                status TEXT NOT NULL CHECK (status IN ('healthy','sick','dead')),
                note TEXT NOT NULL DEFAULT '',
                case_id TEXT NOT NULL DEFAULT '',
                reporter TEXT,
                reporter_id INTEGER,
                corrected_by TEXT,
                corrected_by_id INTEGER
            );
            CREATE INDEX IF NOT EXISTS bird_timeline ON records(bird,date,id);
            CREATE INDEX IF NOT EXISTS by_date ON records(date,id);
            CREATE UNIQUE INDEX IF NOT EXISTS case_once ON records(case_id) WHERE case_id <> '';
            CREATE TABLE IF NOT EXISTS record_counts (
                record_id INTEGER PRIMARY KEY REFERENCES records(id) ON DELETE CASCADE,
                healthy INTEGER NOT NULL, sick INTEGER NOT NULL, dead INTEGER NOT NULL,
                recovered INTEGER NOT NULL, dead_sick INTEGER NOT NULL
            );
            CREATE TABLE IF NOT EXISTS record_sequence (
                singleton INTEGER PRIMARY KEY CHECK (singleton=1),
                highest_deleted INTEGER NOT NULL
            );
        """)
        ensure_attribution(db)
        db.execute("BEGIN IMMEDIATE" if write else "BEGIN")
        yield db
        db.commit()
    finally:
        db.close()


class InvalidRecord(ValueError):
    pass


@flock.errorhandler(InvalidRecord)
def invalid(error):
    return jsonify(error=str(error)), 400


@flock.errorhandler(sqlite3.Error)
@flock.errorhandler(OSError)
def storage_error(error):
    current_app.logger.error("Penyimpanan kandang gagal: %s", error)
    return jsonify(error="Penyimpanan lokal tidak dapat diakses. Periksa izin dan ruang disk, lalu coba lagi."), 503


@flock.after_request
def no_cache(response):
    response.headers["Cache-Control"] = "private, no-store"
    return response


def code(value, label, maximum=40):
    if not isinstance(value, str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_. /-]*", value.strip()):
        raise InvalidRecord(f"{label} wajib diisi dengan huruf atau angka. Tanda - _ . / dan spasi juga boleh.")
    result = " ".join(value.split()).upper()
    if len(result) > maximum:
        raise InvalidRecord(f"{label} maksimal {maximum} karakter.")
    return result


def check_date(value):
    try:
        if not isinstance(value, str) or date.fromisoformat(value).isoformat() != value:
            raise ValueError
    except ValueError:
        raise InvalidRecord("Tanggal tidak valid.") from None
    if not "1900-01-01" <= value <= today():
        raise InvalidRecord("Gunakan tanggal pengamatan hingga hari ini.")
    return value


def parse_counts(raw):
    if not isinstance(raw, dict) or raw.keys() - set(MOVEMENTS):
        raise InvalidRecord("Periksa jenis dan jumlah ayam yang dilaporkan.")
    values = {key: raw.get(key, 0) for key in MOVEMENTS}
    if any(type(n) is not int or not 0 <= n <= MAX_COUNT for n in values.values()):
        raise InvalidRecord("Isi jumlah dengan bilangan bulat dari 0 sampai 1.000.000 ekor.")
    if values["dead_sick"] > values["dead"]:
        raise InvalidRecord("Jumlah mati dari kelompok sakit tidak boleh melebihi seluruh kematian.")
    if not any(values.values()):
        raise InvalidRecord("Isi jumlah ayam minimal satu ekor.")
    return values


def parse(data):
    if not isinstance(data, dict):
        raise InvalidRecord("Isi data pengamatan.")
    note = data.get("note", "")
    if not isinstance(note, str) or len(note) > 600 or "\x00" in note:
        raise InvalidRecord("Catatan maksimal 600 karakter.")
    case = data.get("case_id", "")
    if not isinstance(case, str) or not re.fullmatch(r"(?:DA-[A-F0-9]{8})?", case):
        raise InvalidRecord("Kode kasus tidak valid.")
    entry = dict(date=check_date(data.get("date")), coop=code(data.get("coop"), "Nomor kandang", 24),
                 note=note.strip(), case_id=case)
    if "counts" in data:
        if "bird" in data or "status" in data:
            raise InvalidRecord("Gunakan satu laporan jumlah per kandang.")
        return dict(entry, counts=parse_counts(data["counts"]))
    if data.get("status") not in STATES:
        raise InvalidRecord("Isi jumlah ayam yang dilaporkan.")
    return dict(entry, bird=code(data.get("bird"), "Kode ayam"), status=data["status"])


def validate_timeline(db, bird):

    invalid = db.execute("""
        SELECT 1 FROM records d JOIN records r ON r.bird=d.bird
        WHERE d.bird=? AND d.status='dead' AND (r.date,r.id)>(d.date,d.id) LIMIT 1
    """, (bird,)).fetchone()
    if invalid:
        raise InvalidRecord("Ada catatan setelah kematian ayam ini. Cek kode ayam atau koreksi tanggal dan status di Riwayat.")


def highest_record_id(db):


    return db.execute("""
        SELECT MAX(COALESCE((SELECT MAX(id) FROM records), 0),
                   COALESCE((SELECT highest_deleted FROM record_sequence), 0))
    """).fetchone()[0]


LEDGER = """SELECT r.*,c.healthy,c.sick,c.dead,c.recovered,c.dead_sick
            FROM records r LEFT JOIN record_counts c ON c.record_id=r.id"""


def unpack(row):
    entry = dict(row)
    values = {key: entry.pop(key) for key in MOVEMENTS}
    if values["healthy"] is not None:

        del entry["bird"], entry["status"]
        entry["counts"] = values
    return entry


def get_record(db, record_id):
    if not 0 < record_id < 2**63:
        return None
    row = db.execute(LEDGER + " WHERE r.id=?", (record_id,)).fetchone()
    return unpack(row) if row else None


def matches_record(db, record_id, previous):
    if not isinstance(previous, dict) or not 0 < record_id < 2**63:
        return False
    current = get_record(db, record_id)
    return (current is not None and previous == current
            and all(type(previous[k]) is type(v) for k, v in current.items())
            and all(type(n) is int for n in previous.get("counts", {}).values()))


def notify(db, action, row):
    enqueue = current_app.config.get("FLOCK_NOTIFY")
    if enqueue:
        enqueue(db, action, row)


def stale_record():
    return jsonify(error="Catatan sudah berubah atau dihapus. Tutup formulir dan muat ulang rekap."), 409


@flock.post("/reports")
def submit_report():
    if not g.get("user"):
        return jsonify(error="Masuk untuk mengirim laporan."), 401
    body = request.get_json(silent=True)
    if not isinstance(body, dict) or set(body) - {"counts","bird","coop","date","status","note","case_id","photo"}:
        raise InvalidRecord("Kirim pengamatan baru tanpa mengubah data sebelumnya.")
    data = parse(body)
    if not data["case_id"] or data["date"] != today():
        raise InvalidRecord("Laporan baru perlu kode kasus dan tanggal hari ini (WIB).")
    return write_record(data, photo=body.get("photo"), action="report")


@flock.post("/records")
@flock.put("/records/<int:record_id>")
def record(record_id=None):
    user = g.get("user")
    if user is not None and user.get("role") != "admin":
        return jsonify(error="Hanya admin yang dapat mengedit rekap. Kirim laporan lewat Skrining."), 403
    body = request.get_json(silent=True)
    return write_record(parse(body), record_id, previous=body.get("previous"))


@flock.delete("/records/<int:record_id>")
def delete_record(record_id):
    if not g.get("user"):
        return jsonify(error="Masuk untuk menghapus catatan."), 401
    if g.user.get("role") != "admin":
        return jsonify(error="Hanya admin yang dapat menghapus catatan."), 403
    body = request.get_json(silent=True)
    previous = body.get("previous") if isinstance(body, dict) else None
    with database(write=True) as db:
        if not matches_record(db, record_id, previous):
            return stale_record()
        db.execute("""
            INSERT INTO record_sequence(singleton,highest_deleted) VALUES(1,?)
            ON CONFLICT(singleton) DO UPDATE SET highest_deleted=MAX(highest_deleted,excluded.highest_deleted)
        """, (record_id,))
        db.execute("DELETE FROM records WHERE id=?", (record_id,))
        validate_groups(db, previous)
        notify(db, "delete", previous)
    return jsonify(ok=True, id=record_id)


def write_record(data, record_id=None, photo=None, previous=None, action="add"):
    attached = False
    data["actor"], data["actor_id"] = actor()
    values = data.get("counts")
    if values:

        data.update(bird="", status="healthy")
    old = None
    with database(write=True) as db:
        if record_id is None:
            if data["case_id"]:
                stored = db.execute("SELECT id FROM records WHERE case_id=?", (data["case_id"],)).fetchone()
                if stored:
                    return jsonify(error="Kasus ini sudah disimpan. Lihat riwayat untuk mengoreksi."), 409
            row_id = db.execute("""
                INSERT INTO records(id,date,bird,coop,status,note,case_id,reporter,reporter_id)
                VALUES(:id,:date,:bird,:coop,:status,:note,:case_id,:actor,:actor_id)
            """, dict(data, id=highest_record_id(db)+1)).lastrowid
        else:
            if current_app.config.get("FLOCK_REQUIRE_PREVIOUS") and not matches_record(db, record_id, previous):
                return stale_record()
            old = get_record(db, record_id)
            if not old:
                return jsonify(error="Catatan tidak ditemukan."), 404
            if ("counts" in old) != bool(values):
                raise InvalidRecord("Jenis catatan tidak dapat diubah.")
            changed = db.execute("""
                UPDATE records SET date=:date,bird=:bird,coop=:coop,status=:status,note=:note,
                                   corrected_by=:actor,corrected_by_id=:actor_id
                WHERE id=:id
            """, dict(data, id=record_id)).rowcount
            if not changed:
                return jsonify(error="Catatan tidak ditemukan."), 404
            row_id = record_id
        if values:
            db.execute("""INSERT OR REPLACE INTO record_counts(record_id,healthy,sick,dead,recovered,dead_sick)
                          VALUES(:id,:healthy,:sick,:dead,:recovered,:dead_sick)""", dict(values, id=row_id))
        else:
            validate_timeline(db, data["bird"])
        validate_groups(db, old)
        if photo is not None:
            from proofs import save_proof
            try:
                attached = save_proof(db, row_id, photo)
            except ValueError as exc:
                raise InvalidRecord(str(exc)) from None
        notify(db, "edit" if old else action, get_record(db, row_id))
    result = {"id": row_id}
    if action == "population":
        result["count"] = values["healthy"]
    if photo is not None:
        result["photo_saved"] = attached
    return jsonify(result), 201 if record_id is None else 200


@flock.post("/population")
def register_population():
    if g.get("user") is not None and g.user.get("role") != "admin":
        return jsonify(error="Hanya admin yang dapat mendaftarkan kelompok."), 403
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        raise InvalidRecord("Isi data populasi.")
    coop = code(data.get("coop"), "Nomor kandang", 24)
    day = check_date(data.get("date"))
    count = data.get("count")
    if "prefix" not in data:
        if set(data) - {"date", "coop", "count"}:
            raise InvalidRecord("Periksa data populasi.")
        return write_record(parse(dict(date=day, coop=coop, counts={"healthy": count},
                                       note="Pendaftaran kelompok")), action="population")
    if type(count) is not int or not 1 <= count <= 10000:
        raise InvalidRecord("Jumlah ayam harus 1 sampai 10.000 ekor per pendaftaran.")
    prefix = code(data.get("prefix"), "Awalan kode", 30)
    birds = [f"{prefix}-{i:04d}" for i in range(1, count + 1)]
    with database(write=True) as db:
        if db.execute("SELECT 1 FROM records WHERE bird=?", (birds[0],)).fetchone():
            raise InvalidRecord("Awalan sudah digunakan. Pilih awalan baru untuk kelompok yang berbeda.")
        db.execute("CREATE TEMP TABLE batch(bird TEXT PRIMARY KEY)")
        db.executemany("INSERT INTO batch VALUES(?)", ((bird,) for bird in birds))
        if db.execute("SELECT 1 FROM batch JOIN records USING(bird) LIMIT 1").fetchone():
            raise InvalidRecord("Sebagian kode sudah terdaftar. Gunakan awalan lain.")
        first_id = highest_record_id(db) + 1
        db.execute("""
            INSERT INTO records(id,date,bird,coop,status,note,reporter,reporter_id)
            SELECT ?+rowid,?,bird,?,'healthy','Pendaftaran kelompok',?,? FROM batch
        """, (first_id - 1, day, coop, *actor()))
        validate_groups(db)
        notify(db, "population", dict(id=first_id, date=day, coop=coop, counts=parse_counts({"healthy":count})))
    return jsonify(count=count, first=birds[0], last=birds[-1]), 201


def counts():
    return dict(healthy=0, sick=0, dead=0, total=0, ever_sick=0)


def movements(db, end, start=None, coop="", old=None):
    groups, latest = {}, {}
    known, legacy_sick, local_sick, active = set(), set(), set(), set()
    history = []


    former = old and (old.get("counts", {}).get("healthy") or old.get("status") == "healthy")
    for raw in db.execute(LEDGER + " WHERE r.date<=? ORDER BY r.date,r.id", (end,)):
        row = unpack(raw)
        location = row["coop"]
        if location not in groups:
            groups[location] = dict(counts(), coop=location)
        pool = groups[location]
        this_month = start and row["date"] >= start
        if this_month:
            active.add(location)
            if not coop or coop == location:
                history.append(row)
        qty = row.get("counts")
        if not qty:

            prior = latest.get(row["bird"])
            if prior:
                source, status = prior
                groups[source][status] -= 1
                if groups[source][status] < 0:
                    raise InvalidRecord(f"Catatan lama berbenturan dengan jumlah ayam di kandang {source}.")
            latest[row["bird"]] = location, row["status"]
            if row["status"] == "healthy":
                known.add(location)
            if row["status"] != "dead" or this_month:
                pool[row["status"]] += 1
            if this_month and row["status"] == "sick":
                pair = location, row["bird"]
                if pair not in local_sick:
                    local_sick.add(pair)
                    pool["ever_sick"] += 1
                if not coop or coop == location:
                    legacy_sick.add(row["bird"])
            continue

        if qty["healthy"]:
            known.add(location)
        before = pool["healthy"] + qty["healthy"]
        draw = qty["sick"] + qty["dead"] - qty["dead_sick"]
        out = qty["recovered"] + qty["dead_sick"]
        label = f"Kandang {location} pada {row['date']}"
        if out > pool["sick"]:
            raise InvalidRecord(f"{label} hanya punya {pool['sick']} ekor sakit sebelum laporan ini. "
                                "Periksa jumlah sembuh dan mati dari kelompok sakit.")
        removed = (former and location == old["coop"] and
                   (row["date"], row["id"]) > (old["date"], old["id"]))
        if draw > before and (location in known or removed):
            raise InvalidRecord(f"{label} hanya punya {before} ekor sehat. Periksa jumlah sakit baru, "
                                "kematian dan populasi masuk.")

        pool["healthy"] = max(0, before - draw) + qty["recovered"]
        pool["sick"] += qty["sick"] - out
        if this_month:
            pool["dead"] += qty["dead"]
            pool["ever_sick"] += qty["sick"]

    if not start:
        return
    totals = counts()
    for key, pool in list(groups.items()):
        pool["total"] = sum(pool[k] for k in STATES)
        if (coop and coop != key) or (not pool["total"] and key not in active):
            del groups[key]
            continue
        for field in totals:
            totals[field] += pool[field]

    if not coop:
        totals["ever_sick"] -= len(local_sick) - len(legacy_sick)
    return groups, totals, history[::-1]


def validate_groups(db, old=None):
    if db.execute("SELECT 1 FROM record_counts LIMIT 1").fetchone():
        movements(db, "9999-12-31", old=old)


def monthly_data():
    current = today()
    month = request.args.get("month", current[:7])
    if not re.fullmatch(r"\d{4}-(0[1-9]|1[0-2])", month) or not "1900-01" <= month <= current[:7]:
        raise InvalidRecord("Pilih bulan yang valid hingga bulan berjalan.")
    coop = request.args.get("coop", "")
    if coop:
        coop = code(coop, "Nomor kandang", 24)
    start, end = month + "-01", min(current, month + "-31")
    with database() as db:
        coops = [row[0] for row in db.execute("SELECT DISTINCT coop FROM records ORDER BY length(coop),coop")]
        if db.execute("SELECT 1 FROM record_counts c JOIN records r ON r.id=c.record_id "
                      "WHERE r.date<=? LIMIT 1", (end,)).fetchone():
            groups, totals, history = movements(db, end, start, coop)
            return dict(month=month, today=current, coop=coop, coops=coops, totals=totals,
                        by_coop=[groups[key] for key in coops if key in groups],
                        history=history, birds=history, grouped=True)

        birds = [dict(row) for row in db.execute("""
            WITH ranked AS (
                SELECT *,row_number() OVER (PARTITION BY bird ORDER BY date DESC,id DESC) AS rn
                FROM records WHERE date<=?
            )
            SELECT id,date,bird,coop,status,note,case_id,reporter,reporter_id,corrected_by,corrected_by_id FROM ranked
            WHERE rn=1 AND (status<>'dead' OR date>=?) AND (?='' OR coop=?)
            ORDER BY date DESC,id DESC
        """, (end, start, coop, coop))]
        history = [dict(row) for row in db.execute("""
            SELECT * FROM records WHERE date BETWEEN ? AND ? AND (?='' OR coop=?)
            ORDER BY date DESC,id DESC
        """, (start, end, coop, coop))]
    totals = counts()
    groups = {}
    seen_sick, seen_local = set(), set()
    for row in birds:
        row["carried"] = row["date"] < start
        group = groups.setdefault(row["coop"], dict(counts(), coop=row["coop"]))
        for target in (group, totals):
            target[row["status"]] += 1
            target["total"] += 1
    for row in history:
        group = groups.setdefault(row["coop"], dict(counts(), coop=row["coop"]))
        if row["status"] == "sick":
            seen_sick.add(row["bird"])
            pair = row["coop"], row["bird"]
            if pair not in seen_local:
                seen_local.add(pair)
                group["ever_sick"] += 1
    totals["ever_sick"] = len(seen_sick)
    return dict(month=month, today=current, coop=coop, coops=coops, totals=totals, birds=birds,
                by_coop=[groups[key] for key in coops if key in groups], history=history)


@flock.get("/monthly")
def summary():
    data = monthly_data()
    if g.get("user"):
        from proofs import proof_usage, visible_proofs, drive_active
        data["drive_active"] = drive_active()
        with database() as db:
            ids = {r["id"] for key in ("history", "birds") for r in data[key]}
            data["photos"] = visible_proofs(db, g.user, list(ids))
            if g.user.get("role") == "admin":
                data["photo_usage"] = proof_usage(db)
    return jsonify(data)


@flock.get("/monthly.xls")
def download_xls():
    data = monthly_data()
    suffix = "-" + re.sub(r"[^A-Z0-9_-]", "_", data["coop"]) if data["coop"] else ""
    return send_file(BytesIO(make_xls(data)), mimetype="application/vnd.ms-excel",
                     as_attachment=True, download_name=f"DathafaApps-{data['month']}{suffix}.xls")

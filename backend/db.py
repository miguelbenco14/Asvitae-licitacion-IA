import hashlib
import json
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path

from backend import alerts, search
from backend.lighting import normalize
from collectors.placsp import utc_string


ROOT = Path(__file__).resolve().parents[1]
DEFAULT_DB = ROOT / "data" / "asvitae.sqlite3"
SOURCE = "PLACSP-643"
OPEN_STATES = ("PUB",)
ACTIVE = """NOT EXISTS (
    SELECT 1 FROM tender_withdrawal w WHERE w.entry_id=tender.entry_id AND w.updated>=tender.updated
)"""


def now():
    return utc_string(datetime.now(timezone.utc))


@contextmanager
def connect(path):
    database = sqlite3.connect(path, timeout=10)
    database.row_factory = sqlite3.Row
    try:
        database.execute("PRAGMA foreign_keys = ON")
        with database:
            yield database
    finally:
        database.close()


def initialize(path):
    path.parent.mkdir(parents=True, exist_ok=True)
    with connect(path) as database:
        database.execute("PRAGMA journal_mode = WAL")
        database.execute("BEGIN IMMEDIATE")
        installed = database.execute("PRAGMA user_version").fetchone()[0]
        for file in sorted((ROOT / "backend/migrations").glob("*.sql")):
            version = int(file.name.split("_", 1)[0])
            if version > installed:
                statement = ""
                for line in file.read_text(encoding="utf-8").splitlines(keepends=True):
                    statement += line
                    if sqlite3.complete_statement(statement):
                        database.execute(statement)
                        statement = ""
                if statement.strip():
                    raise ValueError(f"Migración incompleta: {file.name}")
                database.execute(f"PRAGMA user_version = {version}")


def cents(amount):
    if amount is None or amount["currency"] != "EUR":
        return None
    decimal = Decimal(amount["value"]) * 100
    return int(decimal) if decimal == decimal.to_integral_value() else None


def store(database, rows, page_url, retrieved):
    monitors = alerts.enabled(database)
    if monitors:
        search.register(database)
    for row in rows:
        older = database.execute(f"""
            SELECT id, updated, payload, {ACTIVE} AS active FROM tender WHERE source=? AND entry_id=?
        """, (SOURCE, row["entry_id"])).fetchone() if monitors else None
        kinds, previous_matches = set(), set()
        if monitors and (older is None or row["updated"] > older["updated"]):
            kinds = alerts.events(json.loads(older["payload"]) if older else None, row)
            if older and older["active"]:
                previous_matches = alerts.matched(database, monitors, older["id"], kinds,
                                                  retrieved, ACTIVE, OPEN_STATES[0])
        payload = json.dumps(row, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
        digest = hashlib.sha256(payload.encode()).hexdigest()
        search_text = " ".join(normalize(row[key]) for key in
                               ("title", "description", "buyer", "file_number", "region_name", "location"))
        database.execute("""
            INSERT INTO tender (source, entry_id, updated, status, deadline_at, net_eur_cents,
                                lighting, has_winner, search_text, payload)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT (source, entry_id) DO UPDATE SET
                updated=excluded.updated, status=excluded.status, deadline_at=excluded.deadline_at,
                net_eur_cents=excluded.net_eur_cents, lighting=excluded.lighting,
                has_winner=excluded.has_winner, search_text=excluded.search_text, payload=excluded.payload
            WHERE excluded.updated > tender.updated
        """, (SOURCE, row["entry_id"], row["updated"], row["status"], row["deadline_at"],
              cents(row["net_budget"]), bool(row["lighting"]), any(a["winner"] for a in row["awards"]),
              search_text, payload))
        stored = database.execute(
            f"SELECT id, {ACTIVE} AS active FROM tender WHERE source=? AND entry_id=?", (SOURCE, row["entry_id"])
        ).fetchone()
        database.execute("""
            INSERT INTO tender_revision (tender_id, updated, hash, payload, source_url, retrieved)
            VALUES (?, ?, ?, ?, ?, ?)
            ON CONFLICT (tender_id, updated, hash) DO NOTHING
        """, (stored["id"], row["updated"], digest, payload, page_url, retrieved))
        if kinds and stored["active"]:
            matches = previous_matches | alerts.matched(database, monitors, stored["id"], kinds,
                                                       retrieved, ACTIVE, OPEN_STATES[0])
            alerts.record(database, matches, stored["id"], row["updated"], row["title"], retrieved)


def store_withdrawals(database, withdrawals, page_url, retrieved):
    if not withdrawals:
        return
    monitors = alerts.enabled(database)
    if monitors:
        search.register(database)
    for entry_id, updated in withdrawals:
        current = database.execute(f"""
            SELECT id, json_extract(payload, '$.title') AS title FROM tender
            WHERE entry_id = ? AND updated <= ? AND {ACTIVE}
        """, (entry_id, updated)).fetchone() if monitors else None
        matches = alerts.matched(database, monitors, current["id"], {"withdrawn"}, retrieved,
                                 ACTIVE, OPEN_STATES[0]) if current else set()
        database.execute("""
            INSERT INTO tender_withdrawal (entry_id, updated, source_url, retrieved)
            VALUES (?, ?, ?, ?) ON CONFLICT (entry_id, updated) DO NOTHING
        """, (entry_id, updated, page_url, retrieved))
        if matches:
            alerts.record(database, matches, current["id"], updated, current["title"], retrieved)


def enrich(record, reference, weights=search.WEIGHTS):
    row = json.loads(record["payload"])
    row["id"] = record["id"]
    row["source"] = SOURCE
    if not record["active"]:
        row["status"] = "RETIRADA_FEED"
    row["in_time"] = (row["status"] in OPEN_STATES and row["deadline_at"] is not None
                      and row["deadline_at"] > reference)
    return search.display_fields(row, weights)


def listing(path, filters):
    reference = now()
    clauses, params = search.criteria(filters, reference, ACTIVE, OPEN_STATES[0])
    where = " WHERE " + " AND ".join(clauses) if clauses else ""
    page_size = 25
    with connect(path) as database:
        search.register(database)
        database.execute("BEGIN")
        total = database.execute("SELECT count(*) FROM tender" + where, params).fetchone()[0]
        rows = database.execute(
            f"SELECT id, payload, {ACTIVE} AS active FROM tender" + where
            + " ORDER BY updated DESC, id DESC LIMIT ? OFFSET ?",
            (*params, page_size, (filters["page"] - 1) * page_size),
        ).fetchall()
    return {"items": [enrich(row, reference, filters["weights"]) for row in rows], "total": total, "page_size": page_size}


def detail(path, record_id):
    with connect(path) as database:
        database.execute("BEGIN")
        record = database.execute(
            f"SELECT id, entry_id, payload, {ACTIVE} AS active FROM tender WHERE id=?", (record_id,)
        ).fetchone()
        if record is None:
            return None
        revisions = database.execute("""
            SELECT updated, payload, source_url, retrieved FROM tender_revision
            WHERE tender_id=? ORDER BY updated DESC, retrieved DESC, hash LIMIT 100
        """, (record_id,)).fetchall()
        withdrawals = database.execute("""
            SELECT updated, source_url, retrieved FROM tender_withdrawal
            WHERE entry_id=? ORDER BY updated DESC LIMIT 100
        """, (record["entry_id"],)).fetchall()
        total = database.execute("""
            SELECT (SELECT count(*) FROM tender_revision WHERE tender_id=?)
                 + (SELECT count(*) FROM tender_withdrawal WHERE entry_id=?)
        """, (record_id, record["entry_id"])).fetchone()[0]
    item = enrich(record, now())
    item["revisions"] = [{
        "updated": revision["updated"], "feed": revision["source_url"], "retrieved": revision["retrieved"],
        "snapshot": json.loads(revision["payload"])
    } for revision in revisions]
    item["revisions"].extend({
        "updated": row["updated"], "feed": row["source_url"], "retrieved": row["retrieved"],
        "snapshot": {"status": "RETIRADA_FEED"}
    } for row in withdrawals)
    item["revisions"] = sorted(item["revisions"], key=lambda row: row["updated"], reverse=True)[:100]
    item["revision_count"] = total
    return item


def overview(path):
    with connect(path) as database:
        database.execute("BEGIN")
        row = database.execute(f"""
            SELECT count(*) AS total,
                   count(CASE WHEN lighting=1 THEN 1 END) AS lighting,
                   count(CASE WHEN lighting=1 AND status=? AND deadline_at>? AND {ACTIVE} THEN 1 END) AS open_lighting,
                   count(CASE WHEN lighting=1 AND has_winner=1 AND {ACTIVE} THEN 1 END) AS awarded_lighting,
                   min(updated) AS oldest, max(updated) AS newest
            FROM tender
        """, (OPEN_STATES[0], now())).fetchone()
        latest = database.execute("SELECT * FROM import_run ORDER BY id DESC LIMIT 1").fetchone()
    return {**dict(row), "last_import": dict(latest) if latest else None}


def saved_searches(path):
    with connect(path) as database:
        rows = database.execute("SELECT id, name, query, alert_kinds FROM saved_search ORDER BY name").fetchall()
    return [{**dict(row), "alert_kinds": json.loads(row["alert_kinds"])} for row in rows]


def save_search(path, payload, search_id=None):
    fields = (*alerts.validate(payload), now())
    with connect(path) as database:
        database.execute("BEGIN IMMEDIATE")
        try:
            if search_id is None:
                total = database.execute("SELECT count(*) FROM saved_search").fetchone()[0]
                if total >= 50:
                    raise ValueError("Se pueden guardar hasta 50 búsquedas")
                search_id = database.execute(
                    "INSERT INTO saved_search (name, query, alert_kinds, updated) VALUES (?, ?, ?, ?)", fields
                ).lastrowid
            elif not database.execute(
                "UPDATE saved_search SET name=?, query=?, alert_kinds=?, updated=? WHERE id=?", (*fields, search_id)
            ).rowcount:
                return None
        except sqlite3.IntegrityError as error:
            if error.sqlite_errorname != "SQLITE_CONSTRAINT_UNIQUE":
                raise
            raise ValueError("Ya existe una búsqueda con ese nombre") from error
    return search_id


def delete_search(path, search_id):
    with connect(path) as database:
        return database.execute("DELETE FROM saved_search WHERE id=?", (search_id,)).rowcount == 1


def notifications(path, unread_only):
    restriction = " WHERE a.read_at IS NULL" if unread_only else ""
    with connect(path) as database:
        database.execute("BEGIN")
        count = database.execute("SELECT count(*) FROM search_alert WHERE read_at IS NULL").fetchone()[0]
        rows = database.execute("""
            SELECT a.id, a.tender_id, a.title, a.kind, a.created, a.read_at, s.name
            FROM search_alert a JOIN saved_search s ON s.id = a.search_id
        """ + restriction + " ORDER BY a.created DESC, a.id DESC LIMIT 100").fetchall()
    return {"items": [dict(row) for row in rows], "unread": count}


def read_alert(path, alert_id):
    with connect(path) as database:
        return database.execute(
            "UPDATE search_alert SET read_at=coalesce(read_at, ?) WHERE id=?", (now(), alert_id)
        ).rowcount == 1

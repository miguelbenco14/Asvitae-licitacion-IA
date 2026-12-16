import hashlib
import json
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path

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
    for row in rows:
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
        tender_id = database.execute(
            "SELECT id FROM tender WHERE source=? AND entry_id=?", (SOURCE, row["entry_id"])
        ).fetchone()["id"]
        database.execute("""
            INSERT INTO tender_revision (tender_id, updated, hash, payload, source_url, retrieved)
            VALUES (?, ?, ?, ?, ?, ?)
            ON CONFLICT (tender_id, updated, hash) DO NOTHING
        """, (tender_id, row["updated"], digest, payload, page_url, retrieved))


def enrich(record, reference):
    row = json.loads(record["payload"])
    row["id"] = record["id"]
    row["source"] = SOURCE
    if not record["active"]:
        row["status"] = "RETIRADA_FEED"
    row["in_time"] = (row["status"] in OPEN_STATES and row["deadline_at"] is not None
                      and row["deadline_at"] > reference)
    return row


def listing(path, filters):
    reference = now()
    clauses, params = [], []
    if filters["lighting"]:
        clauses.append("lighting = 1")
    if filters["awarded"]:
        clauses.append("has_winner = 1")
        clauses.append(ACTIVE)
    if filters["open"]:
        clauses.append("status = ? AND deadline_at > ?")
        clauses.append(ACTIVE)
        params.extend((OPEN_STATES[0], reference))
    for word in normalize(filters["q"]).split():
        clauses.append("instr(search_text, ?) > 0")
        params.append(word)
    for column in ("buyer", "location", "region_name", "nuts"):
        if filters[column]:
            clauses.append("instr(fold(json_extract(payload, ?)), ?) > 0")
            params.extend((f"$.{column}", normalize(filters[column])))
    for column in ("contract_type", "procedure"):
        if filters[column]:
            clauses.append("json_extract(payload, ?) = ?")
            params.extend((f"$.{column}", filters[column]))
    if filters["status"]:
        clauses.append("status = ?")
        params.append(filters["status"])
    if filters["cpv"]:
        clauses.append("EXISTS (SELECT 1 FROM json_each(tender.payload, '$.cpvs') WHERE value LIKE ?)")
        params.append(filters["cpv"] + "%")
    for key, op in (("min", ">="), ("max", "<=")):
        if filters[key] is not None:
            clauses.append(f"net_eur_cents {op} ?")
            params.append(filters[key])
    where = " WHERE " + " AND ".join(clauses) if clauses else ""
    page_size = 25
    with connect(path) as database:
        database.create_function("fold", 1, normalize, deterministic=True)
        database.execute("BEGIN")
        total = database.execute("SELECT count(*) FROM tender" + where, params).fetchone()[0]
        rows = database.execute(
            f"SELECT id, payload, {ACTIVE} AS active FROM tender" + where
            + " ORDER BY updated DESC, id DESC LIMIT ? OFFSET ?",
            (*params, page_size, (filters["page"] - 1) * page_size),
        ).fetchall()
    return {"items": [enrich(row, reference) for row in rows], "total": total, "page_size": page_size}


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

import re
from datetime import datetime
from urllib.parse import parse_qs
from zoneinfo import ZoneInfo

from backend import db
from backend.lighting import normalize
from backend.search import valid_date


STATES = {
    "new": "Nueva oportunidad",
    "review": "Pendiente de revisión",
    "contact_pending": "Pendiente de contacto",
    "contacted": "Contactada",
    "offered": "Oferta enviada",
    "negotiation": "En negociación",
    "won": "Ganada",
    "lost": "Perdida",
    "discarded": "Descartada",
}
KINDS = {"supply": "Posible suministro", "bid": "Participación directa"}
FINAL_STATES = ("won", "lost", "discarded")
OPPORTUNITIES = """
    SELECT c.*, json_extract(t.payload, '$.title') AS title,
           json_extract(t.payload, '$.file_number') AS file_number,
           (SELECT count(*) FROM commercial_task k WHERE k.opportunity_id=c.id AND k.completed IS NULL) AS pending
    FROM commercial_opportunity c JOIN tender t ON c.tender_id=t.id
"""


def fields(payload, keys):
    if not isinstance(payload, dict) or set(payload) != set(keys):
        raise ValueError("Los campos de la solicitud no son válidos")


def clean(value, size, minimum=0):
    if not isinstance(value, str) or not minimum <= len(value.strip()) <= size:
        raise ValueError(f"El texto debe tener entre {minimum} y {size} caracteres")
    return value.strip()


def day_or_none(value):
    if value in ("", None):
        return None
    if not valid_date(value):
        raise ValueError("La fecha debe tener el formato AAAA-MM-DD")
    return value


def create(path, payload):
    fields(payload, ("tender_id", "kind", "company"))
    tender_id = payload["tender_id"]
    kind = clean(payload["kind"], 10, 1)
    if type(tender_id) is not int or not 1 <= tender_id <= 10**18 - 1 or kind not in KINDS:
        raise ValueError("El expediente o el tipo de oportunidad no es válido")
    company_key = normalize(clean(payload["company"], 500))
    with db.connect(path) as database:
        database.execute("BEGIN IMMEDIATE")
        tender = database.execute(
            f"SELECT id, payload, {db.ACTIVE} AS active FROM tender WHERE id=?", (tender_id,)
        ).fetchone()
        if tender is None:
            return None
        company = None
        if kind == "supply":
            item = db.enrich(tender, db.now())
            company = next((award["winner"] for award in item["awards"]
                            if normalize((award["winner"] or "").strip()) == company_key), None) if company_key else None
            if not company:
                raise ValueError("Selecciona un adjudicatario publicado en el expediente")
            company = company.strip()
        elif company_key:
            raise ValueError("Una oportunidad de participación directa se vincula al expediente")
        moment = db.now()
        result = database.execute("""
            INSERT INTO commercial_opportunity (tender_id, kind, company_key, company, state, created, updated)
            VALUES (?, ?, ?, ?, 'new', ?, ?) ON CONFLICT (tender_id, kind, company_key) DO NOTHING
            RETURNING id
        """, (tender_id, kind, company_key, company, moment, moment)).fetchone()
        if result:
            database.execute("""
                INSERT INTO commercial_activity (opportunity_id, created, kind, value) VALUES (?, ?, 'state', 'new')
            """, (result["id"], moment))
            return result["id"], True
        existing = database.execute("""
            SELECT id FROM commercial_opportunity WHERE tender_id=? AND kind=? AND company_key=?
        """, (tender_id, kind, company_key)).fetchone()
        return existing["id"], False


def detail(path, record_id):
    with db.connect(path) as database:
        database.execute("BEGIN")
        row = database.execute(OPPORTUNITIES + " WHERE c.id=?", (record_id,)).fetchone()
        if row is None:
            return None
        tasks = database.execute("""
            SELECT id, title, owner, due, completed FROM commercial_task WHERE opportunity_id=?
            ORDER BY completed IS NOT NULL, due IS NULL, due, id DESC
        """, (record_id,)).fetchall()
        activities = database.execute("""
            SELECT created, kind, value FROM commercial_activity WHERE opportunity_id=? ORDER BY id DESC
        """, (record_id,)).fetchall()
    return {**dict(row), "tasks": [dict(task) for task in tasks], "activity": [dict(item) for item in activities]}


def update(path, record_id, payload):
    fields(payload, ("state", "owner", "follow_up", "note"))
    state = clean(payload["state"], 20, 1)
    if state not in STATES:
        raise ValueError("El estado comercial no es válido")
    owner = clean(payload["owner"], 120)
    follow_up = day_or_none(payload["follow_up"])
    note = clean(payload["note"], 2500)
    moment = db.now()
    with db.connect(path) as database:
        database.execute("BEGIN IMMEDIATE")
        row = database.execute("SELECT state FROM commercial_opportunity WHERE id=?", (record_id,)).fetchone()
        if row is None:
            return False
        database.execute("""
            UPDATE commercial_opportunity SET state=?, owner=?, follow_up=?, updated=? WHERE id=?
        """, (state, owner, follow_up, moment, record_id))
        if row["state"] != state:
            database.execute("""
                INSERT INTO commercial_activity (opportunity_id, created, kind, value) VALUES (?, ?, 'state', ?)
            """, (record_id, moment, state))
        if note:
            database.execute("""
                INSERT INTO commercial_activity (opportunity_id, created, kind, value) VALUES (?, ?, 'note', ?)
            """, (record_id, moment, note))
    return True


def add_task(path, record_id, payload):
    fields(payload, ("title", "owner", "due"))
    title = clean(payload["title"], 180, 1)
    owner = clean(payload["owner"], 120)
    due = day_or_none(payload["due"])
    with db.connect(path) as database:
        result = database.execute("""
            INSERT INTO commercial_task (opportunity_id, title, owner, due, created)
            SELECT id, ?, ?, ?, ? FROM commercial_opportunity WHERE id=? RETURNING id
        """, (title, owner, due, db.now(), record_id)).fetchone()
    return result["id"] if result else None


def set_task(path, record_id, task_id, payload):
    fields(payload, ("complete",))
    if type(payload["complete"]) is not bool:
        raise ValueError("El estado de la tarea no es válido")
    with db.connect(path) as database:
        return database.execute("""
            UPDATE commercial_task
            SET completed=CASE WHEN ? THEN coalesce(completed, ?) ELSE NULL END WHERE id=? AND opportunity_id=?
        """, (payload["complete"], db.now(), task_id, record_id)).rowcount == 1


def listing(path, query):
    params = parse_qs(query, keep_blank_values=True, max_num_fields=4)
    if params.keys() - {"kind", "state", "page", "q"} or any(len(values) != 1 for values in params.values()):
        raise ValueError("Filtro de seguimiento desconocido")
    kind, state, page, term = (params.get(key, [default])[0] for key, default in
                               (("kind", ""), ("state", ""), ("page", "1"), ("q", "")))
    if ((kind and kind not in KINDS) or (state and state not in STATES)
            or not re.fullmatch(r"[1-9][0-9]{0,5}", page) or len(term) > 160):
        raise ValueError("Filtro de seguimiento no válido")
    where = """
        WHERE (?='' OR c.kind=?) AND (?='' OR c.state=?)
        AND instr(fold(coalesce(c.company, '') || ' ' || c.owner || ' ' ||
                  coalesce(json_extract(t.payload, '$.title'), '') || ' ' ||
                  coalesce(json_extract(t.payload, '$.file_number'), '')), ?) > 0
    """
    criteria = (kind, kind, state, state, normalize(term).strip())
    with db.connect(path) as database:
        database.execute("BEGIN")
        database.create_function("fold", 1, normalize, deterministic=True)
        count = database.execute("SELECT count(*) FROM (" + OPPORTUNITIES + where + ")", criteria).fetchone()[0]
        rows = database.execute(OPPORTUNITIES + where + """
            ORDER BY c.state IN (?, ?, ?), c.follow_up IS NULL, c.follow_up, c.updated DESC, c.id DESC
            LIMIT 25 OFFSET ?
        """, (*criteria, *FINAL_STATES, (int(page) - 1) * 25)).fetchall()
        today = datetime.now(ZoneInfo("Europe/Madrid")).date().isoformat()
        summary = database.execute("""
            SELECT count(*) AS total,
                   count(CASE WHEN state NOT IN (?, ?, ?) THEN 1 END) AS active,
                   count(CASE WHEN follow_up <= ? AND state NOT IN (?, ?, ?) THEN 1 END) AS follow_up_due,
                   count(CASE WHEN state='won' THEN 1 END) AS won,
                   (SELECT count(*) FROM commercial_task k JOIN commercial_opportunity o ON o.id=k.opportunity_id
                    WHERE k.completed IS NULL AND o.state NOT IN (?, ?, ?)) AS pending_tasks
            FROM commercial_opportunity
        """, (*FINAL_STATES, today, *FINAL_STATES, *FINAL_STATES)).fetchone()
    return {"items": [dict(row) for row in rows], "total": count, "page_size": 25, "summary": dict(summary)}

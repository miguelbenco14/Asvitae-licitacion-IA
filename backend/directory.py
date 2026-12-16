from urllib.parse import parse_qs, urlencode

from backend import db, search
from backend.lighting import normalize


ORDER = {
    "contracts": "contracts DESC, name",
    "amount": "amount IS NULL, length(amount) DESC, amount DESC, contracts DESC, name",
    "recent": "latest DESC, contracts DESC, name",
    "name": "entity, name",
}


class CentsTotal:
    def __init__(self):
        self.total = None

    def step(self, value):
        if value is not None:
            self.total = (self.total or 0) + value

    def finalize(self):
        return str(self.total) if self.total is not None else None


def euro_cents(value, currency):
    return db.cents({"value": value, "currency": currency}) if value is not None else None


def page(path, kind, query):
    supplied = parse_qs(query, keep_blank_values=True, max_num_fields=40)
    options = supplied.pop("sort", ["contracts"])
    if len(options) != 1 or options[0] not in ORDER:
        raise ValueError("Orden desconocido")
    filters = search.parse_filters(urlencode(supplied, doseq=True))
    entity_filter, filters["q"] = normalize(filters["q"]), ""
    reference = db.now()
    clauses, params = search.criteria(filters, reference, db.ACTIVE, db.OPEN_STATES[0])
    where = " AND ".join([db.ACTIVE, *clauses])
    if kind == "companies":
        rows = f"""
            SELECT tender.id, trim(json_extract(a.value, '$.winner')) AS name,
                   json_extract(a.value, '$.lot') AS lot, json_extract(a.value, '$.date') AS event_date,
                   euro_cents(json_extract(a.value, '$.net_amount.value'),
                              json_extract(a.value, '$.net_amount.currency')) AS value,
                   json_extract(tender.payload, '$.nuts') AS nuts
            FROM tender JOIN json_each(tender.payload, '$.awards') a
            WHERE has_winner = 1 AND {where}
        """
    else:
        rows = f"""
            SELECT id, trim(json_extract(payload, '$.buyer')) AS name, NULL AS lot,
                   substr(updated, 1, 10) AS event_date, net_eur_cents AS value,
                   json_extract(payload, '$.nuts') AS nuts
            FROM tender WHERE {where}
        """
    grouped = f"""
        WITH raw AS ({rows}), unique_entries AS (
            SELECT fold(name) AS entity, min(name) AS name, id, lot, event_date, value, nuts
            FROM raw WHERE name <> '' AND instr(fold(name), ?) > 0
            GROUP BY fold(name), id, lot, event_date, value, nuts
        )
        SELECT entity, min(name) AS name, count(DISTINCT id) AS contracts, cents_total(value) AS amount,
               count(value) AS amount_count, max(event_date) AS latest, count(DISTINCT nuts) AS locations
        FROM unique_entries GROUP BY entity
    """
    page_size = 25
    with db.connect(path) as database:
        search.register(database)
        database.create_function("euro_cents", 2, euro_cents, deterministic=True)
        database.create_aggregate("cents_total", 1, CentsTotal)
        database.execute("BEGIN")
        query_params = (*params, entity_filter)
        total = database.execute(f"SELECT count(*) FROM ({grouped})", query_params).fetchone()[0]
        result = database.execute(
            grouped + " ORDER BY " + ORDER[options[0]] + " LIMIT ? OFFSET ?",
            (*query_params, page_size, (filters["page"] - 1) * page_size),
        ).fetchall()
    return {"items": [dict(row) for row in result], "total": total, "page_size": page_size}

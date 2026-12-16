import json

from backend import search


KINDS = {
    "new": "Nuevo en el radar",
    "deadline_extended": "Ampliación de plazo",
    "awarded": "Adjudicación publicada o actualizada",
    "status_changed": "Cambio de estado",
    "changed": "Modificación de datos",
    "withdrawn": "Retirada del canal",
}


def enabled(database):
    searches = []
    for row in database.execute("SELECT id, query, alert_kinds FROM saved_search WHERE alert_kinds <> '[]'"):
        searches.append((row["id"], search.parse_filters(row["query"]), set(json.loads(row["alert_kinds"]))))
    return searches


def validate(payload):
    if not isinstance(payload, dict) or set(payload) != {"name", "query", "alert_kinds"}:
        raise ValueError("Se esperaba un nombre, filtros y tipos de alerta")
    name, query, kinds = (payload[key] for key in ("name", "query", "alert_kinds"))
    if not isinstance(name, str) or not 1 <= len(name.strip()) <= 80:
        raise ValueError("El nombre debe tener entre 1 y 80 caracteres")
    if not isinstance(query, str) or len(query) > 4000:
        raise ValueError("Los filtros superan el tamaño admitido")
    if not isinstance(kinds, list) or not all(isinstance(kind, str) and kind in KINDS for kind in kinds):
        raise ValueError("El tipo de alerta no es válido")
    return name.strip(), search.canonical_query(query), json.dumps(sorted(set(kinds)))


def events(previous, current):
    if previous is None:
        return {"new", "awarded"} if any(a["winner"] for a in current["awards"]) else {"new"}
    kinds = set()
    if previous["status"] != current["status"]:
        kinds.add("status_changed")
    if previous["deadline_at"] and current["deadline_at"] and current["deadline_at"] > previous["deadline_at"]:
        kinds.add("deadline_extended")
    if current["awards"] != previous["awards"] and any(a["winner"] for a in current["awards"]):
        kinds.add("awarded")
    if any(current.get(key) != previous.get(key) for key in (
        "title", "description", "net_budget", "gross_budget", "estimated_value", "deadline_at", "deadline_date",
        "deadline_time", "documents", "notices", "lots", "procedure", "cpvs",
    )):
        kinds.add("changed")
    return kinds


def matched(database, monitors, tender_id, event_kinds, reference, active, status_open):
    matches = set()
    for search_id, filters, selected in monitors:
        kinds = selected & event_kinds
        if not kinds:
            continue
        clauses, params = search.criteria(filters, reference, active, status_open)
        if database.execute(
            "SELECT 1 FROM tender WHERE " + " AND ".join(["id = ?", *clauses]),
            (tender_id, *params),
        ).fetchone():
            matches.update((search_id, kind) for kind in kinds)
    return matches


def record(database, matches, tender_id, version, title, retrieved):
    database.executemany("""
        INSERT INTO search_alert (search_id, tender_id, version, kind, title, created)
        VALUES (?, ?, ?, ?, ?, ?) ON CONFLICT (search_id, tender_id, version, kind) DO NOTHING
    """, [(search_id, tender_id, version, kind, title, retrieved) for search_id, kind in sorted(matches)])

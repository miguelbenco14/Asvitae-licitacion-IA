import json
import re
from datetime import date
from decimal import Decimal
from functools import lru_cache
from urllib.parse import parse_qs, urlencode

from backend.geography import COMMUNITIES, PROVINCES, PROVINCE_BY_NUTS
from backend.lighting import FAMILIES, normalize, product_families, query_groups, relevance


TEXT_FILTERS = (
    "q", "buyer", "winner", "location", "contract_type", "procedure", "region_name", "nuts",
    "province", "community", "status", "cpv", "family", "opportunity",
)
DATE_FILTERS = ("published_from", "published_to", "deadline_from", "deadline_to")
BOOL_FILTERS = {"lighting": True, "open": False, "awarded": False, "synonyms": True}
WEIGHTS = {"title": 3, "description": 1, "cpv": 2}


def parse_filters(query):
    supplied = parse_qs(query, keep_blank_values=True, max_num_fields=40)
    if any(len(values) != 1 for values in supplied.values()):
        raise ValueError("Hay parámetros repetidos")
    values = {key: items[0].strip() for key, items in supplied.items()}
    if values.keys() - {*TEXT_FILTERS, *BOOL_FILTERS, *DATE_FILTERS, "page", "min", "max", "min_score",
                        *(f"weight_{key}" for key in WEIGHTS)}:
        raise ValueError("Filtro desconocido")
    if any(len(item) > 160 for item in values.values()):
        raise ValueError("Un filtro supera los 160 caracteres")
    result = {key: values.get(key, "") for key in TEXT_FILTERS}
    for key, default in BOOL_FILTERS.items():
        raw = values.get(key, str(int(default)))
        if raw not in ("0", "1"):
            raise ValueError("Se esperaba un filtro de tipo sí/no")
        result[key] = raw == "1"
    if result["cpv"] and not re.fullmatch(r"[0-9]{2,8}|[0-9]{8}-[0-9]", result["cpv"]):
        raise ValueError("Usa un código CPV o un prefijo de 2 a 8 cifras")
    result["cpv"] = result["cpv"].split("-")[0]
    for key, options in (("province", PROVINCES), ("community", COMMUNITIES), ("family", FAMILIES),
                         ("opportunity", {"bid", "supply"})):
        if result[key] and result[key] not in options:
            raise ValueError("El filtro territorial, de familia o de oportunidad no es válido")
    page = values.get("page", "1")
    if not re.fullmatch(r"[1-9][0-9]{0,5}", page):
        raise ValueError("Página fuera de rango")
    result["page"] = int(page)
    for bound in ("min", "max"):
        raw = values.get(bound, "").replace(",", ".")
        if raw and not re.fullmatch(r"[0-9]{1,14}(?:\.[0-9]{1,2})?", raw):
            raise ValueError("El presupuesto debe ser un importe positivo en euros")
        result[bound] = int(Decimal(raw) * 100) if raw else None
    if result["min"] is not None and result["max"] is not None and result["min"] > result["max"]:
        raise ValueError("El mínimo supera el máximo")
    for key in DATE_FILTERS:
        raw = values.get(key, "")
        if raw and valid_date(raw) is None:
            raise ValueError("Las fechas deben tener el formato AAAA-MM-DD")
        result[key] = raw
    for key in ("published", "deadline"):
        start, end = result[f"{key}_from"], result[f"{key}_to"]
        if start and end and start > end:
            raise ValueError("La fecha inicial supera la fecha final")
    weights = {}
    for key, default in WEIGHTS.items():
        raw = values.get(f"weight_{key}", "") or str(default)
        if not re.fullmatch(r"[0-5]", raw):
            raise ValueError("Los pesos de relevancia van de 0 a 5")
        weights[key] = int(raw)
    result["weights"] = weights
    raw_score = values.get("min_score", "") or "0"
    if not re.fullmatch(r"[0-9]|1[0-5]", raw_score):
        raise ValueError("La relevancia mínima va de 0 a 15")
    result["min_score"] = int(raw_score)
    return result


def canonical_query(query):
    parse_filters(query)
    supplied = parse_qs(query, keep_blank_values=True)
    return urlencode(sorted((key, items[0].strip()) for key, items in supplied.items()
                            if key != "page" and items[0].strip()))


def valid_date(raw):
    if isinstance(raw, str) and re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", raw):
        try:
            return date.fromisoformat(raw).isoformat()
        except ValueError:
            pass
    return None


def publication(row):
    dates = [valid_date(value) for notice in row.get("notices", ()) if notice["type"] == "DOC_CN"
             for value in notice["dates"]]
    valid = [day for day in dates if day]
    if valid:
        return min(valid)
    published = row.get("published")
    return valid_date(published.split("T", 1)[0]) if published else None


def catalog():
    return {
        "communities": COMMUNITIES, "provinces": {key: entry[0] for key, entry in PROVINCES.items()},
        "families": {key: entry[0] for key, entry in FAMILIES.items()}, "weights": WEIGHTS,
    }


@lru_cache(maxsize=256)
def decode(payload):
    return json.loads(payload)


def register(database):
    database.create_function("fold", 1, normalize, deterministic=True)
    database.create_function("publication", 1, lambda raw: publication(decode(raw)), deterministic=True)
    database.create_function("product_family", 2, lambda raw, key: key in product_families(decode(raw)),
                             deterministic=True)
    database.create_function("has_product_family", 1, lambda raw: bool(product_families(decode(raw))), deterministic=True)
    database.create_function("relevance", 4, lambda raw, title, description, cpv: relevance(
        decode(raw), {"title": title, "description": description, "cpv": cpv}
    )["score"], deterministic=True)


def display_fields(row, weights):
    nuts = row.get("nuts", "").upper() if row.get("nuts") else ""
    row["community"] = COMMUNITIES.get(nuts[:4])
    row["province"] = PROVINCE_BY_NUTS.get(nuts)
    row["publication_date"] = publication(row)
    row["families"] = [FAMILIES[key][0] for key in product_families(row)]
    row["relevance"] = relevance(row, weights)
    return row


def criteria(filters, reference, active, status_open):
    clauses, params = [], []
    if filters["lighting"]:
        clauses.append("lighting = 1")
    if filters["awarded"] or filters["opportunity"] == "supply":
        clauses.extend(("has_winner = 1", active))
    if filters["opportunity"] == "supply":
        clauses.append("has_product_family(payload)")
    if filters["open"] or filters["opportunity"] == "bid":
        clauses.extend(("status = ? AND deadline_at > ?", active))
        params.extend((status_open, reference))
    for group in query_groups(filters["q"], filters["synonyms"]):
        clauses.append("(" + " OR ".join("instr(search_text, ?) > 0" for _ in group) + ")")
        params.extend(group)
    for column in ("buyer", "location", "region_name", "nuts"):
        if filters[column]:
            clauses.append("instr(fold(json_extract(payload, ?)), ?) > 0")
            params.extend((f"$.{column}", normalize(filters[column])))
    for column in ("contract_type", "procedure"):
        if filters[column]:
            clauses.append("json_extract(payload, ?) = ?")
            params.extend((f"$.{column}", filters[column]))
    if filters["winner"]:
        clauses.append("""EXISTS (SELECT 1 FROM json_each(tender.payload, '$.awards')
                                 WHERE fold(json_extract(value, '$.winner')) = ?)""")
        params.append(normalize(filters["winner"]))
    if filters["status"] == "RETIRADA_FEED":
        clauses.append(f"NOT ({active})")
    elif filters["status"]:
        clauses.extend(("status = ?", active))
        params.append(filters["status"])
    if filters["cpv"]:
        clauses.append("EXISTS (SELECT 1 FROM json_each(tender.payload, '$.cpvs') WHERE value LIKE ?)")
        params.append(filters["cpv"] + "%")
    if filters["community"]:
        clauses.append("upper(json_extract(payload, '$.nuts')) LIKE ?")
        params.append(filters["community"] + "%")
    if filters["province"]:
        codes = PROVINCES[filters["province"]][1]
        clauses.append("upper(json_extract(payload, '$.nuts')) IN (" + ",".join("?" for _ in codes) + ")")
        params.extend(codes)
    if filters["family"]:
        clauses.append("product_family(payload, ?)")
        params.append(filters["family"])
    if filters["min_score"]:
        clauses.append("relevance(payload, ?, ?, ?) >= ?")
        params.extend((*filters["weights"].values(), filters["min_score"]))
    for column, low, high in (("net_eur_cents", "min", "max"),
                              ("publication(payload)", "published_from", "published_to"),
                              ("json_extract(payload, '$.deadline_date')", "deadline_from", "deadline_to")):
        for key, op in ((low, ">="), (high, "<=")):
            if filters[key] not in ("", None):
                clauses.append(f"{column} {op} ?")
                params.append(filters[key])
    return clauses, params

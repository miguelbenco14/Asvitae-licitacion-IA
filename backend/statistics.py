from urllib.parse import parse_qs, urlencode

from backend import db, search
from backend.directory import CentsTotal
from backend.geography import COMMUNITIES


def overview(path, query):
    supplied = parse_qs(query, keep_blank_values=True, max_num_fields=4)
    if supplied.keys() - {"lighting", "published_from", "published_to"}:
        raise ValueError("Filtro de estadísticas desconocido")
    filters = search.parse_filters(urlencode(supplied, doseq=True))
    clauses, params = search.criteria(filters, db.now(), db.ACTIVE, db.OPEN_STATES[0])
    where = " WHERE " + " AND ".join(clauses) if clauses else ""
    records = " FROM tender" + where
    with db.connect(path) as database:
        database.execute("BEGIN")
        search.register(database)
        database.create_aggregate("cents_total", 1, CentsTotal)
        totals = database.execute("""
            SELECT count(*) AS contracts, count(net_eur_cents) AS priced, cents_total(net_eur_cents) AS net,
                   count(CASE WHEN has_winner=1 THEN 1 END) AS with_winner,
                   count(CASE WHEN publication(payload) IS NULL THEN 1 END) AS undated
        """ + records, params).fetchone()
        months = database.execute("""
            SELECT substr(publication(payload), 1, 7) AS month, count(*) AS contracts,
                   count(net_eur_cents) AS priced, cents_total(net_eur_cents) AS net
        """ + records + """
            GROUP BY month HAVING month IS NOT NULL ORDER BY month DESC LIMIT 24
        """, params).fetchall()
        regions = database.execute("""
            SELECT substr(upper(json_extract(payload, '$.nuts')), 1, 4) AS code, count(*) AS contracts
        """ + records + " GROUP BY code", params).fetchall()
    coverage = {}
    for row in regions:
        name = COMMUNITIES.get(row["code"], "Sin comunidad española identificada")
        coverage[name] = coverage.get(name, 0) + row["contracts"]
    return {
        "totals": dict(totals), "months": [dict(row) for row in months],
        "regions": [{"name": name, "contracts": count}
                    for name, count in sorted(coverage.items(), key=lambda item: (-item[1], item[0]))],
    }

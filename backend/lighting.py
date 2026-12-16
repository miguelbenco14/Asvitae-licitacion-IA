import re
import unicodedata


TERMS = (
    "alumbrado", "iluminación", "luminaria", "farola", "proyector led",
    "iluminación deportiva", "iluminación ornamental", "alumbrado solar",
    "columnas de alumbrado", "balizas", "telegestión", "enllumenat",
    "il·luminació", "lluminària", "fanals", "alumeado",
    "argiteria", "argiztapena", "argi publiko",
)

# Ocho dígitos base, sin el dígito de control del vocabulario oficial.
CPV_PREFIXES = ("315", "349285", "45316", "502321")
FAMILIES = {
    "vial": ("Vial y urbana", ("alumbrado público", "alumbrado exterior", "luminaria vial", "farola",
                               "enllumenat públic", "alumeado público", "argiteria publikoa"),
             ("349285", "453161", "502321", "31527200")),
    "solar": ("Solar", ("farola solar", "farolas solares", "alumbrado solar",
                       "luminaria solar", "luminarias solares", "enllumenat solar"), ()),
    "deportiva": ("Deportiva", ("iluminación deportiva", "alumbrado deportivo", "iluminación del campo",
                               "il·luminació esportiva", "proyector deportivo", "proyectores deportivos"), ()),
    "ornamental": ("Ornamental y arquitectónica", ("iluminación ornamental", "alumbrado ornamental",
                                                  "iluminación arquitectónica", "alumbrado navideño"), ()),
    "telegestion": ("Telegestión", ("telegestión", "control de alumbrado", "telegestió"), ()),
    "soportes": ("Columnas y soportes", ("columna de alumbrado", "brazo de alumbrado", "columna para luminaria"),
                 ("34928510",)),
    "clasica": ("Clásica y bloques ópticos", ("luminaria clásica", "farola clásica", "bloque óptico",
                                             "bloques ópticos"), ()),
    "industrial": ("Industrial, marina y ATEX", ("iluminación industrial", "proyector industrial",
                                                "luminaria marina", "alumbrado portuario", "luminaria atex"), ()),
    "rgbw": ("RGBW", ("rgbw",), ()),
    "balizas": ("Balizas luminosas", ("baliza luminosa", "balizas luminosas", "balizamiento luminoso"), ()),
}
SYNONYMS = (
    ("alumbrado público", "alumbrado exterior", "iluminación pública", "enllumenat públic",
     "enllumenat exterior", "alumeado público", "alumeamento público", "argiteria publikoa"),
    ("alumbrado", "iluminación", "enllumenat", "il·luminació", "alumeado", "alumeamento", "argiteria", "argiztapena"),
    ("luminaria", "luminarias", "farola", "farolas", "lluminària", "lluminàries", "fanal", "fanals"),
    ("alumbrado solar", "farola solar", "farolas solares", "enllumenat solar", "luminaria solar"),
    ("iluminación deportiva", "alumbrado deportivo", "il·luminació esportiva", "proyector deportivo"),
    ("telegestión", "telegestió", "control de alumbrado"),
)


def normalize(value):
    return "".join(
        char for char in unicodedata.normalize("NFKD", str(value or "").casefold())
        if not unicodedata.combining(char)
    )


def match_lighting(title, description, cpvs):
    corpus = normalize(f"{title} {description or ''}")
    matched = list(dict.fromkeys(
        term for term in TERMS
        if re.search(r"(?<!\w)" + re.escape(normalize(term)) + r"(?:s|es)?(?!\w)", corpus)
    ))
    matched.extend(f"CPV {code}" for code in cpvs if code.startswith(CPV_PREFIXES))
    return matched


def product_families(tender):
    text = normalize(f"{tender.get('title') or ''} {tender.get('description') or ''}")
    return [key for key, (_, terms, prefixes) in FAMILIES.items()
            if any(normalize(term) in text for term in terms)
            or any(code.startswith(prefixes) for code in tender.get("cpvs", ()))]


def query_groups(query, include_synonyms):
    words = normalize(query).split()
    if not include_synonyms:
        return [(word,) for word in words]
    alternatives = {}
    for group in SYNONYMS:
        terms = tuple(normalize(term) for term in group)
        alternatives.update({tuple(term.split()): terms for term in terms})
    groups = []
    while words:
        for size in range(min(len(words), 3), 0, -1):
            term = tuple(words[:size])
            if term in alternatives or size == 1:
                groups.append(alternatives.get(term, term))
                words = words[size:]
                break
    return groups


def relevance(tender, weights):
    cpvs = tender.get("cpvs", ())
    hits = {
        "title": bool(match_lighting(tender.get("title"), None, ())),
        "description": bool(match_lighting(tender.get("description"), None, ())),
        "cpv": any(code.startswith(CPV_PREFIXES) for code in cpvs),
    }
    return {"score": sum(weights[key] for key, hit in hits.items() if hit), "hits": hits, "weights": weights}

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

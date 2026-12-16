import json
import re
import socket
from decimal import Decimal
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlsplit

from backend import db


STATIC = {
    "/": ("index.html", "text/html; charset=utf-8"),
    "/app.js": ("app.js", "text/javascript; charset=utf-8"),
    "/style.css": ("style.css", "text/css; charset=utf-8"),
}
TEXT_FILTERS = ("q", "buyer", "location", "contract_type", "procedure", "region_name", "nuts", "status", "cpv")
BOOL_FILTERS = {"lighting": True, "open": False, "awarded": False}


def parse_filters(query):
    supplied = parse_qs(query, keep_blank_values=True, max_num_fields=20)
    if any(len(values) != 1 for values in supplied.values()):
        raise ValueError("Hay parámetros repetidos")
    values = {key: items[0].strip() for key, items in supplied.items()}
    if values.keys() - {*TEXT_FILTERS, *BOOL_FILTERS, "page", "min", "max"}:
        raise ValueError("Filtro desconocido")
    if any(len(item) > 160 for item in values.values()):
        raise ValueError("Un filtro supera los 160 caracteres")
    result = {key: values.get(key, "") for key in TEXT_FILTERS}
    for key, default in BOOL_FILTERS.items():
        raw = values.get(key, str(int(default)))
        if raw not in ("0", "1"):
            raise ValueError("Se esperaba un filtro de tipo sí/no")
        result[key] = raw == "1"
    if result["cpv"] and not re.fullmatch(r"[0-9]{2,8}(?:-[0-9])?", result["cpv"]):
        raise ValueError("Usa un código CPV o un prefijo de 2 a 8 cifras")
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
    return result


class Handler(BaseHTTPRequestHandler):
    server_version = "ASVITAE/0.1"
    sys_version = ""

    def setup(self):
        self.request.settimeout(10)
        super().setup()

    def reply(self, body, mime, status=200):
        self.send_response(status)
        self.send_header("Content-Type", mime)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Cross-Origin-Resource-Policy", "same-origin")
        self.send_header(
            "Content-Security-Policy",
            "default-src 'none'; script-src 'self'; style-src 'self'; connect-src 'self'; "
            "img-src 'self'; base-uri 'none'; frame-ancestors 'none'; form-action 'self'",
        )
        self.end_headers()
        self.wfile.write(body)

    def send_json(self, payload, status=200):
        self.reply(json.dumps(payload, ensure_ascii=False).encode(), "application/json; charset=utf-8", status)

    def do_GET(self):
        if self.headers.get_all("Host") != [f"127.0.0.1:{self.server.server_port}"]:
            self.send_json({"error": "Usa la dirección local indicada en la terminal"}, 403)
            return
        if self.headers.get("Sec-Fetch-Site") not in (None, "same-origin", "none"):
            self.send_json({"error": "Solo se permite el acceso desde la aplicación local"}, 403)
            return
        try:
            url = urlsplit(self.path)
            if url.scheme or url.netloc:
                raise ValueError("Se esperaba una ruta local")
            if url.path in STATIC:
                file, mime = STATIC[url.path]
                self.reply((db.ROOT / "frontend" / file).read_bytes(), mime)
                return
            if url.path == "/api/overview":
                self.send_json(db.overview(self.server.database))
                return
            if url.path == "/api/tenders":
                self.send_json(db.listing(self.server.database, parse_filters(url.query)))
                return
            match = re.fullmatch(r"/api/tenders/([1-9][0-9]{0,17})", url.path)
            if match:
                item = db.detail(self.server.database, int(match[1]))
                if item is not None:
                    self.send_json(item)
                    return
            self.send_json({"error": "Recurso no encontrado"}, 404)
        except ValueError as error:
            self.send_json({"error": str(error)}, 400)
        except (BrokenPipeError, ConnectionResetError, socket.timeout):
            return


def serve(database, port):
    with ThreadingHTTPServer(("127.0.0.1", port), Handler) as server:
        server.database = database
        print(f"ASVITAE Licitaciones IA · http://127.0.0.1:{server.server_port}", flush=True)
        server.serve_forever()

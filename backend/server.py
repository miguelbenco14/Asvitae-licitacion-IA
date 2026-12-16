import json
import re
import socket
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlsplit

from backend import alerts, commercial, db, directory, search, statistics
from backend.search import parse_filters


STATIC = {
    "/": ("index.html", "text/html; charset=utf-8"),
    "/app.js": ("app.js", "text/javascript; charset=utf-8"),
    "/style.css": ("style.css", "text/css; charset=utf-8"),
}
RESOURCE_ID = r"([1-9][0-9]{0,17})"


class Handler(BaseHTTPRequestHandler):
    server_version = "ASVITAE/0.2"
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

    def local_request(self, write=False):
        authority = f"127.0.0.1:{self.server.server_port}"
        if self.headers.get_all("Host") != [authority]:
            self.send_json({"error": "Usa la dirección local indicada en la terminal"}, 403)
            return False
        if self.headers.get("Sec-Fetch-Site") not in (None, "same-origin", "none"):
            self.send_json({"error": "Solo se permite el acceso desde la aplicación local"}, 403)
            return False
        if write and self.headers.get_all("Origin") != [f"http://{authority}"]:
            self.send_json({"error": "Las modificaciones requieren el origen de la aplicación local"}, 403)
            return False
        return True

    def json_body(self):
        if self.headers.get_content_type() != "application/json" or self.headers.get("Transfer-Encoding"):
            raise ValueError("Se esperaba una solicitud JSON")
        lengths = self.headers.get_all("Content-Length")
        if not lengths or len(lengths) != 1 or not re.fullmatch(r"[1-9][0-9]{0,3}", lengths[0]):
            raise ValueError("El cuerpo de la solicitud supera el tamaño permitido")
        return json.loads(self.rfile.read(int(lengths[0])).decode("utf-8"))

    def do_GET(self):
        if not self.local_request():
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
            if url.path == "/api/search-options":
                self.send_json({**search.catalog(), "alert_kinds": alerts.KINDS,
                                "commercial_states": commercial.STATES, "commercial_kinds": commercial.KINDS})
                return
            if url.path == "/api/saved-searches":
                self.send_json(db.saved_searches(self.server.database))
                return
            if url.path == "/api/alerts":
                params = parse_qs(url.query, keep_blank_values=True, max_num_fields=2)
                if params and params not in ({"unread": ["1"]}, {"unread": ["0"]}):
                    raise ValueError("Filtro de alertas desconocido")
                self.send_json(db.notifications(self.server.database, params.get("unread") == ["1"]))
                return
            match = re.fullmatch(r"/api/directory/(companies|buyers)", url.path)
            if match:
                self.send_json(directory.page(self.server.database, match[1], url.query))
                return
            if url.path == "/api/commercial":
                self.send_json(commercial.listing(self.server.database, url.query))
                return
            if url.path == "/api/statistics":
                self.send_json(statistics.overview(self.server.database, url.query))
                return
            match = re.fullmatch(r"/api/commercial/" + RESOURCE_ID, url.path)
            if match:
                item = commercial.detail(self.server.database, int(match[1]))
                if item is not None:
                    self.send_json(item)
                    return
            match = re.fullmatch(r"/api/tenders/" + RESOURCE_ID, url.path)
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

    def do_POST(self):
        if not self.local_request(write=True):
            return
        database = self.server.database
        try:
            match = re.fullmatch(r"/api/saved-searches/" + RESOURCE_ID, self.path)
            if self.path == "/api/saved-searches" or match:
                search_id = db.save_search(database, self.json_body(), int(match[1]) if match else None)
                if search_id:
                    self.send_json({"id": search_id}, 200 if match else 201)
                    return
            alert = re.fullmatch(r"/api/alerts/" + RESOURCE_ID + r"/read", self.path)
            if alert and db.read_alert(database, int(alert[1])):
                self.send_json({"read": True})
                return
            if self.path == "/api/commercial":
                created = commercial.create(database, self.json_body())
                if created:
                    record_id, inserted = created
                    self.send_json({"id": record_id}, 201 if inserted else 200)
                    return
            record = re.fullmatch(r"/api/commercial/" + RESOURCE_ID, self.path)
            if record and commercial.update(database, int(record[1]), self.json_body()):
                self.send_json({"updated": True})
                return
            tasks = re.fullmatch(r"/api/commercial/" + RESOURCE_ID + r"/tasks", self.path)
            if tasks:
                task_id = commercial.add_task(database, int(tasks[1]), self.json_body())
                if task_id:
                    self.send_json({"id": task_id}, 201)
                    return
            task = re.fullmatch(r"/api/commercial/" + RESOURCE_ID + r"/tasks/" + RESOURCE_ID, self.path)
            if task and commercial.set_task(database, int(task[1]), int(task[2]), self.json_body()):
                self.send_json({"updated": True})
                return
            self.send_json({"error": "Recurso no encontrado"}, 404)
        except ValueError as error:
            self.send_json({"error": str(error)}, 400)
        except (BrokenPipeError, ConnectionResetError, socket.timeout):
            return

    def do_DELETE(self):
        if not self.local_request(write=True):
            return
        match = re.fullmatch(r"/api/saved-searches/" + RESOURCE_ID, self.path)
        if match and db.delete_search(self.server.database, int(match[1])):
            self.send_json({"deleted": True})
        else:
            self.send_json({"error": "Recurso no encontrado"}, 404)


def serve(database, port):
    with ThreadingHTTPServer(("127.0.0.1", port), Handler) as server:
        server.database = database
        print(f"ASVITAE Licitaciones IA · http://127.0.0.1:{server.server_port}", flush=True)
        server.serve_forever()

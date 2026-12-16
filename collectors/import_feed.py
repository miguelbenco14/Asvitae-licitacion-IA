import gzip
import time
import urllib.request

from backend.db import connect, now, store
from collectors.placsp import FEED_URL, parse_feed, parse_sample, trusted_url


MAX_BYTES = 48 * 1024 * 1024


class SafeRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if not trusted_url(newurl):
            raise ValueError("La fuente redirigió fuera de los dominios oficiales admitidos")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def open_feed(url):
    if not trusted_url(url):
        raise ValueError("La URL de sindicación no pertenece a PLACSP")
    request = urllib.request.Request(url, headers={
        "User-Agent": "ASVITAE-Licitaciones/0.1",
        "Accept": "application/atom+xml, application/xml, text/xml",
        "Accept-Encoding": "gzip",
    })
    opener = urllib.request.build_opener(SafeRedirect)
    return opener.open(request, timeout=30)


def fetch(url):
    with open_feed(url) as response:
        if response.headers.get("Content-Encoding") == "gzip":
            with gzip.GzipFile(fileobj=response) as decoded:
                payload = decoded.read(MAX_BYTES + 1)
        else:
            payload = response.read(MAX_BYTES + 1)
        if len(payload) > MAX_BYTES:
            raise ValueError("La página de sindicación supera el límite de tamaño")
        return payload


def sample(url, maximum):
    with open_feed(url) as response:
        if response.headers.get("Content-Encoding") == "gzip":
            with gzip.GzipFile(fileobj=response) as decoded:
                return parse_sample(decoded, url, maximum, MAX_BYTES)
        return parse_sample(response, url, maximum, MAX_BYTES)


def run(path, maximum, *, sample_size=None, get=fetch, pause=time.sleep, report=print):
    scope = "sample" if sample_size else "pages"
    with connect(path) as database:
        run_id = database.execute(
            "INSERT INTO import_run (started, scope) VALUES (?, ?)", (now(), scope)
        ).lastrowid
    page_url, visited = FEED_URL, set()
    pages = entries = skipped = 0
    try:
        while page_url and pages < maximum:
            if page_url in visited:
                raise ValueError("Se detectó un ciclo en la paginación oficial")
            visited.add(page_url)
            if pages:
                pause(0.5)
            if sample_size:
                rows, withdrawals, next_page, rejected = sample(page_url, sample_size)
            else:
                rows, withdrawals, next_page, rejected = parse_feed(get(page_url), page_url)
            retrieved = now()
            with connect(path) as database:
                store(database, rows, page_url, retrieved)
                database.executemany("""
                    INSERT INTO tender_withdrawal (entry_id, updated, source_url, retrieved)
                    VALUES (?, ?, ?, ?) ON CONFLICT (entry_id, updated) DO NOTHING
                """, [(entry_id, updated, page_url, retrieved) for entry_id, updated in withdrawals])
                database.execute("""
                    UPDATE import_run SET pages=pages+1, entries=entries+?, skipped=skipped+?, next_page=?
                    WHERE id=?
                """, (len(rows), rejected, next_page, run_id))
            pages += 1
            entries += len(rows)
            skipped += rejected
            report(f"Página {pages}: {len(rows)} entradas, {rejected} omitidas")
            page_url = next_page
            if sample_size:
                break
    except (Exception, KeyboardInterrupt) as error:
        with connect(path) as database:
            database.execute(
                "UPDATE import_run SET ended=?, state='error', error=? WHERE id=?",
                (now(), (str(error) or "Importación cancelada")[:500], run_id),
            )
        raise
    with connect(path) as database:
        database.execute("UPDATE import_run SET ended=?, state='ok' WHERE id=?", (now(), run_id))
    return {"scope": scope, "pages": pages, "entries": entries, "skipped": skipped, "truncated": bool(page_url)}

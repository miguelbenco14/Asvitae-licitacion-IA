import http.client
import io
import json
import threading
import unittest
import uuid
from unittest.mock import patch

from backend import db
from backend.__main__ import backup
from backend.server import Handler, ThreadingHTTPServer, parse_filters
from collectors.import_feed import SafeRedirect, run
from collectors.placsp import FEED_URL, parse_feed, parse_sample


# Ejemplos artificiales de prueba, sin datos de expedientes reales.
PAGE_2 = FEED_URL.replace(".atom", "_test.atom")
IDENTIFIER = "urn:asvitae:prueba:1"
HEADER = '<feed xmlns="http://www.w3.org/2005/Atom" xmlns:at="http://purl.org/atompub/tombstones/1.0">'


def example(update="2026-07-18T10:00:00+02:00", state="PUB", amount="10024.01", end="2026-07-30"):
    return f"""
    <entry><id>{IDENTIFIER}</id><updated>{update}</updated>
    <title>Prueba artificial de alumbrado</title><link href="https://contrataciondelestado.es/prueba"/>
    <ContractFolderStatus>
      <ContractFolderID>PRUEBA-NO-REAL</ContractFolderID><ContractFolderStatusCode>{state}</ContractFolderStatusCode>
      <LocatedContractingParty><Party><PartyName><Name>Órgano de prueba</Name></PartyName></Party></LocatedContractingParty>
      <ProcurementProject>
        <BudgetAmount><TaxExclusiveAmount currencyID="EUR">{amount}</TaxExclusiveAmount></BudgetAmount>
        <RequiredCommodityClassification><ItemClassificationCode>45316110</ItemClassificationCode></RequiredCommodityClassification>
      </ProcurementProject>
      <TenderingProcess><TenderSubmissionDeadlinePeriod><EndDate>{end}</EndDate><EndTime>23:59:00</EndTime></TenderSubmissionDeadlinePeriod></TenderingProcess>
      <LegalDocumentReference><ID>PCAP de prueba</ID><Attachment><ExternalReference><URI>https://contrataciondelestado.es/pcap</URI></ExternalReference></Attachment></LegalDocumentReference>
      <ValidNoticeInfo><NoticeTypeCode>DOC_CN</NoticeTypeCode><AdditionalPublicationStatus>
        <AdditionalPublicationDocumentReference><IssueDate>2026-07-14</IssueDate></AdditionalPublicationDocumentReference>
      </AdditionalPublicationStatus></ValidNoticeInfo>
    </ContractFolderStatus></entry>
    """


def page(body="", next_url=None):
    link = f'<link rel="next" href="{next_url}"/>' if next_url else ""
    return (HEADER + link + body + "</feed>").encode()


class CoreTests(unittest.TestCase):
    def setUp(self):
        temporary = db.DEFAULT_DB.parent / ("test-" + uuid.uuid4().hex)
        temporary.mkdir(parents=True)
        self.addCleanup(temporary.rmdir)
        self.path = temporary / "test.sqlite"
        for name in ("test.sqlite", "test.sqlite-wal", "test.sqlite-shm", "backup.sqlite"):
            self.addCleanup((temporary / name).unlink, missing_ok=True)
        db.initialize(self.path)

    def ingest(self, pages):
        return run(self.path, 10, get=pages.__getitem__, pause=lambda _: None, report=lambda _: None)

    def list(self, query=""):
        return db.listing(self.path, parse_filters(query))

    def test_exact_budget_and_peninsular_deadline(self):
        self.ingest({FEED_URL: page(example())})
        item = self.list("q=ORGANO&cpv=45316110&min=10024,01&max=10024.01")["items"][0]
        self.assertEqual(item["net_budget"], {"value": "10024.01", "currency": "EUR"})
        self.assertEqual(item["deadline_date"], "2026-07-30")
        self.assertEqual(item["deadline_at"], "2026-07-30T21:59:00.000000+00:00")
        self.assertEqual(item["documents"][0]["category"], "Documento administrativo")
        with patch.object(db, "now", return_value="2026-07-30T21:58:59.999999+00:00"):
            self.assertEqual(self.list("open=1")["total"], 1)
        with patch.object(db, "now", return_value=item["deadline_at"]):
            self.assertEqual(self.list("open=1")["total"], 0)

    def test_cpv_and_ambiguity(self):
        data = page(example(end="2026-10-25").replace("23:59:00", "02:30:00"))
        row = parse_feed(data, FEED_URL)[0][0]
        self.assertIsNone(row["deadline_at"])
        self.assertEqual(row["cpvs"], ["45316110"])
        self.assertIn("CPV 45316110", row["lighting"])

    def test_revisions_deduplicate_and_old_page_cannot_override_new(self):
        newest = example(update="2026-07-19T10:00:00+02:00", state="EV", amount="10123.04")
        feed = {FEED_URL: page(newest, PAGE_2), PAGE_2: page(example())}
        self.ingest(feed)
        self.ingest(feed)
        item = self.list()["items"][0]
        self.assertEqual(item["status"], "EV")
        self.assertEqual(item["net_budget"]["value"], "10123.04")
        self.assertEqual(self.list()["total"], 1)
        self.assertEqual(db.detail(self.path, item["id"])["revision_count"], 2)

    def test_removed_before_previous_version_is_imported(self):
        tombstone = f'<at:deleted-entry ref="{IDENTIFIER}" when="2026-07-20T08:00:00Z"/>'
        self.ingest({FEED_URL: page(tombstone, PAGE_2), PAGE_2: page(example())})
        self.assertEqual(self.list()["items"][0]["status"], "RETIRADA_FEED")
        with patch.object(db, "now", return_value="2026-07-22T13:00:00.000000+00:00"):
            self.assertEqual(self.list("open=1")["total"], 0)
        newer = example(update="2026-07-22T18:30:00+02:00")
        self.ingest({FEED_URL: page(newer)})
        self.assertEqual(self.list()["items"][0]["status"], "PUB")

    def test_failed_page_leaves_auditable_and_recoverable_import(self):
        with self.assertRaises(ValueError):
            self.ingest({FEED_URL: page(example(), PAGE_2), PAGE_2: b"<html/>"})
        self.assertEqual(db.overview(self.path)["last_import"]["state"], "error")
        self.assertEqual(self.list()["total"], 1)
        self.ingest({FEED_URL: page(example())})
        self.assertEqual(db.overview(self.path)["last_import"]["state"], "ok")
        self.assertEqual(self.list()["total"], 1)

    def test_untrusted_xml_and_links(self):
        with self.assertRaises(ValueError):
            parse_feed(b'<!DOCTYPE feed [<!ENTITY x SYSTEM "file:///test">]><feed/>', FEED_URL)
        with self.assertRaises(ValueError):
            parse_feed(page(next_url="https://example.org/private"), FEED_URL)
        with self.assertRaises(ValueError):
            SafeRedirect().redirect_request(None, None, 301, "", {}, "https://example.org/")

    def test_atom_sample_only_returns_complete_entries(self):
        half_page = io.BytesIO((HEADER + example() + "<entry>").encode())
        rows, tombstones, next_page, skipped = parse_sample(half_page, FEED_URL, 1, 20000)
        self.assertEqual(len(rows), 1)
        self.assertEqual((tombstones, next_page, skipped), ([], FEED_URL, 0))
        with self.assertRaises(ValueError):
            parse_sample(io.BytesIO(b"<!DOCTYPE feed><feed/>"), FEED_URL, 1, 20000)

    def test_filters_and_backup(self):
        self.ingest({FEED_URL: page(example())})
        self.assertEqual(self.list("q=%27%20OR%201%3D1")["total"], 0)
        with self.assertRaises(ValueError):
            parse_filters("lighting=1&lighting=0")
        target = self.path.with_name("backup.sqlite")
        backup(self.path, target)
        with self.assertRaises(FileExistsError):
            backup(self.path, target)
        with db.connect(target) as copy:
            self.assertEqual(copy.execute("SELECT count(*) FROM tender").fetchone()[0], 1)

    def test_local_http_routes_and_origin_checks(self):
        self.ingest({FEED_URL: page(example())})
        server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        server.database = self.path
        worker = threading.Thread(target=server.serve_forever)
        worker.start()
        self.addCleanup(worker.join)
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        connection = http.client.HTTPConnection("127.0.0.1", server.server_port, timeout=5)
        self.addCleanup(connection.close)
        connection.request("GET", "/")
        response = connection.getresponse()
        self.assertEqual(response.status, 200)
        self.assertIn("frame-ancestors 'none'", response.getheader("Content-Security-Policy"))
        self.assertIn(b"Contrataci", response.read())
        connection.request("GET", "/api/tenders")
        self.assertEqual(json.load(connection.getresponse())["total"], 1)
        connection.request("GET", "/api/overview", headers={"Host": "example.org"})
        self.assertEqual(connection.getresponse().status, 403)
        connection.request("GET", "/api/overview", headers={"Sec-Fetch-Site": "cross-site"})
        self.assertEqual(connection.getresponse().status, 403)


if __name__ == "__main__":
    unittest.main()

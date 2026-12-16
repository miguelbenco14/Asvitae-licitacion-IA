import codecs
import re
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
from urllib.parse import urljoin, urlsplit
from zoneinfo import ZoneInfo

from backend.lighting import match_lighting


FEED_URL = (
    "https://contrataciondelsectorpublico.gob.es/sindicacion/sindicacion_643/"
    "licitacionesPerfilesContratanteCompleto3.atom"
)
HOSTS = {"contrataciondelestado.es", "www.contrataciondelestado.es",
         "contrataciondelsectorpublico.gob.es", "www.contrataciondelsectorpublico.gob.es"}
ATOM = "{http://www.w3.org/2005/Atom}"
TOMBSTONES = "{http://purl.org/atompub/tombstones/1.0}"
XML_DEFINITIONS = re.compile(r"<!\s*(?:DOCTYPE|ENTITY)\b", re.IGNORECASE)


def trusted_url(value):
    try:
        parts = urlsplit(value)
        return (parts.scheme == "https" and parts.hostname in HOSTS
                and parts.port in (None, 443) and parts.username is None
                and parts.password is None)
    except ValueError:
        return False


def source_link(value):
    # La sindicación histórica incluye enlaces oficiales con el esquema HTTP.
    if value.startswith("http://"):
        value = "https://" + value[7:]
    return value if trusted_url(value) else None


def pagination_link(link, source):
    href = link.get("href")
    next_page = source_link(urljoin(source, href)) if href else None
    if not next_page:
        raise ValueError("El feed contiene un enlace de paginación fuera de la fuente admitida")
    return next_page


def child(element, path):
    return element.find("/".join("{*}" + part for part in path.split("/"))) if element is not None else None


def children(element, name):
    return element.findall("{*}" + name) if element is not None else []


def value(element, path):
    node = child(element, path)
    return (node.text or "").strip() or None if node is not None else None


def utc_string(moment):
    return moment.astimezone(timezone.utc).isoformat(timespec="microseconds")


def atom_time(raw):
    try:
        moment = datetime.fromisoformat(raw.replace("Z", "+00:00"))
        return utc_string(moment) if moment.tzinfo else None
    except (AttributeError, ValueError):
        return None


def deadline(period):
    day, hour = value(period, "EndDate"), value(period, "EndTime")
    if not day or not hour:
        return day, hour, None
    try:
        moment = datetime.fromisoformat(f"{day}T{hour}".replace("Z", "+00:00"))
        if moment.tzinfo is None:
            local = ZoneInfo("Europe/Madrid")
            first = moment.replace(tzinfo=local, fold=0)
            second = moment.replace(tzinfo=local, fold=1)
            if first.utcoffset() != second.utcoffset():
                return day, hour, None
            moment = first
        return day, hour, utc_string(moment)
    except ValueError:
        return day, hour, None


def money(element, tag):
    node = child(element, tag)
    if node is None or not node.text:
        return None
    try:
        amount = Decimal(node.text.strip())
    except InvalidOperation:
        return None
    currency = node.get("currencyID")
    if not amount.is_finite() or not 0 <= amount < 10**15 or not -8 <= amount.as_tuple().exponent <= 15:
        return None
    return {"value": format(amount, "f"), "currency": currency}


def documents(status):
    categories = {
        "LegalDocumentReference": "Documento administrativo",
        "TechnicalDocumentReference": "Documento técnico",
        "AdditionalDocumentReference": "Documento adicional",
    }
    return [
        {"category": category, "name": value(ref, "ID"),
         "url": source_link(value(ref, "Attachment/ExternalReference/URI") or "")}
        for element, category in categories.items() for ref in children(status, element)
    ]


def awards(status):
    result = []
    for award in children(status, "TenderResult"):
        winner = child(award, "WinningParty")
        price = child(award, "AwardedTenderedProject/LegalMonetaryTotal")
        result.append({
            "status": value(award, "ResultCode"),
            "winner": value(winner, "PartyName/Name"),
            "date": value(award, "AwardDate"),
            "lot": value(award, "AwardedTenderedProject/ProcurementProjectLotID"),
            "net_amount": money(price, "TaxExclusiveAmount"),
            "gross_amount": money(price, "PayableAmount"),
        })
    return result


def parse_entry(entry):
    entry_id = value(entry, "id")
    updated = atom_time(value(entry, "updated"))
    status = child(entry, "ContractFolderStatus")
    project = child(status, "ProcurementProject")
    buyer = child(status, "LocatedContractingParty/Party")
    process = child(status, "TenderingProcess")
    if not entry_id or not updated or status is None:
        return None

    title = value(project, "Name") or value(entry, "title")
    description = value(project, "Description")
    classifications = children(project, "RequiredCommodityClassification")
    lots = children(status, "ProcurementProjectLot")
    for lot in lots:
        classifications.extend(children(child(lot, "ProcurementProject"), "RequiredCommodityClassification"))
    cpvs = sorted({code for item in classifications
                   if (code := value(item, "ItemClassificationCode"))
                   and re.fullmatch(r"[0-9]{8}(?:-[0-9])?", code)})
    day, hour, ends_at = deadline(child(process, "TenderSubmissionDeadlinePeriod"))
    budget = child(project, "BudgetAmount")
    notices = [
        {"type": value(notice, "NoticeTypeCode"),
         "dates": [issue_date for medium in children(notice, "AdditionalPublicationStatus")
                   for ref in children(medium, "AdditionalPublicationDocumentReference")
                   if (issue_date := value(ref, "IssueDate"))]}
        for notice in children(status, "ValidNoticeInfo")
    ]
    official = next((url for link in entry.findall(ATOM + "link")
                     if link.get("rel", "alternate") == "alternate"
                     and (url := source_link(link.get("href", "")))), None)
    return {
        "entry_id": entry_id, "updated": updated, "title": title, "description": description,
        "file_number": value(status, "ContractFolderID"),
        "status": value(status, "ContractFolderStatusCode"),
        "buyer": value(buyer, "PartyName/Name"),
        "contract_type": value(project, "TypeCode"),
        "procedure": value(process, "ProcedureCode"),
        "location": value(project, "RealizedLocation/Address/CityName"),
        "region_name": value(project, "RealizedLocation/CountrySubentity"),
        "nuts": value(project, "RealizedLocation/CountrySubentityCode"),
        "country": value(project, "RealizedLocation/Address/Country/IdentificationCode"),
        "cpvs": cpvs, "lighting": match_lighting(title, description, cpvs),
        "net_budget": money(budget, "TaxExclusiveAmount"),
        "gross_budget": money(budget, "TotalAmount"),
        "estimated_value": money(budget, "EstimatedOverallContractAmount"),
        "deadline_date": day, "deadline_time": hour, "deadline_at": ends_at,
        "published": value(entry, "published"), "notices": notices,
        "documents": documents(status), "awards": awards(status),
        "lots": [{"id": value(lot, "ID"), "title": value(lot, "ProcurementProject/Name")}
                 for lot in lots],
        "official_url": official,
    }


def parse_feed(content, source):
    # Solo se admite UTF-8 y se excluyen definiciones XML externas e internas.
    xml = content.decode("utf-8-sig")
    if XML_DEFINITIONS.search(xml):
        raise ValueError("El XML contiene definiciones de tipo o entidades")
    root = ET.fromstring(xml)
    if root.tag != ATOM + "feed":
        raise ValueError("Se esperaba un feed Atom de PLACSP")
    entries = root.findall(ATOM + "entry")
    rows = [row for entry in entries if (row := parse_entry(entry)) is not None]
    removed = root.findall(TOMBSTONES + "deleted-entry")
    tombstones = [
        (identifier, updated) for item in removed
        if (identifier := item.get("ref")) and (updated := atom_time(item.get("when")))
    ]
    next_page = None
    for link in root.findall(ATOM + "link"):
        if link.get("rel") == "next":
            next_page = pagination_link(link, source)
            break
    return rows, tombstones, next_page, len(entries) + len(removed) - len(rows) - len(tombstones)


def parse_sample(stream, source, maximum, max_bytes):
    parser = ET.XMLPullParser(events=("start", "end"))
    decoder = codecs.getincrementaldecoder("utf-8-sig")()
    rows, tombstones = [], []
    depth = total = skipped = size = 0
    boundary = ""
    next_page = None
    while True:
        chunk = stream.read1(16384)
        size += len(chunk)
        if size > max_bytes:
            raise ValueError("La muestra supera el límite de tamaño")
        xml = decoder.decode(chunk, final=not chunk)
        if XML_DEFINITIONS.search(boundary + xml):
            raise ValueError("El XML contiene definiciones de tipo o entidades")
        boundary = (boundary + xml)[-24:]
        parser.feed(xml)
        for event, element in parser.read_events():
            if event == "start":
                depth += 1
                if depth == 1 and element.tag != ATOM + "feed":
                    raise ValueError("Se esperaba un feed Atom de PLACSP")
                continue
            depth -= 1
            if depth != 1:
                continue
            if element.tag == ATOM + "link" and element.get("rel") == "next":
                next_page = pagination_link(element, source)
            if element.tag == ATOM + "entry":
                total += 1
                row = parse_entry(element)
                if row is None:
                    skipped += 1
                else:
                    rows.append(row)
            if element.tag == TOMBSTONES + "deleted-entry":
                entry_id, updated = element.get("ref"), atom_time(element.get("when"))
                if entry_id and updated:
                    tombstones.append((entry_id, updated))
                else:
                    skipped += 1
            element.clear()
            if total == maximum:
                return rows, tombstones, source, skipped
        if not chunk:
            parser.close()
            return rows, tombstones, next_page, skipped

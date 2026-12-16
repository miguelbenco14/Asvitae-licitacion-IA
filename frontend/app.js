"use strict";

const byId = id => document.getElementById(id);
const form = byId("filters");
const modal = byId("detail");
const countFormat = new Intl.NumberFormat("es-ES");
const dateFormat = new Intl.DateTimeFormat("es-ES", {
  dateStyle: "medium", timeStyle: "short", timeZone: "Europe/Madrid",
});
const statusNames = {
  PRE: "Anuncio previo", PUB: "Publicada", EV: "En evaluación",
  ADJ: "Adjudicada", RES: "Resuelta", ANUL: "Anulada", RETIRADA_FEED: "Retirada del feed",
};
const missing = "Sin dato";
let page = 1;
let requestNumber = 0;
let detailNumber = 0;
let appliedFilters = new URLSearchParams();

function node(tag, value, className) {
  const element = document.createElement(tag);
  if (value !== undefined) element.textContent = value;
  if (className) element.className = className;
  return element;
}

function labelDate(value) {
  if (!value) return missing;
  const date = new Date(value);
  return Number.isNaN(date.valueOf()) ? value : dateFormat.format(date);
}

function amount(value) {
  if (!value) return missing;
  if (!value.currency) return value.value;
  const number = new Intl.NumberFormat("es-ES", { maximumFractionDigits: 20 }).format(value.value);
  return number + (value.currency === "EUR" ? " €" : " " + value.currency);
}

function showStatus(item) {
  if (item.status === "PUB" && item.in_time === false) {
    return item.deadline_at ? "Plazo vencido" : "Plazo sin confirmar";
  }
  return item.in_time ? "En plazo" : (statusNames[item.status] || item.status || missing);
}

function endDate(item) {
  if (item.deadline_at) return labelDate(item.deadline_at);
  if (item.deadline_date) return [item.deadline_date, item.deadline_time].filter(Boolean).join(" ") + " (sin hora verificada)";
  return missing;
}

function officialLink(url, name) {
  const link = node("a", name);
  link.href = url;
  link.target = "_blank";
  link.rel = "noopener noreferrer";
  return link;
}

async function get(path) {
  const response = await fetch(path, { headers: { Accept: "application/json" } });
  const payload = await response.json();
  if (!response.ok) throw new Error(payload.error || "La consulta ha fallado");
  return payload;
}

async function overview() {
  const target = byId("coverage");
  try {
    const data = await get("/api/overview");
    ["total", "lighting", "open_lighting", "awarded_lighting"].forEach((key, index) => {
      byId("metric-" + ["total", "lighting", "open", "awarded"][index]).textContent = countFormat.format(data[key]);
    });
    const run = data.last_import;
    if (!run) {
      target.textContent = "La base local está vacía. Importa PLACSP desde la terminal con el comando del README.";
      return;
    }
    const range = data.total ? " · Actualizaciones de expedientes entre " + labelDate(data.oldest) + " y " + labelDate(data.newest) : "";
    const result = run.state === "ok" ? "Última consulta " + labelDate(run.ended) :
      run.state === "error" ? "Última importación interrumpida" : "Última importación en curso o sin cierre registrado";
    const coverage = run.scope === "sample" ? run.entries + " entradas de muestra" :
      run.pages + (run.pages === 1 ? " página" : " páginas");
    target.textContent = "PLACSP 643 · " + result + " · " + coverage + range + ". Horario peninsular.";
  } catch {
    target.textContent = "No se ha podido consultar el estado de la base local.";
  }
}

function recordRow(item) {
  const row = node("tr");
  const subject = node("td");
  const detail = node("button", item.title || "Abrir expediente", "row-link");
  detail.type = "button";
  detail.addEventListener("click", () => openDetail(item.id));
  subject.append(detail, node("small", item.file_number || missing));
  const buyer = node("td", item.buyer || missing);
  if (item.region_name || item.location) buyer.append(node("small", item.location || item.region_name));
  const state = node("td");
  state.append(node("span", showStatus(item), item.in_time ? "open" : undefined));
  row.append(subject, buyer, state, node("td", amount(item.net_budget)), node("td", endDate(item)));
  return row;
}

function capture() {
  appliedFilters = new URLSearchParams(new FormData(form));
  appliedFilters.set("lighting", byId("lighting").checked ? "1" : "0");
  appliedFilters.set("open", byId("open").checked ? "1" : "0");
  if (location.hash === "#adjudicaciones") appliedFilters.set("awarded", "1");
}

async function listing() {
  const request = ++requestNumber;
  const params = new URLSearchParams(appliedFilters);
  params.set("page", String(page));
  const message = byId("result-status");
  byId("prev").disabled = true;
  byId("next").disabled = true;
  message.textContent = "Consultando expedientes…";
  try {
    const data = await get("/api/tenders?" + params);
    if (request !== requestNumber) return;
    const last = Math.max(1, Math.ceil(data.total / data.page_size));
    if (page > last) {
      page = last;
      return listing();
    }
    byId("results").replaceChildren(...data.items.map(recordRow));
    message.textContent = data.total ? countFormat.format(data.total) + " expedientes" : "No hay expedientes con estos filtros.";
    byId("page-label").textContent = data.total ? "Página " + page + " de " + last : "";
    byId("prev").disabled = page <= 1;
    byId("next").disabled = page >= last;
  } catch (error) {
    if (request !== requestNumber) return;
    byId("results").replaceChildren();
    byId("page-label").textContent = "";
    message.textContent = error.message;
  }
}

function addList(parent, heading, entries, makeContent, empty) {
  parent.append(node("h3", heading));
  if (!entries.length) {
    parent.append(node("p", empty));
    return;
  }
  const list = node("ul", undefined, "history");
  entries.forEach(entry => {
    const line = node("li");
    line.append(makeContent(entry));
    list.append(line);
  });
  parent.append(list);
}

function revision(entry) {
  const details = node("details");
  const item = entry.snapshot;
  details.append(node("summary", labelDate(entry.updated) + " · " + showStatus(item) +
    " · " + endDate(item) + " · " + amount(item.net_budget)));
  details.append(node("p", "Consultada el " + labelDate(entry.retrieved) + " · "), officialLink(entry.feed, "Página de sindicación ↗"));
  const snapshot = node("pre");
  snapshot.append(node("code", JSON.stringify(item, null, 2)));
  details.append(snapshot);
  return details;
}

function renderDetail(item) {
  byId("detail-title").textContent = item.title || "Expediente";
  const container = byId("detail-content");
  container.replaceChildren();
  if (item.official_url) container.append(officialLink(item.official_url, "Abrir expediente oficial ↗"));
  if (item.description && item.description !== item.title) container.append(node("p", item.description));
  const facts = node("dl", undefined, "detail-data");
  for (const [label, value] of Object.entries({
    Expediente: item.file_number, Organismo: item.buyer, Estado: showStatus(item),
    "Plazo de ofertas": endDate(item), "Presupuesto sin IVA": amount(item.net_budget),
    "Presupuesto con IVA": amount(item.gross_budget), "Valor estimado": amount(item.estimated_value),
    Municipio: item.location, Ubicación: item.region_name, NUTS: item.nuts,
    "Tipo (código)": item.contract_type, "Procedimiento (código)": item.procedure,
    CPV: item.cpvs.join(", "),
    "Anuncios de licitación": [...new Set(item.notices.filter(n => n.type === "DOC_CN").flatMap(n => n.dates))].sort().join(", "),
    "Última actualización": labelDate(item.updated),
    "Coincide por": item.lighting.join(", "),
  })) {
    const block = node("div");
    block.append(node("dt", label), node("dd", value || missing));
    facts.append(block);
  }
  container.append(facts);
  addList(container, "Adjudicatarios publicados", item.awards.filter(a => a.winner), award => {
    const fields = [award.winner, award.date, award.lot ? "Lote " + award.lot : "", award.net_amount ? amount(award.net_amount) + " sin IVA" : ""];
    return node("span", fields.filter(Boolean).join(" · "));
  }, "El feed no identifica adjudicatarios en esta versión.");
  addList(container, "Documentos enlazados", item.documents, doc => {
    const name = doc.name || doc.category;
    return doc.url ? officialLink(doc.url, name + " ↗") : node("span", name + " · Sin enlace admitido");
  }, "El feed no incluye referencias a documentos.");
  if (item.lots.length) addList(container, "Lotes registrados", item.lots, lot => {
    return node("span", [lot.id, lot.title].filter(Boolean).join(" · ") || missing);
  }, "");
  addList(container, "Historial registrado (" + item.revision_count + ")", item.revisions, revision, "Sin versiones.");
}

async function openDetail(id) {
  const request = ++detailNumber;
  byId("detail-title").textContent = "Expediente";
  byId("detail-content").textContent = "Cargando ficha…";
  if (!modal.open) modal.showModal();
  try {
    const item = await get("/api/tenders/" + id);
    if (request === detailNumber && modal.open) renderDetail(item);
  } catch (error) {
    if (request === detailNumber && modal.open) byId("detail-content").textContent = error.message;
  }
}

function navigation() {
  const mode = location.hash;
  const awards = mode === "#adjudicaciones";
  const home = mode === "" || mode === "#inicio";
  const selected = home ? "#inicio" : awards ? "#adjudicaciones" : "#licitaciones";
  for (const link of document.querySelectorAll("nav a")) {
    if (link.hash === selected) link.setAttribute("aria-current", "page");
    else link.removeAttribute("aria-current");
  }
  byId("heading").textContent = home ? "Radar de contratación" : awards ? "Adjudicaciones" : "Licitaciones";
  byId("list-heading").textContent = awards ? "Expedientes con adjudicatario publicado" : "Explorar expedientes";
  form.reset();
  byId("lighting").checked = mode !== "#licitaciones/todas";
  byId("open").checked = mode === "#licitaciones/abiertas";
  page = 1;
  capture();
  listing();
}

form.addEventListener("submit", event => {
  event.preventDefault();
  page = 1;
  capture();
  listing();
});
for (const id of ["lighting", "open"]) byId(id).addEventListener("change", () => form.requestSubmit());
byId("prev").addEventListener("click", () => { page -= 1; listing(); });
byId("next").addEventListener("click", () => { page += 1; listing(); });
byId("refresh").addEventListener("click", () => { overview(); listing(); });
byId("close").addEventListener("click", () => modal.close());
window.addEventListener("hashchange", navigation);
overview();
navigation();

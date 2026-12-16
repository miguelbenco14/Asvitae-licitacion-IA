"use strict";

const byId = id => document.getElementById(id);
const form = byId("filters");
const modal = byId("detail");
const directoryForm = byId("directory-filters");
const savedDialog = byId("saved-dialog");
const commercialForm = byId("commercial-filters");
const commercialDialog = byId("commercial-dialog");
const statisticsForm = byId("statistics-filters");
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
let activeView = "tenders";
let directoryKind = "companies";
let directoryNumber = 0;
let directoryPage = 1;
let directoryQuery = new URLSearchParams();
let selectedSearch = null;
let editingSearch = null;
let savedSearches = [];
let alertKinds = {};
let alertNumber = 0;
let commercialStates = {};
let commercialKinds = {};
let commercialPage = 1;
let commercialRequest = 0;
let commercialDetailRequest = 0;
let commercialQuery = new URLSearchParams();
let statisticsRequest = 0;
let statisticsQuery = new URLSearchParams();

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

function netTotal(cents) {
  if (cents === null) return missing;
  const digits = cents.padStart(3, "0");
  return amount({ value: digits.slice(0, -2) + "." + digits.slice(-2), currency: "EUR" });
}

function renderMetrics(container, entries) {
  container.replaceChildren(...entries.map(([label, value]) => {
    const metric = node("div");
    metric.append(node("dt", label), node("dd", value));
    return metric;
  }));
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

async function get(path, method = "GET", data = null) {
  const headers = { Accept: "application/json" };
  if (data !== null) headers["Content-Type"] = "application/json";
  const response = await fetch(path, { method, headers, body: data === null ? null : JSON.stringify(data) });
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
  if (appliedFilters.get("opportunity") === "supply") subject.append(node("small", item.families.join(" · ")));
  const buyer = node("td", item.buyer || missing);
  if (item.region_name || item.location) buyer.append(node("small", item.location || item.region_name));
  const state = node("td");
  state.append(node("span", showStatus(item), item.in_time ? "open" : undefined));
  const rank = node("td", item.relevance.score.toString());
  if (item.relevance.score) rank.append(node("small", relevanceLabel(item.relevance)));
  row.append(subject, buyer, state, node("td", amount(item.net_budget)), node("td", endDate(item)), rank);
  return row;
}

function relevanceLabel(relevance) {
  const sources = { title: "título", description: "descripción", cpv: "CPV" };
  const matched = Object.keys(sources).filter(key => relevance.hits[key])
    .map(key => sources[key] + " +" + relevance.weights[key]);
  return matched.length ? matched.join(", ") : "Sin coincidencias ponderadas";
}

function formParams(target) {
  const params = new URLSearchParams(new FormData(target));
  for (const element of target.querySelectorAll('input[type="checkbox"][name]')) {
    params.set(element.name, element.checked ? "1" : "0");
  }
  for (const key of Array.from(params.keys())) {
    if (!params.get(key)) params.delete(key);
  }
  return params;
}

function fillForm(target, query) {
  target.reset();
  for (const [name, value] of new URLSearchParams(query)) {
    const element = target.elements.namedItem(name);
    if (!element) continue;
    if (element.type === "checkbox") element.checked = value === "1";
    else element.value = value;
  }
}

function capture() {
  appliedFilters = formParams(form);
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
    message.textContent = data.total ? countFormat.format(data.total) +
      (data.total === 1 ? " expediente" : " expedientes") : "No hay expedientes con estos filtros.";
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
  if (item.status !== "RETIRADA_FEED") container.append(trackActions(item));
  if (item.description && item.description !== item.title) container.append(node("p", item.description));
  const facts = node("dl", undefined, "detail-data");
  for (const [label, value] of Object.entries({
    Expediente: item.file_number, Organismo: item.buyer, Estado: showStatus(item),
    "Plazo de ofertas": endDate(item), "Presupuesto sin IVA": amount(item.net_budget),
    "Presupuesto con IVA": amount(item.gross_budget), "Valor estimado": amount(item.estimated_value),
    Municipio: item.location, Provincia: item.province, Comunidad: item.community,
    Ubicación: item.region_name, NUTS: item.nuts,
    "Tipo (código)": item.contract_type, "Procedimiento (código)": item.procedure,
    CPV: item.cpvs.join(", "),
    "Primera fecha de anuncio disponible": item.publication_date,
    "Anuncios de licitación": [...new Set(item.notices.filter(n => n.type === "DOC_CN").flatMap(n => n.dates))].sort().join(", "),
    "Última actualización": labelDate(item.updated),
    "Coincide por": item.lighting.join(", "),
    "Familias asociadas": item.families.join(", "),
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

function trackActions(item) {
  const toolbar = node("div", undefined, "track-actions");
  const result = node("p");
  result.setAttribute("role", "status");
  const button = node("button", "Seguir para participación directa", "button secondary");
  button.type = "button";
  button.addEventListener("click", () => trackTender(item.id, "bid", "", button, result));
  toolbar.append(button);
  const winners = [...new Set(item.awards.map(award => award.winner).filter(Boolean))];
  if (winners.length) {
    const label = node("label", "Adjudicatario para suministro");
    const select = node("select");
    for (const winner of winners) select.add(new Option(winner, winner));
    label.append(select);
    const supply = node("button", "Seguir posible suministro", "button secondary");
    supply.type = "button";
    supply.addEventListener("click", () => trackTender(item.id, "supply", select.value, supply, result));
    toolbar.append(label, supply);
  }
  toolbar.append(result);
  return toolbar;
}

async function trackTender(tenderId, kind, company, button, status) {
  button.disabled = true;
  status.textContent = "";
  try {
    const record = await get("/api/commercial", "POST", { tender_id: tenderId, kind, company });
    if (!modal.open) return;
    modal.close();
    openCommercial(record.id);
  } catch (error) {
    status.textContent = error.message;
  } finally {
    button.disabled = false;
  }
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

function fillOptions(select, values, alphabetical = true) {
  const entries = Object.entries(values);
  if (alphabetical) entries.sort((a, b) => a[1].localeCompare(b[1], "es"));
  for (const [key, label] of entries) {
    select.add(new Option(label, key));
  }
}

async function options() {
  const data = await get("/api/search-options");
  fillOptions(form.elements.namedItem("province"), data.provinces);
  fillOptions(form.elements.namedItem("community"), data.communities);
  fillOptions(directoryForm.elements.namedItem("community"), data.communities);
  fillOptions(form.elements.namedItem("family"), data.families);
  alertKinds = data.alert_kinds;
  commercialStates = data.commercial_states;
  commercialKinds = data.commercial_kinds;
  fillOptions(commercialForm.elements.namedItem("kind"), commercialKinds, false);
  fillOptions(commercialForm.elements.namedItem("state"), commercialStates, false);
  for (const [key, label] of Object.entries(alertKinds)) {
    const control = node("input");
    control.type = "checkbox";
    control.value = key;
    const wrapper = node("label", undefined, "alert-choice");
    wrapper.append(control, document.createTextNode(label));
    byId("alert-kinds").append(wrapper);
  }
}

async function restoreSearches() {
  savedSearches = await get("/api/saved-searches");
  const select = byId("saved-search");
  select.replaceChildren(new Option("Selecciona una búsqueda", ""));
  for (const saved of savedSearches) select.add(new Option(saved.name, String(saved.id)));
  select.value = String(selectedSearch || "");
  byId("edit-search").disabled = !select.value;
}

function openSaved(edit) {
  editingSearch = edit ? savedSearches.find(item => item.id === selectedSearch) : null;
  byId("saved-title").textContent = editingSearch ? "Editar búsqueda guardada" : "Guardar búsqueda";
  byId("saved-name").value = editingSearch?.name || "";
  byId("saved-status").textContent = "";
  byId("delete-search").hidden = !editingSearch;
  for (const input of byId("alert-kinds").querySelectorAll("input")) {
    input.checked = editingSearch ? editingSearch.alert_kinds.includes(input.value) : input.value === "new";
  }
  savedDialog.showModal();
}

async function saveCurrentSearch(event) {
  event.preventDefault();
  const base = "/api/saved-searches";
  const query = formParams(form);
  const kinds = [...byId("alert-kinds").querySelectorAll("input:checked")].map(input => input.value);
  const submit = byId("saved-form").querySelector('button[type="submit"]');
  submit.disabled = true;
  try {
    const saved = await get(editingSearch ? base + "/" + editingSearch.id : base, "POST", {
      name: byId("saved-name").value, query: query.toString(), alert_kinds: kinds,
    });
    selectedSearch = saved.id;
    await restoreSearches();
    savedDialog.close();
    form.requestSubmit();
  } catch (error) {
    byId("saved-status").textContent = error.message;
  } finally {
    submit.disabled = false;
  }
}

async function deleteSaved() {
  if (!editingSearch || !window.confirm("¿Eliminar la búsqueda guardada y sus notificaciones?")) return;
  try {
    await get("/api/saved-searches/" + editingSearch.id, "DELETE");
    selectedSearch = null;
    await restoreSearches();
    savedDialog.close();
    loadAlerts();
  } catch (error) {
    byId("saved-status").textContent = error.message;
  }
}

function directoryRow(entry, companies, controls) {
  const row = node("tr");
  const name = node("td");
  const target = new URLSearchParams();
  target.set(companies ? "winner" : "buyer", entry.name);
  if (companies) target.set("awarded", "1");
  for (const field of ["community", "lighting"]) {
    if (controls.has(field)) target.set(field, controls.get(field));
  }
  const link = node("a", entry.name);
  link.href = "#licitaciones?" + target;
  name.append(link);
  const money = node("td", netTotal(entry.amount));
  if (entry.amount_count) money.append(node("small", countFormat.format(entry.amount_count) + " importes publicados"));
  row.append(name, node("td", countFormat.format(entry.contracts)), money,
    node("td", entry.latest || missing), node("td", countFormat.format(entry.locations)));
  return row;
}

async function loadDirectory() {
  const request = ++directoryNumber;
  const companies = directoryKind === "companies";
  const params = new URLSearchParams(directoryQuery);
  params.set("page", String(directoryPage));
  byId("directory-prev").disabled = true;
  byId("directory-next").disabled = true;
  const message = byId("directory-status");
  message.textContent = "Consultando directorio…";
  try {
    const result = await get("/api/directory/" + directoryKind + "?" + params);
    if (request !== directoryNumber) return;
    const last = Math.max(1, Math.ceil(result.total / result.page_size));
    if (directoryPage > last) {
      directoryPage = last;
      return loadDirectory();
    }
    byId("directory-results").replaceChildren(...result.items.map(entry => directoryRow(entry, companies, params)));
    message.textContent = result.total ? countFormat.format(result.total) + " nombres agrupados" : "Sin resultados para estos filtros.";
    byId("directory-page").textContent = result.total ? "Página " + directoryPage + " de " + last : "";
    byId("directory-prev").disabled = directoryPage <= 1;
    byId("directory-next").disabled = directoryPage >= last;
  } catch (error) {
    if (request !== directoryNumber) return;
    byId("directory-results").replaceChildren();
    byId("directory-page").textContent = "";
    message.textContent = error.message;
  }
}

function alertRow(entry) {
  const row = node("li", undefined, "alert-item");
  const summary = node("div");
  const show = node("button", entry.title || "Abrir expediente", "row-link");
  show.type = "button";
  show.addEventListener("click", () => openDetail(entry.tender_id));
  summary.append(show, node("p", (alertKinds[entry.kind] || entry.kind) + " · " + entry.name + " · " + labelDate(entry.created)));
  row.append(summary);
  if (!entry.read_at) {
    const read = node("button", "Marcar leída", "button secondary");
    read.type = "button";
    read.addEventListener("click", async () => {
      read.disabled = true;
      try {
        await get("/api/alerts/" + entry.id + "/read", "POST");
        await loadAlerts();
      } catch (error) {
        byId("alerts-status").textContent = error.message;
        read.disabled = false;
      }
    });
    row.append(read);
  }
  return row;
}

async function loadAlerts() {
  const request = ++alertNumber;
  try {
    const result = await get("/api/alerts?unread=" + (byId("alerts-unread").checked ? "1" : "0"));
    if (request !== alertNumber) return;
    const badge = byId("alerts-link").querySelector(".alert-count") || node("span", "", "alert-count");
    badge.textContent = result.unread ? countFormat.format(result.unread) : "";
    badge.hidden = !result.unread;
    byId("alerts-link").append(badge);
    byId("alerts-results").replaceChildren(...result.items.map(alertRow));
    byId("alerts-status").textContent = result.items.length
      ? result.items.length + " mostradas · " + result.unread + " sin leer"
      : "Sin notificaciones para esta vista.";
  } catch (error) {
    if (request === alertNumber) byId("alerts-status").textContent = error.message;
  }
}

function commercialRow(item) {
  const row = node("tr");
  const subject = node("td");
  const button = node("button", item.company || item.title || "Abrir seguimiento", "row-link");
  button.type = "button";
  button.addEventListener("click", () => openCommercial(item.id));
  subject.append(button, node("small", [commercialKinds[item.kind], item.file_number].filter(Boolean).join(" · ")));
  row.append(subject, node("td", commercialStates[item.state]), node("td", item.owner || missing),
    node("td", item.follow_up || missing), node("td", countFormat.format(item.pending)));
  return row;
}

async function loadCommercial() {
  const request = ++commercialRequest;
  const params = new URLSearchParams(commercialQuery);
  params.set("page", String(commercialPage));
  const status = byId("commercial-status");
  byId("commercial-prev").disabled = true;
  byId("commercial-next").disabled = true;
  status.textContent = "Consultando seguimientos…";
  try {
    const result = await get("/api/commercial?" + params);
    if (request !== commercialRequest) return;
    const last = Math.max(1, Math.ceil(result.total / result.page_size));
    if (commercialPage > last) {
      commercialPage = last;
      return loadCommercial();
    }
    byId("commercial-results").replaceChildren(...result.items.map(commercialRow));
    const labels = { active: "Activas", follow_up_due: "Seguimientos hasta hoy", pending_tasks: "Tareas abiertas", won: "Ganadas" };
    renderMetrics(byId("commercial-summary"), Object.entries(labels).map(([key, label]) =>
      [label, countFormat.format(result.summary[key])]));
    status.textContent = result.total ? countFormat.format(result.total) +
      (result.total === 1 ? " oportunidad guardada" : " oportunidades guardadas") :
      "Sin seguimientos con estos filtros. Puedes abrir un expediente y guardar una oportunidad desde su ficha.";
    byId("commercial-page").textContent = result.total ? "Página " + commercialPage + " de " + last : "";
    byId("commercial-prev").disabled = commercialPage <= 1;
    byId("commercial-next").disabled = commercialPage >= last;
  } catch (error) {
    if (request !== commercialRequest) return;
    byId("commercial-results").replaceChildren();
    byId("commercial-page").textContent = "";
    status.textContent = error.message;
  }
}

function inputField(label, name, { type = "text", value = "", maximum, required = false } = {}) {
  const wrapper = node("label", label);
  const control = node(type === "textarea" ? "textarea" : "input");
  if (type !== "textarea") control.type = type;
  control.name = name;
  control.value = value || "";
  control.required = required;
  if (maximum) control.maxLength = maximum;
  wrapper.append(control);
  return wrapper;
}

function commercialEditor(item) {
  const editor = node("form", undefined, "commercial-editor");
  const fields = node("div", undefined, "fields");
  const label = node("label", "Estado comercial");
  const select = node("select");
  select.name = "state";
  fillOptions(select, commercialStates, false);
  select.value = item.state;
  label.append(select);
  fields.append(label, inputField("Responsable", "owner", { value: item.owner, maximum: 120 }),
    inputField("Próximo seguimiento", "follow_up", { type: "date", value: item.follow_up }));
  editor.append(fields, node("div", undefined, "fields"));
  editor.lastChild.append(inputField("Añadir nota al historial", "note", { type: "textarea", maximum: 2500 }));
  const submit = node("button", "Guardar seguimiento", "button primary");
  submit.type = "submit";
  editor.append(submit);
  editor.addEventListener("submit", event => {
    event.preventDefault();
    changeCommercial(item.id, "", Object.fromEntries(new FormData(editor)), submit);
  });
  return editor;
}

function commercialTasks(item) {
  const section = node("section");
  addList(section, "Tareas", item.tasks, task => {
    const line = node("div", undefined, "task-line");
    const label = node("span", [task.title, task.owner, task.due, task.completed ? "Completada" : ""].filter(Boolean).join(" · "));
    const button = node("button", task.completed ? "Reabrir" : "Completar", "button secondary");
    button.type = "button";
    button.addEventListener("click", () => changeCommercial(item.id, "/tasks/" + task.id,
      { complete: !task.completed }, button));
    line.append(label, button);
    return line;
  }, "Aún no hay tareas.");
  const editor = node("form", undefined, "commercial-editor");
  const fields = node("div", undefined, "fields");
  fields.append(inputField("Nueva tarea", "title", { maximum: 180, required: true }),
    inputField("Responsable de tarea", "owner", { maximum: 120 }),
    inputField("Vencimiento de tarea", "due", { type: "date" }));
  const button = node("button", "Añadir tarea", "button secondary");
  button.type = "submit";
  editor.append(fields, button);
  editor.addEventListener("submit", event => {
    event.preventDefault();
    changeCommercial(item.id, "/tasks", Object.fromEntries(new FormData(editor)), button);
  });
  section.append(editor);
  return section;
}

async function openCommercial(id) {
  const request = ++commercialDetailRequest;
  const container = byId("commercial-detail");
  if (!commercialDialog.open) {
    byId("commercial-title").textContent = "Seguimiento";
    container.textContent = "Consultando seguimiento…";
    commercialDialog.showModal();
  }
  try {
    const item = await get("/api/commercial/" + id);
    if (request !== commercialDetailRequest || !commercialDialog.open) return;
    byId("commercial-title").textContent = item.company || item.title || "Seguimiento";
    const summary = node("p", [commercialKinds[item.kind], item.file_number, item.company && item.title].filter(Boolean).join(" · "));
    const tender = node("button", "Ver expediente", "button secondary");
    tender.type = "button";
    tender.addEventListener("click", () => { commercialDialog.close(); openDetail(item.tender_id); });
    const status = node("p", "", "result-status");
    status.id = "commercial-message";
    status.setAttribute("role", "status");
    container.replaceChildren(summary, tender, status, commercialEditor(item), commercialTasks(item));
    addList(container, "Historial comercial", item.activity, activity => node("span",
      labelDate(activity.created) + " · " + (activity.kind === "state" ? commercialStates[activity.value] : activity.value)),
    "Aún no hay movimientos.");
  } catch (error) {
    if (request === commercialDetailRequest && commercialDialog.open) container.textContent = error.message;
  }
}

async function changeCommercial(id, suffix, values, button) {
  button.disabled = true;
  const message = byId("commercial-message");
  message.textContent = "";
  try {
    await get("/api/commercial/" + id + suffix, "POST", values);
    if (commercialDialog.open && message.isConnected) await openCommercial(id);
    if (activeView === "commercial") loadCommercial();
  } catch (error) {
    message.textContent = error.message;
  } finally {
    button.disabled = false;
  }
}

async function loadStatistics() {
  const request = ++statisticsRequest;
  const status = byId("statistics-status");
  status.textContent = "Calculando estadísticas…";
  try {
    const result = await get("/api/statistics?" + statisticsQuery);
    if (request !== statisticsRequest) return;
    const { contracts, priced, net, with_winner, undated } = result.totals;
    renderMetrics(byId("statistics-summary"), [
      ["Expedientes", countFormat.format(contracts)],
      ["Con adjudicatario publicado", countFormat.format(with_winner)],
      ["Presupuesto acumulado sin IVA", netTotal(net)],
      ["Expedientes con presupuesto en euros", countFormat.format(priced)],
    ]);
    byId("statistics-months").replaceChildren(...result.months.map(item => {
      const row = node("tr");
      row.append(node("td", item.month), node("td", countFormat.format(item.contracts)),
        node("td", countFormat.format(item.priced)), node("td", netTotal(item.net)));
      return row;
    }));
    byId("statistics-regions").replaceChildren(...result.regions.map(item => {
      const row = node("tr");
      const bar = node("meter");
      bar.max = contracts || 1;
      bar.value = item.contracts;
      bar.setAttribute("aria-label", item.name + " sobre el total");
      bar.textContent = item.contracts + " de " + contracts;
      const cell = node("td");
      cell.append(bar);
      row.append(node("td", item.name), node("td", countFormat.format(item.contracts)), cell);
      return row;
    }));
    status.textContent = !contracts ? "Sin expedientes para estos filtros." : undated
      ? countFormat.format(undated) + " expedientes sin fecha de anuncio disponible quedan fuera del desglose mensual."
      : "";
  } catch (error) {
    if (request !== statisticsRequest) return;
    for (const id of ["statistics-months", "statistics-regions", "statistics-summary"]) byId(id).replaceChildren();
    status.textContent = error.message;
  }
}

function navigation() {
  const [mode, query] = location.hash.slice(1).split("?", 2);
  const awards = mode === "adjudicaciones";
  const opportunities = mode === "oportunidades";
  const home = !mode || mode === "inicio";
  const isDirectory = mode === "empresas" || mode === "organismos";
  const views = { alertas: "alerts", seguimiento: "commercial", estadisticas: "statistics" };
  activeView = isDirectory ? "directory" : (Object.hasOwn(views, mode) ? views[mode] : "tenders");
  const selected = home ? "inicio" : mode.split("/")[0];
  for (const link of document.querySelectorAll("nav a")) {
    if (link.hash === "#" + selected) link.setAttribute("aria-current", "page");
    else link.removeAttribute("aria-current");
  }
  byId("tender-panel").hidden = activeView !== "tenders";
  byId("directory-panel").hidden = !isDirectory;
  byId("alerts-panel").hidden = activeView !== "alerts";
  byId("commercial-panel").hidden = activeView !== "commercial";
  byId("statistics-panel").hidden = activeView !== "statistics";
  if (isDirectory) {
    const companies = mode === "empresas";
    directoryKind = companies ? "companies" : "buyers";
    byId("heading").textContent = companies ? "Empresas adjudicatarias" : "Organismos contratantes";
    byId("subtitle").textContent = "Los grupos se forman por el nombre publicado en los expedientes.";
    byId("directory-heading").textContent = companies ? "Adjudicatarios publicados" : "Organismos publicados";
    byId("directory-amount").textContent = companies ? "Adjudicación sin IVA" : "Presupuesto sin IVA";
    byId("directory-date").textContent = companies ? "Última adjudicación" : "Última actualización";
    fillForm(directoryForm, query);
    directoryQuery = formParams(directoryForm);
    directoryPage = 1;
    loadDirectory();
  } else if (activeView === "alerts") {
    byId("heading").textContent = "Alertas";
    byId("subtitle").textContent = "Cambios detectados durante la importación de PLACSP.";
    loadAlerts();
  } else if (activeView === "commercial") {
    byId("heading").textContent = "Seguimiento comercial";
    byId("subtitle").textContent = "Coordina oportunidades, contactos previstos y tareas.";
    fillForm(commercialForm, query);
    commercialQuery = formParams(commercialForm);
    commercialPage = 1;
    loadCommercial();
  } else if (activeView === "statistics") {
    byId("heading").textContent = "Estadísticas";
    byId("subtitle").textContent = "Presupuesto publicado y distribución territorial del catálogo local.";
    fillForm(statisticsForm, query);
    statisticsQuery = formParams(statisticsForm);
    loadStatistics();
  } else {
    byId("heading").textContent = home ? "Radar de contratación" : awards ? "Adjudicaciones" :
      opportunities ? "Oportunidades comerciales" : "Licitaciones";
    byId("subtitle").textContent = opportunities ? "Posible suministro inferido de la adjudicación y la familia de producto." :
      "Expedientes y adjudicaciones de alumbrado e iluminación.";
    byId("list-heading").textContent = awards ? "Expedientes con adjudicatario publicado" :
      opportunities ? "Explorar oportunidades" : "Explorar expedientes";
    fillForm(form, query);
    if (mode === "licitaciones/todas") byId("lighting").checked = false;
    if (mode === "licitaciones/abiertas") byId("open").checked = true;
    if (awards) form.elements.namedItem("awarded").checked = true;
    if (opportunities) form.elements.namedItem("opportunity").value = "supply";
    selectedSearch = null;
    byId("saved-search").value = "";
    byId("edit-search").disabled = true;
    page = 1;
    capture();
    listing();
  }
}

form.addEventListener("submit", event => {
  event.preventDefault();
  page = 1;
  capture();
  listing();
});
for (const control of form.querySelectorAll('input[type="checkbox"]')) {
  control.addEventListener("change", () => form.requestSubmit());
}
byId("prev").addEventListener("click", () => { page -= 1; listing(); });
byId("next").addEventListener("click", () => { page += 1; listing(); });
byId("refresh").addEventListener("click", () => {
  overview();
  loadAlerts();
  if (activeView === "tenders") listing();
  if (activeView === "directory") loadDirectory();
  if (activeView === "commercial") loadCommercial();
  if (activeView === "statistics") loadStatistics();
});
byId("close").addEventListener("click", () => modal.close());
byId("saved-close").addEventListener("click", () => savedDialog.close());
byId("save-search").addEventListener("click", () => openSaved(false));
byId("edit-search").addEventListener("click", () => openSaved(true));
byId("saved-form").addEventListener("submit", saveCurrentSearch);
byId("delete-search").addEventListener("click", deleteSaved);
byId("saved-search").addEventListener("change", event => {
  selectedSearch = Number(event.target.value) || null;
  const saved = savedSearches.find(item => item.id === selectedSearch);
  byId("edit-search").disabled = !saved;
  if (saved) {
    fillForm(form, saved.query);
    form.requestSubmit();
  }
});
directoryForm.addEventListener("submit", event => {
  event.preventDefault();
  directoryQuery = formParams(directoryForm);
  directoryPage = 1;
  loadDirectory();
});
byId("directory-prev").addEventListener("click", () => { directoryPage -= 1; loadDirectory(); });
byId("directory-next").addEventListener("click", () => { directoryPage += 1; loadDirectory(); });
byId("alerts-unread").addEventListener("change", loadAlerts);
commercialForm.addEventListener("submit", event => {
  event.preventDefault();
  commercialQuery = formParams(commercialForm);
  commercialPage = 1;
  loadCommercial();
});
byId("commercial-prev").addEventListener("click", () => { commercialPage -= 1; loadCommercial(); });
byId("commercial-next").addEventListener("click", () => { commercialPage += 1; loadCommercial(); });
byId("commercial-close").addEventListener("click", () => commercialDialog.close());
statisticsForm.addEventListener("submit", event => {
  event.preventDefault();
  statisticsQuery = formParams(statisticsForm);
  loadStatistics();
});
window.addEventListener("hashchange", navigation);
overview();
Promise.all([options(), restoreSearches()]).catch(() => {
  byId("save-search").disabled = true;
  byId("saved-search").disabled = true;
}).finally(() => {
  navigation();
  if (activeView !== "alerts") loadAlerts();
});

"use strict";
/*
 * PEP Brands PO tool: everything the browser does, in one plain JavaScript file (no framework, no build).
 *
 * Two rules hold throughout:
 * 1. Every value from the API goes into the page with textContent or .value, never innerHTML. Vendor
 *    names, descriptions and reject reasons come from PDFs and from people, so they are always just text.
 * 2. Money arrives as strings ("254200.00") and is only formatted here, never calculated. The server's
 *    checks decide what is right; the page shows their results.
 *
 * Each HTML page names the part of this file it uses: <body data-page="login|home|upload|po">.
 */

/* ============================================================== Talking to the API */

class ApiError extends Error {
  constructor(status, message, issues = []) {
    super(message);
    this.status = status;
    this.issues = issues;
  }
}

const MESSAGES_BY_STATUS = {
  0: "We can't reach the server. Check your internet connection and try again.",
  413: "That file is larger than 5 MB.",
  500: "Something went wrong on our side. Please try again.",
  502: "A service we depend on isn't answering just now. Please try again in a minute.",
  503: "The database isn't available just now. Please try again in a minute.",
};

/**
 * Call the API and return its JSON. On any failure, throw an ApiError whose message is safe to show a
 * person: the server's own "error" sentence, or a plain one chosen here. Never raw JSON, never a trace.
 * A 401 (not logged in, or the session was ended) sends the browser to the login page.
 */
async function api(method, path, body) {
  const options = { method, headers: {}, credentials: "same-origin" };
  if (body instanceof FormData) {
    options.body = body; // the browser writes the multipart Content-Type itself
  } else if (body !== undefined) {
    options.headers["Content-Type"] = "application/json";
    options.body = JSON.stringify(body);
  }

  let response;
  try {
    response = await fetch(path, options);
  } catch {
    throw new ApiError(0, MESSAGES_BY_STATUS[0]);
  }
  let data = null;
  try {
    data = await response.json();
  } catch {
    // empty or not JSON: a plain message is chosen below
  }

  if (response.status === 401 && path !== "/api/login") {
    goToLogin();
    throw new ApiError(401, "Please log in.");
  }
  if (!response.ok) {
    let message = data && typeof data.error === "string"
      ? data.error
      : MESSAGES_BY_STATUS[response.status] || `Something went wrong (error ${response.status}). Please try again.`;
    if (data && typeof data.error_id === "string") message += ` (Reference: ${data.error_id})`;
    const issues = data && Array.isArray(data.issues) ? data.issues : [];
    throw new ApiError(response.status, message, issues);
  }
  return data;
}

function goToLogin() {
  const here = location.pathname + location.search;
  location.href = "/login.html" + (here === "/" ? "" : "?next=" + encodeURIComponent(here));
}

/** Where to go after logging in: only a page of this site ("/..."), never "//other.site" or "/\other". */
function safeNext() {
  const next = new URLSearchParams(location.search).get("next") || "/";
  return /^\/(?![/\\])/.test(next) ? next : "/";
}

/* ============================================================== Building the page safely */

/**
 * el("td", { class: "number" }, "text", otherNode) creates an element. Strings become text nodes
 * (append() never parses HTML), "on..." props become event listeners, other props become attributes.
 */
function el(tag, props = {}, ...children) {
  const node = document.createElement(tag);
  for (const [key, value] of Object.entries(props)) {
    if (value === null || value === undefined || value === false) continue;
    if (key === "class") node.className = value;
    else if (key.startsWith("on")) node.addEventListener(key.slice(2), value);
    else node.setAttribute(key, value === true ? "" : value);
  }
  for (const child of children.flat()) {
    if (child !== null && child !== undefined && child !== false) node.append(child);
  }
  return node;
}

function byId(id) {
  return document.getElementById(id);
}

function banner(kind, title, detail) {
  return el("div", { class: `banner ${kind}`, role: kind === "error" ? "alert" : "status" },
    detail ? el("strong", {}, title) : title, detail || null);
}

function showMessage(id, text) {
  const box = byId(id);
  box.textContent = text;
  box.hidden = !text;
}

/* ============================================================== Formatting (text in, text out) */

/** "254200" -> "2,54,200" (Indian grouping: the last three digits, then pairs). */
function groupIndian(digits) {
  if (digits.length <= 3) return digits;
  let head = digits.slice(0, -3);
  const parts = [digits.slice(-3)];
  while (head.length > 2) {
    parts.unshift(head.slice(-2));
    head = head.slice(0, -2);
  }
  parts.unshift(head);
  return parts.join(",");
}

/** "254200.00" -> "₹2,54,200.00"; "0.355" -> "₹0.355". Works on the text, so no float rounding. */
function formatMoney(text) {
  if (text === null || text === undefined || text === "") return "";
  const [whole, fraction = ""] = String(text).split(".");
  return "₹" + groupIndian(whole) + "." + fraction.padEnd(2, "0");
}

/** "1200" -> "1,200"; "12.5" -> "12.5". */
function formatQuantity(text) {
  if (text === null || text === undefined || text === "") return "";
  const [whole, fraction] = String(text).split(".");
  return groupIndian(whole) + (fraction ? "." + fraction : "");
}

/** "2026-11-15" (ISO, from the API) -> "15-11-2026". */
function formatDate(iso) {
  if (!iso) return "";
  const [year, month, day] = iso.split("-");
  return `${day}-${month}-${year}`;
}

const IST = new Intl.DateTimeFormat("en-GB", {
  timeZone: "Asia/Kolkata", day: "2-digit", month: "2-digit", year: "numeric",
  hour: "2-digit", minute: "2-digit", hourCycle: "h23",
});

/** A server timestamp ("2026-11-27T12:38:30.987088+00:00") -> "27-11-2026 18:08" in India time. */
function formatWhen(timestamp) {
  if (!timestamp) return "";
  const moment = new Date(timestamp.replace(/(\.\d{3})\d+/, "$1")); // JS dates take milliseconds only
  const parts = Object.fromEntries(IST.formatToParts(moment).map((part) => [part.type, part.value]));
  return `${parts.day}-${parts.month}-${parts.year} ${parts.hour}:${parts.minute}`;
}

const STATUS_LABELS = {
  DRAFT: "Draft", SUBMITTED: "Waiting for approval", APPROVED: "Approved", REJECTED: "Rejected",
};
const ACTION_LABELS = {
  CREATE: "Uploaded", SUBMIT: "Submitted for approval", RESUBMIT: "Resubmitted for approval",
  APPROVE: "Approved", REJECT: "Rejected",
};

function statusBadge(status) {
  return el("span", { class: `badge ${STATUS_LABELS[status] ? status : ""}` }, STATUS_LABELS[status] || status);
}

function methodBadge(method) {
  return method === "manual"
    ? el("span", { class: "badge method manual" }, "Typed in by hand")
    : el("span", { class: "badge method" }, "Read from the PDF");
}

function roleLabel(me) {
  if (me.isCreator && me.isApprover) return "Creator and Approver";
  return me.isApprover ? "Approver" : "Creator";
}

/* ============================================================== Shared page start */

/** Every page except login: find out who is logged in (or go to login), then draw the top bar. */
async function startPage() {
  const me = await api("GET", "/api/me");
  me.isCreator = me.roles.includes("creator");
  me.isApprover = me.roles.includes("approver");
  byId("topbar").replaceChildren(
    el("a", { href: "/", class: "brand" }, "PEP Brands · Purchase Orders"),
    el("a", { href: "/" }, "PO list"),
    me.isCreator ? el("a", { href: "/upload.html" }, "Upload a PO") : null,
    el("span", { class: "who" }, `${me.username} (${roleLabel(me)})`),
    el("button", { type: "button", onclick: logout }, "Log out"),
  );
  return me;
}

async function logout() {
  try {
    await api("POST", "/api/logout");
  } finally {
    location.href = "/login.html";
  }
}

/* ============================================================== Login page */

async function loginPage() {
  const already = await fetch("/api/me", { credentials: "same-origin" }).catch(() => null);
  if (already && already.ok) {
    location.replace(safeNext());
    return;
  }
  const form = byId("login-form");
  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    showMessage("message", "");
    const button = form.querySelector("button");
    button.disabled = true;
    try {
      await api("POST", "/api/login", { username: form.username.value, password: form.password.value });
      location.replace(safeNext());
    } catch (error) {
      showMessage("message", error.message);
      button.disabled = false;
    }
  });
}

/* ============================================================== Home page: the lists */

function poUrl(id) {
  return `/po.html?id=${encodeURIComponent(id)}`;
}

/** A table of POs. In the approval queue, a PO the viewer created gets a note instead of a decision. */
function poTable(pos, me, { showCreator = false, queue = false } = {}) {
  if (!pos.length) return el("p", { class: "panel empty" }, "Nothing here.");
  const head = el("tr", {},
    el("th", {}, "PO number"), el("th", {}, "Vendor"), el("th", {}, "PO date"),
    el("th", { class: "number" }, "PO total"), el("th", {}, "Status"),
    showCreator ? el("th", {}, "Created by") : null, el("th", {}, "Last change (IST)"));
  const rows = pos.map((po) => el("tr", {},
    el("td", {}, el("a", { href: poUrl(po.id) }, po.po_number || "(no number yet)")),
    el("td", {}, po.vendor_name || "-"),
    el("td", {}, formatDate(po.po_date) || "-"),
    el("td", { class: "number" }, formatMoney(po.document_total) || "-"),
    el("td", {}, statusBadge(po.status),
      queue && po.created_by === me.id
        ? el("div", { class: "note" }, "You created this PO, so another approver must decide it.")
        : null),
    showCreator ? el("td", {}, po.created_by_username) : null,
    el("td", {}, formatWhen(po.updated_at))));
  return el("table", {}, el("thead", {}, head), el("tbody", {}, rows));
}

async function homePage() {
  const me = await startPage();
  let pos;
  try {
    pos = await api("GET", "/api/pos"); // only the POs this user may see, decided by the server
  } catch (error) {
    showMessage("message", error.message);
    return;
  }

  if (me.isCreator) {
    const mine = pos.filter((po) => po.created_by === me.id);
    const filter = byId("status-filter");
    const draw = () => byId("mine-list").replaceChildren(
      poTable(mine.filter((po) => !filter.value || po.status === filter.value), me));
    filter.addEventListener("change", draw);
    draw();
    byId("mine").hidden = false;
  }
  if (me.isApprover) {
    const waiting = pos.filter((po) => po.status === "SUBMITTED");
    const decided = pos.filter((po) => po.status === "APPROVED" || po.status === "REJECTED");
    byId("waiting-list").replaceChildren(poTable(waiting, me, { showCreator: true, queue: true }));
    byId("decided-list").replaceChildren(poTable(decided, me, { showCreator: true }));
    byId("waiting").hidden = false;
    byId("decided").hidden = false;
  }
}

/* ============================================================== Upload page */

const MAX_PDF_BYTES = 5 * 1024 * 1024; // the server enforces this too; checking here just saves a wait

async function uploadPage() {
  const me = await startPage();
  const form = byId("upload-form");
  if (!me.isCreator) {
    form.hidden = true;
    showMessage("message", "Only creators can upload POs.");
    return;
  }
  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    showMessage("message", "");
    const file = byId("file").files[0];
    if (!file) return showMessage("message", "Choose a PDF file first.");
    if (file.size > MAX_PDF_BYTES) return showMessage("message", "That file is larger than 5 MB. Please choose a smaller PDF.");

    const button = form.querySelector("button");
    button.disabled = true;
    showMessage("status", "Uploading and reading the PDF. This can take a few seconds...");
    const body = new FormData();
    body.append("file", file);
    try {
      const po = await api("POST", "/api/pos", body);
      sessionStorage.setItem(`upload-note-${po.id}`, JSON.stringify({ note: po.extraction_note, detail: po.extraction_detail }));
      location.href = poUrl(po.id);
    } catch (error) {
      showMessage("status", "");
      showMessage("message", error.status === 409
        ? `${error.message} This PO is already in the system (perhaps an earlier or signed copy), so nothing was saved.`
        : error.message);
      button.disabled = false;
    }
  });
}

/* ============================================================== PO page */

const HEADER_FIELDS = ["po_number", "po_date", "vendor_name", "document_total"];
const LINE_COLUMNS = [
  { key: "sku", label: "SKU" },
  { key: "description", label: "Description" },
  { key: "quantity", label: "Qty", number: true, format: formatQuantity },
  { key: "unit_price", label: "Unit price", number: true, format: formatMoney },
  { key: "line_total", label: "Line total", number: true, format: formatMoney },
];
const MANUAL_NOTE = "We couldn't read this PDF automatically. Please type the details in.";
const current = { me: null, po: null, busy: false };

function poPath() {
  return `/api/pos/${current.po.id}`;
}

function can(action) {
  return current.po.allowed_actions.includes(action); // decided by the server's permission rules
}

async function poPage() {
  current.me = await startPage();
  const id = new URLSearchParams(location.search).get("id");
  if (!/^[0-9]+$/.test(id || "")) {
    byId("banners").replaceChildren(banner("error", "No PO was chosen. Go back to the list and open one."));
    return;
  }
  try {
    current.po = await api("GET", `/api/pos/${id}`);
  } catch (error) {
    byId("banners").replaceChildren(banner("error", error.message)); // e.g. "PO not found."
    return;
  }
  byId("po-form").addEventListener("submit", (event) => event.preventDefault()); // Enter must not reload
  byId("add-line").addEventListener("click", () => {
    byId("lines").tBodies[0].append(lineRow({}, true));
    numberLines();
  });
  byId("save").addEventListener("click", () => run(save));
  byId("submit").addEventListener("click", () => run(submit));
  byId("approve").addEventListener("click", () => run(approve));
  byId("reject").addEventListener("click", () => run(reject));
  renderPo();
}

/** Show a one-time note saved by the upload page ("Filled in from the PDF..."). */
function takeUploadNote(id) {
  const key = `upload-note-${id}`;
  const saved = sessionStorage.getItem(key);
  sessionStorage.removeItem(key);
  try {
    return saved ? JSON.parse(saved) : null;
  } catch {
    return null;
  }
}

function lastEntry(action) {
  return [...current.po.history].reverse().find((entry) => entry.action === action);
}

function renderPo(flash) {
  const { po, me } = current;
  const editable = can("edit");
  document.title = `PO ${po.po_number || "(no number yet)"} · PEP Brands`;
  byId("title").replaceChildren(`PO ${po.po_number || "(no number yet)"}`, statusBadge(po.status), methodBadge(po.extraction_method));

  // Banners, most important first.
  const banners = [];
  if (flash) banners.push(banner(flash.kind, flash.text));
  const upload = takeUploadNote(po.id);
  if (po.extraction_method === "manual") {
    banners.push(banner("warning", editable ? MANUAL_NOTE : "This PDF couldn't be read automatically, so its details were typed in by hand.",
      upload && upload.detail));
  } else if (upload) {
    banners.push(banner("info", upload.note, upload.detail));
  }
  const rejected = lastEntry("REJECT");
  if (po.status === "REJECTED" && rejected) {
    banners.push(banner("error", `Rejected by ${rejected.actor} on ${formatWhen(rejected.at)}. Reason:`, rejected.remark));
  }
  const approved = lastEntry("APPROVE");
  if (po.status === "APPROVED" && approved) {
    banners.push(banner("success", `Approved by ${approved.actor} on ${formatWhen(approved.at)}.`, approved.remark));
  }
  if (po.status === "SUBMITTED" && po.created_by === me.id) {
    banners.push(banner("info", me.isApprover
      ? "You created this PO, so another approver must decide it."
      : "Waiting for an approver's decision. It can't be changed until then."));
  }
  const errors = po.checks.filter((issue) => issue.level === "error").length;
  if (editable && errors) {
    banners.push(banner("warning", `${errors} ${errors === 1 ? "thing needs" : "things need"} fixing before this PO can be submitted. They are marked in red below.`));
  }
  byId("banners").replaceChildren(...banners);

  // Header fields and line items: editable only if the server allows "edit".
  for (const name of HEADER_FIELDS) {
    const input = byId(name);
    input.value = name === "po_date" ? formatDate(po[name]) : name === "document_total" ? formatMoney(po[name]) : po[name] || "";
    input.readOnly = !editable;
  }
  const body = byId("lines").tBodies[0];
  body.replaceChildren(...po.lines.map((line) => lineRow(line, editable)));
  if (!po.lines.length && !editable) body.append(el("tr", {}, el("td", { colspan: "7", class: "empty" }, "No line items.")));
  numberLines();
  byId("add-line").hidden = !editable;
  byId("totals").textContent = po.totals_match === null
    ? ""
    : `The line totals add up to ${formatMoney(po.calculated_total)}, which ${po.totals_match ? "matches" : "does NOT match"} the PO total.`;
  showIssues(po.checks);

  // Buttons: only the actions the server says this user may take now.
  byId("save").hidden = !can("edit");
  byId("submit").hidden = !can("submit");
  byId("submit").textContent = po.status === "REJECTED" ? "Resubmit for approval" : "Submit for approval";
  byId("approve").hidden = !can("approve");
  byId("reject").hidden = !can("reject");
  byId("decision").hidden = !(can("approve") || can("reject"));
  byId("comment").value = "";
  byId("actions").hidden = !po.allowed_actions.length;

  byId("pdf-link").href = `${poPath()}/pdf`;
  byId("history").tBodies[0].replaceChildren(...po.history.map((entry) => el("tr", {},
    el("td", {}, formatWhen(entry.at)),
    el("td", {}, entry.actor),
    el("td", {}, ACTION_LABELS[entry.action] || entry.action),
    el("td", {}, entry.remark || ""))));
  byId("po").hidden = false;
}

function lineRow(line, editable) {
  const cells = LINE_COLUMNS.map((column) => {
    const input = el("input", { "data-column": column.key, "aria-label": column.label, autocomplete: "off" });
    input.value = column.format ? column.format(line[column.key]) : line[column.key] || "";
    input.readOnly = !editable;
    return el("td", { class: column.number ? "number" : null }, input);
  });
  const remove = editable
    ? el("button", {
      type: "button", class: "secondary small",
      onclick: (event) => { event.target.closest("tr").remove(); numberLines(); },
    }, "Remove")
    : null;
  return el("tr", {}, el("td", { class: "line-no" }), cells, el("td", {}, remove));
}

/** Number the rows and name each input "lines.<row>.<column>", the names the server uses in its checks. */
function numberLines() {
  [...byId("lines").tBodies[0].rows].forEach((row, index) => {
    const number = row.querySelector(".line-no");
    if (number) number.textContent = String(index + 1);
    row.querySelectorAll("[data-column]").forEach((input) => {
      input.dataset.field = `lines.${index}.${input.dataset.column}`;
    });
  });
}

/** Mark each problem on its own field: red border plus the server's message under it. */
function showIssues(issues) {
  document.querySelectorAll(".invalid").forEach((node) => node.classList.remove("invalid"));
  document.querySelectorAll(".field-error, .field-warning").forEach((node) => node.remove());
  for (const issue of issues) {
    const message = el("div", { class: issue.level === "warning" ? "field-warning" : "field-error" }, issue.message);
    const input = issue.field === "lines" ? null : document.querySelector(`[data-field="${CSS.escape(issue.field)}"]`);
    if (input) {
      if (issue.level !== "warning") input.classList.add("invalid");
      input.after(message);
    } else {
      byId("lines-message").append(message); // "Line items not checked", or a problem with a whole row
    }
  }
}

function collectBody() {
  const value = (name) => byId(name).value;
  const lines = [...byId("lines").tBodies[0].rows]
    .filter((row) => row.querySelector("[data-column]"))
    .map((row) => Object.fromEntries(LINE_COLUMNS.map((column) => [column.key, row.querySelector(`[data-column="${column.key}"]`).value])));
  return { po_number: value("po_number"), po_date: value("po_date"), vendor_name: value("vendor_name"), document_total: value("document_total"), lines };
}

/** Run one action at a time with the buttons disabled, and show any failure next to the fields. */
async function run(action) {
  if (current.busy) return;
  current.busy = true;
  const buttons = document.querySelectorAll("#actions button, #po-form button");
  buttons.forEach((button) => { button.disabled = true; });
  try {
    await action();
  } catch (error) {
    if (error.status !== 401) {
      byId("banners").prepend(banner("error", error.message));
      if (error.issues.length) showIssues(error.issues);
      byId("banners").scrollIntoView({ behavior: "smooth" });
    }
  } finally {
    current.busy = false;
    buttons.forEach((button) => { button.disabled = false; });
  }
}

async function putForm() {
  try {
    current.po = await api("PUT", poPath(), collectBody());
  } catch (error) {
    if (error.status === 409 && /^PO number .* already exists\.$/.test(error.message)) {
      error.issues = [{ field: "po_number", level: "error", message: error.message }];
    }
    throw error;
  }
}

async function save() {
  await putForm();
  renderPo({ kind: "success", text: "Saved." });
}

async function submit() {
  const resubmit = current.po.status === "REJECTED";
  if (can("edit")) await putForm(); // what gets submitted is exactly what is on the screen
  try {
    current.po = await api("POST", `${poPath()}/submit`, {});
  } catch (error) {
    renderPo(); // show the saved values with their red fields, then the reason it couldn't go
    throw error;
  }
  renderPo({ kind: "success", text: resubmit ? "Resubmitted for approval." : "Submitted for approval." });
}

async function decide(action, payload, doneText) {
  try {
    current.po = await api("POST", `${poPath()}/${action}`, payload);
  } catch (error) {
    if (error.status === 409) { // someone else decided first: show the PO as it is now
      current.po = await api("GET", poPath());
      renderPo();
    }
    throw error;
  }
  renderPo({ kind: "success", text: doneText });
}

async function approve() {
  const total = formatMoney(current.po.document_total);
  if (!window.confirm(`Approve PO ${current.po.po_number} for ${total}?`)) return;
  await decide("approve", { remark: byId("comment").value }, "Approved.");
}

async function reject() {
  const reason = byId("comment").value;
  if (!reason.trim()) { // the server refuses this too; saying so here saves a round trip
    throw new ApiError(422, "Please say why you are rejecting this PO.",
      [{ field: "reason", level: "error", message: "A reason is required to reject a PO." }]);
  }
  if (!window.confirm(`Reject PO ${current.po.po_number}?`)) return;
  await decide("reject", { reason }, "Rejected. The creator can now fix it and resubmit.");
}

/* ============================================================== Start the right page */

const PAGES = { login: loginPage, home: homePage, upload: uploadPage, po: poPage };

if (typeof document !== "undefined") { // (not in Node, where the formatting functions are tested)
  document.addEventListener("DOMContentLoaded", () => {
    const start = PAGES[document.body.dataset.page];
    if (!start) return;
    start().catch((error) => {
      if (error.status === 401) return; // already on the way to the login page
      const main = document.querySelector("main");
      main.prepend(banner("error", error.message || MESSAGES_BY_STATUS[500]));
    });
  });
}

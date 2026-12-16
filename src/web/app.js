// Invoice reader: upload queue for POST /extract, then review and correct the results.
{
  const MAX_BYTES = 10 * 1024 * 1024; // same limit as the service
  const PARALLEL = 2;
  const FIELDS = [
    ["vendor_name", "Vendor", "text"],
    ["vendor_tax_id", "Tax ID", "text"],
    ["invoice_number", "Invoice no.", "text"],
    ["invoice_date", "Date", "date"],
    ["currency", "Currency", "text"],
    ["subtotal", "Subtotal", "number"],
    ["vat_amount", "VAT", "number"],
    ["total", "Total", "number"],
  ];
  // Fake invoices served by the app: one clean, one wrong total, one missing its number.
  const SAMPLES = ["invoice-01.pdf", "invoice-03-bad-total.pdf", "invoice-07-no-number.pdf"];
  const REASONS = {
    "subtotal + vat != total": "Subtotal + VAT doesn't equal the total.",
  };

  const $ = (id) => document.getElementById(id);
  const drop = $("drop"), picker = $("picker"), list = $("list"), notice = $("notice");

  /**
   * status: queued | extracting | done | error
   * data: the /extract answer; checked: a person accepted it despite the flag;
   * corrected: a person changed fields; open: details expanded.
   */
  const items = [];
  let nextId = 1;

  // Read results survive a reload; the PDFs themselves are not stored.
  const STORE = "invoice-reader:v1";
  function persist() {
    try {
      const done = items.filter((i) => i.status === "done").map(({ file, ...rest }) => rest);
      localStorage.setItem(STORE, JSON.stringify(done));
    } catch { /* storage full or disabled: the list still works for this visit */ }
  }
  function restore() {
    try {
      const saved = JSON.parse(localStorage.getItem(STORE) || "[]");
      if (!Array.isArray(saved)) return;
      items.push(...saved.filter((i) => i && i.status === "done" && i.data));
      nextId = Math.max(0, ...items.map((i) => i.id)) + 1;
    } catch { /* unreadable: start empty */ }
  }

  const esc = (v) => String(v ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);
  const byId = (id) => items.find((i) => i.id === id);
  const fmtMoney = (n, cur) => n == null ? "—" : `${Number(n).toLocaleString(undefined, { minimumFractionDigits: 2, maximumFractionDigits: 2 })} ${cur ?? ""}`.trim();

  function showNotice(text) {
    notice.textContent = text;
    notice.hidden = !text;
  }

  function reasonText(reason) {
    if (reason.startsWith("missing: ")) return `Missing: ${reason.slice(9).replaceAll("_", " ")}.`;
    if (reason.startsWith("error: ")) return reason.slice(7);
    return REASONS[reason] ?? reason;
  }

  // ---- queue

  function addFiles(files) {
    const rejected = [];
    for (const file of files) {
      const isPdf = file.type === "application/pdf" || /\.pdf$/i.test(file.name);
      if (!isPdf) rejected.push(`${file.name}: not a PDF`);
      else if (file.size > MAX_BYTES) rejected.push(`${file.name}: larger than 10 MB`);
      else items.unshift({ id: nextId++, name: file.name, file, status: "queued" });
    }
    showNotice(rejected.length ? `Skipped ${rejected.join("; ")}.` : "");
    renderList();
    pump();
  }

  async function extract(item) {
    item.status = "extracting";
    renderItem(item);
    const body = new FormData();
    body.append("file", item.file, item.name);
    try {
      const res = await fetch("extract", { method: "POST", body });
      const json = await res.json().catch(() => ({}));
      if (!res.ok) throw new Error(json.detail || `server answered ${res.status}`);
      Object.assign(item, { data: json, status: "done", error: null, open: json.needs_review });
    } catch (err) {
      item.status = "error";
      item.error = err instanceof TypeError ? "Could not reach the server." : err.message;
    }
    if (byId(item.id)) renderItem(item); // it may have been removed meanwhile
    pump();
  }

  function pump() {
    const running = items.filter((i) => i.status === "extracting").length;
    const waiting = items.filter((i) => i.status === "queued").reverse(); // oldest first
    waiting.slice(0, Math.max(0, PARALLEL - running)).forEach(extract);
  }

  // ---- actions

  async function save(item, form) {
    const fields = {};
    for (const [key, , type] of FIELDS) {
      const raw = form.elements[key].value.trim();
      fields[key] = raw === "" ? null : type === "number" ? Number(raw) : key === "currency" ? raw.toUpperCase() : raw;
    }
    const button = form.querySelector("[data-action=save]");
    button.disabled = true;
    button.textContent = "Checking…";
    try {
      const res = await fetch("validate", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(fields) });
      const json = await res.json().catch(() => ({}));
      if (!res.ok) throw new Error(res.status === 422 ? "Some values are not valid (check the date and amounts)." : `server answered ${res.status}`);
      Object.assign(item.data, fields, json);
      item.corrected = true;
      item.checked = false;
      item.saveError = null;
      item.open = json.needs_review;
    } catch (err) {
      item.saveError = err instanceof TypeError ? "Could not reach the server." : err.message;
    }
    renderItem(item);
  }

  function act(item, action, form) {
    if (action === "save") return save(item, form);
    if (action === "accept") { item.checked = true; item.open = false; }
    if (action === "retry") { item.status = "queued"; item.error = null; pump(); }
    if (action === "pdf") { window.open(URL.createObjectURL(item.file), "_blank", "noopener"); return; }
    if (action === "remove") { items.splice(items.indexOf(item), 1); renderList(); return; }
    renderItem(item);
  }

  function exportCsv() {
    const done = items.filter((i) => i.status === "done").reverse(); // upload order
    const status = { ok: "approved", checked: "accepted_by_reviewer", review: "needs_review" };
    const header = ["file", ...FIELDS.map(([key]) => key), "status", "review_reason", "corrected_by_person"];
    const rows = done.map((i) => [i.name, ...FIELDS.map(([key]) => i.data[key]), status[state(i)], i.data.review_reason, i.corrected ? "yes" : "no"]);
    const cell = (v) => {
      let s = String(v ?? "");
      // Text read from a PDF is untrusted: keep spreadsheets from running it as a formula.
      if (typeof v === "string" && /^[=+\-@\t\r]/.test(s)) s = "'" + s;
      return /[",\n\r]/.test(s) ? `"${s.replaceAll('"', '""')}"` : s;
    };
    const csv = [header, ...rows].map((r) => r.map(cell).join(",")).join("\r\n");
    // The BOM makes Excel read the file as UTF-8 (Turkish characters).
    const url = URL.createObjectURL(new Blob(["\ufeff" + csv], { type: "text/csv;charset=utf-8" }));
    const a = Object.assign(document.createElement("a"), { href: url, download: `invoices-${new Date().toLocaleDateString("sv")}.csv` });
    document.body.append(a);
    a.click();
    a.remove();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
  }

  async function loadSamples() {
    const button = $("samples");
    button.disabled = true;
    try {
      const files = await Promise.all(SAMPLES.map(async (name) => {
        const res = await fetch(`samples/${name}`);
        if (!res.ok) throw new Error(`${name}: ${res.status}`);
        return new File([await res.blob()], name, { type: "application/pdf" });
      }));
      addFiles(files);
    } catch (err) {
      showNotice(`Could not load the sample invoices (${err.message}).`);
    } finally {
      button.disabled = false;
    }
  }

  function clearAll() {
    if (!confirm("Remove all invoices from this list?")) return;
    items.length = 0;
    showNotice("");
    renderList();
  }

  // ---- rendering

  function state(item) {
    if (item.status !== "done") return item.status;
    if (!item.data.needs_review) return "ok";
    return item.checked ? "checked" : "review";
  }

  function badge(item) {
    return {
      queued: `<span class="badge queued">Queued</span>`,
      extracting: `<span class="badge extracting"><span class="spin" aria-hidden="true"></span>Reading…</span>`,
      error: `<span class="badge error">Failed</span>`,
      ok: `<span class="badge ok">${item.corrected ? "Approved after fix" : "Approved"}</span>`,
      review: `<span class="badge review">Needs review</span>`,
      checked: `<span class="badge checked">Accepted by you</span>`,
    }[state(item)];
  }

  function form(item) {
    const d = item.data;
    const inputs = FIELDS.map(([key, label, type]) => `
      <label class="field"><span>${label}</span>
        <input name="${key}" type="${type}" ${type === "number" ? 'step="0.01" inputmode="decimal"' : ""}
          ${key === "currency" ? 'maxlength="3" autocapitalize="characters"' : ""} value="${esc(d[key])}">
      </label>`).join("");
    const review = state(item) === "review";
    return `
      <form class="fields" data-id="${item.id}">
        <div class="grid">${inputs}</div>
        ${item.saveError ? `<p class="item-msg error" role="alert">${esc(item.saveError)}</p>` : ""}
        <div class="actions">
          <button type="submit" class="primary" data-action="save">Save changes</button>
          ${review ? `<button type="button" data-action="accept">Accept as is</button>` : ""}
          ${item.file ? `<button type="button" data-action="pdf">View PDF</button>` : ""}
          <button type="button" class="ghost" data-action="remove">Remove</button>
        </div>
      </form>`;
  }

  function body(item) {
    if (item.status === "error") {
      return `<p class="item-msg error">${esc(item.error)}</p>
        <div class="actions"><button type="button" data-action="retry">Retry</button>
        <button type="button" class="ghost" data-action="remove">Remove</button></div>`;
    }
    if (item.status !== "done") return "";
    const d = item.data;
    const why = d.needs_review ? `<p class="why">${esc(reasonText(d.review_reason))}</p>` : "";
    return `
      ${why}
      <dl class="summary">
        <div><dt>Vendor</dt><dd>${esc(d.vendor_name ?? "—")}</dd></div>
        <div><dt>Invoice no.</dt><dd>${esc(d.invoice_number ?? "—")}</dd></div>
        <div><dt>Date</dt><dd>${esc(d.invoice_date ?? "—")}</dd></div>
        <div><dt>Total</dt><dd>${esc(fmtMoney(d.total, d.currency))}</dd></div>
      </dl>
      <details ${item.open ? "open" : ""}><summary>All fields</summary>${form(item)}</details>`;
  }

  function itemHtml(item) {
    return `<li class="item ${state(item)}" data-id="${item.id}">
      <div class="item-head"><span class="item-name">${esc(item.name)}</span>${badge(item)}</div>
      ${body(item)}
    </li>`;
  }

  function renderItem(item) {
    const el = list.querySelector(`li[data-id="${item.id}"]`);
    if (el) el.outerHTML = itemHtml(item);
    renderCount();
  }

  function renderList() {
    list.innerHTML = items.map(itemHtml).join("");
    renderCount();
  }

  function renderCount() {
    $("empty").hidden = items.length > 0;
    const review = items.filter((i) => state(i) === "review").length;
    $("count").textContent = items.length ? `(${items.length}${review ? ` · ${review} to review` : ""})` : "";
    $("export").disabled = !items.some((i) => i.status === "done");
    $("clear").disabled = items.length === 0 || items.some((i) => i.status === "extracting");
    persist();
  }

  // ---- events

  $("export").addEventListener("click", exportCsv);
  $("samples").addEventListener("click", loadSamples);
  $("clear").addEventListener("click", clearAll);
  picker.addEventListener("change", () => { addFiles(picker.files); picker.value = ""; });
  for (const type of ["dragenter", "dragover"]) {
    drop.addEventListener(type, (e) => { e.preventDefault(); drop.classList.add("over"); });
  }
  for (const type of ["dragleave", "drop"]) {
    drop.addEventListener(type, () => drop.classList.remove("over"));
  }
  drop.addEventListener("drop", (e) => { e.preventDefault(); addFiles(e.dataTransfer.files); });
  // A file dropped outside the drop zone would otherwise replace the page.
  window.addEventListener("dragover", (e) => e.preventDefault());
  window.addEventListener("drop", (e) => e.preventDefault());

  list.addEventListener("click", (e) => {
    const button = e.target.closest("button[data-action]");
    if (!button || button.type === "submit") return;
    const item = byId(Number(button.closest("li").dataset.id));
    if (item) act(item, button.dataset.action, button.closest("form"));
  });
  list.addEventListener("submit", (e) => {
    e.preventDefault();
    const item = byId(Number(e.target.dataset.id));
    if (item) act(item, "save", e.target);
  });
  list.addEventListener("toggle", (e) => {
    const item = byId(Number(e.target.closest("li")?.dataset.id));
    if (item) item.open = e.target.open;
  }, true);

  restore();
  renderList();
}

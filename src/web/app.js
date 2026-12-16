// Invoice reader: upload queue for POST /extract.
{
  const MAX_BYTES = 10 * 1024 * 1024; // same limit as the service
  const PARALLEL = 2;

  const $ = (id) => document.getElementById(id);
  const drop = $("drop"), picker = $("picker"), list = $("list"), notice = $("notice");

  /** @type {{id:number,name:string,file:Blob,status:string,error?:string,data?:object}[]} */
  const items = [];
  let nextId = 1;

  const esc = (v) => String(v ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);

  function showNotice(text) {
    notice.textContent = text;
    notice.hidden = !text;
  }

  function addFiles(files) {
    const rejected = [];
    for (const file of files) {
      const isPdf = file.type === "application/pdf" || /\.pdf$/i.test(file.name);
      if (!isPdf) rejected.push(`${file.name}: not a PDF`);
      else if (file.size > MAX_BYTES) rejected.push(`${file.name}: larger than 10 MB`);
      else items.unshift({ id: nextId++, name: file.name, file, status: "queued" });
    }
    showNotice(rejected.length ? `Skipped ${rejected.join("; ")}.` : "");
    render();
    pump();
  }

  async function extract(item) {
    item.status = "extracting";
    render();
    const body = new FormData();
    body.append("file", item.file, item.name);
    try {
      const res = await fetch("extract", { method: "POST", body });
      const json = await res.json().catch(() => ({}));
      if (!res.ok) throw new Error(json.detail || `server answered ${res.status}`);
      item.data = json;
      item.status = "done";
    } catch (err) {
      item.status = "error";
      item.error = err instanceof TypeError ? "could not reach the server" : err.message;
    }
    render();
    pump();
  }

  function pump() {
    const running = items.filter((i) => i.status === "extracting").length;
    const waiting = items.filter((i) => i.status === "queued").reverse(); // oldest first
    waiting.slice(0, Math.max(0, PARALLEL - running)).forEach(extract);
  }

  function badge(item) {
    if (item.status === "queued") return `<span class="badge queued">Queued</span>`;
    if (item.status === "extracting") return `<span class="badge extracting"><span class="spin" aria-hidden="true"></span>Reading…</span>`;
    if (item.status === "error") return `<span class="badge error">Failed</span>`;
    return item.data.needs_review ? `<span class="badge review">Needs review</span>` : `<span class="badge ok">Approved</span>`;
  }

  function body(item) {
    if (item.status === "error") return `<p class="item-msg error">${esc(item.error)}</p>`;
    if (item.status !== "done") return "";
    const d = item.data;
    return `<p class="item-msg">${esc(d.vendor_name)} · ${esc(d.invoice_number)} · ${esc(d.total)} ${esc(d.currency)}</p>`;
  }

  function render() {
    $("empty").hidden = items.length > 0;
    $("count").textContent = items.length ? `(${items.length})` : "";
    list.innerHTML = items.map((item) => `
      <li class="item" data-id="${item.id}">
        <div class="item-head"><span class="item-name">${esc(item.name)}</span>${badge(item)}</div>
        ${body(item)}
      </li>`).join("");
  }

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

  render();
}

"use strict";
// P-touch Etiketten – Editor. Relative URLs, damit alles hinter dem Ingress-Pfad läuft.

const $ = (sel, el = document) => el.querySelector(sel);
const DRAFT_KEY = "ptouch-draft-v2";

const TYPE_NAMES = { text: "Text", barcode: "Barcode", qr: "QR-Code", image: "Bild", line: "Linie", spacer: "Abstand",
  icon: "Symbol", stack: "Tabelle" };

const DEFAULTS = {
  text: () => ({ type: "text", text: "", font: "", size: 0, bold: false, italic: false, underline: false,
    strike: false, align: "center", spacing: 1, rotate: 0, invert: false }),
  barcode: () => ({ type: "barcode", symbology: "code128", data: "", module: 2, height: 100, show_text: true, quiet: true }),
  qr: () => ({ type: "qr", data: "", ecc: "M", size: 100, border: 1 }),
  image: () => ({ type: "image", src: "", scale: 100, threshold: 50, dither: false, contrast: 0, rotate: 0, invert_image: false }),
  line: () => ({ type: "line", thickness: 2, padding: 1 }),
  spacer: () => ({ type: "spacer", width: 3 }),
  icon: () => ({ type: "icon", icon: "printer", scale: 100 }),
  stack: () => ({ type: "stack", border: "grid", line_width: 2, width: 0, invert: false,
    rows: [{ kind: "text", text: "", bold: true }, { kind: "text", text: "" }] }),
};
let iconList = [];
const iconOptions = () => iconList.map((i) => [i.id, i.label]);

const newLabel = () => ({ tape: "auto", length: 0, margin: 2, gap: 2, align: "center", frame: "none",
  frame_width: 2, invert: false, blocks: [DEFAULTS.text()] });

let state = {
  label: newLabel(),
  print: { copies: 1, start: 1, count: 5, step: 1, cut: "full", mirror: false },
  series: { mode: "off" },
  page: 0,
  collapsed: {},
};
let meta = { tapes: [], barcodes: [], cut_modes: [] };
let fontList = [];
let printerStatus = null;
let lastPreview = null;

// --------------------------------------------------------------------------- //
// API
// --------------------------------------------------------------------------- //
async function api(path, opts = {}) {
  const init = { ...opts };
  if (opts.json !== undefined) {
    init.method = opts.method || "POST";
    init.headers = { "Content-Type": "application/json" };
    init.body = JSON.stringify(opts.json);
  }
  const res = await fetch(path, init);
  let data = {};
  try { data = await res.json(); } catch { /* leer */ }
  if (!res.ok || data.ok === false) throw new Error(data.error || `${res.status} ${res.statusText}`);
  return data;
}

// --------------------------------------------------------------------------- //
// Formular-Bausteine
// --------------------------------------------------------------------------- //
function field(def, obj, onChange) {
  const wrap = document.createElement("label");
  wrap.className = "field" + (def.wide ? " wide" : "") + (def.type === "checkbox" ? " check" : "");
  const cap = document.createElement("span");
  cap.textContent = def.label;
  let input;
  const val = obj[def.key];
  switch (def.type) {
    case "textarea":
      input = document.createElement("textarea");
      input.value = val ?? "";
      input.rows = def.rows || 2;
      if (def.placeholder) input.placeholder = def.placeholder;
      break;
    case "select":
      input = document.createElement("select");
      for (const [v, t] of def.options()) {
        const o = document.createElement("option");
        o.value = v; o.textContent = t;
        input.appendChild(o);
      }
      input.value = String(val ?? "");
      if (input.value !== String(val ?? "") && input.options.length) {
        // unbekannter Wert (z. B. Schrift nicht mehr vorhanden) trotzdem zeigen
        const o = document.createElement("option"); o.value = val; o.textContent = `${val} (fehlt)`;
        input.appendChild(o); input.value = val;
      }
      break;
    case "checkbox":
      input = document.createElement("input");
      input.type = "checkbox";
      input.checked = !!val;
      break;
    case "file":
      input = document.createElement("input");
      input.type = "file";
      input.accept = def.accept || "";
      break;
    default:
      input = document.createElement("input");
      input.type = def.type || "text";
      input.value = val ?? "";
      for (const k of ["min", "max", "step", "placeholder"]) if (def[k] !== undefined) input[k] = def[k];
  }
  input.addEventListener(def.type === "checkbox" || def.type === "select" || def.type === "file" ? "change" : "input", async () => {
    let v;
    if (def.type === "checkbox") v = input.checked;
    else if (def.type === "number") v = input.value === "" ? 0 : Number(input.value);
    else if (def.type === "file") { v = await def.read(input.files[0]); if (v === undefined) return; }
    else v = input.value;
    if (def.parse) v = def.parse(v);
    obj[def.key] = v;
    onChange(def);
  });
  if (def.type === "checkbox") { wrap.append(input, cap); } else { wrap.append(cap, input); }
  if (def.extra) wrap.appendChild(def.extra(obj));
  return wrap;
}

function fill(container, defs, obj, onChange) {
  container.replaceChildren(...defs.filter((d) => !d.when || d.when(obj)).map((d) => field(d, obj, onChange)));
}

const fontOptions = () => [["", "Standard (DejaVu Sans)"], ...fontList.map((f) => [f.family, f.family])];
const alignOptions = () => [["left", "Links"], ["center", "Mitte"], ["right", "Rechts"]];
const rotateOptions = () => [["0", "0°"], ["90", "90°"], ["180", "180°"], ["270", "270°"]];

function tapeOptions() {
  const detected = printerStatus && printerStatus.ok ? ` (erkannt: ${printerStatus.tape_label})` : "";
  return [["auto", "Automatisch" + detected], ...meta.tapes.map((t) => [String(t.mm), t.label])];
}

const LABEL_FIELDS = [
  { key: "tape", label: "Bandbreite", type: "select", options: tapeOptions },
  { key: "length", label: "Länge (mm, 0 = auto)", type: "number", min: 0, max: 1000, step: 1 },
  { key: "margin", label: "Rand links/rechts (mm)", type: "number", min: 0, max: 30, step: 0.5 },
  { key: "gap", label: "Abstand zw. Blöcken (mm)", type: "number", min: 0, max: 50, step: 0.5 },
  { key: "align", label: "Ausrichtung", type: "select", options: alignOptions },
  { key: "frame", label: "Rahmen", type: "select", options: () => [["none", "Kein"], ["box", "Rechteck"], ["round", "Abgerundet"]] },
  { key: "frame_width", label: "Rahmenstärke (Punkte)", type: "number", min: 1, max: 10, when: (o) => o.frame !== "none" },
  { key: "invert", label: "Invertiert (weiß auf schwarz)", type: "checkbox" },
];

const PRINT_FIELDS = [
  { key: "copies", label: "Anzahl", type: "number", min: 1, max: 100 },
  { key: "cut", label: "Schneiden", type: "select", options: () => [
    ["full", "Nach jedem Etikett"], ["chain", "Kettendruck (Band sparen)"],
    ["strip", "Ein Streifen mit Schnittlinien"], ["half", "Halbschnitt (falls unterstützt)"], ["none", "Nicht schneiden"]] },
  { key: "mirror", label: "Spiegeln", type: "checkbox" },
];

const NUMBER_FIELDS = [
  { key: "start", label: "Erste Nummer", type: "number" },
  { key: "count", label: "Wie viele Etiketten", type: "number", min: 1, max: 100 },
  { key: "step", label: "Schrittweite", type: "number" },
];

async function readImage(file) {
  if (!file) return undefined;
  const url = await new Promise((resolve, reject) => {
    const r = new FileReader();
    r.onload = () => resolve(r.result); r.onerror = reject; r.readAsDataURL(file);
  });
  // große Fotos verkleinern: mehr als ~600 px Höhe braucht das 24-mm-Band (128 Punkte) nie
  const img = new Image();
  const ok = await new Promise((res) => { img.onload = () => res(true); img.onerror = () => res(false); img.src = url; });
  if (!ok) {
    // Browser kennt das Format nicht (z. B. HEIC am PC): auf dem Server umwandeln
    const fd = new FormData(); fd.append("file", file);
    try { return (await api("api/image", { method: "POST", body: fd })).src; }
    catch (e) { alertMsg(e.message); return undefined; }
  }
  const max = 1200;
  if (img.width <= max && img.height <= max && url.length < 1_500_000 && !/heic|heif/i.test(file.type)) return url;
  const s = Math.min(1, max / Math.max(img.width, img.height));
  const c = document.createElement("canvas");
  c.width = Math.round(img.width * s); c.height = Math.round(img.height * s);
  const ctx = c.getContext("2d");
  ctx.fillStyle = "#fff"; ctx.fillRect(0, 0, c.width, c.height);
  ctx.drawImage(img, 0, 0, c.width, c.height);
  return c.toDataURL("image/png");
}

const BLOCK_FIELDS = {
  text: [
    { key: "text", label: "Text (mehrere Zeilen möglich)", type: "textarea", wide: true, rows: 2,
      placeholder: "z. B. Sicherung F12\nKüche Steckdosen" },
    { key: "font", label: "Schrift", type: "select", options: fontOptions },
    { key: "size", label: "Größe (pt, 0 = auto)", type: "number", min: 0, max: 200, step: 1 },
    { key: "align", label: "Zeilen ausrichten", type: "select", options: alignOptions },
    { key: "spacing", label: "Zeilenabstand", type: "number", min: 0.6, max: 3, step: 0.1 },
    { key: "rotate", label: "Drehung", type: "select", options: rotateOptions, parse: Number },
    { key: "bold", label: "Fett", type: "checkbox" },
    { key: "italic", label: "Kursiv", type: "checkbox" },
    { key: "underline", label: "Unterstrichen", type: "checkbox" },
    { key: "strike", label: "Durchgestrichen", type: "checkbox" },
    { key: "invert", label: "Invertiert", type: "checkbox" },
  ],
  barcode: [
    { key: "data", label: "Daten", type: "text", wide: true, placeholder: "z. B. 4006381333931" },
    { key: "symbology", label: "Typ", type: "select", options: () => meta.barcodes.map((b) => [b.id, b.name]) },
    { key: "module", label: "Strichbreite (Punkte)", type: "number", min: 1, max: 8 },
    { key: "height", label: "Höhe (%)", type: "number", min: 20, max: 100, step: 5 },
    { key: "show_text", label: "Klartext", type: "checkbox" },
    { key: "quiet", label: "Ruhezone", type: "checkbox" },
  ],
  qr: [
    { key: "data", label: "Inhalt (Text, URL, WLAN …)", type: "textarea", wide: true, rows: 2,
      placeholder: "https://… oder WIFI:T:WPA;S:MeinNetz;P:geheim;;" },
    { key: "ecc", label: "Fehlerkorrektur", type: "select",
      options: () => [["L", "L (7 %)"], ["M", "M (15 %)"], ["Q", "Q (25 %)"], ["H", "H (30 %)"]] },
    { key: "size", label: "Größe (%)", type: "number", min: 20, max: 100, step: 5 },
    { key: "border", label: "Rand (Module)", type: "number", min: 0, max: 4 },
  ],
  image: [
    { key: "src", label: "Bilddatei (PNG, JPEG, HEIC …)", type: "file", accept: "image/*,.heic,.heif", wide: true, read: readImage,
      extra: (o) => { const i = document.createElement("img"); i.className = "thumb"; if (o.src) i.src = o.src; else i.hidden = true; return i; } },
    { key: "scale", label: "Höhe (%)", type: "number", min: 10, max: 100, step: 5 },
    { key: "threshold", label: "Schwellwert (%)", type: "number", min: 1, max: 99, when: (o) => !o.dither },
    { key: "contrast", label: "Kontrast", type: "number", min: -100, max: 100, step: 10 },
    { key: "rotate", label: "Drehung", type: "select", options: rotateOptions, parse: Number },
    { key: "dither", label: "Graustufen rastern (Foto)", type: "checkbox" },
    { key: "invert_image", label: "Bild invertieren", type: "checkbox" },
  ],
  line: [
    { key: "thickness", label: "Stärke (Punkte)", type: "number", min: 1, max: 20 },
    { key: "padding", label: "Abstand (mm)", type: "number", min: 0, max: 20, step: 0.5 },
  ],
  spacer: [{ key: "width", label: "Breite (mm)", type: "number", min: 0.5, max: 200, step: 0.5 }],
  icon: [
    { key: "icon", label: "Symbol", type: "select", options: iconOptions, wide: true,
      extra: (o) => { const i = document.createElement("img"); i.className = "icon-thumb"; i.alt = "";
        i.src = `api/icons/${encodeURIComponent(o.icon)}.png`; return i; } },
    { key: "scale", label: "Höhe (%)", type: "number", min: 10, max: 100, step: 5 },
    { key: "invert", label: "Invertiert", type: "checkbox" },
  ],
  stack: [
    { key: "border", label: "Linien", type: "select",
      options: () => [["grid", "Tabelle mit Rahmen"], ["lines", "nur zwischen Zeilen"], ["none", "keine"]] },
    { key: "line_width", label: "Linienstärke (Punkte)", type: "number", min: 1, max: 8, when: (o) => o.border !== "none" },
    { key: "width", label: "Breite (mm, 0 = auto)", type: "number", min: 0, max: 300, step: 1 },
    { key: "invert", label: "Ganze Tabelle invertiert", type: "checkbox" },
  ],
};

const WEIGHTS = [["0.6", "klein"], ["1", "normal"], ["1.5", "groß"], ["2", "sehr groß"]];
const ROW_FIELDS = [
  { key: "kind", label: "Art", type: "select",
    options: () => [["text", "Text"], ["barcode", "Barcode"], ["qr", "QR-Code"], ["icon", "Symbol"]] },
  { key: "text", label: "Inhalt", type: "text", when: (r) => r.kind !== "icon", placeholder: "Text, {n}, {date} …" },
  { key: "text", label: "Symbol", type: "select", options: iconOptions, when: (r) => r.kind === "icon" },
  { key: "weight", label: "Höhe", type: "select", parse: Number, options: () => WEIGHTS },
  { key: "align", label: "Ausrichtung", type: "select", options: alignOptions, when: (r) => !r.kind || r.kind === "text" },
  { key: "bold", label: "Fett", type: "checkbox", when: (r) => !r.kind || r.kind === "text" },
  { key: "invert", label: "Weiß auf Schwarz", type: "checkbox" },
];

function rowsEditor(b, onChange) {
  const wrap = document.createElement("div");
  wrap.className = "rows";
  b.rows = b.rows || [];
  b.rows.forEach((r, i) => {
    r.kind = r.kind || "text";
    const view = { ...r, weight: String(r.weight ?? 1), align: r.align || "center" };
    const item = document.createElement("div");
    item.className = "row-item";
    const head = document.createElement("div");
    head.className = "row-head";
    const t = document.createElement("strong"); t.textContent = `Zeile ${i + 1}`;
    const sp = document.createElement("span"); sp.className = "spacer";
    head.append(t, sp);
    for (const [act, label, title] of [["up", "↑", "Nach oben"], ["down", "↓", "Nach unten"], ["del", "✕", "Zeile entfernen"]]) {
      const btn = document.createElement("button");
      btn.className = "ghost icon" + (act === "del" ? " danger" : ""); btn.textContent = label; btn.title = title;
      btn.disabled = (act === "up" && i === 0) || (act === "down" && i === b.rows.length - 1) || (act === "del" && b.rows.length === 1);
      btn.onclick = () => {
        if (act === "del") b.rows.splice(i, 1);
        if (act === "up") [b.rows[i - 1], b.rows[i]] = [b.rows[i], b.rows[i - 1]];
        if (act === "down") [b.rows[i + 1], b.rows[i]] = [b.rows[i], b.rows[i + 1]];
        renderBlocks(); onChange();
      };
      head.appendChild(btn);
    }
    const grid = document.createElement("div"); grid.className = "grid";
    fill(grid, ROW_FIELDS, view, (def) => {
      r[def.key] = view[def.key];
      if (def.key === "kind") {
        if (view.kind === "icon" && !iconList.some((x) => x.id === r.text)) r.text = "printer";
        if (view.kind !== "icon" && iconList.some((x) => x.id === r.text)) r.text = "";
        renderBlocks();
      }
      onChange();
    });
    item.append(head, grid);
    wrap.appendChild(item);
  });
  if (b.rows.length < 6) {
    const add = document.createElement("button");
    add.textContent = "+ Zeile"; add.className = "add-row-btn";
    add.onclick = () => { b.rows.push({ kind: "text", text: "" }); renderBlocks(); onChange(); };
    wrap.appendChild(add);
  }
  return wrap;
}

function summary(b) {
  if (b.type === "text") return (b.text || "").split("\n").filter(Boolean).join(" / ");
  if (b.type === "barcode" || b.type === "qr") return b.data || "";
  if (b.type === "spacer") return `${b.width} mm`;
  if (b.type === "icon") return (iconList.find((i) => i.id === b.icon) || {}).label || b.icon || "";
  if (b.type === "stack") return (b.rows || []).map((r) => r.kind === "icon" ? `[${r.text}]` : r.text).filter(Boolean).join(" / ");
  return "";
}

// --------------------------------------------------------------------------- //
// Darstellung
// --------------------------------------------------------------------------- //
function renderLabelFields() {
  const onChange = (def) => { if (def.key === "frame") renderLabelFields(); changed(); };
  const view = { ...state.label, tape: String(state.label.tape) };
  fill($("#labelFields"), LABEL_FIELDS, view, (def) => {
    state.label[def.key] = def.key === "tape" && view.tape !== "auto" ? Number(view.tape) : view[def.key];
    onChange(def);
  });
}

function renderPrintFields() {
  const defs = PRINT_FIELDS.map((d) => d.key === "copies" && state.series.mode !== "off"
    ? { ...d, label: "Anzahl je Etikett" } : d);
  fill($("#printFields"), defs, state.print, () => changed());
  renderSeries();
}

// --------------------------------------------------------------------------- //
// Mehrere Etiketten: „Jede Zeile eins“ (die Zeilen des ersten Textes) oder Nummern
// --------------------------------------------------------------------------- //
function detectSep(line) {
  let best = null, max = 0;
  for (const sep of ["\t", ";", ","]) {
    const n = line.split(sep).length - 1;
    if (n > max) { max = n; best = sep; }
  }
  return best;
}

function splitRow(line, sep) {
  // einfache CSV-Felder, auch "in Anführungszeichen; mit Trennzeichen"
  const out = []; let cur = "", q = false;
  for (let i = 0; i < line.length; i++) {
    const ch = line[i];
    if (q) {
      if (ch === '"' && line[i + 1] === '"') { cur += '"'; i++; }
      else if (ch === '"') q = false;
      else cur += ch;
    } else if (ch === '"' && cur.trim() === "") { q = true; cur = ""; }
    else if (ch === sep) { out.push(cur.trim()); cur = ""; }
    else cur += ch;
  }
  out.push(cur.trim());
  return out;
}

const lineBreaks = (v) => String(v).replace(/\s*\|\s*/g, "\n");
/** Im Modus „Jede Zeile eins“ ist der erste Text-Block die Liste. */
const listHolder = (label) => label.blocks.findIndex((b) => b.type === "text");
const listLines = (text) => String(text || "").split(/\r?\n/).map((l) => l.trim()).filter(Boolean);

const usesVar = (label, names) => label.blocks.some((b) =>
  names.some((n) => new RegExp(`\\{${n}(:[^{}]*)?\\}`).test(`${b.text || ""} ${b.data || ""} ${
    (b.rows || []).map((r) => r.text || "").join(" ")}`)));

/** Nummern ohne {n} im Inhalt: an den ersten Text anhängen (sonst Barcode/QR, sonst neuer Text). */
function withNumber(label) {
  const blocks = label.blocks.map((b) => ({ ...b }));
  const t = blocks.find((b) => b.type === "text");
  const code = blocks.find((b) => b.type === "barcode" || b.type === "qr");
  if (t && t.text.trim()) t.text = `${t.text} {n}`;
  else if (t) t.text = "{n}";
  else if (code) code.data = "{n}";
  else blocks.unshift({ ...DEFAULTS.text(), text: "{n}" });
  return { ...label, blocks };
}

function seriesPlan(label) {
  const mode = state.series.mode;
  if (mode === "list") {
    const i = listHolder(label);
    if (i < 0) return { rows: [], label };
    const rows = listLines(label.blocks[i].text).map((l) => ({ wert: lineBreaks(l) }));
    if (!rows.length) return { rows, label };  // leere Liste: Vorschau ohne „{wert}“
    const blocks = label.blocks.map((b, j) => (j === i ? { ...b, text: "{wert}" } : b));
    return { rows, label: { ...label, blocks } };
  }
  if (mode === "numbers") {
    const has = usesVar(label, ["n"]);
    return { auto: !has, label: has ? label : withNumber(label) };
  }
  return splitCut(label);
}

// {cut} im Text: an dieser Stelle schneiden, also mehrere Etiketten in einem Druck
const CUT_RE = /\{cut\}/i;
function splitCut(label) {
  const i = label.blocks.findIndex((b) => b.type === "text" && CUT_RE.test(b.text || ""));
  if (i < 0) return { label };
  const rows = b2rows(label.blocks[i].text);
  const blocks = label.blocks.map((b, j) => (j === i ? { ...b, text: "{wert}" } : b));
  return { rows, label: { ...label, blocks }, cut: true };
}
function b2rows(text) {
  return text.split(/\{cut\}/i).map((t) => t.replace(/^\n+|\n+$/g, "")).filter((t) => t.trim()).map((t) => ({ wert: t }));
}

function setSeriesMode(mode) {
  state.series.mode = mode; state.page = 0;
  if (mode === "list" && listHolder(state.label) < 0) state.label.blocks.unshift(DEFAULTS.text());
  renderBlocks(); renderPrintFields(); changed();
  if (mode === "list") {
    const i = listHolder(state.label);
    const ta = $("#blocks").children[i] && $("#blocks").children[i].querySelector("textarea");
    // am Handy nicht automatisch fokussieren (Tastatur/Zoom), am PC schon
    if (ta && !matchMedia("(pointer: coarse)").matches) { ta.focus({ preventScroll: true }); ta.setSelectionRange(ta.value.length, ta.value.length); }
  }
}

function renderSeries() {
  const mode = state.series.mode;
  document.querySelectorAll("#seriesMode button").forEach((b) => {
    b.classList.toggle("active", b.dataset.mode === mode);
    b.setAttribute("aria-checked", String(b.dataset.mode === mode));
  });
  $("#seriesFileBtn").hidden = mode !== "list";
  $("#seriesNumbers").hidden = mode !== "numbers";
  if (mode === "numbers") fill($("#seriesNumbers"), NUMBER_FIELDS, state.print, () => { updateSeriesHint(); changed(); });
  updateSeriesHint();
}

function updateSeriesHint() {
  const hint = $("#seriesHint");
  const mode = state.series.mode;
  const plan = seriesPlan(cleanLabel());
  hint.hidden = mode === "off" && !plan.cut;
  if (mode === "off") {
    if (plan.cut) hint.textContent = `${plan.rows.length} Etiketten durch {cut}, alle in einem Druck. Mit Schneiden „Ein Streifen mit Schnittlinien“ wird nur eine gestrichelte Linie gedruckt.`;
    return;
  }
  if (mode === "list") {
    const n = plan.rows.length;
    hint.textContent = `${n} Etikett${n === 1 ? "" : "en"}: jede Zeile im ersten Text wird ein eigenes Etikett. `
      + "Mit | bekommt ein Etikett zwei Zeilen, z. B. „Küche|Licht“. Platzhalter wie {date} gehen auch.";
  } else {
    const p = state.print;
    const last = Number(p.start) + (Number(p.count) - 1) * Number(p.step || 1);
    hint.textContent = `Nummern ${p.start} bis ${last}. ` + (plan.auto ? "Die Nummer wird an den ersten Text angehängt."
      : "Die Nummer steht dort, wo {n} im Inhalt steht (z. B. {n:03d} für 001).");
  }
}

/** CSV/TXT in den ersten Text laden; Spalten werden zu Zeilen auf dem Etikett. */
async function loadSeriesFile(file) {
  if (!file) return;
  const buf = await file.arrayBuffer();
  let text = new TextDecoder("utf-8").decode(buf);
  if (text.includes("\ufffd")) text = new TextDecoder("windows-1252").decode(buf); // Excel-CSV
  const lines = text.replace(/^\ufeff/, "").split(/\r?\n/).filter((l) => l.trim());
  const sep = lines.length ? detectSep(lines[0]) : null;
  const out = lines.map((l) => (sep ? splitRow(l, sep).filter(Boolean).join("|") : l.trim()));
  let i = listHolder(state.label);
  if (i < 0) { state.label.blocks.unshift(DEFAULTS.text()); i = 0; }
  state.label.blocks[i].text = out.join("\n");
  state.page = 0;
  renderBlocks(); changed();
}

/** Liste aus Vorlagen/Entwürfen bis v0.6.0 ({wert} + eigene Liste) in den ersten Text übernehmen. */
function adoptListText(label, text) {
  if (!text) return label;
  const blocks = (label.blocks || []).map((b) => ({ ...b }));
  const t = blocks.find((b) => b.type === "text");
  if (t) t.text = text; else blocks.unshift({ ...DEFAULTS.text(), text });
  return { ...label, blocks };
}

function renderBlocks() {
  const list = $("#blocks");
  list.replaceChildren();
  if (!state.label.blocks.length) {
    const e = document.createElement("div"); e.className = "empty";
    e.textContent = "Noch kein Inhalt – oben einen Block hinzufügen.";
    list.appendChild(e);
    return;
  }
  state.label.blocks.forEach((b, i) => {
    const el = $("#blockTpl").content.firstElementChild.cloneNode(true);
    b._id = b._id || Math.random().toString(36).slice(2);
    if (state.collapsed[b._id]) el.classList.add("collapsed");
    $(".block-type", el).textContent = TYPE_NAMES[b.type] || b.type;
    const sum = $(".block-summary", el);
    sum.textContent = summary(b);
    const isList = state.series.mode === "list" && i === listHolder(state.label);
    el.classList.toggle("is-list", isList);
    if (isList) {
      const tag = document.createElement("span"); tag.className = "list-tag"; tag.textContent = "Liste";
      $(".block-type", el).after(tag);
    }
    const defs = (BLOCK_FIELDS[b.type] || []).map((d) => (isList && d.key === "text"
      ? { ...d, label: "Eine Zeile pro Etikett", rows: 6, placeholder: "Etikett 1\nEtikett 2\nEtikett 3\nEtikett 4" } : d));
    fill($(".block-body", el), defs, b, (def) => {
      sum.textContent = summary(b);
      if (def.type === "file" || def.key === "dither" || def.key === "icon" || def.key === "border") renderBlocks();
      changed();
    });
    if (b.type === "text") {
      const ta = $(".block-body textarea", el);
      if (ta) ta.closest("label").after(placeholderPicker(ta));
    }
    if (b.type === "stack") {
      $(".block-body", el).appendChild(rowsEditor(b, () => { sum.textContent = summary(b); changed(); }));
    }
    $(".collapse", el).onclick = () => { state.collapsed[b._id] = !state.collapsed[b._id]; el.classList.toggle("collapsed"); };
    el.querySelectorAll("[data-act]").forEach((btn) => btn.addEventListener("click", () => {
      const blocks = state.label.blocks;
      const act = btn.dataset.act;
      if (act === "del") blocks.splice(i, 1);
      if (act === "dup") blocks.splice(i + 1, 0, { ...structuredClone(b), _id: undefined });
      if (act === "up" && i > 0) [blocks[i - 1], blocks[i]] = [blocks[i], blocks[i - 1]];
      if (act === "down" && i < blocks.length - 1) [blocks[i + 1], blocks[i]] = [blocks[i], blocks[i + 1]];
      renderBlocks(); changed();
    }));
    $("[data-act=up]", el).disabled = i === 0;
    $("[data-act=down]", el).disabled = i === state.label.blocks.length - 1;
    list.appendChild(el);
  });
}

// --------------------------------------------------------------------------- //
// Platzhalter-Liste im Textblock (antippen = einfügen)
// --------------------------------------------------------------------------- //
const PH_KEY = "ptouch.phOpen";
const MONATE = ["Jänner", "Februar", "März", "April", "Mai", "Juni", "Juli", "August", "September", "Oktober", "November", "Dezember"];
function isoWeek(d) {
  const t = new Date(Date.UTC(d.getFullYear(), d.getMonth(), d.getDate()));
  t.setUTCDate(t.getUTCDate() + 4 - (t.getUTCDay() || 7));
  return Math.ceil(((t - Date.UTC(t.getUTCFullYear(), 0, 1)) / 864e5 + 1) / 7);
}
function placeholderList() {
  const now = new Date(), p2 = (x) => String(x).padStart(2, "0");
  const d = `${p2(now.getDate())}.${p2(now.getMonth() + 1)}.${now.getFullYear()}`;
  const t = `${p2(now.getHours())}:${p2(now.getMinutes())}`;
  const fmt = (x) => `${p2(x.getDate())}.${p2(x.getMonth() + 1)}.${x.getFullYear()}`;
  const plusDays = (n) => new Date(now.getFullYear(), now.getMonth(), now.getDate() + n);
  const plusMonths = (n) => new Date(now.getFullYear(), now.getMonth() + n, 1);
  return [
    ["{date}", `Heutiges Datum, z. B. ${d}`],
    ["{time}", `Uhrzeit, z. B. ${t}`],
    ["{datetime}", `Datum und Uhrzeit, z. B. ${d} ${t}`],
    ["{date:%Y-%m-%d}", `Datum andersrum, z. B. ${now.getFullYear()}-${p2(now.getMonth() + 1)}-${p2(now.getDate())}`],
    ["{date:%m/%Y}", `Monat und Jahr, z. B. ${p2(now.getMonth() + 1)}/${now.getFullYear()}`],
    ["{date+30}", `Datum in 30 Tagen, z. B. ${fmt(plusDays(30))} (Zahl änderbar)`],
    ["{date+6m:%m/%Y}", `Monat in 6 Monaten, z. B. ${p2(plusMonths(6).getMonth() + 1)}/${plusMonths(6).getFullYear()} (Haltbarkeit; w = Wochen, y = Jahre)`],
    ["{weekday}", `Wochentag, z. B. ${["Sonntag", "Montag", "Dienstag", "Mittwoch", "Donnerstag", "Freitag", "Samstag"][now.getDay()]}`],
    ["{month} {year}", `Monat ausgeschrieben und Jahr, z. B. ${MONATE[now.getMonth()]} ${now.getFullYear()}`],
    ["{kw}", `Kalenderwoche, z. B. ${isoWeek(now)}`],
    ["{n}", "Laufende Nummer 1, 2, 3 … (bei „Nummern“)"],
    ["{n:03d}", "Nummer dreistellig 001, 002 … (bei „Nummern“)"],
    ["{wert}", "Die Zeile aus der Liste (bei „Jede Zeile eins“)"],
    ["{cut}", "Hier schneiden: der Text danach wird ein eigenes Etikett, alles in einem Druck"],
  ];
}

function placeholderPicker(ta) {
  const det = document.createElement("details");
  det.className = "ph-list wide";
  try { det.open = localStorage.getItem(PH_KEY) === "1"; } catch { /* egal */ }
  det.addEventListener("toggle", () => { try { localStorage.setItem(PH_KEY, det.open ? "1" : "0"); } catch { /* egal */ } });
  const sum = document.createElement("summary");
  sum.innerHTML = '<span class="ph-icon">{ }</span> Platzhalter einfügen <span class="ph-sub">Datum, Nummer, Schnitt …</span>';
  const ul = document.createElement("ul");
  for (const [ph, desc] of placeholderList()) {
    const li = document.createElement("li");
    const btn = document.createElement("button");
    btn.type = "button"; btn.className = "ph-btn"; btn.title = "In den Text einfügen";
    const code = document.createElement("code"); code.textContent = ph;
    const span = document.createElement("span"); span.textContent = desc;
    btn.append(code, span);
    btn.addEventListener("click", () => {
      const a = ta.selectionStart ?? ta.value.length, b = ta.selectionEnd ?? a;
      ta.setRangeText(ph, a, b, "end");
      ta.dispatchEvent(new Event("input", { bubbles: true }));
      if (!matchMedia("(pointer: coarse)").matches) ta.focus({ preventScroll: true });
    });
    li.appendChild(btn); ul.appendChild(li);
  }
  const note = document.createElement("p");
  note.className = "hint";
  note.innerHTML = "Eigene Platzhalter wie <code>{inhalt}</code> füllst du per API oder Automation.";
  det.append(sum, ul, note);
  return det;
}

function renderAll() { renderLabelFields(); renderBlocks(); renderPrintFields(); }

// --------------------------------------------------------------------------- //
// Vorschau
// --------------------------------------------------------------------------- //
function cleanLabel() {
  return { ...state.label, blocks: state.label.blocks.map(({ _id, ...b }) => b) };
}

function requestBody(forPreview = false) {
  const p = state.print;
  const plan = seriesPlan(cleanLabel());
  const body = { label: plan.label, copies: p.copies || 1, cut: p.cut, mirror: p.mirror, tape: state.label.tape };
  if (state.series.mode === "numbers") body.numbering = { start: p.start, count: p.count, step: p.step };
  if (state.series.mode === "list") {
    if (!plan.rows.length && !forPreview) throw new Error("Die Serienliste ist leer");
    if (plan.rows.length) body.series = plan.rows;
  }
  if (plan.cut) body.series = plan.rows;
  if (forPreview) body.page = state.page;
  return body;
}

let previewTimer = null;
let previewSeq = 0;
function changed() {
  saveDraft();
  updateSeriesHint();
  clearTimeout(previewTimer);
  previewTimer = setTimeout(preview, 250);
}

async function preview() {
  const seq = ++previewSeq;
  $("#previewStage").classList.add("busy");
  try {
    const data = await api("api/preview", { json: requestBody(true) });
    if (seq !== previewSeq) return;
    lastPreview = data;
    state.page = data.page || 0;
    $("#pager").hidden = data.count <= 1 || data.strip;
    $("#pageInfo").textContent = `${state.page + 1} / ${data.count}`;
    $("#pagePrev").disabled = state.page <= 0;
    $("#pageNext").disabled = state.page >= data.count - 1;
    await drawPreview();
    const parts = [`${data.tape_mm === 4 ? "3,5" : data.tape_mm} mm Band${data.tape_detected ? " (erkannt)" : ""}`,
      `${data.strip ? `Streifen mit ${data.count} Etiketten, ` : ""}Länge ≈ ${data.length_mm.toLocaleString("de-DE")} mm`];
    $("#previewInfo").textContent = parts.join(" · ");
    const w = $("#warnings"); w.className = "warnings"; w.textContent = data.warnings.join("\n");
  } catch (e) {
    if (seq !== previewSeq) return;
    const w = $("#warnings"); w.className = "warnings err"; w.textContent = e.message;
  } finally {
    if (seq === previewSeq) $("#previewStage").classList.remove("busy");
  }
}

async function drawPreview() {
  const data = lastPreview;
  if (!data) return;
  const empty = data.width <= 1;
  $("#previewCanvas").hidden = empty;
  $("#previewEmpty").hidden = !empty;
  $("#previewEmpty").textContent = empty ? "Etikett ist leer – Text oder anderen Inhalt hinzufügen" : "";
  if (empty) return;
  const img = new Image();
  await new Promise((res, rej) => { img.onload = res; img.onerror = rej; img.src = data.image; });
  const tapeDots = Math.round(Math.max(data.tape_mm === 4 ? 3.5 : data.tape_mm, 3.5) * 180 / 25.4);
  const marginDots = Math.round(data.margin_mm * 180 / 25.4);
  const W = img.width + 2 * marginDots;
  const H = Math.max(tapeDots, img.height + 4);
  const c = $("#previewCanvas");
  c.width = W; c.height = H;
  const ctx = c.getContext("2d");
  const real = $("#realColors").checked && printerStatus && printerStatus.ok && data.tape_detected;
  const tapeColor = real ? printerStatus.tape_color_hex : "#ffffff";
  const inkColor = real ? printerStatus.text_color_hex : "#000000";
  ctx.fillStyle = tapeColor; ctx.fillRect(0, 0, W, H);
  // schwarze Pixel in Schriftfarbe einfärben
  const tmp = document.createElement("canvas");
  tmp.width = img.width; tmp.height = img.height;
  const t = tmp.getContext("2d");
  t.drawImage(img, 0, 0);
  const px = t.getImageData(0, 0, img.width, img.height);
  const ink = [parseInt(inkColor.slice(1, 3), 16), parseInt(inkColor.slice(3, 5), 16), parseInt(inkColor.slice(5, 7), 16)];
  for (let i = 0; i < px.data.length; i += 4) {
    if (px.data[i] < 128) { px.data[i] = ink[0]; px.data[i + 1] = ink[1]; px.data[i + 2] = ink[2]; px.data[i + 3] = 255; }
    else px.data[i + 3] = 0;
  }
  t.putImageData(px, 0, 0);
  ctx.drawImage(tmp, marginDots, Math.round((H - img.height) / 2));
  // Zoom: automatisch auf Breite, höchstens 4x
  const stageW = $("#previewStage").clientWidth - 32;
  let zoom = Number($("#zoom").value);
  $("#zoomVal").textContent = zoom ? `${zoom}×` : "auto";
  if (!zoom) zoom = Math.max(0.5, Math.min(4, stageW / W, 200 / H));
  c.style.width = `${Math.round(W * zoom)}px`;
  c.style.height = `${Math.round(H * zoom)}px`;
}

// --------------------------------------------------------------------------- //
// Drucken, Status, Vorlagen, Verlauf
// --------------------------------------------------------------------------- //
async function printLabel() {
  const btn = $("#btnPrint"), msg = $("#printMsg");
  btn.disabled = true; msg.className = "msg";
  msg.textContent = printerStatus && printerStatus.off && printerStatus.power_switch ? "Schalte Drucker ein und drucke …" : "Drucke …";
  try {
    const r = await api("api/print", { json: requestBody() });
    msg.className = "msg ok";
    msg.textContent = `Gedruckt: ${r.printed} Etikett${r.printed === 1 ? "" : "en"}${r.dry_run ? " (Trockenlauf)" : ""}`;
    loadHistory(); loadStatus(true);
  } catch (e) {
    msg.className = "msg err"; msg.textContent = "Druck fehlgeschlagen: " + e.message;
  } finally { btn.disabled = false; }
}

function renderTape(s) {
  const chip = $("#tapeChip");
  const sw = $("#tapeSwatch");
  if (s && s.ok && s.tape_mm) {
    const mm = s.tape_mm === 4 ? 3.5 : s.tape_mm;
    chip.className = "tape-chip" + (s.errors.length ? " warn" : "");
    sw.style.background = s.tape_color_hex;
    sw.style.color = s.text_color_hex;
    sw.style.height = `${Math.round(10 + mm * 0.9)}px`;
    $("#tapeWidth").textContent = s.tape_label;
    $("#tapeColor").textContent = `${s.text_color} auf ${s.tape_color}`;
    chip.title = `Eingelegtes Band: ${s.tape_label}, ${s.text_color} auf ${s.tape_color} (${s.media_type})`;
  } else if (s && s.ok) {
    chip.className = "tape-chip none warn"; sw.removeAttribute("style");
    $("#tapeWidth").textContent = "Kein Band"; $("#tapeColor").textContent = s.errors.join(", ") || "eingelegt?";
  } else {
    chip.className = "tape-chip none"; sw.removeAttribute("style");
    $("#tapeWidth").textContent = "–";
    $("#tapeColor").textContent = lastTape ? `zuletzt ${lastTape}` : "Drucker aus";
  }
  if (s && s.ok && s.tape_mm) lastTape = `${s.tape_label} ${s.tape_color}`;
}

let lastTape = null;
let powerBusy = false;

function renderPower(state) {
  const t = $("#powerToggle");
  t.hidden = !(printerStatus && printerStatus.power_switch);
  if (t.hidden || powerBusy) return;
  const on = state === "on", known = state === "on" || state === "off";
  t.className = "power" + (on ? " on" : "") + (known ? "" : " unknown");
  t.setAttribute("aria-checked", String(on));
  $("#powerText").textContent = known ? (on ? "Strom an" : "Strom aus") : "Steckdose ?";
  t.title = `${printerStatus.power_switch}: ${known ? (on ? "an" : "aus") : (state || "nicht lesbar")} – klicken zum ${on ? "Ausschalten" : "Einschalten"}`;
  $("#btnPower").hidden = !(printerStatus.off && on);
}

async function loadStatus(refresh = false) {
  const pill = $("#statusPill");
  try {
    const s = await fetch(`api/status${refresh ? "?refresh=1" : ""}`).then((r) => r.json());
    printerStatus = s;
    if (s.ok) {
      pill.className = "pill " + (s.dry_run ? "dry" : s.errors.length ? "err" : "ok");
      $("#statusText").textContent = `${s.model}${s.errors.length ? " · " + s.errors.join(", ") : " · bereit"}`;
    } else {
      pill.className = "pill " + (s.off ? "off" : "err");
      $("#statusText").textContent = s.off ? (s.power_switch ? "Drucker aus – wird beim Drucken eingeschaltet" : "Drucker aus oder nicht angeschlossen")
        : (s.error || "Drucker nicht erreichbar");
    }
    renderTape(s);
    renderPower(s.power_state);
    const info = $("#printerInfo");
    const rows = s.ok ? [["Modell", s.model], ["USB", s.usb_id], ["Band", `${s.tape_label}, ${s.media_type}`],
      ["Bandfarbe", s.tape_color], ["Schriftfarbe", s.text_color], ["Druckbar", `${s.printable_dots} Punkte (180 dpi)`],
      ["Fehler", s.errors.join(", ") || "keine"]] : [["Status", s.error]];
    if (s.power_switch) rows.push(["Steckdose", `${s.power_switch} (${s.power_state || "?"})`]);
    info.replaceChildren(...rows.flatMap(([k, v]) => { const dt = document.createElement("dt"); dt.textContent = k;
      const dd = document.createElement("dd"); dd.textContent = v; return [dt, dd]; }));
  } catch (e) {
    pill.className = "pill err"; $("#statusText").textContent = "Fehler: " + e.message;
    renderTape(null);
  }
  if (state.label.tape === "auto") { renderLabelFields(); changed(); }
}

async function togglePower() {
  const t = $("#powerToggle");
  const turnOn = t.getAttribute("aria-checked") !== "true";
  powerBusy = true; t.disabled = true;
  $("#powerText").textContent = turnOn ? "Schalte ein …" : "Schalte aus …";
  try { await api("api/power", { json: { state: turnOn ? "on" : "off" } }); }
  catch (e) { alertMsg(e.message); }
  finally {
    powerBusy = false; t.disabled = false;
    // Zigbee-Steckdosen melden den neuen Zustand oft erst nach 1–2 s an HA
    if (printerStatus) printerStatus.power_state = turnOn ? "on" : "off";
    renderPower(printerStatus && printerStatus.power_state);
    fastPoll(turnOn ? "on" : "off");
  }
}

/** Nach dem Schalten kurz öfter nachsehen, bis HA und Drucker den neuen Zustand melden. */
function fastPoll(want, tries = 12) {
  clearTimeout(fastPoll.t);
  fastPoll.t = setTimeout(async () => {
    try {
      const { state: st } = await api("api/power");
      await loadStatus(true);
      const done = st === want && (want === "off" ? !printerStatus.ok : printerStatus.ok);
      if (!done && tries > 1) fastPoll(want, tries - 1);
    } catch { if (tries > 1) fastPoll(want, tries - 1); }
  }, 1500);
}

async function pollPower() {
  if (document.hidden || powerBusy || !printerStatus || !printerStatus.power_switch) return;
  try {
    const { state: st } = await api("api/power");
    const ps = printerStatus;
    // neu laden, wenn die Steckdose (auch in HA) geschaltet wurde oder Drucker und Steckdose nicht zusammenpassen
    if (st !== ps.power_state || (st === "off" && ps.ok) || (st === "on" && ps.off)) await loadStatus(true);
  } catch { /* ignorieren */ }
}

async function loadTemplates(select) {
  try {
    const { templates } = await api("api/templates");
    const sel = $("#tplSelect");
    sel.replaceChildren(new Option("– Vorlage laden –", ""), ...templates.map((t) => new Option(t.name, t.id)));
    if (select) sel.value = select;
  } catch { /* ignorieren */ }
}

function setLabel(label) {
  state.label = { ...newLabel(), ...structuredClone(label) };
  state.label.blocks = (state.label.blocks || []).map((b) => ({ ...(DEFAULTS[b.type] ? DEFAULTS[b.type]() : {}), ...b,
    text: b.text ?? (Array.isArray(b.lines) ? b.lines.join("\n") : undefined) }));
  for (const b of state.label.blocks) { delete b.lines; if (b.type !== "text") delete b.text; }
  renderAll(); changed();
}

async function loadHistory() {
  try {
    const { history } = await api("api/history");
    const ul = $("#history");
    ul.replaceChildren(...history.map((h) => {
      const li = document.createElement("li");
      const s = document.createElement("span");
      s.textContent = `${new Date(h.time * 1000).toLocaleString("de-DE")} · ${h.count}× ${h.tape_mm} mm · ${h.summary || "–"}`;
      s.title = s.textContent;
      li.appendChild(s);
      const acts = document.createElement("span"); acts.className = "history-btns";
      if (h.label) { const b = document.createElement("button"); b.textContent = "Laden"; b.onclick = () => setLabel(h.label); acts.appendChild(b); }
      if (h.id) {
        const d = document.createElement("button");
        d.className = "ghost icon danger"; d.textContent = "✕"; d.title = "Aus dem Verlauf löschen";
        d.onclick = async () => {
          d.disabled = true;
          try { await api(`api/history/${encodeURIComponent(h.id)}`, { method: "DELETE" }); }
          catch (e) { alertMsg(e.message); }
          loadHistory();
        };
        acts.appendChild(d);
      }
      li.appendChild(acts);
      return li;
    }));
    $("#historyClear").hidden = !history.length;
    if (!history.length) ul.innerHTML = '<li class="muted">Noch nichts gedruckt</li>';
  } catch { /* ignorieren */ }
}

function saveDraft() {
  try { localStorage.setItem(DRAFT_KEY, JSON.stringify({ label: cleanLabel(), print: state.print, series: state.series })); } catch { /* egal */ }
}

function loadDraft() {
  try {
    const d = JSON.parse(localStorage.getItem(DRAFT_KEY) || "null");
    if (d && d.label) {
      const { numbering, ...print } = d.print || {};
      state.print = { ...state.print, ...print };
      state.series = { mode: (d.series && d.series.mode) || "off" };
      if (numbering && !d.series) state.series.mode = "numbers"; // Entwurf aus v0.4
      if (d.series && d.series.mode === "list" && d.series.text) return adoptListText(d.label, d.series.text); // bis v0.6.0
      return d.label;
    }
  } catch { /* egal */ }
  return null;
}

// --------------------------------------------------------------------------- //
// Start
// --------------------------------------------------------------------------- //
function bind() {
  document.querySelectorAll("[data-add]").forEach((b) => b.addEventListener("click", () => {
    state.label.blocks.push(DEFAULTS[b.dataset.add]());
    renderBlocks(); changed();
    const last = $("#blocks").lastElementChild;
    const input = last && last.querySelector("textarea, input[type=text], input[type=file]");
    if (input) { input.focus(); if (input.type !== "file") last.scrollIntoView({ block: "nearest" }); }
  }));
  $("#btnPrint").addEventListener("click", printLabel);
  document.addEventListener("keydown", (e) => {
    if (e.key === "Enter" && (e.ctrlKey || e.metaKey)) { e.preventDefault(); printLabel(); }
  });
  $("#statusPill").addEventListener("click", () => loadStatus(true));
  $("#powerToggle").addEventListener("click", togglePower);
  $("#btnGallery").addEventListener("click", openGallery);
  $("#galleryClose").addEventListener("click", closeGallery);
  $("#gallery").addEventListener("click", (e) => { if (e.target.id === "gallery") closeGallery(); });
  document.querySelectorAll("#seriesMode button").forEach((b) => b.addEventListener("click", () => setSeriesMode(b.dataset.mode)));
  $("#seriesFile").addEventListener("change", async (e) => {
    try { await loadSeriesFile(e.target.files[0]); } catch (err) { alertMsg(err.message); }
    e.target.value = "";
  });
  $("#pagePrev").addEventListener("click", () => { state.page = Math.max(0, state.page - 1); preview(); });
  $("#pageNext").addEventListener("click", () => { state.page += 1; preview(); });
  const top = document.querySelector(".top");
  const setTopH = () => document.documentElement.style.setProperty("--top-h", `${top.offsetHeight}px`);
  if (window.ResizeObserver) new ResizeObserver(setTopH).observe(top);
  setTopH();
  setInterval(pollPower, 5000);
  document.addEventListener("visibilitychange", () => { if (!document.hidden) loadStatus(); });
  // Bereich „Etikett“ auf/zu merken
  const ld = $("#labelDetails");
  try { if (localStorage.getItem("ptouch.labelOpen") === "0") ld.open = false; } catch { /* egal */ }
  ld.addEventListener("toggle", () => { try { localStorage.setItem("ptouch.labelOpen", ld.open ? "1" : "0"); } catch { /* egal */ } });
  $("#historyClear").addEventListener("click", async () => {
    if (!confirm("Ganzen Verlauf löschen?")) return;
    try { await api("api/history", { method: "DELETE" }); } catch (e) { alertMsg(e.message); }
    loadHistory();
  });
  $("#btnPower").addEventListener("click", async () => {
    const b = $("#btnPower"); b.disabled = true; $("#statusText").textContent = "Schalte Drucker ein …";
    try { await api("api/power", { json: { state: "on" } }); }
    catch (e) { alertMsg(e.message); }
    finally { b.disabled = false; loadStatus(true); }
  });
  $("#zoom").addEventListener("input", drawPreview);
  $("#realColors").addEventListener("change", drawPreview);
  window.addEventListener("resize", () => { clearTimeout(window._rz); window._rz = setTimeout(drawPreview, 150); });
  $("#btnNew").addEventListener("click", () => { $("#tplSelect").value = ""; setLabel(newLabel()); });
  $("#tplSelect").addEventListener("change", async (e) => {
    if (!e.target.value) return;
    try { const t = await api(`api/templates/${encodeURIComponent(e.target.value)}`); setLabel(t.label); }
    catch (err) { alertMsg(err.message); }
  });
  $("#tplSave").addEventListener("click", async () => {
    const sel = $("#tplSelect");
    const current = sel.value ? sel.options[sel.selectedIndex].text : "";
    const name = prompt("Name der Vorlage:", current);
    if (!name) return;
    try {
      const r = await api(`api/templates/${encodeURIComponent(name)}`, { method: "PUT", json: { name, label: cleanLabel() } });
      await loadTemplates(r.id); alertMsg(`Vorlage „${r.name}“ gespeichert`, true);
    } catch (err) { alertMsg(err.message); }
  });
  $("#tplDelete").addEventListener("click", async () => {
    const sel = $("#tplSelect");
    if (!sel.value || !confirm(`Vorlage „${sel.options[sel.selectedIndex].text}“ löschen?`)) return;
    try { await api(`api/templates/${encodeURIComponent(sel.value)}`, { method: "DELETE" }); await loadTemplates(); }
    catch (err) { alertMsg(err.message); }
  });
  $("#fontFile").addEventListener("change", async (e) => {
    const f = e.target.files[0]; if (!f) return;
    const fd = new FormData(); fd.append("file", f);
    const msg = $("#fontMsg");
    try {
      const r = await api("api/fonts", { method: "POST", body: fd });
      msg.className = "msg ok"; msg.textContent = `Installiert: ${r.family} (${r.style})`;
      await loadFonts(); renderBlocks();
    } catch (err) { msg.className = "msg err"; msg.textContent = err.message; }
  });
}

function alertMsg(text, ok = false) {
  const m = $("#printMsg"); m.className = "msg " + (ok ? "ok" : "err"); m.textContent = text;
}

async function loadIcons() {
  try { iconList = (await api("api/icons")).icons; } catch { iconList = []; }
}

// --------------------------------------------------------------------------- //
// Vorlagen-Galerie
// --------------------------------------------------------------------------- //
async function openGallery() {
  const dlg = $("#gallery");
  const grid = $("#galleryGrid");
  grid.replaceChildren();
  $("#galleryInfo").textContent = "Lade Vorlagen …";
  if (dlg.showModal) dlg.showModal(); else dlg.setAttribute("open", "");
  try {
    const tape = state.label.tape === "auto" ? "auto" : state.label.tape;
    const data = await api(`api/gallery?tape=${encodeURIComponent(tape)}`);
    $("#galleryInfo").textContent = `Vorschau für ${data.tape_mm === 4 ? "3,5" : data.tape_mm} mm Band. Antippen zum Übernehmen.`;
    grid.replaceChildren(...data.items.map((it) => {
      const card = document.createElement("button");
      card.className = "gal-item";
      const pv = document.createElement("div"); pv.className = "gal-preview";
      if (it.preview) { const im = document.createElement("img"); im.src = it.preview; im.alt = ""; pv.appendChild(im); }
      else { pv.textContent = it.error || "passt nicht"; pv.classList.add("muted"); }
      const name = document.createElement("strong"); name.textContent = it.name;
      const desc = document.createElement("span"); desc.className = "muted";
      desc.textContent = `${it.description} · empfohlen ${it.tape} mm`;
      card.append(pv, name, desc);
      card.onclick = () => { applyGalleryItem(it); closeGallery(); };
      return card;
    }));
  } catch (e) { $("#galleryInfo").textContent = "Fehler: " + e.message; }
}

function closeGallery() {
  const dlg = $("#gallery");
  if (dlg.close) dlg.close(); else dlg.removeAttribute("open");
}

function applyGalleryItem(it) {
  $("#tplSelect").value = "";
  state.series = { mode: (it.series && it.series.mode) || "off" };
  if (it.series && it.series.mode === "numbers") Object.assign(state.print, { start: 1, count: 5, step: 1 });
  state.print.cut = (it.print && it.print.cut) || (state.print.cut === "strip" ? "full" : state.print.cut);
  state.page = 0;
  setLabel(it.series && it.series.mode === "list" ? adoptListText(it.label, it.series.text) : it.label);
  renderPrintFields();
  alertMsg(`Vorlage „${it.name}“ übernommen – Texte im Bereich Inhalt anpassen.`, true);
  window.scrollTo({ top: 0, behavior: "smooth" });
}

async function loadFonts() {
  try { fontList = (await api("api/fonts")).fonts; } catch { fontList = []; }
}

(async function init() {
  bind();
  try { meta = await api("api/meta"); } catch { /* Standardwerte */ }
  await Promise.all([loadFonts(), loadIcons()]);
  const draft = loadDraft();
  if (draft) setLabel(draft); else renderAll();
  changed();
  loadStatus();
  loadTemplates();
  loadHistory();
})();

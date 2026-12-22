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
/** Symbol der Oberfläche aus dem Sprite in index.html */
function svgIcon(name) {
  const ns = "http://www.w3.org/2000/svg";
  const svg = document.createElementNS(ns, "svg"); svg.setAttribute("class", "i"); svg.setAttribute("aria-hidden", "true");
  const use = document.createElementNS(ns, "use"); use.setAttribute("href", `#i-${name}`);
  svg.appendChild(use);
  return svg;
}
function iconButton(name, title, cls = "") {
  const b = document.createElement("button");
  b.type = "button"; b.className = `icon-btn ${cls}`.trim(); b.title = title; b.setAttribute("aria-label", title);
  b.appendChild(svgIcon(name));
  return b;
}
function el(tag, cls, text) {
  const e = document.createElement(tag);
  if (cls) e.className = cls;
  if (text !== undefined) e.textContent = text;
  return e;
}

let iconList = [];
const iconOptions = () => iconList.map((i) => [i.id, i.label]);

const newLabel = () => ({ tape: "auto", length: 0, margin: 2, gap: 2, align: "center", frame: "none",
  frame_width: 2, invert: false, blocks: [DEFAULTS.text()] });

let state = {
  label: newLabel(),
  print: { copies: 1, start: 1, count: 5, step: 1, cut: "full", mirror: false },
  series: { mode: "off" },
  page: 0,
  view: "edit",
  tpl: null,      // geladene Vorlage {id, name}
  collapsed: {},
  more: {},       // „Weitere Optionen“ je Block offen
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
/** Auswahl als nebeneinanderliegende Knöpfe (Ausrichtung, Rahmen …) */
function segField(def, obj, onChange) {
  const wrap = el("div", "field" + (def.wide ? " wide" : ""));
  const seg = el("div", "seg");
  seg.setAttribute("role", "radiogroup"); seg.setAttribute("aria-label", def.label);
  for (const [v, t, ico] of def.options()) {
    const b = el("button");
    b.type = "button"; b.title = t; b.setAttribute("role", "radio");
    if (ico) { b.appendChild(svgIcon(ico)); b.setAttribute("aria-label", t); } else b.textContent = t;
    const mark = () => { const on = String(obj[def.key] ?? def.fallback) === v; b.classList.toggle("active", on); b.setAttribute("aria-checked", String(on)); };
    b._mark = mark; mark();
    b.addEventListener("click", () => {
      obj[def.key] = v;
      for (const x of seg.children) x._mark();
      onChange(def);
    });
    seg.appendChild(b);
  }
  if (!def.bar) wrap.appendChild(el("span", "cap", def.label));
  wrap.appendChild(seg);
  return wrap;
}

/** Ein/Aus-Knopf in der Formatleiste (fett, kursiv …) */
function toolButton(def, obj, onChange) {
  const b = el("button", `tool ${def.cls || ""}`.trim());
  b.type = "button"; b.title = def.label; b.setAttribute("aria-label", def.label);
  const s = el("span", "", def.glyph); if (def.glyphStyle) s.style.cssText = def.glyphStyle;
  b.appendChild(s);
  const mark = () => b.setAttribute("aria-pressed", String(!!obj[def.key]));
  mark();
  b.addEventListener("click", () => { obj[def.key] = !obj[def.key]; mark(); onChange(def); });
  return b;
}

function field(def, obj, onChange) {
  if (def.type === "seg") return segField(def, obj, onChange);
  const wrap = document.createElement("label");
  wrap.className = def.type === "checkbox" ? "switch" : def.type === "file" ? "drop" : "field";
  if (def.wide) wrap.classList.add("wide");
  const cap = el("span", "cap", def.label);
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
      input.value = def.auto && !val ? "" : val ?? "";
      if (def.auto) input.placeholder = "Auto";
      if (def.type === "number") input.inputMode = def.min < 0 || def.min === undefined ? "text" : "decimal";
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
  if (def.type === "checkbox") wrap.append(input, cap);
  else if (def.type === "file") wrap.append(input, svgIcon("upload"), cap);
  else if (def.unit) {
    const u = el("span", "with-unit"); u.append(input, el("small", "", def.unit));
    wrap.append(cap, u);
  } else wrap.append(cap, input);
  if (def.extra && def.type === "file") wrap.appendChild(def.extra(obj));
  return wrap;
}

function fill(container, defs, obj, onChange) {
  container.replaceChildren(...defs.filter((d) => !d.when || d.when(obj)).map((d) => field(d, obj, onChange)));
}

/** Felder eines Blocks: Hauptfeld, Formatleiste, wichtige Optionen, „Weitere Optionen“ zum Aufklappen. */
function fillBlock(container, defs, obj, onChange) {
  const shown = defs.filter((d) => !d.when || d.when(obj));
  const pick = (test) => shown.filter(test);
  const grid = (list) => { const g = el("div", "grid"); g.append(...list.map((d) => field(d, obj, onChange))); return g; };
  container.replaceChildren(...pick((d) => d.wide).map((d) => field(d, obj, onChange)));
  const bar = pick((d) => d.bar);
  if (bar.length) {
    const row = el("div", "toolbar");
    const tools = el("div", "seg");
    tools.append(...bar.filter((d) => d.type === "checkbox").map((d) => toolButton(d, obj, onChange)));
    if (tools.children.length) row.appendChild(tools);
    row.append(...bar.filter((d) => d.type === "seg").map((d) => segField(d, obj, onChange)));
    container.appendChild(row);
  }
  const main = pick((d) => !d.wide && !d.bar && !d.more);
  if (main.length) container.appendChild(grid(main));
  const more = pick((d) => d.more);
  if (more.length) {
    const det = el("details", "more");
    det.open = !!state.more[obj._id];
    det.addEventListener("toggle", () => { state.more[obj._id] = det.open; });
    const sum = el("summary", "", "Weitere Optionen");
    const ch = svgIcon("chevron"); ch.classList.add("chev"); sum.appendChild(ch);
    det.append(sum, grid(more));
    container.appendChild(det);
  }
}

const fontOptions = () => [["", "Standard (DejaVu Sans)"], ...fontList.map((f) => [f.family, f.family])];
const alignOptions = () => [["left", "Links", "align-left"], ["center", "Mitte", "align-center"], ["right", "Rechts", "align-right"]];
const rotateOptions = () => [["0", "0°"], ["90", "90°"], ["180", "180°"], ["270", "270°"]];

function tapeOptions() {
  const detected = printerStatus && printerStatus.ok ? ` (erkannt: ${printerStatus.tape_label})` : "";
  return [["auto", "Automatisch" + detected], ...meta.tapes.map((t) => [String(t.mm), t.label])];
}

const LABEL_FIELDS = [
  { key: "tape", label: "Bandbreite", type: "select", options: tapeOptions, wide: true },
  { key: "length", label: "Länge", unit: "mm", auto: true, type: "number", min: 0, max: 1000, step: 1 },
  { key: "margin", label: "Rand links/rechts", unit: "mm", type: "number", min: 0, max: 30, step: 0.5 },
  { key: "gap", label: "Elementabstand", unit: "mm", type: "number", min: 0, max: 50, step: 0.5 },
  { key: "align", label: "Ausrichtung", type: "seg", options: alignOptions },
  { key: "frame", label: "Rahmen", type: "seg", wide: true, options: () => [["none", "Kein"], ["box", "Eckig"], ["round", "Rund"]] },
  { key: "frame_width", label: "Rahmenstärke", unit: "Pkt.", type: "number", min: 1, max: 10, when: (o) => o.frame !== "none" },
  { key: "invert", label: "Invertiert (weiß auf schwarz)", type: "checkbox" },
];

const PRINT_FIELDS = [
  { key: "cut", label: "Schneiden", type: "select", wide: true, options: () => [
    ["full", "Nach jedem Etikett"], ["chain", "Kettendruck (Band sparen)"],
    ["strip", "Ein Streifen mit Schnittlinien"], ["half", "Halbschnitt (falls unterstützt)"], ["none", "Nicht schneiden"]] },
  { key: "mirror", label: "Spiegeln", type: "checkbox" },
];

const NUMBER_FIELDS = [
  { key: "start", label: "Erste Nummer", type: "number" },
  { key: "count", label: "Wie viele Etiketten", type: "number", min: 1, max: 100 },
  { key: "step", label: "Schrittweite", type: "number" },
];

const IMAGE_ACCEPT = "image/*,.ico,.svg,.heic,.heif";
const isSvg = (f) => /svg/i.test(f.type) || /\.svg$/i.test(f.name);
const URL_OF = (blob) => new Promise((resolve, reject) => {
  const r = new FileReader(); r.onload = () => resolve(r.result); r.onerror = reject; r.readAsDataURL(blob);
});

/** SVG kann nur der Browser zeichnen: in ein PNG mit 512 Punkten Kantenlänge umwandeln. */
async function svgToPng(file) {
  const root = new DOMParser().parseFromString(await file.text(), "image/svg+xml").documentElement;
  if (root.nodeName !== "svg") throw new Error("SVG kann nicht gelesen werden");
  const vb = (root.getAttribute("viewBox") || "").trim().split(/[\s,]+/).map(Number);
  const w = parseFloat(root.getAttribute("width")), h = parseFloat(root.getAttribute("height"));
  const [W, H] = vb.length === 4 && vb[2] > 0 && vb[3] > 0 ? [vb[2], vb[3]] : w > 0 && h > 0 ? [w, h] : [1, 1];
  if (vb.length !== 4 && w > 0 && h > 0) root.setAttribute("viewBox", `0 0 ${w} ${h}`);
  const s = 512 / Math.max(W, H);
  const c = document.createElement("canvas");
  c.width = Math.max(1, Math.round(W * s)); c.height = Math.max(1, Math.round(H * s));
  root.setAttribute("width", c.width); root.setAttribute("height", c.height);
  const img = new Image();
  const src = URL.createObjectURL(new Blob([new XMLSerializer().serializeToString(root)], { type: "image/svg+xml" }));
  try {
    await new Promise((res, rej) => { img.onload = res; img.onerror = () => rej(new Error("SVG kann nicht gelesen werden")); img.src = src; });
    c.getContext("2d").drawImage(img, 0, 0, c.width, c.height);
  } finally { URL.revokeObjectURL(src); }
  return new Promise((res) => c.toBlob(res, "image/png"));
}

/** Eigene Symbole hochladen. Gibt die neuen IDs zurück, Fehler je Datei als Meldung. */
async function uploadIcons(files) {
  const ids = [], errors = [];
  for (const f of files) {
    try {
      const fd = new FormData();
      if (isSvg(f)) fd.append("file", await svgToPng(f), f.name.replace(/\.svg$/i, "") + ".png");
      else fd.append("file", f);
      ids.push((await api("api/icons", { method: "POST", body: fd })).id);
    } catch (e) { errors.push(`${f.name}: ${e.message}`); }
  }
  if (ids.length) { await loadIcons(); renderOwnIcons(); }
  if (errors.length) alertMsg(errors.join("\n"));
  else if (ids.length) alertMsg(ids.length === 1 ? "Symbol hochgeladen" : `${ids.length} Symbole hochgeladen`, true);
  return ids;
}

/** Eigene Symbole im Bereich „Drucker“ mit Löschknopf. */
function renderOwnIcons() {
  $("#ownIcons").replaceChildren(...iconList.filter((i) => i.own).map((ic) => {
    const box = el("div", "own-icon");
    const im = el("img"); im.alt = ""; im.src = `api/icons/${encodeURIComponent(ic.id)}.png`;
    const del = iconButton("trash", `Symbol „${ic.label}“ löschen`, "danger");
    del.onclick = async () => {
      if (await ask({ title: "Symbol löschen?", text: `„${ic.label}“ wird endgültig gelöscht. Vorlagen, die es verwenden, lassen sich dann nicht mehr drucken.`, ok: "Löschen" }) === null) return;
      try { await api(`api/icons/${encodeURIComponent(ic.id)}`, { method: "DELETE" }); } catch (e) { alertMsg(e.message); return; }
      for (const b of state.label.blocks) {
        if (b.icons) b.icons = b.icons.filter((x) => x !== ic.id);
        if (b.icon === ic.id) b.icon = (b.icons || [])[0] || "printer";
        for (const r of b.rows || []) if (r.kind === "icon" && r.text === ic.id) r.text = "printer";
      }
      await loadIcons(); renderOwnIcons(); renderBlocks(); changed();
    };
    box.append(im, el("span", "", ic.label), del);
    return box;
  }));
}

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
  if (isSvg(file)) return URL_OF(await svgToPng(file));
  // nur Formate durchreichen, die der Server sicher kennt; alles andere (z. B. ICO) als PNG
  if (img.width <= max && img.height <= max && url.length < 1_500_000 && /^data:image\/(png|jpeg|gif|webp|bmp);/.test(url)) return url;
  const s = Math.min(1, max / Math.max(img.width, img.height));
  const c = document.createElement("canvas");
  c.width = Math.round(img.width * s); c.height = Math.round(img.height * s);
  const ctx = c.getContext("2d");
  ctx.fillStyle = "#fff"; ctx.fillRect(0, 0, c.width, c.height);
  ctx.drawImage(img, 0, 0, c.width, c.height);
  return c.toDataURL("image/png");
}

// wide = volle Breite oben, bar = Formatleiste, more = unter „Weitere Optionen“
const BLOCK_FIELDS = {
  text: [
    { key: "text", label: "Text (mehrere Zeilen möglich)", type: "textarea", wide: true, rows: 2,
      placeholder: "z. B. Sicherung F12\nKüche Steckdosen" },
    { key: "bold", label: "Fett", type: "checkbox", bar: true, glyph: "F", glyphStyle: "font-weight:800" },
    { key: "italic", label: "Kursiv", type: "checkbox", bar: true, glyph: "K", glyphStyle: "font-style:italic;font-family:Georgia,serif" },
    { key: "underline", label: "Unterstrichen", type: "checkbox", bar: true, glyph: "U", glyphStyle: "text-decoration:underline" },
    { key: "strike", label: "Durchgestrichen", type: "checkbox", bar: true, glyph: "S", glyphStyle: "text-decoration:line-through" },
    { key: "invert", label: "Invertiert (weiß auf schwarz)", type: "checkbox", bar: true, glyph: "Abc", cls: "inv" },
    { key: "align", label: "Zeilen ausrichten", type: "seg", options: alignOptions, bar: true },
    { key: "font", label: "Schrift", type: "select", options: fontOptions },
    { key: "size", label: "Größe", unit: "pt", auto: true, type: "number", min: 0, max: 200, step: 1 },
    { key: "spacing", label: "Zeilenabstand", type: "number", min: 0.6, max: 3, step: 0.1, more: true },
    { key: "rotate", label: "Drehung", type: "select", options: rotateOptions, parse: Number, more: true },
  ],
  barcode: [
    { key: "data", label: "Daten", type: "text", wide: true, placeholder: "z. B. 4006381333931" },
    { key: "symbology", label: "Typ", type: "select", options: () => meta.barcodes.map((b) => [b.id, b.name]) },
    { key: "show_text", label: "Klartext darunter", type: "checkbox" },
    { key: "module", label: "Strichbreite", unit: "Pkt.", type: "number", min: 1, max: 8, more: true },
    { key: "height", label: "Höhe", unit: "%", type: "number", min: 20, max: 100, step: 5, more: true },
    { key: "quiet", label: "Ruhezone", type: "checkbox", more: true },
  ],
  qr: [
    { key: "data", label: "Inhalt (Text, URL, WLAN …)", type: "textarea", wide: true, rows: 2,
      placeholder: "https://… oder WIFI:T:WPA;S:MeinNetz;P:geheim;;" },
    { key: "size", label: "Größe", unit: "%", type: "number", min: 20, max: 100, step: 5 },
    { key: "ecc", label: "Fehlerkorrektur", type: "select", more: true,
      options: () => [["L", "L (7 %)"], ["M", "M (15 %)"], ["Q", "Q (25 %)"], ["H", "H (30 %)"]] },
    { key: "border", label: "Rand (Module)", type: "number", min: 0, max: 4, more: true },
  ],
  image: [
    { key: "src", label: "Bild auswählen (PNG, JPG, ICO, SVG, HEIC …)", type: "file", accept: IMAGE_ACCEPT, wide: true, read: readImage,
      extra: (o) => { const i = el("img", "thumb"); i.alt = ""; if (o.src) i.src = o.src; else i.hidden = true; return i; } },
    { key: "scale", label: "Höhe", unit: "%", type: "number", min: 10, max: 100, step: 5 },
    { key: "threshold", label: "Schwellwert", unit: "%", type: "number", min: 1, max: 99, when: (o) => !o.dither },
    { key: "dither", label: "Graustufen rastern (Foto)", type: "checkbox" },
    { key: "contrast", label: "Kontrast", type: "number", min: -100, max: 100, step: 10, more: true },
    { key: "rotate", label: "Drehung", type: "select", options: rotateOptions, parse: Number, more: true },
    { key: "invert_image", label: "Bild invertieren", type: "checkbox", more: true },
  ],
  line: [
    { key: "thickness", label: "Stärke", unit: "Pkt.", type: "number", min: 1, max: 20 },
    { key: "padding", label: "Abstand", unit: "mm", type: "number", min: 0, max: 20, step: 0.5 },
  ],
  spacer: [{ key: "width", label: "Breite", unit: "mm", type: "number", min: 0.5, max: 200, step: 0.5 }],
  icon: [ // die Auswahl selbst baut iconPicker()
    { key: "scale", label: "Höhe", unit: "%", type: "number", min: 10, max: 100, step: 5 },
    { key: "invert", label: "Invertiert", type: "checkbox" },
  ],
  stack: [
    { key: "border", label: "Linien", type: "select",
      options: () => [["grid", "Tabelle mit Rahmen"], ["lines", "nur zwischen Zeilen"], ["none", "keine"]] },
    { key: "line_width", label: "Linienstärke", unit: "Pkt.", type: "number", min: 1, max: 8, when: (o) => o.border !== "none" },
    { key: "width", label: "Breite", unit: "mm", auto: true, type: "number", min: 0, max: 300, step: 1 },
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
  { key: "align", label: "Ausrichtung", type: "seg", options: alignOptions, when: (r) => !r.kind || r.kind === "text" },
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
    head.append(t);
    for (const [act, ico, title] of [["up", "up", "Nach oben"], ["down", "down", "Nach unten"], ["del", "trash", "Zeile entfernen"]]) {
      const btn = iconButton(ico, title, act === "del" ? "danger" : "");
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
    add.className = "btn small"; add.append(svgIcon("plus"), el("span", "", "Zeile"));
    add.onclick = () => { b.rows.push({ kind: "text", text: "" }); renderBlocks(); onChange(); };
    wrap.appendChild(add);
  }
  return wrap;
}

/**
 * Symbole zum Antippen, mit Suche. Bei „Jede Zeile eins“ lassen sich im ersten Symbolelement mehrere
 * wählen, jedes wird ein eigenes Etikett (Reihenfolge = Reihenfolge der Auswahl).
 */
function iconPicker(b, multi, onChange) {
  const wrap = el("div", "icons");
  const head = el("div", "icons-head");
  const search = el("input"); search.type = "search"; search.placeholder = "Symbol suchen"; search.setAttribute("aria-label", "Symbol suchen");
  const act = el("button", "btn small"); act.type = "button";
  const info = el("p", "hint");
  const grid = el("div", "icons-grid");
  const up = el("label", "icon-tile upload"); up.title = "Eigene Symbole hochladen (ICO, PNG, JPG, SVG …), auch mehrere auf einmal";
  const file = el("input"); file.type = "file"; file.multiple = true; file.accept = IMAGE_ACCEPT;
  up.append(file, svgIcon("upload"), el("span", "name", "Hochladen"));
  grid.appendChild(up);
  const add = async (files) => {
    if (!files.length) return;
    const ids = await uploadIcons([...files]);
    if (!ids.length) return;
    if (multi) { b.icons = [...iconSelection(b), ...ids]; b.icon = b.icons[0]; } else b.icon = ids[0];
    renderBlocks(); changed();
  };
  file.addEventListener("change", () => add(file.files));
  wrap.addEventListener("dragover", (e) => { e.preventDefault(); wrap.classList.add("over"); });
  wrap.addEventListener("dragleave", () => wrap.classList.remove("over"));
  wrap.addEventListener("drop", (e) => { e.preventDefault(); wrap.classList.remove("over"); add(e.dataTransfer.files); });
  const none = el("p", "hint", "Kein Symbol gefunden."); none.hidden = true;
  const chosen = () => (multi ? iconSelection(b) : [b.icon]);
  const tiles = iconList.map((ic) => {
    const t = el("button", "icon-tile"); t.type = "button"; t.title = ic.label;
    const im = el("img"); im.alt = ""; im.loading = "lazy"; im.src = `api/icons/${encodeURIComponent(ic.id)}.png`;
    const badge = el("span", "badge");
    t.append(im, el("span", "name", ic.label), badge);
    t.onclick = () => {
      if (multi) {
        const sel = iconSelection(b);
        b.icons = sel.includes(ic.id) ? sel.filter((x) => x !== ic.id) : [...sel, ic.id];
        if (b.icons.length) b.icon = b.icons[0];
      } else b.icon = ic.id;
      mark(); onChange();
    };
    grid.appendChild(t);
    return { t, ic, badge };
  });
  function mark() {
    const sel = chosen();
    for (const { t, ic, badge } of tiles) {
      const i = sel.indexOf(ic.id);
      t.setAttribute("aria-pressed", String(i >= 0));
      badge.textContent = multi && i >= 0 ? i + 1 : "";
    }
    info.textContent = multi
      ? `${sel.length} Symbol${sel.length === 1 ? "" : "e"} gewählt. Jedes wird ein eigenes Etikett, in der Reihenfolge der Auswahl.`
      : "";
    info.hidden = !multi;
    act.disabled = multi && !sel.length;
  }
  search.addEventListener("input", () => {
    const q = search.value.trim().toLowerCase();
    let n = 0;
    for (const { t, ic } of tiles) { t.hidden = !`${ic.label} ${ic.id}`.toLowerCase().includes(q); if (!t.hidden) n++; }
    none.hidden = n > 0;
  });
  if (multi) {
    act.textContent = "Auswahl leeren";
    act.onclick = () => { b.icons = []; mark(); onChange(); };
  } else {
    act.textContent = "Mehrere wählen"; act.title = "Mehrere Symbole in einem Druck, jedes ein eigenes Etikett";
    act.onclick = () => setSeriesMode("list", false);
  }
  head.append(search);
  // ein zweites Symbolelement im Listenmodus bleibt auf allen Etiketten gleich
  if (multi || state.series.mode !== "list") head.append(act);
  wrap.append(head, info, grid, none);
  mark();
  return wrap;
}

function summary(b) {
  if (b.type === "text") return (b.text || "").split("\n").filter(Boolean).join(" / ");
  if (b.type === "barcode" || b.type === "qr") return b.data || "";
  if (b.type === "spacer") return `${b.width} mm`;
  if (b.type === "icon") return (state.series.mode === "list" ? iconSelection(b) : [b.icon])
    .map((id) => (iconList.find((i) => i.id === id) || {}).label || id).join(", ");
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
  fill($("#printFields"), PRINT_FIELDS, state.print, () => changed());
  const c = $("#copies");
  c.value = state.print.copies || 1;
  c.title = state.series.mode === "off" ? "Anzahl" : "Anzahl je Etikett";
  c.setAttribute("aria-label", c.title); $("#copiesLabel").textContent = c.title;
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
/** … und im ersten Symbolelement lassen sich mehrere Symbole wählen. */
const iconHolder = (label) => label.blocks.findIndex((b) => b.type === "icon");
const iconSelection = (b) => b.icons || (b.icon ? [b.icon] : []);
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
    const ti = listHolder(label), si = iconHolder(label);
    const lines = ti < 0 ? [] : listLines(label.blocks[ti].text);
    const icons = si < 0 ? [] : iconSelection(label.blocks[si]);
    // Ein einzelnes Symbol neben einer Textliste steht auf jedem Etikett, mehrere werden der Reihe nach verteilt
    const spread = icons.length > 1 || (icons.length === 1 && !lines.length);
    const rows = Array.from({ length: Math.max(lines.length, spread ? icons.length : 0) }, (_, i) => ({
      ...(lines.length ? { wert: lineBreaks(lines[i] || "") } : {}), ...(spread ? { symbol: icons[i] || "" } : {}) }));
    const blocks = label.blocks.map((b, j) => {
      if (j === ti && lines.length) return { ...b, text: "{wert}" };  // leere Liste: Vorschau ohne „{wert}“
      if (j === si) return { ...b, icon: spread ? "{symbol}" : icons[0] || "" };
      return b;
    });
    return { rows, label: { ...label, blocks }, lines: lines.length, icons: spread ? icons.length : 0 };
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

function setSeriesMode(mode, focus = true) {
  state.series.mode = mode; state.page = 0;
  if (mode !== "list") for (const b of state.label.blocks) delete b.icons;
  if (mode === "list" && listHolder(state.label) < 0 && iconHolder(state.label) < 0) state.label.blocks.unshift(DEFAULTS.text());
  renderBlocks(); renderPrintFields(); changed();
  if (mode === "list" && focus) {
    const i = listHolder(state.label);
    const ta = $("#blocks").children[i] && $("#blocks").children[i].querySelector("textarea");
    // am Handy nicht automatisch fokussieren (Tastatur/Zoom), am PC schon
    if (ta && !matchMedia("(pointer: coarse)").matches) { ta.focus({ preventScroll: true }); ta.setSelectionRange(ta.value.length, ta.value.length); }
  }
}

function setCopies(n, write = true) {
  state.print.copies = Math.max(1, Math.min(100, Math.round(n) || 1));
  if (write) $("#copies").value = state.print.copies;
  changed();
}

/** Der Druckknopf sagt, wie viele Etiketten herauskommen. */
function updatePrintButton(busyText) {
  const n = lastPreview ? lastPreview.count : 1;
  $("#btnPrintText").textContent = busyText || (n > 1 ? `${n} Etiketten drucken` : "Drucken");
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
    const count = `${n} Etikett${n === 1 ? "" : "en"}: `;
    if (plan.icons && !plan.lines) hint.textContent = `${count}jedes gewählte Symbol wird ein eigenes Etikett.`;
    else if (plan.icons) hint.textContent = `${count}Zeile 1 bekommt Symbol 1, Zeile 2 Symbol 2 und so weiter.`
      + (plan.icons !== plan.lines ? ` Gerade sind es ${plan.lines} Zeile${plan.lines === 1 ? "" : "n"} und ${plan.icons} Symbole.` : "");
    else hint.textContent = `${count}jede Zeile im ersten Text wird ein eigenes Etikett. `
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
    e.textContent = "Noch kein Inhalt. Unten ein Element hinzufügen.";
    list.appendChild(e);
    return;
  }
  state.label.blocks.forEach((b, i) => {
    const art = $("#blockTpl").content.firstElementChild.cloneNode(true);
    b._id = b._id || Math.random().toString(36).slice(2);
    if (state.collapsed[b._id]) art.classList.add("collapsed");
    $(".block-type", art).textContent = TYPE_NAMES[b.type] || b.type;
    $(".block-icon", art).appendChild(svgIcon(b.type));
    const sum = $(".block-summary", art);
    sum.textContent = summary(b);
    const isList = state.series.mode === "list" && i === listHolder(state.label);
    art.classList.toggle("is-list", isList);
    if (isList) {
      const tag = document.createElement("span"); tag.className = "list-tag"; tag.textContent = "Liste";
      $(".block-type", art).after(tag);
    }
    const defs = (BLOCK_FIELDS[b.type] || []).map((d) => (isList && d.key === "text"
      ? { ...d, label: "Eine Zeile pro Etikett", rows: 6, placeholder: "Etikett 1\nEtikett 2\nEtikett 3\nEtikett 4" } : d));
    fillBlock($(".block-body", art), defs, b, (def) => {
      sum.textContent = summary(b);
      if (def.type === "file" || def.key === "dither" || (b.type === "stack" && def.key === "border")) renderBlocks();
      changed();
    });
    if (b.type === "text") {
      const ta = $(".block-body textarea", art);
      if (ta) ta.closest("label").after(placeholderPicker(ta));
    }
    if (b.type === "icon") {
      const multi = state.series.mode === "list" && i === iconHolder(state.label);
      art.classList.toggle("is-list", multi);
      $(".block-body", art).prepend(iconPicker(b, multi, () => { sum.textContent = summary(b); state.page = 0; changed(); }));
    }
    if (b.type === "stack") {
      $(".block-body", art).appendChild(rowsEditor(b, () => { sum.textContent = summary(b); changed(); }));
    }
    const col = $(".collapse", art);
    col.setAttribute("aria-expanded", String(!state.collapsed[b._id]));
    col.onclick = () => {
      state.collapsed[b._id] = !state.collapsed[b._id];
      art.classList.toggle("collapsed", state.collapsed[b._id]);
      col.setAttribute("aria-expanded", String(!state.collapsed[b._id]));
    };
    art.querySelectorAll("[data-act]").forEach((btn) => btn.addEventListener("click", () => {
      const blocks = state.label.blocks;
      const act = btn.dataset.act;
      if (act === "del") blocks.splice(i, 1);
      if (act === "dup") blocks.splice(i + 1, 0, { ...structuredClone(b), _id: undefined });
      if (act === "up" && i > 0) [blocks[i - 1], blocks[i]] = [blocks[i], blocks[i - 1]];
      if (act === "down" && i < blocks.length - 1) [blocks[i + 1], blocks[i]] = [blocks[i], blocks[i + 1]];
      renderBlocks(); changed();
    }));
    $("[data-act=up]", art).disabled = i === 0;
    $("[data-act=down]", art).disabled = i === state.label.blocks.length - 1;
    list.appendChild(art);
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
  const ch = svgIcon("chevron"); ch.classList.add("chev"); sum.appendChild(ch);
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
    if (!plan.rows.length && !forPreview) throw new Error("Die Liste ist leer. Text eintippen oder Symbole auswählen");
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
    updatePrintButton();
    await drawPreview();
    const parts = [`${data.strip ? `Streifen mit ${data.count} Etiketten, ` : ""}${data.length_mm.toLocaleString("de-DE")} mm lang`,
      `${data.tape_mm === 4 ? "3,5" : data.tape_mm} mm Band${data.tape_detected ? " (erkannt)" : ""}`];
    $("#previewInfo").textContent = parts.join(" · "); $("#previewInfo").title = parts.join(" · ");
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
  $("#tapeWrap").hidden = empty;
  $("#previewEmpty").hidden = !empty;
  $("#previewEmpty").textContent = empty ? "Das Etikett ist noch leer. Tippe unten einen Text ein." : "";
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
  // Zoom: automatisch so groß, dass es auf die Matte passt, höchstens 4x
  const stage = $("#previewStage");
  if (!stage.clientWidth) return; // Bereich gerade nicht sichtbar
  const cs = getComputedStyle(stage);
  const availW = stage.clientWidth - 2 * parseFloat(cs.paddingLeft);
  const availH = stage.clientHeight - 2 * parseFloat(cs.paddingTop) - RULER_H;
  shownZoom = userZoom || Math.max(0.3, Math.min(4, availW / W, availH / H));
  $("#zoomVal").textContent = userZoom ? `${userZoom.toLocaleString("de-DE")}×` : "Auto";
  c.style.width = `${Math.round(W * shownZoom)}px`;
  c.style.height = `${Math.round(H * shownZoom)}px`;
  drawRuler(W * 25.4 / 180, shownZoom * 180 / 25.4);
}

/** Lineal in echten Millimetern unter dem Band. */
const RULER_H = 34; // Höhe samt Abstand, siehe .ruler in app.css
function drawRuler(mm, pxPerMm) {
  const r = $("#ruler");
  const step = [5, 10, 20, 50, 100, 200].find((x) => x * pxPerMm >= 34) || 500;
  const tick = [1, 5, 10, 50].find((x) => x * pxPerMm >= 5) || 100;
  const out = [];
  for (let m = 0; m <= mm; m += tick) {
    const i = el("i", m % step === 0 ? "big" : ""); i.style.left = `${m * pxPerMm}px`; out.push(i);
    if (m % step === 0 && m > 0 && (mm - m) * pxPerMm > 8) {
      const t = el("span", "", String(m)); t.style.left = `${m * pxPerMm}px`; out.push(t);
    }
  }
  r.style.width = `${Math.round(mm * pxPerMm)}px`;
  r.replaceChildren(...out);
}

let userZoom = 0;   // 0 = automatisch
let shownZoom = 1;
function zoomBy(d) {
  userZoom = Math.max(0.5, Math.min(6, (d > 0 ? Math.floor(shownZoom * 2 + 0.01) : Math.ceil(shownZoom * 2 - 0.01)) / 2 + d * 0.5));
  drawPreview();
}

// --------------------------------------------------------------------------- //
// Kleine Vorschaubilder für Vorlagen und Verlauf (erst laden, wenn sichtbar)
// --------------------------------------------------------------------------- //
const thumbQueue = [];
let thumbBusy = false;
const thumbWatch = new IntersectionObserver((entries) => {
  for (const e of entries) if (e.isIntersecting) { thumbWatch.unobserve(e.target); thumbQueue.push(e.target); }
  nextThumb();
}, { rootMargin: "200px" });
async function nextThumb() {
  if (thumbBusy) return;
  thumbBusy = true;
  while (thumbQueue.length) {
    const box = thumbQueue.shift();
    if (!box.isConnected) continue;
    try {
      const { label, tape, variables } = await box._thumb();
      const d = await api("api/preview", { json: { label, tape, variables: { n: 1, wert: "…", ...variables } } });
      const im = el("img"); im.alt = ""; im.src = d.image;
      box.replaceChildren(im);
    } catch { box.textContent = "Keine Vorschau"; }
  }
  thumbBusy = false;
}
function thumbBox(load) {
  const box = el("div", "mat");
  box._thumb = load;
  thumbWatch.observe(box);
  return box;
}

// --------------------------------------------------------------------------- //
// Drucken, Status, Vorlagen, Verlauf
// --------------------------------------------------------------------------- //
async function printLabel() {
  const btn = $("#btnPrint");
  if (btn.disabled) return;
  btn.disabled = true;
  updatePrintButton(printerStatus && printerStatus.off && printerStatus.power_switch ? "Schalte ein …" : "Drucke …");
  try {
    const r = await api("api/print", { json: requestBody() });
    alertMsg(`Gedruckt: ${r.printed} Etikett${r.printed === 1 ? "" : "en"}${r.dry_run ? " (Trockenlauf)" : ""}`, true);
    loadHistory(); loadStatus(true);
  } catch (e) {
    alertMsg("Druck fehlgeschlagen: " + e.message);
  } finally { btn.disabled = false; updatePrintButton(); }
}

function renderTape(s) {
  const sw = $("#tapeSwatch"), text = $("#tapeWidth"), pill = $("#statusPill");
  if (s && s.ok && s.tape_mm) {
    const mm = s.tape_mm === 4 ? 3.5 : s.tape_mm;
    sw.style.background = s.tape_color_hex;
    sw.style.color = s.text_color_hex;
    sw.style.height = `${Math.round(10 + mm * 0.9)}px`;
    text.textContent = `${s.tape_label}, ${s.text_color} auf ${s.tape_color}`;
    pill.title = `Eingelegtes Band: ${s.tape_label}, ${s.text_color} auf ${s.tape_color} (${s.media_type}). Klicken zum Aktualisieren`;
    lastTape = `${s.tape_label} ${s.tape_color}`;
  } else {
    sw.removeAttribute("style");
    text.textContent = s && s.ok ? "Kein Band eingelegt" : s && s.off ? "Drucker aus" : "Nicht erreichbar";
    pill.title = (lastTape ? `Zuletzt eingelegt: ${lastTape}. ` : "") + "Klicken zum Aktualisieren";
  }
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
      pill.className = "status " + (s.dry_run ? "dry" : s.errors.length ? "err" : "ok");
      $("#statusText").textContent = `${s.model}${s.errors.length ? " · " + s.errors.join(", ") : " · bereit"}`;
    } else {
      pill.className = "status " + (s.off ? "off" : "err");
      $("#statusText").textContent = s.off ? (s.power_switch ? "startet beim Drucken" : "oder nicht angeschlossen")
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
    pill.className = "status err"; $("#statusText").textContent = "Fehler: " + e.message;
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

async function loadTemplates() {
  try {
    const { templates } = await api("api/templates");
    const grid = $("#tplGrid");
    if (!templates.length) {
      grid.replaceChildren(el("div", "empty", "Noch keine eigenen Vorlagen. Im Bereich Gestalten auf „Speichern“ tippen."));
      return;
    }
    const get = (t) => api(`api/templates/${encodeURIComponent(t.id)}`);
    grid.replaceChildren(...templates.map((t) => {
      const main = card(thumbBox(async () => { const { label } = await get(t); return { label, tape: label.tape || "auto" }; }), t.name,
        t.updated ? `Gespeichert am ${new Date(t.updated * 1000).toLocaleDateString("de-DE")}` : "");
      main.firstChild.onclick = async () => {
        try { setLabel((await get(t)).label, { id: t.id, name: t.name }); setView("edit"); }
        catch (e) { alertMsg(e.message); }
      };
      const del = iconButton("trash", `Vorlage „${t.name}“ löschen`, "danger");
      del.onclick = async () => {
        if (await ask({ title: "Vorlage löschen?", text: `„${t.name}“ wird endgültig gelöscht.`, ok: "Löschen" }) === null) return;
        try {
          await api(`api/templates/${encodeURIComponent(t.id)}`, { method: "DELETE" });
          if (state.tpl && state.tpl.id === t.id) { state.tpl = null; renderDocName(); saveDraft(); }
        } catch (e) { alertMsg(e.message); }
        loadTemplates();
      };
      main.appendChild(del);
      return main;
    }));
  } catch (e) { alertMsg(e.message); }
}

/** Karte mit Vorschau auf der Matte, Name und Beschreibung. */
function card(preview, name, desc) {
  const wrap = el("div", "card");
  const main = el("button", "card-main"); main.type = "button";
  const text = el("span", "card-text");
  text.append(el("strong", "", name));
  if (desc) text.append(el("small", "", desc));
  main.append(preview, text);
  wrap.appendChild(main);
  return wrap;
}

async function saveTemplate() {
  const name = await ask({ title: "Als Vorlage speichern", text: "Gleicher Name überschreibt die vorhandene Vorlage.",
    ok: "Speichern", value: state.tpl ? state.tpl.name : "" });
  if (!name) return;
  try {
    const r = await api(`api/templates/${encodeURIComponent(name)}`, { method: "PUT", json: { name, label: cleanLabel() } });
    state.tpl = { id: r.id, name: r.name }; renderDocName(); saveDraft();
    alertMsg(`Vorlage „${r.name}“ gespeichert`, true);
  } catch (err) { alertMsg(err.message); }
}

function renderDocName() {
  const h = $("#docName");
  h.textContent = state.tpl ? state.tpl.name : "Neues Etikett"; h.title = h.textContent;
}

function setLabel(label, tpl = null) {
  state.tpl = tpl;
  state.label = { ...newLabel(), ...structuredClone(label) };
  state.label.blocks = (state.label.blocks || []).map((b) => ({ ...(DEFAULTS[b.type] ? DEFAULTS[b.type]() : {}), ...b,
    text: b.text ?? (Array.isArray(b.lines) ? b.lines.join("\n") : undefined) }));
  for (const b of state.label.blocks) { delete b.lines; if (b.type !== "text") delete b.text; }
  // Vorlage mit mehreren Symbolen: Listenmodus gehört dazu
  if (state.label.blocks.some((b) => (b.icons || []).length > 1)) state.series.mode = "list";
  renderDocName(); renderAll(); changed();
}

/** Druck aus dem Verlauf zurück in den Editor, Listen (Zeilen und Symbole) inklusive. */
function loadFromHistory(h) {
  const rows = h.series || [];
  const blocks = (h.label.blocks || []).map((b) => ({ ...b }));
  let list = false;
  const t = blocks.find((b) => b.type === "text" && b.text === "{wert}");
  if (t && rows.length) {
    t.text = rows.map((r) => String(r.wert ?? "").replace(/\n/g, "|")).filter(Boolean).join("\n"); list = true;
  }
  const s = blocks.find((b) => b.type === "icon" && b.icon === "{symbol}");
  if (s && rows.length) { s.icons = rows.map((r) => r.symbol).filter(Boolean); s.icon = s.icons[0] || ""; list = true; }
  if (list) state.series.mode = "list"; else if (state.series.mode === "list") state.series.mode = "off";
  state.page = 0;
  setLabel({ ...h.label, blocks });
  setView("edit");
}

async function loadHistory() {
  if (state.view !== "history") return; // wird beim Öffnen des Bereichs geladen
  try {
    const { history } = await api("api/history");
    const ul = $("#history");
    ul.replaceChildren(...history.map((h) => {
      const li = el("li");
      li.appendChild(h.label ? thumbBox(async () => ({ label: h.label, tape: h.tape_mm, variables: { ...h.variables, ...(h.series || [])[0] } }))
        : el("div", "mat", "Keine Vorschau"));
      const text = el("div", "history-text");
      const s = el("strong", "", h.summary || "Ohne Text"); s.title = s.textContent;
      text.append(s, el("small", "", `${new Date(h.time * 1000).toLocaleString("de-DE", { dateStyle: "medium", timeStyle: "short" })}, `
        + `${h.count} Etikett${h.count === 1 ? "" : "en"}, ${h.tape_mm === 4 ? "3,5" : h.tape_mm} mm`));
      li.appendChild(text);
      const acts = el("div", "history-btns");
      if (h.label) {
        const b = el("button", "btn small", "Laden");
        b.onclick = () => loadFromHistory(h);
        acts.appendChild(b);
      }
      if (h.id) {
        const d = iconButton("trash", "Aus dem Verlauf löschen", "danger");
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
    if (!history.length) ul.replaceChildren(el("li", "empty", "Noch nichts gedruckt. Hier erscheinen die letzten 30 Drucke."));
  } catch (e) { alertMsg(e.message); }
}

function saveDraft() {
  try { localStorage.setItem(DRAFT_KEY, JSON.stringify({ label: cleanLabel(), print: state.print, series: state.series, tpl: state.tpl })); } catch { /* egal */ }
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
      state.tpl = d.tpl || null;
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
    // am Handy nicht automatisch fokussieren (Tastatur/Zoom)
    if (input && !matchMedia("(pointer: coarse)").matches) input.focus({ preventScroll: true });
    if (last) last.scrollIntoView({ block: "end", behavior: "smooth" });
  }));
  $("#btnPrint").addEventListener("click", printLabel);
  document.addEventListener("keydown", (e) => {
    if (e.key === "Enter" && (e.ctrlKey || e.metaKey) && state.view === "edit" && !$("#ask").open) { e.preventDefault(); printLabel(); }
  });
  $("#statusPill").addEventListener("click", () => loadStatus(true));
  $("#powerToggle").addEventListener("click", togglePower);
  $("#statusRefresh").addEventListener("click", () => loadStatus(true));
  $("#toastClose").addEventListener("click", () => { $("#toast").hidden = true; });
  document.querySelectorAll("[data-view]").forEach((b) => b.addEventListener("click", () => setView(b.dataset.view)));
  $("#copiesMinus").addEventListener("click", () => setCopies(state.print.copies - 1));
  $("#copiesPlus").addEventListener("click", () => setCopies(state.print.copies + 1));
  $("#copies").addEventListener("input", (e) => setCopies(Number(e.target.value), false));
  $("#copies").addEventListener("blur", (e) => { e.target.value = state.print.copies; });
  document.querySelectorAll("#seriesMode button").forEach((b) => b.addEventListener("click", () => setSeriesMode(b.dataset.mode)));
  $("#seriesFile").addEventListener("change", async (e) => {
    try { await loadSeriesFile(e.target.files[0]); } catch (err) { alertMsg(err.message); }
    e.target.value = "";
  });
  $("#pagePrev").addEventListener("click", () => { state.page = Math.max(0, state.page - 1); preview(); });
  $("#pageNext").addEventListener("click", () => { state.page += 1; preview(); });
  setInterval(pollPower, 5000);
  document.addEventListener("visibilitychange", () => { if (!document.hidden) loadStatus(); });
  // Bereich „Etikett“ auf/zu merken
  const ld = $("#labelDetails");
  try { if (localStorage.getItem("ptouch.labelOpen") === "0") ld.open = false; } catch { /* egal */ }
  ld.addEventListener("toggle", () => { try { localStorage.setItem("ptouch.labelOpen", ld.open ? "1" : "0"); } catch { /* egal */ } });
  $("#historyClear").addEventListener("click", async () => {
    if (await ask({ title: "Verlauf leeren?", text: "Alle Einträge werden endgültig gelöscht.", ok: "Leeren" }) === null) return;
    try { await api("api/history", { method: "DELETE" }); } catch (e) { alertMsg(e.message); }
    loadHistory();
  });
  $("#btnPower").addEventListener("click", async () => {
    const b = $("#btnPower"); b.disabled = true; $("#statusText").textContent = "Schalte Drucker ein …";
    try { await api("api/power", { json: { state: "on" } }); }
    catch (e) { alertMsg(e.message); }
    finally { b.disabled = false; loadStatus(true); }
  });
  $("#zoomIn").addEventListener("click", () => zoomBy(1));
  $("#zoomOut").addEventListener("click", () => zoomBy(-1));
  $("#zoomVal").addEventListener("click", () => { userZoom = 0; drawPreview(); });
  $("#realColors").addEventListener("change", drawPreview);
  window.addEventListener("resize", () => { clearTimeout(window._rz); window._rz = setTimeout(drawPreview, 150); });
  $("#btnNew").addEventListener("click", () => setLabel(newLabel()));
  $("#tplSave").addEventListener("click", saveTemplate);
  $("#iconFile").accept = IMAGE_ACCEPT;
  $("#iconFile").addEventListener("change", async (e) => {
    if ((await uploadIcons([...e.target.files])).length) renderBlocks();
    e.target.value = "";
  });
  $("#fontFile").addEventListener("change", async (e) => {
    const f = e.target.files[0]; if (!f) return;
    const fd = new FormData(); fd.append("file", f);
    try {
      const r = await api("api/fonts", { method: "POST", body: fd });
      alertMsg(`Schrift installiert: ${r.family} (${r.style})`, true);
      await loadFonts(); renderBlocks();
    } catch (err) { alertMsg(err.message); }
    e.target.value = "";
  });
}

/** Meldung unten im Bild. Fehler bleiben stehen, bis man sie schließt. */
function alertMsg(text, ok = false) {
  const t = $("#toast");
  clearTimeout(alertMsg.t);
  t.className = "toast" + (ok ? "" : " err");
  t.setAttribute("role", ok ? "status" : "alert");
  $("#toastText").textContent = text; t.hidden = false;
  if (ok) alertMsg.t = setTimeout(() => { t.hidden = true; }, 4000);
}

/** Rückfrage. Mit "value" als Eingabefeld. Ergebnis: Text (oder ""), bei Abbruch null. */
function ask({ title, text = "", ok = "OK", value }) {
  const dlg = $("#ask"), input = $("#askInput");
  $("#askTitle").textContent = title; $("#askText").textContent = text; $("#askOk").textContent = ok;
  input.hidden = value === undefined; input.value = value || ""; input.required = value !== undefined;
  $("#askCancel").onclick = () => dlg.close("");
  dlg.returnValue = "";
  return new Promise((resolve) => {
    dlg.addEventListener("close", () => resolve(dlg.returnValue === "ok" ? input.value.trim() : null), { once: true });
    dlg.showModal();
    if (value !== undefined) input.select();
  });
}

/** Zwischen Gestalten, Vorlagen, Verlauf und Drucker wechseln. */
function setView(view) {
  if (state.view === "edit") state.editScroll = $("#main").scrollTop;
  state.view = view;
  document.querySelectorAll("main > .view").forEach((v) => { v.hidden = v.id !== `view-${view}`; });
  document.querySelectorAll("[data-view]").forEach((b) => {
    if (b.dataset.view === view) b.setAttribute("aria-current", "page"); else b.removeAttribute("aria-current");
  });
  $("#main").scrollTop = view === "edit" ? state.editScroll || 0 : 0;
  if (view === "edit") drawPreview();
  if (view === "templates") { loadTemplates(); loadGallery(); }
  if (view === "history") loadHistory();
  if (view === "printer") loadStatus();
}

async function loadIcons() {
  try { iconList = (await api("api/icons")).icons; } catch { iconList = []; }
}

// --------------------------------------------------------------------------- //
// Fertige Vorlagen
// --------------------------------------------------------------------------- //
async function loadGallery() {
  const grid = $("#galleryGrid");
  $("#galleryInfo").textContent = "Lade Vorlagen …";
  try {
    const data = await api(`api/gallery?tape=${encodeURIComponent(state.label.tape)}`);
    $("#galleryInfo").textContent = `Vorschau für ${data.tape_mm === 4 ? "3,5" : data.tape_mm} mm Band. Antippen zum Übernehmen.`;
    grid.replaceChildren(...data.items.map((it) => {
      const pv = el("div", "mat");
      if (it.preview) { const im = el("img"); im.src = it.preview; im.alt = ""; pv.appendChild(im); }
      else pv.textContent = it.error || "passt nicht";
      const c = card(pv, it.name, `${it.description}. Empfohlen: ${it.tape} mm`);
      c.firstChild.onclick = () => applyGalleryItem(it);
      return c;
    }));
  } catch (e) { $("#galleryInfo").textContent = "Fehler: " + e.message; }
}

function applyGalleryItem(it) {
  state.series = { mode: (it.series && it.series.mode) || "off" };
  if (it.series && it.series.mode === "numbers") Object.assign(state.print, { start: 1, count: 5, step: 1 });
  state.print.cut = (it.print && it.print.cut) || (state.print.cut === "strip" ? "full" : state.print.cut);
  state.page = 0;
  setLabel(it.series && it.series.mode === "list" ? adoptListText(it.label, it.series.text) : it.label);
  state.editScroll = 0;
  setView("edit");
  alertMsg(`Vorlage „${it.name}“ übernommen. Jetzt die Texte anpassen.`, true);
}

async function loadFonts() {
  try { fontList = (await api("api/fonts")).fonts; } catch { fontList = []; }
}

(async function init() {
  bind();
  try { meta = await api("api/meta"); } catch { /* Standardwerte */ }
  await Promise.all([loadFonts(), loadIcons()]);
  const draft = loadDraft();
  renderOwnIcons();
  if (draft) setLabel(draft, state.tpl); else renderAll();
  changed();
  loadStatus();
})();

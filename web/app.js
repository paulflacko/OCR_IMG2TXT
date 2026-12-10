// Bild-zu-Text im Browser: Tesseract.js erkennt den Text direkt auf dem Gerät.
// Die Oberflächentexte kommen aus locales/ (dieselben Dateien wie die Desktop-Version).
"use strict";

const $ = (id) => document.getElementById(id);

// Tesseract-Sprachcode -> BCP-47 (für den Sprachnamen in der Oberflächensprache)
const TESS_LANGS = {
  deu: "de", eng: "en", srp_latn: "sr-Latn", srp: "sr-Cyrl", hrv: "hr", bos: "bs", slv: "sl",
  mkd: "mk", bul: "bg", rus: "ru", ukr: "uk", bel: "be", pol: "pl", ces: "cs", slk: "sk",
  hun: "hu", ron: "ro", fra: "fr", spa: "es", ita: "it", por: "pt", nld: "nl", cat: "ca",
  glg: "gl", eus: "eu", dan: "da", swe: "sv", nor: "nb", fin: "fi", isl: "is", est: "et",
  lav: "lv", lit: "lt", gle: "ga", mlt: "mt", sqi: "sq", tur: "tr", ell: "el", ara: "ar",
  fas: "fa", heb: "he", hin: "hi", ben: "bn", tam: "ta", tel: "te", tha: "th", vie: "vi",
  ind: "id", chi_sim: "zh-Hans", chi_tra: "zh-Hant", jpn: "ja", kor: "ko",
};
const NON_LATIN = new Set(["srp", "mkd", "bul", "rus", "ukr", "bel", "ell", "ara", "fas", "heb",
  "hin", "ben", "tam", "tel", "tha", "chi_sim", "chi_tra", "jpn", "kor"]);
// Tesseract setzt zwischen chinesische/japanische Zeichen oft Leerzeichen
const CJK = "\\u3040-\\u30ff\\u3400-\\u4dbf\\u4e00-\\u9fff\\uf900-\\ufaff\\u3000-\\u303f\\uff00-\\uffef";
const CJK_GAP = new RegExp(`([${CJK}])[ \\t]+(?=[${CJK}])`, "g");

const state = {
  ui: "en", names: {}, texts: {}, fallback: {},
  langs: [], items: [], selected: null, nextId: 1,
  busy: false, worker: null, workerLangs: "", status: null,
};

// ------------------------------------------------------------------ Texte
function tr(key, kw) {
  let s = state.texts[key] ?? state.fallback[key] ?? key;
  if (kw) s = s.replace(/\{(\w+)\}/g, (m, k) => (k in kw ? kw[k] : m));
  return s;
}

async function loadJson(path) {
  const res = await fetch(path);
  if (!res.ok) throw new Error(`${path}: ${res.status}`);
  return res.json();
}

function matchUi(tag) {
  const t = tag.toLowerCase();
  if (t.startsWith("sr")) return t.includes("latn") ? "sr-Latn" : "sr-Cyrl";
  if (t.startsWith("zh")) return "zh-Hans";
  const base = t.split("-")[0];
  return Object.keys(state.names).find((c) => c.toLowerCase() === base) || null;
}

async function setUi(code) {
  state.ui = code;
  state.texts = await loadJson(`locales/${code}.json`);
  localStorage.setItem("ocr.ui", code);
  document.documentElement.lang = code;
  $("uiLang").value = code;
  for (const el of document.querySelectorAll("[data-i18n]")) el.textContent = tr(el.dataset.i18n);
  for (const el of document.querySelectorAll("[data-i18n-placeholder]")) el.placeholder = tr(el.dataset.i18nPlaceholder);
  for (const el of document.querySelectorAll("[data-i18n-label]")) el.setAttribute("aria-label", tr(el.dataset.i18nLabel));
  document.title = tr("web_title");
  renderLangs();
  renderList();
  renderStatus();
}

function langName(code) {
  try {
    const dn = new Intl.DisplayNames([state.ui, "en"], { type: "language" });
    const name = dn.of(TESS_LANGS[code]);
    return name.charAt(0).toLocaleUpperCase(state.ui) + name.slice(1);
  } catch {
    return code;
  }
}

// ------------------------------------------------------------- Textsprachen
function defaultLangs() {
  const bcp = { "sr-Latn": "sr-Latn", "sr-Cyrl": "sr-Cyrl", "zh-Hans": "zh-Hans" }[state.ui] || state.ui;
  const own = Object.keys(TESS_LANGS).find((k) => TESS_LANGS[k] === bcp);
  if (!own || own === "eng") return ["eng"];
  return NON_LATIN.has(own) ? [own] : [own, "eng"];
}

function setLangs(langs) {
  state.langs = langs;
  localStorage.setItem("ocr.langs", JSON.stringify(langs));
  renderLangs();
}

function renderLangs() {
  const chips = $("langChips");
  chips.replaceChildren();
  for (const code of state.langs) {
    const chip = document.createElement("span");
    chip.className = "chip";
    chip.textContent = langName(code);
    const x = document.createElement("button");
    x.type = "button";
    x.textContent = "×";
    x.setAttribute("aria-label", tr("web_remove_lang", { lang: langName(code) }));
    x.onclick = () => setLangs(state.langs.filter((l) => l !== code));
    chip.append(x);
    chips.append(chip);
  }
  const sel = $("addLang");
  sel.replaceChildren(new Option(tr("web_add_lang"), ""));
  const collator = new Intl.Collator(state.ui);
  Object.keys(TESS_LANGS)
    .filter((c) => !state.langs.includes(c))
    .map((c) => [c, langName(c)])
    .sort((a, b) => collator.compare(a[1], b[1]))
    .forEach(([c, n]) => sel.add(new Option(n, c)));
}

// ------------------------------------------------------------------ Status
function setStatus(key, kw) {
  state.status = key ? { key, kw } : null;
  renderStatus();
}

function renderStatus() {
  const s = state.status;
  $("status").textContent = s ? tr(s.key, s.kw) : "";
}

function setProgress(value) {
  const p = $("progress");
  p.hidden = value == null;
  if (value != null) p.value = value;
}

// ------------------------------------------------------------------- Liste
function addFiles(fileList) {
  let added = 0;
  for (const file of fileList) {
    if (!file.type.startsWith("image/") && !/\.(bmp|png|jpe?g)$/i.test(file.name)) {
      setStatus("not_image", { name: file.name });
      continue;
    }
    // Eingefügte Bilder heißen im Browser alle "image.png" - durchnummerieren
    const name = file.name && file.name !== "image.png" ? file.name : `image-${state.nextId}.png`;
    const item = { id: state.nextId++, file, name, url: URL.createObjectURL(file), status: "wait", text: "", error: "" };
    state.items.push(item);
    if (state.selected == null) state.selected = item.id;
    added++;
  }
  if (!added) return;
  renderList();
  showSelected();
  pump();
}

function renderList() {
  const list = $("list");
  list.replaceChildren();
  for (const item of state.items) {
    const li = document.createElement("li");
    li.className = `item ${item.status}` + (item.id === state.selected ? " selected" : "");
    li.tabIndex = 0;
    li.setAttribute("role", "button");
    li.setAttribute("aria-pressed", String(item.id === state.selected));
    const img = document.createElement("img");
    img.src = item.url;
    img.alt = "";
    const label = document.createElement("span");
    label.className = "name";
    label.textContent = item.name;
    const badge = document.createElement("span");
    badge.className = "badge";
    badge.textContent = { wait: "…", run: "⟳", ok: "OK", err: "!" }[item.status];
    li.append(img, label, badge);
    li.onclick = () => select(item.id);
    li.onkeydown = (e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); select(item.id); } };
    list.append(li);
  }
  $("empty").hidden = state.items.length > 0;
}

function select(id) {
  state.selected = id;
  renderList();
  showSelected();
  if (window.matchMedia("(max-width: 800px)").matches) $("resultPane").scrollIntoView({ behavior: "smooth" });
}

function current() {
  return state.items.find((i) => i.id === state.selected) || null;
}

function showSelected() {
  const item = current();
  const text = $("text");
  $("previewBox").hidden = !item;
  if (!item) {
    text.value = "";
    return;
  }
  $("preview").src = item.url;
  if (item.status === "ok") text.value = item.text;
  else if (item.status === "err") text.value = tr("error", { error: item.error });
  else text.value = tr("recognizing");
  text.readOnly = item.status !== "ok";
}

// --------------------------------------------------------------- Erkennung
async function ensureWorker(langs) {
  const key = langs.join("+");
  if (state.worker && state.workerLangs === key) return state.worker;
  setStatus("web_loading", { langs: langs.map(langName).join(", ") });
  setProgress(0);
  try {
    if (!state.worker) {
      state.worker = await Tesseract.createWorker(langs, 1, {
        workerPath: new URL("vendor/worker.min.js", location.href).href,
        corePath: new URL("vendor/core/", location.href).href,
        workerBlobURL: false,
        logger: (m) => { if (typeof m.progress === "number") setProgress(m.progress); },
      });
    } else {
      await state.worker.reinitialize(langs, 1);
    }
  } catch (err) {
    if (state.worker) await state.worker.terminate().catch(() => {});
    state.worker = null;
    state.workerLangs = "";
    throw err;
  }
  state.workerLangs = key;
  return state.worker;
}

// Bild in eine Leinwand zeichnen: Drehung laut EXIF (macht der Browser), weißer
// Hintergrund statt Transparenz, kleine Bilder vergrößern, riesige Fotos verkleinern.
async function prepare(file) {
  const url = URL.createObjectURL(file);
  try {
    const img = new Image();
    img.src = url;
    await img.decode();
    const w = img.naturalWidth, h = img.naturalHeight, longest = Math.max(w, h);
    let s = 1;
    if (longest < 1200) s = Math.min(4, 1200 / longest);
    else if (longest > 3000) s = 3000 / longest;
    const canvas = document.createElement("canvas");
    canvas.width = Math.round(w * s);
    canvas.height = Math.round(h * s);
    const g = canvas.getContext("2d");
    g.fillStyle = "#fff";
    g.fillRect(0, 0, canvas.width, canvas.height);
    g.imageSmoothingQuality = "high";
    g.drawImage(img, 0, 0, canvas.width, canvas.height);
    return canvas;
  } catch {
    throw new Error(tr("not_image", { name: file.name }));
  } finally {
    URL.revokeObjectURL(url);
  }
}

// Leerzeichen zwischen CJK-Zeichen und unsichtbare Trennzeichen (ZWNJ) am Wortende
// entfernen - Tesseract hängt sie z. B. bei Tamil an; innerhalb von Wörtern (Persisch) bleiben sie.
function cleanText(text) {
  return text.replace(CJK_GAP, "$1").replace(/‌+(?=\s|$)/g, "").split("\n").map((l) => l.trimEnd()).join("\n").trim();
}

async function pump() {
  if (state.busy) return;
  if (!state.items.some((i) => i.status === "wait")) return;
  if (!state.langs.length) {
    setStatus("web_no_lang");
    return;
  }
  state.busy = true;
  let done = 0;
  try {
    for (;;) {
      const item = state.items.find((i) => i.status === "wait");
      if (!item) break;
      const total = done + state.items.filter((i) => i.status === "wait").length;
      item.status = "run";
      renderList();
      try {
        const worker = await ensureWorker(state.langs);
        setStatus("progress", { done, total });
        setProgress(0);
        const canvas = await prepare(item.file);
        const { data } = await worker.recognize(canvas);
        item.text = cleanText(data.text);
        item.status = "ok";
      } catch (err) {
        item.status = "err";
        item.error = (err && err.message) || String(err);
      }
      done++;
      renderList();
      if (item.id === state.selected) showSelected();
    }
  } finally {
    state.busy = false;
    setProgress(null);
  }
  const errors = state.items.filter((i) => i.status === "err").length;
  setStatus(errors ? "web_done_errors" : "web_done", { count: state.items.length, errors });
  if (navigator.serviceWorker && navigator.serviceWorker.controller && state.items.some((i) => i.status === "ok")) {
    localStorage.setItem("ocr.used", "1");
    $("offline").hidden = false;
  }
}

// ----------------------------------------------------------------- Aktionen
function download(name, text) {
  const a = document.createElement("a");
  a.href = URL.createObjectURL(new Blob([text], { type: "text/plain;charset=utf-8" }));
  a.download = name;
  document.body.append(a);
  a.click();
  a.remove();
  setTimeout(() => URL.revokeObjectURL(a.href), 1000);
}

async function copyText() {
  const item = current();
  if (!item || item.status !== "ok") return;
  try {
    await navigator.clipboard.writeText(item.text);
  } catch {
    $("text").select();
    document.execCommand("copy");
  }
  setStatus("copied");
}

function saveCurrent() {
  const item = current();
  if (!item || item.status !== "ok") return;
  download(item.name.replace(/\.[^.]+$/, "") + ".txt", item.text + "\n");
}

function saveAll() {
  const ok = state.items.filter((i) => i.status === "ok");
  if (!ok.length) return;
  const text = ok.length === 1 ? ok[0].text + "\n"
    : ok.map((i) => `===== ${i.name} =====\n${i.text}\n`).join("\n");
  download(tr("all_file_name"), text);
}

function rerun() {
  if (state.busy) return;
  for (const i of state.items) i.status = "wait";
  renderList();
  showSelected();
  pump();
}

function clearList() {
  if (state.busy) {
    setStatus("wait_clear");
    return;
  }
  for (const i of state.items) URL.revokeObjectURL(i.url);
  state.items = [];
  state.selected = null;
  renderList();
  showSelected();
  setStatus("cleared");
}

// -------------------------------------------------------------------- Start
async function init() {
  state.names = await loadJson("locales/index.json");
  state.fallback = await loadJson("locales/en.json");
  const uiSel = $("uiLang");
  for (const [code, name] of Object.entries(state.names)) uiSel.add(new Option(name, code));

  let ui = localStorage.getItem("ocr.ui");
  if (!(ui in state.names)) ui = navigator.languages.map(matchUi).find(Boolean) || "en";
  try {
    state.langs = JSON.parse(localStorage.getItem("ocr.langs")).filter((l) => l in TESS_LANGS);
  } catch {
    state.langs = null;
  }
  state.ui = ui;
  if (!state.langs || !state.langs.length) state.langs = defaultLangs();
  await setUi(ui);
  setStatus(null);

  uiSel.onchange = () => setUi(uiSel.value);
  $("addLang").onchange = (e) => { if (e.target.value) setLangs([...state.langs, e.target.value]); };
  $("btnChoose").onclick = () => $("fileInput").click();
  $("btnCamera").onclick = () => $("cameraInput").click();
  $("btnCamera").hidden = !window.matchMedia("(pointer: coarse)").matches;
  for (const id of ["fileInput", "cameraInput"]) {
    $(id).onchange = (e) => { addFiles(e.target.files); e.target.value = ""; };
  }
  $("btnRerun").onclick = rerun;
  $("btnClear").onclick = clearList;
  $("btnCopy").onclick = copyText;
  $("btnSave").onclick = saveCurrent;
  $("btnSaveAll").onclick = saveAll;
  $("text").oninput = (e) => { const item = current(); if (item && item.status === "ok") item.text = e.target.value; };

  document.addEventListener("dragover", (e) => { e.preventDefault(); document.body.classList.add("dragging"); });
  document.addEventListener("dragleave", (e) => { if (!e.relatedTarget) document.body.classList.remove("dragging"); });
  document.addEventListener("drop", (e) => {
    e.preventDefault();
    document.body.classList.remove("dragging");
    addFiles(e.dataTransfer.files);
  });
  document.addEventListener("paste", (e) => {
    if (e.clipboardData && e.clipboardData.files.length) addFiles(e.clipboardData.files);
  });

  if ("serviceWorker" in navigator && (location.protocol === "https:" || location.hostname === "localhost")) {
    navigator.serviceWorker.register("sw.js").catch(() => {});
    if (navigator.serviceWorker.controller && localStorage.getItem("ocr.used")) $("offline").hidden = false;
  }
}

init().catch((err) => { $("status").textContent = String(err); });

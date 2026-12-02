// app.js - UI glue for the FT-710 browser firmware patcher.
// All work is local: File API in, Blob download out, zero network (CSP connect-src 'none').

import * as sfl from "./sfl.js";

// --- mod registry -----------------------------------------------------------
// Mods are data-only JSON files in site/mods/*.json. The strict CSP forbids any
// network request (connect-src 'none'), so the page cannot fetch() or import them
// at runtime; tools/site/embed_mods.py embeds each file verbatim into index.html
// as an inline <script type="application/json" class="mod-data"> block, which we
// read from the DOM here. No network, no build at runtime.
function loadMods() {
  const out = [];
  for (const el of document.querySelectorAll("script.mod-data")) {
    try {
      out.push(JSON.parse(el.textContent));
    } catch (err) {
      console.error("failed to parse mod block", el.dataset.src, err);
    }
  }
  return out;
}

const MODS = loadMods();

// --- state ------------------------------------------------------------------
const state = {
  fileName: null,
  bytes: null,        // Uint8Array of the chosen .SFL
  inputSflHash: null, // SHA-256 of the chosen file
  decoded: null,      // { header, payload, image } or null if not a usable SFL
  selectedMod: null,
};

const $ = (id) => document.getElementById(id);
const fileInput = $("file");
const fileInfo = $("file-info");
const modList = $("mod-list");
const applyBtn = $("apply");
const pinsBox = $("pins");
const resultBox = $("result");
const downloadLink = $("download");

let downloadUrl = null;

// --- helpers ----------------------------------------------------------------

function resetResult() {
  pinsBox.hidden = true;
  pinsBox.innerHTML = "";
  resultBox.textContent = "";
  resultBox.className = "result";
  downloadLink.hidden = true;
  if (downloadUrl) { URL.revokeObjectURL(downloadUrl); downloadUrl = null; }
}

function modMatchesFile(mod) {
  return state.inputSflHash && mod.pins && mod.pins.input_sfl === state.inputSflHash;
}

function renderMods() {
  modList.innerHTML = "";
  for (const mod of MODS) {
    const li = document.createElement("li");
    const matches = modMatchesFile(mod);
    const haveFile = !!state.bytes;
    li.setAttribute("aria-disabled", String(!matches));

    const label = document.createElement("label");
    const radio = document.createElement("input");
    radio.type = "radio";
    radio.name = "mod";
    radio.value = mod.name;
    radio.disabled = !matches;
    radio.addEventListener("change", () => { state.selectedMod = mod; onSelectMod(li); });

    const body = document.createElement("div");
    const name = document.createElement("div");
    name.className = "mod-name";
    name.textContent = mod.name;

    const badge = document.createElement("span");
    badge.className = "badge " + (haveFile ? (matches ? "match" : "nomatch") : "");
    if (haveFile) badge.textContent = matches ? "matches your file" : "does not match your file";

    const desc = document.createElement("div");
    desc.className = "mod-desc";
    desc.textContent = mod.description;

    const target = document.createElement("div");
    target.className = "mod-target";
    const t = mod.target || {};
    target.textContent = `Target: ${t.image || "?"} ${t.version || ""} (${t.input_sfl_name || "?"})`;

    if (haveFile) { name.appendChild(document.createTextNode(" ")); name.appendChild(badge); }
    body.append(name, desc, target);
    label.append(radio, body);
    li.appendChild(label);
    modList.appendChild(li);
  }
}

function onSelectMod(li) {
  for (const el of modList.querySelectorAll("li")) el.classList.remove("selected");
  li.classList.add("selected");
  applyBtn.disabled = false;
  resetResult();
}

// --- file selection ---------------------------------------------------------

fileInput.addEventListener("change", async () => {
  resetResult();
  applyBtn.disabled = true;
  state.selectedMod = null;
  const file = fileInput.files && fileInput.files[0];
  if (!file) { fileInfo.hidden = true; return; }

  state.fileName = file.name;
  const buf = await file.arrayBuffer();
  state.bytes = new Uint8Array(buf);
  state.inputSflHash = await sfl.sha256Hex(state.bytes);

  let detail = "";
  state.decoded = null;
  try {
    state.decoded = sfl.decodeSfl(state.bytes);
    const h = state.decoded.header;
    detail = `Recognized: ${sfl.imageName(h.tag)} (tag ${h.tag}), version ${h.fields["FIRM VERSION"] || "?"}, ` +
             `${state.bytes.length} bytes, header CRC verified.`;
  } catch (err) {
    detail = `This file could not be used as a supported .SFL: ${err.message}`;
  }

  const anyMatch = MODS.some(modMatchesFile);
  fileInfo.hidden = false;
  fileInfo.className = "info " + (anyMatch ? "match" : "nomatch");
  fileInfo.innerHTML =
    `<div><strong>${escapeHtml(file.name)}</strong></div>` +
    `<div>SHA-256: <code>${state.inputSflHash}</code></div>` +
    `<div>${escapeHtml(detail)}</div>` +
    `<div>${anyMatch ? "A listed modification matches this file." :
       "No listed modification targets this exact file. Patching is only offered for files that match a mod's input hash."}</div>`;

  renderMods();
});

// --- apply, verify, download ------------------------------------------------

applyBtn.addEventListener("click", async () => {
  resetResult();
  const mod = state.selectedMod;
  if (!mod || !state.bytes) return;

  const rows = [];      // {key, label, expected, got, ok}
  let stageError = null;
  let outSfl = null;

  try {
    // Stage 1: input .SFL hash
    rows.push(pinRow("input_sfl", "Input .SFL", mod.pins.input_sfl, state.inputSflHash));

    // Must be a usable SFL to go further.
    const dec = state.decoded || sfl.decodeSfl(state.bytes);
    const inImg = await sfl.sha256Hex(dec.image);
    rows.push(pinRow("input_image", "Decoded input image", mod.pins.input_image, inImg));

    // Stage 3: apply edits -> output image
    const patched = sfl.applyEdits(dec.image, mod.edits);
    const outImg = await sfl.sha256Hex(patched);
    rows.push(pinRow("output_image", "Decoded output image", mod.pins.output_image, outImg));

    // Stage 4: re-encode -> output .SFL
    outSfl = sfl.encodeSfl(state.bytes, dec.header, patched);
    const outSflHash = await sfl.sha256Hex(outSfl);
    rows.push(pinRow("output_sfl", "Output .SFL", mod.pins.output_sfl, outSflHash));
  } catch (err) {
    stageError = err.message;
  }

  renderPins(rows);

  const allOk = !stageError && rows.length === 4 && rows.every((r) => r.ok);
  if (allOk) {
    // Only now do we create a downloadable file. No pin match => no download.
    const outName = (mod.target && mod.target.output_sfl_name) || "patched.SFL";
    const blob = new Blob([outSfl], { type: "application/octet-stream" });
    downloadUrl = URL.createObjectURL(blob);
    downloadLink.href = downloadUrl;
    downloadLink.download = outName;
    downloadLink.hidden = false;
    resultBox.className = "result ok";
    resultBox.textContent = "All four safety hashes match. The modified file is ready to download.";
  } else {
    downloadLink.hidden = true;
    resultBox.className = "result bad";
    const failed = rows.find((r) => !r.ok);
    resultBox.textContent = stageError
      ? `Refused: ${stageError}. No file was produced.`
      : `Refused: the ${failed ? failed.label.toLowerCase() : "integrity"} hash did not match its safety pin. No file was produced.`;
  }
});

function pinRow(key, label, expected, got) {
  return { key, label, expected, got, ok: !!expected && expected === got };
}

function renderPins(rows) {
  pinsBox.hidden = false;
  pinsBox.innerHTML = "";
  for (const r of rows) {
    const div = document.createElement("div");
    div.className = "pin " + (r.ok ? "ok" : "bad");
    div.innerHTML =
      `<span class="label">${escapeHtml(r.label)}</span>` +
      `<span class="state">${r.ok ? "match" : "MISMATCH"}</span>` +
      `<span class="hash">${escapeHtml(r.got || "(not computed)")}</span>`;
    pinsBox.appendChild(div);
  }
}

function escapeHtml(s) {
  return String(s).replace(/[&<>"']/g, (c) =>
    ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
}

// Initial render (no file yet).
renderMods();

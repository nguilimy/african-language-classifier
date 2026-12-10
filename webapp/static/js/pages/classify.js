// Classify: (1) by meaning - any labels (crime, jokes, threats, your own) in any language, zero-shot;
// (2) with a trained adapter (its dataset's labels), (3) test an adapter on real labelled data,
// (4) on every language of its dataset, or (5) classify a CSV file with an adapter.
// Modes 1 and 2 also take speech (voice.js): it is written out with Whisper, then classified like typed text.
import { get, overview, post } from "../api.js";
import { spokenMap } from "../map.js";
import { voiceInput } from "../voice.js";
import {
  barList, esc, growBars, icon, labelIcon, loading, options, pageHead, pct, segmented, toast,
} from "../ui.js";

const LOW_CONFIDENCE = 0.5;
const WEAK_MATCH = 0.3;   // below this no open label really fits
const SAMPLES = [  // short hand-written examples; "Random real example" loads real test data instead
  ["Hausa", "Kungiyar kwallon kafa ta Kano Pillars ta lashe wasan karshe a gasar Firimiya ta Najeriya"],
  ["Swahili", "Serikali ya Tanzania imetangaza bajeti mpya ya afya kwa hospitali za mikoa"],
  ["Kinyarwanda", "Perezida Kagame yakiriye abashyitsi i Kigali baganira ku bukungu bw'igihugu"],
];

const state = { adapter: null, mode: "open", text: "" };  // the typed text is kept when switching tabs

export async function render(el) {
  el.innerHTML = pageHead("tag", "Classify", "Understand what a message or article means, in any language: crime, threats, " +
    "jokes, scams, topics or your own labels, with its tone, its language and its meaning in English.") + loading();
  const o = await overview();
  if (!o.adapters.length) {
    el.innerHTML = pageHead("tag", "Classify", "") +
      `<div class="card empty">No trained adapters yet. Start one on the <a href="#/train">Train</a> page.</div>`;
    return;
  }
  const byName = Object.fromEntries(o.adapters.map((a) => [a.name, a]));
  if (!byName[state.adapter]) state.adapter = (byName.afriberta_swa_s42 || o.adapters[0]).name;

  el.innerHTML = pageHead("tag", "Classify", "Understand what a message or article means, in any language: crime, threats, " +
    "jokes, scams, topics or your own labels, with its tone, its language and its meaning in English.") + `
    <div class="card" id="adapter-card">
      <div class="grid cols-2">
        <label class="field">Adapter (the trained model to use)
          <select id="adapter">${options(o.adapters.map((a) => [a.name,
            `${a.dataset_name} · ${a.model_name} · trained on ${a.source_name}`]), state.adapter)}</select>
        </label>
        <div id="adapter-info"></div>
      </div>
      <div id="adapter-labels" style="margin-top:14px"></div>
    </div>
    <div class="spacer" style="height:18px"></div>
    <div id="modes"></div>
    <div class="spacer" style="height:16px"></div>
    <div id="mode-body"></div>`;

  const showAdapter = () => {
    const a = byName[state.adapter];
    el.querySelector("#adapter-info").innerHTML = `
      <div class="row" style="height:100%;align-items:flex-end;gap:8px">
        <span class="chip primary">${icon("layers")} ${esc(a.model_name)}</span>
        <span class="chip">${icon("globe")} trained on ${esc(a.source_name)}</span>
        <span class="chip">${icon("tag")} ${a.labels.length} labels</span>
        ${a.scores.length ? `<span class="chip good">${icon("check")} tested on ${a.scores.length} languages</span>` : ""}
      </div>`;
    el.querySelector("#adapter-labels").innerHTML = `<div class="chips">${a.labels.map((l) =>
      `<span class="chip" data-tip="${esc(l.meaning)}">${labelIcon(l)} ${esc(l.en)}</span>`).join("")}</div>`;
    drawMode();
  };
  const drawMode = () => {
    const body = el.querySelector("#mode-body");
    const a = byName[state.adapter];
    el.querySelector("#adapter-card").hidden = state.mode === "open";  // open labels don't use an adapter
    ({ type: typeMode, open: openMode, test: testMode, all: allMode, csv: csvMode })[state.mode](body, a);
  };

  el.querySelector("#adapter").onchange = (e) => { state.adapter = e.target.value; showAdapter(); };
  segmented(el.querySelector("#modes"), [
    ["open", `${icon("sparkles")} Classify by meaning`], ["type", `${icon("layers")} Trained adapter (news topics)`],
    ["test", `${icon("target")} Test on real data`],
    ["all", `${icon("globe")} All languages`], ["csv", `${icon("upload")} Upload CSV`],
  ], state.mode, (m) => { state.mode = m; drawMode(); });
  showAdapter();
}

// ============================================================================ 1. type a message
function typeMode(body, a) {
  body.innerHTML = `
    <div class="split">
      <form class="card" id="form">
        <label class="field">Text to classify <span class="muted" style="font-weight:400">— one message per line to classify several</span>
          <textarea id="text" placeholder="Paste a news headline, article or SMS in any African language or Arabic…"></textarea>
        </label>
        <div class="examples">
          ${SAMPLES.map(([lang], i) => `<button type="button" data-sample="${i}">${lang} example</button>`).join("")}
          <button type="button" id="random">${icon("sparkles")} Random real example</button>
        </div>
        <div id="truth" style="margin-top:10px"></div>
        <div class="grid cols-2" style="margin-top:14px">
          <label class="field">Language
            <select id="lang">${options([["auto", "Detect automatically"], ...a.languages.map((l) => [l.code, l.name])], "auto")}</select>
          </label>
          <label class="check" style="align-self:end;padding-bottom:10px"><input type="checkbox" id="translate" checked> Show the English meaning</label>
        </div>
        <button class="btn wide" style="margin-top:16px" id="go">${icon("sparkles")} Classify</button>
      </form>
      <div id="out">
        <div class="card placeholder">
          <div class="card-icon">${icon("sparkles")}</div>
          <h3>The prediction will appear here</h3>
          <p>You will see the label in English, how confident the model is, the language it detected and what the text means in English.</p>
        </div>
      </div>
    </div>`;

  const text = body.querySelector("#text");
  text.value = state.text;
  text.oninput = () => { state.text = text.value; };
  voiceInput(text, { language: () => body.querySelector("#lang").value });
  body.querySelectorAll("[data-sample]").forEach((b) => b.onclick = () => {
    text.value = state.text = SAMPLES[b.dataset.sample][1];
    body.querySelector("#truth").innerHTML = "";
  });
  body.querySelector("#random").onclick = async () => {
    const lang = a.languages[Math.floor(Math.random() * a.languages.length)];
    const r = await get(`/api/examples?dataset=${a.dataset}&language=${lang.code}&split=test&limit=1&random=true`);
    const ex = r.items[0];
    text.value = state.text = ex.text;
    body.querySelector("#truth").innerHTML = `<span class="chip">${icon("check")} Real ${esc(lang.name)} test example · true label: <b>${esc(ex.label.en)}</b></span>`;
  };

  body.querySelector("#form").onsubmit = async (e) => {
    e.preventDefault();
    const texts = text.value.split("\n").map((t) => t.trim()).filter(Boolean);
    if (!texts.length) return toast("Type or paste some text first.");
    const button = body.querySelector("#go");
    const out = body.querySelector("#out");
    const translate = body.querySelector("#translate").checked;
    button.disabled = true;
    button.innerHTML = `<span class="spinner"></span> Classifying${translate ? " and translating" : ""}…`;
    out.innerHTML = `<div class="card"><div class="skeleton" style="height:40px;width:50%"></div><br>
      <div class="skeleton" style="height:70px"></div><br><div class="skeleton" style="height:120px"></div></div>`;
    try {
      const r = await post("/api/classify", { texts, adapter: a.name, language: body.querySelector("#lang").value, translate });
      out.innerHTML = (r.results.length === 1 ? resultCard(r.results[0]) : r.results.map(compactCard).join("")) + `
        <div class="card" style="margin-top:12px;display:flex;gap:12px;align-items:center">
          <div class="card-icon" style="margin:0">${icon("info")}</div>
          <div style="flex:1"><b>This adapter can only choose among its ${a.labels.length} labels</b>
            <div class="muted" style="font-size:.9rem">${esc(a.labels.map((l) => l.en).join(", "))}. For anything else
            (crime, threats, jokes, sensitive content or your own labels) use <b>Any label</b>.</div></div>
          <button type="button" class="btn secondary" id="to-open">${icon("sparkles")} Any label</button>
        </div>`;
      out.querySelector("#to-open").onclick = () => document.querySelector('#modes [data-v="open"]').click();
      growBars(out);
      meaningCheck(out, texts[0], r.results[0].predictions[0]);
      showSpoken(out, r.results);
    } catch {
      out.innerHTML = `<div class="card empty">Something went wrong. Check the server window for details.</div>`;
    } finally {
      button.disabled = false;
      button.innerHTML = `${icon("sparkles")} Classify`;
    }
  };
}

// After an adapter's answer, check what the text actually means, so a threat is never shown only as "Business".
async function meaningCheck(out, text, adapterBest) {
  const box = document.createElement("div");
  box.className = "card";
  box.style.marginBottom = "12px";
  box.innerHTML = `<span class="spinner"></span>&nbsp; Checking what the text means…`;
  out.prepend(box);
  try {
    const r = (await post("/api/open-classify", { texts: [text] })).results[0];
    const top = r.predictions[0];
    const flagged = r.flags.length > 0;
    box.innerHTML = `<div class="row" style="justify-content:space-between">
      <div><div class="muted" style="font-weight:600;font-size:.8rem">BY MEANING</div>
        <div class="result-label" style="font-size:1.5rem;color:var(${flagged ? "--bad" : "--text"})">${openIcon(top.label)} ${esc(top.label)} ${pct(top.score)}</div>
        <div class="muted" style="font-size:.9rem">Tone: ${esc(r.tone.label)} · ${r.predictions.slice(1, 3).map((p) => `${esc(p.label)} ${pct(p.score)}`).join(" · ")}</div></div>
      ${flagged ? `<span class="chip bad">${icon("shield")} Sensitive: ${esc(r.flags.join(", "))}</span>` : ""}</div>
      ${flagged || top.score > 0.8 && adapterBest.score < 0.8 ? `<p style="margin:10px 0 0;font-size:.9rem">The adapter's
        answer (<b>${esc(adapterBest.en)}</b>) is the closest of its own labels; by meaning the text is
        <b>${esc(top.label.toLowerCase())}</b>.</p>` : ""}`;
    box.style.borderLeft = `4px solid var(${flagged ? "--bad" : "--s3"})`;
  } catch { box.remove(); }
}

function resultCard(r) {
  const best = r.predictions[0];
  const confident = best.score >= LOW_CONFIDENCE;
  return `<div class="card" data-result>
    <div class="result-head">
      <div>
        <div class="muted" style="font-weight:600;font-size:.85rem">PREDICTED LABEL</div>
        <div class="result-label">${labelIcon(best)} ${esc(best.en)}</div>
        <div class="result-meaning">${esc(best.meaning)}${best.group !== "News topic" ? ` · ${esc(best.group)}` : ""}</div>
        <div class="row" style="margin-top:10px;gap:8px">
          <span class="chip ${confident ? "good" : "warn"}">${icon(confident ? "check" : "info")} ${confident ? "Confident" : "Unsure — check the other labels"}</span>
          ${languageChip(r.language)}
        </div>
      </div>
      <div class="confidence-ring" style="--p:${(best.score * 100).toFixed(0)};--ring:var(${confident ? "--good" : "--warn"})">
        <span>${pct(best.score)}</span></div>
    </div>
    ${englishBox(r.english)}
    ${spokenStrip(r.language)}
    <h3 style="margin:20px 0 10px">Probability of every label</h3>
    ${barList(r.predictions.map((p) => ({ html: `${labelIcon(p)} ${esc(p.en)}`, value: p.score, text: pct(p.score, 1), tip: esc(p.meaning) })))}
  </div>`;
}

function compactCard(r) {
  const best = r.predictions[0];
  return `<div class="card" data-result style="margin-bottom:12px">
    <div class="row" style="justify-content:space-between">
      <div class="result-label" style="font-size:1.3rem">${labelIcon(best)} ${esc(best.en)}</div>
      <div class="row" style="gap:6px">${languageChip(r.language)}<span class="chip ${best.score >= LOW_CONFIDENCE ? "good" : "warn"}">${pct(best.score)}</span></div>
    </div>
    <p style="margin:8px 0 0">${esc(r.text)}</p>
    ${englishBox(r.english)}
    ${spokenStrip(r.language)}
    <p class="muted" style="margin:10px 0 0;font-size:.85rem">Next: ${r.predictions.slice(1, 3).map((p) => `${esc(p.en)} ${pct(p.score)}`).join(" · ")}</p>
  </div>`;
}

// Under the results: a map of every country where the detected language(s) are spoken.
async function showSpoken(out, results) {
  const langs = new Map();
  results.forEach((r) => {
    const g = r.language?.geo;
    if (g && !langs.has(g.code)) langs.set(g.code, { name: r.language.name, code: g.code, geo: g });
  });
  if (!langs.size) return;
  const box = document.createElement("div");
  box.id = "spoken";
  box.style.margin = "14px 0";
  const cards = out.querySelectorAll("[data-result]");
  (cards[cards.length - 1] || out.lastElementChild).after(box);
  out.onclick = (e) => {                       // "See them on the map" in a result card
    const b = e.target.closest("[data-spoken]");
    if (!b) return;
    box.scrollIntoView({ behavior: "smooth", block: "center" });
    box.querySelector(`.spoken-tabs [data-code="${b.dataset.spoken}"]`)?.click();
  };
  spokenMap(box, (await overview()).countries, [...langs.values()]);
}

// Inside each result: every African country where the detected language is spoken, by role, with a link to the map.
function spokenStrip(lang) {
  const g = lang?.geo;
  if (!g) return "";
  const africa = g.countries.filter((c) => c.africa), outside = g.countries.length - africa.length;
  const family = g.family && g.countries.some((c) => !c.home);
  const chips = (role, cls) => africa.filter((c) => c.role === role).map((c) =>
    `<span class="chip ${cls}" data-tip="${esc(c.name)}: ${role}${c.share ? ` · about ${c.share}% of people` : ""}<br>${esc(c.varieties.join(", "))}">${esc(c.name)}</span>`).join("");
  return `<div class="spoken-strip">
    <div class="tag">${icon("globe")} ${esc(family ? g.family : lang.name)} is spoken in
      <b>${africa.length} African ${africa.length === 1 ? "country" : "countries"}</b>${outside ? ` <span class="muted">+ ${outside} outside Africa</span>` : ""}</div>
    ${family ? `<div class="muted" style="font-size:.84rem">${esc(lang.name)} itself: ${esc(g.countries.filter((c) => c.home).map((c) => c.name).join(", "))}</div>` : ""}
    <div class="chips">${chips("official", "official") + chips("national", "national") + chips("widely spoken", "") ||
      `<span class="muted">Not linked to a country on the map yet.</span>`}</div>
    <div class="row" style="justify-content:space-between">
      <div class="legend" style="margin:0"><span><i style="background:var(--s2)"></i>official</span>
        <span><i style="background:color-mix(in srgb, var(--s2) 62%, var(--surface))"></i>national</span>
        <span><i style="background:var(--surface);border:1px solid var(--border)"></i>widely spoken</span></div>
      <button type="button" class="btn secondary" data-spoken="${esc(g.code)}">${icon("target")} See them on the map</button>
    </div>
  </div>`;
}

function languageChip(lang) {
  const alt = (lang.guesses || []).slice(1).map((g) => `${g.name} ${pct(g.score)}`).join(", ");
  const sure = lang.guesses?.length ? ` ${pct(lang.guesses[0].score)}` : "";
  return `<span class="chip primary" data-tip="${esc(alt ? "Other possibilities: " + alt : "Language chosen by you")}">${icon("globe")} ${esc(lang.name)}${sure}</span>`;
}

function englishBox(english) {
  if (!english || !english.english) return "";
  return `<div class="meaning-box"><div class="tag">${icon("translate")} Meaning in English
    ${english.partial ? `<span class="chip">first sentences</span>` : ""}</div><p>${esc(english.english)}</p></div>`;
}

// ============================================================================ 2. any label (zero-shot, open labels)
const OPEN_ICONS = { "Crime / violence": "shield", Threat: "shield", "Hate speech / insult": "x", "Sensitive / harmful": "info",
  "Joke / funny": "sparkles", Politics: "landmark", "Business / economy": "briefcase", Sport: "trophy", Health: "heart",
  Religion: "star", "Technology / science": "cpu", Entertainment: "music", Education: "book", "Love / relationships": "heart",
  "Accident / disaster": "shield", "Request / question": "message", "Greeting / small talk": "users",
  "Scam / fraud": "shield", "Advertisement / promotion": "tag" };
const TONE_STYLE = { Positive: "good", Negative: "bad", Neutral: "" };
const openIcon = (name) => icon(OPEN_ICONS[name] || "tag");
let openLabels = null;   // [{name, on, sensitive}], kept while the page is open

async function openMode(body) {
  if (!openLabels) {
    const r = await get("/api/open-labels");
    openLabels = r.labels.map((l) => ({ name: l.name, on: true, sensitive: l.sensitive, hint: l.hypothesis }));
  }
  body.innerHTML = `
    <div class="split">
      <form class="card" id="form">
        <p class="muted" style="margin-top:0">Understands what the text <b>means</b>, in any language (French, English, Arabic,
          Kinyarwanda, Swahili…), and checks it against <b>any labels</b>: crime, threats, jokes, scams, topics, or your own.
          The text is translated to English, then a zero-shot model judges each label from the meaning, not from keywords.</p>
        <label class="field">Text <span class="muted" style="font-weight:400">— any language; one message per line for several</span>
          <textarea id="text" placeholder="e.g. J'ai mon arme en main, je tue n'importe qui vient auprès de moi"></textarea>
        </label>
        <div class="field" style="margin-top:14px">Labels to check <span class="muted" style="font-weight:400">— click to switch off, or add your own</span>
          <div class="chip-picker" id="labels" style="max-height:none"></div>
          <div class="row" style="margin-top:4px">
            <input type="text" id="new-label" placeholder="Add a label, e.g. corruption, football, scam" style="flex:1">
            <button type="button" class="btn secondary" id="add">${icon("check")} Add</button>
          </div>
        </div>
        <button class="btn wide" style="margin-top:16px" id="go">${icon("sparkles")} Check the labels</button>
        <div class="row" style="margin-top:12px;justify-content:space-between">
          <span class="muted" style="font-size:.85rem">Or a file: a <b>PDF or Word</b> document (each paragraph is checked, then the whole document),
            or a CSV (a <code>text</code> column; a <code>label</code> column becomes the labels and gives an accuracy)</span>
          <input type="file" id="file" accept="${FILE_TYPES}" style="max-width:230px">
        </div>
      </form>
      <div id="out">
        <div class="card placeholder">
          <div class="card-icon">${icon("sparkles")}</div>
          <h3>Every label gets its own score</h3>
          <p>A text can be both a threat and about crime. Sensitive content (violence, threats, hate) is flagged in red.</p>
        </div>
      </div>
    </div>`;

  const text = body.querySelector("#text");
  text.value = state.text;
  text.oninput = () => { state.text = text.value; };
  voiceInput(text);
  const drawLabels = () => {
    body.querySelector("#labels").innerHTML = openLabels.map((l, i) =>
      `<button type="button" data-i="${i}" class="${l.on ? "active" : ""}" data-tip="${esc(l.hint || "Your own label")}">${esc(l.name)}</button>`).join("");
  };
  body.querySelector("#labels").onclick = (e) => {
    const b = e.target.closest("button");
    if (b) { openLabels[b.dataset.i].on = !openLabels[b.dataset.i].on; drawLabels(); }
  };
  const addLabel = () => {
    const input = body.querySelector("#new-label");
    const name = input.value.trim();
    if (name && !openLabels.some((l) => l.name.toLowerCase() === name.toLowerCase())) {
      openLabels.push({ name, on: true, sensitive: false, hint: `This text is about ${name}.` });
      drawLabels();
    }
    input.value = "";
  };
  body.querySelector("#add").onclick = addLabel;
  body.querySelector("#new-label").onkeydown = (e) => { if (e.key === "Enter") { e.preventDefault(); addLabel(); } };
  drawLabels();

  body.querySelector("#form").onsubmit = async (e) => {
    e.preventDefault();
    const texts = text.value.split("\n").map((t) => t.trim()).filter(Boolean);
    const labels = openLabels.filter((l) => l.on).map((l) => l.name);
    if (!texts.length) return toast("Type or paste some text first.");
    if (!labels.length) return toast("Switch on at least one label.");
    const button = body.querySelector("#go");
    const out = body.querySelector("#out");
    button.disabled = true;
    button.innerHTML = `<span class="spinner"></span> Translating and checking ${labels.length} labels…`;
    out.innerHTML = `<div class="card"><div class="skeleton" style="height:40px;width:50%"></div><br><div class="skeleton" style="height:160px"></div></div>`;
    try {
      const r = await post("/api/open-classify", { texts, labels });
      out.innerHTML = r.results.map(openCard).join("");
      growBars(out);
      showSpoken(out, r.results);
    } catch {
      out.innerHTML = `<div class="card empty">Something went wrong. Check the server window for details.</div>`;
    } finally {
      button.disabled = false;
      button.innerHTML = `${icon("sparkles")} Check the labels`;
    }
  };
  body.querySelector("#file").onchange = (e) => openCsv(body, e.target.files[0]);
}

function openCard(r) {
  const best = r.predictions[0];
  const flags = r.predictions.filter((p) => r.flags.includes(p.label));
  return `<div class="card" data-result style="margin-bottom:12px">
    ${flags.length ? `<div class="meaning-box" style="margin:0 0 16px;border-left-color:var(--bad);background:var(--bad-soft)">
      <div class="tag" style="color:var(--bad)">${icon("shield")} Sensitive content detected</div>
      <p><b>${flags.map((f) => `${esc(f.label)} ${pct(f.score)}`).join(" · ")}</b></p></div>` : ""}
    <div class="result-head">
      <div>
        ${best.score >= WEAK_MATCH ? `
        <div class="muted" style="font-weight:600;font-size:.85rem">BEST MATCHING LABEL</div>
        <div class="result-label">${openIcon(best.label)} ${esc(best.label)}</div>
        <div class="result-meaning">${esc(best.meaning)}</div>` : `
        <div class="muted" style="font-weight:600;font-size:.85rem">NO LABEL FITS STRONGLY</div>
        <div class="result-label">${esc(r.tone.label)} message</div>
        <div class="result-meaning">None of the ${r.predictions.length} labels matches the meaning well (best: ${esc(best.label)} ${pct(best.score)}).
          Add a label of your own if you have one in mind.</div>`}
        <div class="row" style="margin-top:10px;gap:8px">${languageChip(r.language)}
          <span class="chip ${TONE_STYLE[r.tone.label]}" data-tip="${esc(Object.entries(r.tone.scores).map(([k, v]) => `${k} ${pct(v)}`).join(" · "))}">Tone: ${esc(r.tone.label)} ${pct(r.tone.score)}</span></div>
      </div>
      ${best.score >= WEAK_MATCH ? `<div class="confidence-ring" style="--p:${(best.score * 100).toFixed(0)};--ring:var(${best.sensitive ? "--bad" : best.score >= LOW_CONFIDENCE ? "--good" : "--warn"})">
        <span>${pct(best.score)}</span></div>` : ""}
    </div>
    ${englishBox(r.english)}
    ${spokenStrip(r.language)}
    <h3 style="margin:20px 0 4px">How well each label fits</h3>
    <p class="muted" style="margin:0 0 10px;font-size:.85rem">Each label is scored on its own (0–100 %), so several can be high at once.</p>
    ${barList(r.predictions.map((p) => ({ html: `${openIcon(p.label)} ${esc(p.label)}`, value: p.score, text: pct(p.score, 1),
      tip: esc(p.meaning) + (p.sensitive ? " (sensitive label)" : ""), color: p.sensitive ? "var(--bad)" : "" })))}
    <p class="muted" style="margin:10px 0 0;font-size:.8rem"><span class="dot" style="background:var(--bad)"></span> red bars = sensitive labels</p>
  </div>`;
}

async function openCsv(body, file) {
  const out = body.querySelector("#out");
  out.innerHTML = loading(`Reading ${file.name}…`);
  const read = await readRows(file);
  if (!read) { out.innerHTML = ""; return; }
  const { rows, doc } = read;
  if (!rows.length) { out.innerHTML = ""; return toast("No text found in that file.", "error"); }
  const hasGold = rows.some((r) => r.label);
  const labels = hasGold ? [...new Set(rows.map((r) => r.label).filter(Boolean))] : openLabels.filter((l) => l.on).map((l) => l.name);
  if (!labels.length) { out.innerHTML = ""; return toast("Switch on at least one label."); }
  const done = [];
  for (let i = 0; i < rows.length; i += 5) {   // 5 rows per request: each is translated first
    out.innerHTML = `<div class="card"><h3>Classifying ${rows.length} ${doc ? "parts of the document" : "rows"} against ${labels.length} labels…</h3>
      <div class="progress"><div style="width:${(i / rows.length) * 100}%"></div></div>
      <p class="muted" style="font-size:.85rem">About 2 seconds per row on a CPU (translation + one check per label).</p></div>`;
    const r = await post("/api/open-classify", { texts: rows.slice(i, i + 5).map((x) => x.text), labels });
    r.results.forEach((res, j) => done.push({ ...rows[i + j], pred: res.predictions[0].label, score: res.predictions[0].score,
      english: res.english?.english || "", flags: res.flags.join("; "),
      scores: res.predictions.map((p) => ({ name: p.label, score: p.score, sensitive: p.sensitive })) }));
  }
  const correct = done.filter((d) => d.label && d.label === d.pred).length;
  out.innerHTML = (doc ? documentCard(doc, done, done.filter((d) => d.flags).length) : "") + `<div class="card">
    <div class="section-title"><h3>${done.length} ${doc ? "parts" : "rows"}</h3><button class="btn secondary" id="dl">${icon("download")} Download CSV</button></div>
    ${hasGold ? `<p><span class="chip good">${icon("target")} Accuracy ${pct(correct / done.length, 1)}</span> against your <code>label</code> column (${labels.length} labels)</p>` : ""}
    <div class="table-wrap"><table><thead><tr><th>${doc ? "Part" : "Text"}</th><th>English</th>${hasGold ? "<th>Your label</th>" : ""}<th>Predicted</th><th></th></tr></thead><tbody>
    ${done.map((d) => `<tr><td class="wrap">${esc(d.text.slice(0, 100))}</td><td class="wrap muted">${esc(d.english.slice(0, 100))}</td>
      ${hasGold ? `<td>${esc(d.label)}</td>` : ""}<td><b>${esc(d.pred)}</b> ${pct(d.score)}</td>
      <td>${d.flags ? `<span class="chip bad">${esc(d.flags)}</span>` : ""}</td></tr>`).join("")}
    </tbody></table></div></div>`;
  growBars(out);
  out.querySelector("#dl").onclick = () => download(doc ? `${doc.stem}_labels.csv` : "open_label_predictions.csv",
    "text,english,label,predicted,score,sensitive\n" + done.map((d) => [d.text, d.english, d.label || "", d.pred, d.score, d.flags].map(csvCell).join(",")).join("\n"));
}

// ============================================================================ 3. test on real labelled data
function testMode(body, a) {
  body.innerHTML = `
    <div class="card">
      <p class="muted" style="margin-top:0">Run the adapter on real test examples that people labelled, and compare its answers with the true labels.</p>
      <div class="row" style="align-items:flex-end">
        <label class="field" style="min-width:240px">Language
          <select id="lang">${options(a.languages.map((l) => [l.code, l.name]), a.languages.find((l) => l.code.startsWith("kin"))?.code)}</select></label>
        <label class="field">Test examples
          <select id="n">${options([["50", "50"], ["100", "100"], ["200", "200"], ["0", "All of them"]], "100")}</select></label>
        <button class="btn" id="run">${icon("play")} Run test</button>
      </div>
    </div>
    <div class="spacer" style="height:16px"></div>
    <div id="out"></div>`;
  body.querySelector("#run").onclick = async (e) => {
    const out = body.querySelector("#out");
    e.target.disabled = true;
    out.innerHTML = loading("Classifying the test examples… (about 1 second per 10 examples on a CPU)");
    try {
      const r = await post("/api/evaluate", { adapter: a.name, language: body.querySelector("#lang").value, n: +body.querySelector("#n").value });
      out.innerHTML = evaluationView(r);
      growBars(out);
    } finally { e.target.disabled = false; }
  };
}

function evaluationView(r) {
  return `
    <div class="grid cols-3">
      ${tile("target", r.accuracy.toFixed(1) + "%", "Accuracy (share predicted correctly)")}
      ${tile("chart", r.macro_f1.toFixed(1), "Macro-F1 (average over labels)")}
      ${tile("database", r.n, `${r.name} test examples${r.dropped ? ` (${r.dropped} with labels the adapter never saw were skipped)` : ""}`)}
    </div>
    <div class="spacer" style="height:16px"></div>
    <div class="grid cols-2">
      <div class="card"><h3>Correct answers per label</h3>
        ${barList(r.per_label.map((l) => ({ html: `${labelIcon(l)} ${esc(l.en)}`, sub: `${l.correct} of ${l.n}`, value: l.correct / l.n, text: pct(l.correct / l.n) })))}
      </div>
      <div class="card"><h3>Some examples</h3>
        <div class="table-wrap" style="max-height:420px"><table><thead><tr><th></th><th>Text</th><th>True</th><th>Predicted</th></tr></thead><tbody>
          ${r.samples.map((s) => `<tr><td>${s.ok ? `<span class="yes">${icon("check")}</span>` : `<span style="color:var(--bad)">${icon("x")}</span>`}</td>
            <td class="wrap">${esc(s.text.slice(0, 110))}${s.text.length > 110 ? "…" : ""}</td><td>${esc(s.gold)}</td><td><b>${esc(s.pred)}</b></td></tr>`).join("")}
        </tbody></table></div>
      </div>
    </div>`;
}

const tile = (iconName, value, label) =>
  `<div class="card stat"><div class="card-icon">${icon(iconName)}</div><div><div class="value">${value}</div><div class="label">${esc(label)}</div></div></div>`;

// ============================================================================ 4. every language of the dataset
function allMode(body, a) {
  body.innerHTML = `
    <div class="card">
      <p class="muted" style="margin-top:0">Test the adapter on every language in ${esc(a.dataset_name)} (${a.languages.length} languages), one after the other.</p>
      <div class="row" style="align-items:flex-end">
        <label class="field">Examples per language
          <select id="n">${options([["30", "30 (quick)"], ["100", "100"], ["0", "All of them (slow)"]], "30")}</select></label>
        <button class="btn" id="run">${icon("play")} Test all languages</button>
      </div>
      <div class="progress" style="margin-top:16px"><div id="bar"></div></div>
      <p class="muted" id="status" style="margin:8px 0 0;font-size:.85rem"></p>
    </div>
    <div class="spacer" style="height:16px"></div>
    <div class="card" id="out" hidden></div>`;
  body.querySelector("#run").onclick = async (e) => {
    e.target.disabled = true;
    const out = body.querySelector("#out");
    const rows = [];
    out.hidden = false;
    for (const [i, lang] of a.languages.entries()) {
      body.querySelector("#status").textContent = `Testing ${lang.name} (${i + 1} of ${a.languages.length})…`;
      try {
        const r = await post("/api/evaluate", { adapter: a.name, language: lang.code, n: +body.querySelector("#n").value });
        rows.push(r);
      } catch { /* a language without test data is skipped */ }
      body.querySelector("#bar").style.width = `${((i + 1) / a.languages.length) * 100}%`;
      rows.sort((x, y) => y.macro_f1 - x.macro_f1);
      out.innerHTML = `<div class="section-title"><h3>Macro-F1 by language</h3><p>${rows.length} languages tested</p></div>` +
        barList(rows.map((r) => ({ name: r.name, sub: `accuracy ${r.accuracy.toFixed(1)}% · ${r.n} examples`, value: r.macro_f1 / 100, text: r.macro_f1.toFixed(1) })));
      out.querySelectorAll("[data-w]").forEach((b) => { b.style.width = b.dataset.w; });
    }
    body.querySelector("#status").textContent = `Done: ${rows.length} languages.`;
    e.target.disabled = false;
  };
}

// ============================================================================ 5. a CSV file
function csvMode(body, a) {
  body.innerHTML = `
    <div class="card">
      <p class="muted" style="margin-top:0">Upload a CSV with a <code>text</code> column (or put the text in the first column): every row is classified.
        Or a <b>PDF or Word (.docx)</b> document: every paragraph is classified, and the whole document gets an overall label.</p>
      <input type="file" id="file" accept="${FILE_TYPES}">
      <div class="progress" style="margin-top:16px"><div id="bar"></div></div>
    </div>
    <div class="spacer" style="height:16px"></div>
    <div id="out"></div>`;
  body.querySelector("#file").onchange = async (e) => {
    const read = await readRows(e.target.files[0]);
    if (!read) return;
    const { doc } = read;
    const texts = read.rows.map((r) => r.text);
    if (!texts.length) return toast("No text found in that file.", "error");
    const rows = [];
    for (let i = 0; i < texts.length; i += 50) {  // 50 rows per request
      const r = await post("/api/classify", { texts: texts.slice(i, i + 50), adapter: a.name, translate: false });
      rows.push(...r.results);
      body.querySelector("#bar").style.width = `${Math.min(100, ((i + 50) / texts.length) * 100)}%`;
    }
    const table = rows.map((r) => ({ text: r.text, language: r.language.name, label: r.predictions[0].en, confidence: r.predictions[0].score }));
    const parts = rows.map((r) => ({ text: r.text, scores: r.predictions.map((p) => ({ name: p.en, score: p.score })) }));
    body.querySelector("#out").innerHTML = (doc ? documentCard(doc, parts) : "") + `<div class="card">
      <div class="section-title"><h3>${rows.length} ${doc ? "parts" : "rows"} classified</h3><button class="btn secondary" id="dl">${icon("download")} Download CSV</button></div>
      <div class="table-wrap"><table><thead><tr><th>${doc ? "Part" : "Text"}</th><th>Language</th><th>Label</th><th>Confidence</th></tr></thead><tbody>
      ${table.map((t) => `<tr><td class="wrap">${esc(t.text.slice(0, 140))}</td><td>${esc(t.language)}</td><td>${esc(t.label)}</td><td class="num">${pct(t.confidence)}</td></tr>`).join("")}
      </tbody></table></div></div>`;
    growBars(body.querySelector("#out"));
    body.querySelector("#dl").onclick = () => download(doc ? `${doc.stem}_predictions.csv` : "predictions.csv",
      "text,language,label,confidence\n" + table.map((t) => [t.text, t.language, t.label, t.confidence.toFixed(4)].map(csvCell).join(",")).join("\n"));
  };
}

// ---------------------------------------------------------------------------- files: CSV / text, or a PDF / Word document
const FILE_TYPES = ".csv,.txt,.pdf,.docx";

// {rows: [{text, label}], doc} from an uploaded file, or null (the reason is shown). A PDF or .docx is read by the
// server and cut into parts (paragraphs); doc then describes it. A CSV or .txt is read here, one row per line.
async function readRows(file) {
  if (!file) return null;
  if (!/\.(pdf|docx)$/i.test(file.name)) return { rows: parseCsvRows(await file.text()), doc: null };
  let r;
  try {
    const res = await fetch(`/api/extract-text?filename=${encodeURIComponent(file.name)}`, {
      method: "POST", headers: { "Content-Type": "application/octet-stream" }, body: file });
    r = await res.json().catch(() => ({}));
    if (!res.ok) throw new Error(typeof r.detail === "string" ? r.detail : "The document could not be read.");
  } catch (e) {
    toast(e.message, "error");
    return null;
  }
  if (r.truncated) toast(`A long document: its first ${r.parts.length} parts are classified.`);
  return { rows: r.parts.map((text) => ({ text, label: "" })),
    doc: { name: file.name, stem: file.name.replace(/\.[^.]+$/, ""), kind: r.kind, pages: r.pages, truncated: r.truncated } };
}

// The whole document's labels: each label's score averaged over the parts, longer parts counting more.
function documentScores(parts) {
  const total = {}, info = {};
  let weight = 0;
  for (const p of parts) {
    const w = p.text.length;
    weight += w;
    for (const s of p.scores) { total[s.name] = (total[s.name] || 0) + s.score * w; info[s.name] = s; }
  }
  return Object.entries(total).map(([name, t]) => ({ ...info[name], name, score: t / weight })).sort((a, b) => b.score - a.score);
}

function documentCard(doc, parts, flagged = 0) {
  const scores = documentScores(parts);
  const best = scores[0];
  const counts = {};
  parts.forEach((p) => { const top = p.scores.reduce((a, b) => (b.score > a.score ? b : a)); counts[top.name] = (counts[top.name] || 0) + 1; });
  const main = Object.entries(counts).sort((a, b) => b[1] - a[1]).slice(0, 3)
    .map(([name, n]) => `${esc(name)} (${n} part${n > 1 ? "s" : ""})`).join(" · ");
  return `<div class="card" style="margin-bottom:12px">
    ${flagged ? `<div class="meaning-box" style="margin:0 0 16px;border-left-color:var(--bad);background:var(--bad-soft)">
      <div class="tag" style="color:var(--bad)">${icon("shield")} Sensitive content detected</div>
      <p><b>${flagged} of ${parts.length} parts</b> are flagged: see the table below.</p></div>` : ""}
    <div class="result-head"><div>
      <div class="muted" style="font-weight:600;font-size:.85rem">WHOLE DOCUMENT · ${esc(doc.name)}</div>
      <div class="result-label">${esc(best.name)}</div>
      <div class="result-meaning">${doc.kind.toUpperCase()}${doc.pages ? ` · ${doc.pages} page${doc.pages > 1 ? "s" : ""}` : ""} ·
        ${parts.length} parts${doc.truncated ? " (the first ones)" : ""} · most parts: ${main}</div>
    </div>
    <div class="confidence-ring" style="--p:${(best.score * 100).toFixed(0)};--ring:var(${best.sensitive ? "--bad" : best.score >= LOW_CONFIDENCE ? "--good" : "--warn"})">
      <span>${pct(best.score)}</span></div></div>
    <h3 style="margin:20px 0 4px">Labels of the whole document</h3>
    <p class="muted" style="margin:0 0 10px;font-size:.85rem">Each label's score averaged over the parts (longer parts count more).</p>
    ${barList(scores.slice(0, 6).map((s) => ({ name: s.name, value: s.score, text: pct(s.score, 1), color: s.sensitive ? "var(--bad)" : "" })))}
  </div>`;
}

// Rows of a CSV as {text, label}: the "text" column (or the first one) and the "label" column if there is one.
function parseCsvRows(content) {
  const lines = content.split(/\r?\n/).filter((l) => l.trim());
  if (!lines.length) return [];
  const header = splitCsvLine(lines[0]).map((h) => h.trim().toLowerCase());
  const textCol = Math.max(0, header.indexOf("text"));
  const labelCol = header.indexOf("label");
  const start = header.includes("text") ? 1 : 0;
  return lines.slice(start).map((l) => {
    const cells = splitCsvLine(l);
    return { text: (cells[textCol] || "").trim(), label: labelCol >= 0 ? (cells[labelCol] || "").trim() : "" };
  }).filter((r) => r.text);
}

function splitCsvLine(line) {  // handles "quoted, cells" and "" escapes
  const cells = []; let cur = ""; let quoted = false;
  for (let i = 0; i < line.length; i++) {
    const c = line[i];
    if (quoted && c === '"' && line[i + 1] === '"') { cur += '"'; i++; }
    else if (c === '"') quoted = !quoted;
    else if (c === "," && !quoted) { cells.push(cur); cur = ""; }
    else cur += c;
  }
  return [...cells, cur];
}

const csvCell = (v) => `"${String(v).replace(/"/g, '""')}"`;

function download(name, content) {
  const link = document.createElement("a");
  link.href = URL.createObjectURL(new Blob([content], { type: "text/csv" }));
  link.download = name;
  link.click();
}

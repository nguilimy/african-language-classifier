// Datasets: browse the labelled examples behind each language, each with its English meaning.
import { get, overview, post } from "../api.js";
import { barList, esc, growBars, icon, labelIcon, loading, options, pageHead } from "../ui.js";

const state = { dataset: "kinnews", lang: "kin", split: "test", label: "", q: "", offset: 0 };
const PAGE = 8;

export async function render(el) {
  const o = await overview();
  const names = Object.fromEntries(o.languages.flatMap((l) => Object.values(l.codes).map((c) => [c, l.name])));
  el.innerHTML = pageHead("database", "Datasets", "The labelled data behind each language. Every example shows its " +
    "label in English and what the text means in English.") + `
    <div class="card"><div class="grid cols-4">
      <label class="field">Dataset<select id="dataset">${options(o.datasets.map((d) => [d.id, d.name]), state.dataset)}</select></label>
      <label class="field">Language<select id="lang"></select></label>
      <label class="field">Split<select id="split"></select></label>
      <label class="field">Search<input type="search" id="q" placeholder="A word in the text or its English meaning"></label>
    </div></div>
    <div class="spacer" style="height:18px"></div>
    <div class="split" style="grid-template-columns:minmax(0,4fr) minmax(0,8fr)">
      <div class="card" id="counts"><div class="skeleton" style="height:180px"></div></div>
      <div id="items"></div>
    </div>`;

  const ds = () => o.datasets.find((d) => d.id === state.dataset);
  const fillPickers = () => {
    if (!ds().languages.includes(state.lang)) state.lang = ds().languages.find((l) => l.startsWith("kin")) || ds().languages[0];
    if (!ds().splits.includes(state.split)) state.split = "test";
    el.querySelector("#lang").innerHTML = options(ds().languages.map((c) => [c, `${names[c] || c} · ${c}`]), state.lang);
    el.querySelector("#split").innerHTML = options(ds().splits.map((s) => [s, s]), state.split);
  };
  const reload = () => { state.offset = 0; state.label = ""; load(el); };
  el.querySelector("#dataset").onchange = (e) => { state.dataset = e.target.value; fillPickers(); reload(); };
  el.querySelector("#lang").onchange = (e) => { state.lang = e.target.value; reload(); };
  el.querySelector("#split").onchange = (e) => { state.split = e.target.value; reload(); };
  let timer;
  el.querySelector("#q").oninput = (e) => { state.q = e.target.value; state.offset = 0; clearTimeout(timer); timer = setTimeout(() => load(el), 300); };
  fillPickers();
  load(el);
}

async function load(el) {
  const items = el.querySelector("#items");
  items.innerHTML = loading("Loading examples (the first time downloads the dataset)…");
  const q = new URLSearchParams({ dataset: state.dataset, language: state.lang, split: state.split, label: state.label,
    q: state.q, offset: state.offset, limit: PAGE });
  let r;
  try { r = await get(`/api/examples?${q}`); } catch { items.innerHTML = `<div class="card empty">Not available.</div>`; return; }

  el.querySelector("#counts").innerHTML = `
    <div class="section-title"><h3>Labels</h3><p>${r.total.toLocaleString()} examples</p></div>
    <p class="muted" style="margin-top:0;font-size:.85rem">Click a label to show only its examples.</p>
    ${barList(r.counts.map((c) => ({ html: `${labelIcon(c)} ${esc(c.en)}`, value: c.count / r.counts[0].count, text: c.count, tip: esc(c.meaning) })))}`;
  el.querySelectorAll("#counts .bar-row").forEach((row, i) => {
    row.style.cursor = "pointer";
    row.style.opacity = state.label && state.label !== r.counts[i].label ? 0.45 : 1;
    row.onclick = () => { state.label = state.label === r.counts[i].label ? "" : r.counts[i].label; state.offset = 0; load(el); };
  });
  growBars(el.querySelector("#counts"));

  items.innerHTML = `<div class="grid">${r.items.map((it, i) => `
    <div class="card example-card">
      <div class="row" style="justify-content:space-between"><span class="chip primary">${labelIcon(it.label)} ${esc(it.label.en)}</span>
        <span class="muted" style="font-size:.8rem">${esc(it.label.meaning)}</span></div>
      <div class="orig">${esc(it.text.length > 420 ? it.text.slice(0, 420) + "…" : it.text)}</div>
      <div class="en ${it.english ? "" : "loading"}" data-i="${i}">${it.english
        ? `<b>English:</b> ${esc(it.english)}` : `<span class="spinner" style="width:12px;height:12px"></span> translating to English…`}</div>
    </div>`).join("") || `<div class="card empty">No examples match.</div>`}</div>
    <div class="row" style="justify-content:space-between;margin-top:14px">
      <span class="muted">${r.matching ? `${state.offset + 1}–${Math.min(state.offset + PAGE, r.matching)} of ${r.matching.toLocaleString()}` : ""}</span>
      <div class="row"><button class="btn secondary" id="prev" ${state.offset ? "" : "disabled"}>Previous</button>
      <button class="btn secondary" id="next" ${state.offset + PAGE < r.matching ? "" : "disabled"}>Next ${icon("arrow")}</button></div>
    </div>`;
  items.querySelector("#prev").onclick = () => { state.offset -= PAGE; load(el); };
  items.querySelector("#next").onclick = () => { state.offset += PAGE; load(el); };

  // Translate the examples one by one, so each English meaning appears as soon as it is ready.
  const shown = { ...state };
  for (const [i, it] of r.items.entries()) {
    if (it.english) continue;
    try {
      const t = await post("/api/translate", { text: it.text, language: state.lang });
      if (shown.offset !== state.offset || shown.lang !== state.lang || shown.dataset !== state.dataset) return;  // user moved on
      const box = items.querySelector(`.en[data-i="${i}"]`);
      if (box) { box.classList.remove("loading"); box.innerHTML = `<b>English${t.partial ? " (first sentences)" : ""}:</b> ${esc(t.english)}`; }
    } catch { return; }
  }
}

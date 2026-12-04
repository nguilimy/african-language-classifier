// Results: zero-shot scores across languages, few-shot learning curves, and every run in a table.
import { get, overview } from "../api.js";
import { esc, growBars, icon, lineChart, loading, options, pageHead, segmented } from "../ui.js";

const COLORS = ["var(--s1)", "var(--s2)", "var(--s3)"];   // validated palette, assigned in fixed order
const METHOD = { "few-shot": "LoRA few-shot", "zero+few": "LoRA zero-shot → few-shot", "tfidf-lr": "TF-IDF baseline" };
const state = { dataset: "masakhanews", view: "zero", lang: null, ntest: null };

export async function render(el) {
  const o = await overview();
  el.innerHTML = pageHead("chart", "Results", "Macro-F1 on held-out test data (0–100, higher is better). " +
    "Zero-shot = no labelled data in the target language; few-shot = k labelled examples per class.") + `
    <div class="row" style="margin-bottom:16px"><div id="datasets"></div><div id="views"></div></div>
    <div id="body">${loading()}</div>`;
  segmented(el.querySelector("#datasets"), o.datasets.map((d) => [d.id, d.name]), state.dataset,
    (v) => { state.dataset = v; state.lang = null; draw(el); });
  segmented(el.querySelector("#views"), [["zero", `${icon("globe")} Zero-shot across languages`],
    ["few", `${icon("chart")} Few-shot learning curves`], ["table", `${icon("database")} All runs`]], state.view,
    (v) => { state.view = v; draw(el); });
  draw(el);
}

async function draw(el) {
  const body = el.querySelector("#body");
  body.innerHTML = loading();
  const r = await get(`/api/results?dataset=${state.dataset}`);
  if (!r.runs) { body.innerHTML = `<div class="card empty">No results for this dataset yet.</div>`; return; }
  ({ zero: zeroShot, few: fewShot, table: allRuns })[state.view](body, r);
}

// ---------------------------------------------------------------------------- zero-shot: grouped bars
function zeroShot(body, r) {
  if (!r.zero_shot.length) { body.innerHTML = `<div class="card empty">No zero-shot runs for this dataset yet.</div>`; return; }
  const seriesNames = [...new Set(r.zero_shot.map((z) => `${z.model} · trained on ${z.source}`))].slice(0, 3);
  const byLang = {};
  r.zero_shot.forEach((z) => { (byLang[z.language] ||= {})[`${z.model} · trained on ${z.source}`] = z; });
  const langs = Object.keys(byLang).sort((a, b) =>
    Math.max(...Object.values(byLang[b]).map((z) => z.macro_f1)) - Math.max(...Object.values(byLang[a]).map((z) => z.macro_f1)));
  const all = r.zero_shot.map((z) => z.macro_f1).sort((a, b) => a - b);
  const best = r.zero_shot.reduce((a, b) => (b.macro_f1 > a.macro_f1 ? b : a));

  body.innerHTML = `
    <div class="grid cols-4">
      ${tile("flask", r.runs, "Runs on this dataset")}
      ${tile("globe", langs.length, "Languages tested zero-shot")}
      ${tile("star", best.macro_f1.toFixed(1), `Best: ${best.language}`)}
      ${tile("chart", all[Math.floor(all.length / 2)].toFixed(1), "Median macro-F1")}
    </div>
    <div class="spacer" style="height:18px"></div>
    <div class="card">
      <div class="legend">${seriesNames.map((s, i) => `<span><i style="background:${COLORS[i]}"></i>${esc(s)}</span>`).join("")}</div>
      ${langs.map((lang) => `<div class="gbar"><div class="name">${esc(lang)}</div><div class="stack">
        ${seriesNames.map((s, i) => {
          const z = byLang[lang][s];
          return z ? `<div class="b" style="background:${COLORS[i]}" data-w="${z.macro_f1 * 0.92}%"
            data-tip="<b>${esc(lang)}</b><br>${esc(s)}<br>Macro-F1 ${z.macro_f1.toFixed(1)} · accuracy ${z.accuracy.toFixed(1)}<br>${z.n_test} test items"><span>${z.macro_f1.toFixed(1)}</span></div>` : "";
        }).join("")}</div></div>`).join("")}
      <div class="axis"><span></span><div class="ticks" style="width:92%"><span>0</span><span>25</span><span>50</span><span>75</span><span>100</span></div></div>
      <p class="muted" style="font-size:.85rem;margin:14px 0 0">No labelled data in the target language was used. Languages with
        fewer classes are easier, so compare models on the same language rather than languages with each other.</p>
    </div>`;
  growBars(body);
}

// ---------------------------------------------------------------------------- few-shot: learning curves
function fewShot(body, r) {
  if (!r.few_shot.length) { body.innerHTML = `<div class="card empty">No few-shot runs for this dataset yet.</div>`; return; }
  const langs = [...new Map(r.few_shot.map((f) => [f.code, f.language])).entries()];
  if (!langs.some(([c]) => c === state.lang)) state.lang = langs[0][0];
  const rows = r.few_shot.filter((f) => f.code === state.lang);
  const sizes = [...new Set(rows.map((f) => f.n_test))].sort((a, b) => b - a);
  if (!sizes.includes(state.ntest)) state.ntest = sizes[0];
  const view = rows.filter((f) => f.n_test === state.ntest);  // never average runs on different test sets

  const groups = {};
  view.forEach((f) => {
    const name = f.method === "tfidf-lr" ? METHOD[f.method] : `${f.model} · ${METHOD[f.method] || f.method}`;
    (groups[name] ||= []).push(f);
  });
  const series = Object.entries(groups).slice(0, 3).map(([name, pts], i) => ({
    name, short: name.replace("LoRA ", "").replace(" baseline", ""), color: COLORS[i],
    points: pts.sort((a, b) => a.k - b.k).map((p) => ({ x: p.k, y: p.mean, lo: p.mean - p.std, hi: p.mean + p.std,
      tip: `<b>${esc(name)}</b><br>k = ${p.k} per class<br>macro-F1 ${p.mean.toFixed(1)} ± ${p.std.toFixed(1)} (${p.runs} run${p.runs > 1 ? "s" : ""})` })),
  }));
  const zero = r.zero_shot.filter((z) => z.code === state.lang)
    .map((z) => ({ y: z.macro_f1, label: `${z.model} zero-shot from ${z.source}` }));

  body.innerHTML = `
    <div class="card">
      <div class="row" style="margin-bottom:12px">
        <label class="field">Language<select id="lang">${options(langs, state.lang)}</select></label>
        ${sizes.length > 1 ? `<label class="field">Test set<select id="ntest">${options(sizes.map((n) => [String(n), `${n} items`]), String(state.ntest))}</select></label>` : ""}
      </div>
      <div class="legend">${series.map((s) => `<span><i style="background:${s.color}"></i>${esc(s.name)}</span>`).join("")}
        ${zero.length ? `<span><i style="background:transparent;border-top:2px dashed var(--text-2);height:0;border-radius:0"></i>zero-shot score</span>` : ""}</div>
      <div class="chart">${lineChart({ series, refs: zero, xLabel: "Labelled examples per class (k)", yLabel: "Macro-F1" })}</div>
      <p class="muted" style="font-size:.85rem;margin:10px 0 0">Lines show the mean over random seeds, bands ±1 standard deviation.</p>
    </div>`;
  body.querySelector("#lang").onchange = (e) => { state.lang = e.target.value; fewShot(body, r); };
  body.querySelector("#ntest")?.addEventListener("change", (e) => { state.ntest = +e.target.value; fewShot(body, r); });
}

// ---------------------------------------------------------------------------- table
function allRuns(body, r) {
  const rows = [
    ...r.zero_shot.map((z) => ({ method: "LoRA zero-shot", model: z.model, language: z.language, k: "—", score: z.macro_f1, n: z.n_test, runs: 1 })),
    ...r.few_shot.map((f) => ({ method: METHOD[f.method] || f.method, model: f.model, language: f.language, k: f.k, score: f.mean, n: f.n_test, runs: f.runs })),
  ].sort((a, b) => b.score - a.score);
  body.innerHTML = `<div class="card">
    <div class="section-title"><h3>${rows.length} result rows</h3><button class="btn secondary" id="dl">${icon("download")} Download CSV</button></div>
    <div class="table-wrap"><table><thead><tr><th>Method</th><th>Model</th><th>Language</th><th>k / class</th><th>Macro-F1</th><th>Test items</th><th>Runs</th></tr></thead><tbody>
    ${rows.map((x) => `<tr><td>${esc(x.method)}</td><td>${esc(x.model)}</td><td>${esc(x.language)}</td><td class="num">${x.k}</td>
      <td><div class="mini-bar"><div class="bar-track"><div class="bar-fill" style="width:${x.score}%"></div></div><b>${x.score.toFixed(1)}</b></div></td>
      <td class="num">${x.n}</td><td class="num">${x.runs}</td></tr>`).join("")}
    </tbody></table></div></div>`;
  body.querySelector("#dl").onclick = () => {
    const csv = "method,model,language,k,macro_f1,n_test,runs\n" + rows.map((x) => [x.method, x.model, x.language, x.k, x.score, x.n, x.runs].join(",")).join("\n");
    const a = document.createElement("a");
    a.href = URL.createObjectURL(new Blob([csv], { type: "text/csv" }));
    a.download = `results_${state.dataset}.csv`;
    a.click();
  };
}

const tile = (iconName, value, label) =>
  `<div class="card stat"><div class="card-icon">${icon(iconName)}</div><div><div class="value">${value}</div><div class="label">${esc(label)}</div></div></div>`;

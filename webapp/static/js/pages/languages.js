// Languages: every language across all datasets, with a map, filters and a detail panel.
import { overview } from "../api.js";
import { esc, icon, loading, pageHead, segmented, statTile, animateCounts } from "../ui.js";
import { countryMap } from "../map.js";

const filters = { q: "", group: "all", min: 1, pick: "kin" };

export async function render(el) {
  el.innerHTML = pageHead("globe", "Languages", "Every language across the five datasets: where it is spoken, " +
    "which datasets have it and how well zero-shot transfer works.") + loading();
  const o = await overview();
  const short = Object.fromEntries(o.datasets.map((d) => [d.id, d.name]));

  el.innerHTML = pageHead("globe", "Languages", "Every language across the five datasets: where it is spoken, " +
    "which datasets have it and how well zero-shot transfer works.") + `
    <details class="explain"><summary>${icon("info")} Why doesn't every dataset have every language?</summary>
      <p>Each dataset was collected by a different team (Masakhane, DSFSI, the KINNEWS and SIB-200 authors) for its own
      languages, and labelled data only exists for the languages they annotated. SIB-200 is the broadest because it
      translated the same sentences into 205 languages; the news datasets are native text but cover fewer languages.
      A language missing from a dataset can still be tried with any adapter, because the models share one multilingual vocabulary.</p>
    </details>
    <div class="card" id="cmap"></div>
    <div class="spacer"></div>
    <div class="section-title"><h2>All languages in the datasets</h2></div>
    <div class="row" style="margin-bottom:16px">
      <input type="search" id="q" placeholder="Find a language, e.g. Kinyarwanda, Arabic, Zulu" style="max-width:340px" value="${esc(filters.q)}">
      <div id="group"></div>
      <div id="min"></div>
    </div>
    <div id="stats" class="grid cols-3"></div>
    <div class="spacer" style="height:18px"></div>
    <div class="split" style="grid-template-columns:minmax(0,7fr) minmax(0,5fr)">
      <div class="table-wrap" id="table"></div>
      <div class="card" id="detail" style="align-self:start"></div>
    </div>`;

  const datasetIds = o.datasets.map((d) => d.id);
  const draw = async () => {
    const q = filters.q.toLowerCase();
    const rows = o.languages.filter((l) =>
      (filters.group === "all" ? l.group !== "Source (high-resource)" : l.group === filters.group) &&
      l.n_datasets >= filters.min && (!q || l.name.toLowerCase().includes(q) || l.base.includes(q)));

    el.querySelector("#stats").innerHTML =
      statTile("globe", rows.length, "Languages shown") +
      statTile("chart", rows.filter((l) => l.best_zero_shot != null).length, "With zero-shot results") +
      statTile("layers", rows.filter((l) => l.n_datasets >= 3).length, "In 3 or more datasets");
    animateCounts(el.querySelector("#stats"));

    el.querySelector("#table").innerHTML = `<table><thead><tr><th>Language</th>
      ${datasetIds.map((d) => `<th>${esc(short[d].replace("Intent", "").replace("NEWS", ""))}</th>`).join("")}<th>Best zero-shot</th></tr></thead><tbody>
      ${rows.map((l) => `<tr data-base="${l.base}" style="cursor:pointer">
        <td><span class="dot" style="background:var(${l.group === "Arabic" ? "--s2" : "--s1"})" data-tip="${esc(l.group)}"></span>
          <b>${esc(l.name)}</b> <span class="muted">${l.base}</span></td>
        ${datasetIds.map((d) => `<td>${l.codes[d] ? `<span class="yes">${icon("check")}</span>` : `<span class="no">—</span>`}</td>`).join("")}
        <td>${l.best_zero_shot != null ? `<div class="mini-bar"><div class="bar-track"><div class="bar-fill" style="width:${l.best_zero_shot}%"></div></div><b>${l.best_zero_shot.toFixed(1)}</b></div>` : `<span class="muted">not tested</span>`}</td>
      </tr>`).join("") || `<tr><td colspan="9" class="empty">No language matches.</td></tr>`}</tbody></table>`;
    el.querySelectorAll("#table tr[data-base]").forEach((tr) => tr.onclick = () => { filters.pick = tr.dataset.base; detail(); });

    detail();
  };

  const detail = () => {
    const l = o.languages.find((x) => x.base === filters.pick) || o.languages[0];
    const usable = o.adapters.filter((a) => l.codes[a.dataset]);
    el.querySelector("#detail").innerHTML = `
      <div class="section-title"><h2>${esc(l.name)}</h2><span class="chip">${l.base}</span></div>
      <p class="muted" style="margin-top:0">${esc(l.group)} · in ${l.n_datasets} dataset${l.n_datasets > 1 ? "s" : ""}
        ${l.best_zero_shot != null ? ` · best zero-shot macro-F1 <b>${l.best_zero_shot.toFixed(1)}</b>` : ""}</p>
      <h3>Labelled data</h3>
      <div class="chips">${Object.entries(l.codes).map(([d, code]) => `<span class="chip primary">${esc(short[d])} · ${esc(code)}</span>`).join("")}</div>
      <h3 style="margin-top:14px">Adapters you can use for it</h3>
      ${usable.length ? usable.map((a) => `<div style="margin:4px 0">${icon("layers")} <b>${esc(a.model_name)}</b> · ${esc(a.dataset_name)} ·
        ${a.source_name === l.name ? "trained on this language" : `zero-shot from ${esc(a.source_name)}`}</div>`).join("") +
        `<a class="btn secondary" style="margin-top:10px" href="#/classify">${icon("arrow")} Classify text</a>`
        : `<p class="muted">No trained adapter for these datasets yet.</p>`}`;
  };

  let timer;
  el.querySelector("#q").oninput = (e) => { filters.q = e.target.value; clearTimeout(timer); timer = setTimeout(draw, 200); };
  segmented(el.querySelector("#group"), [["all", "All"], ["African", "African"], ["Arabic", "Arabic"], ["Source (high-resource)", "English / French"]],
    filters.group, (v) => { filters.group = v; draw(); });
  segmented(el.querySelector("#min"), [["1", "Any"], ["2", "2+ datasets"], ["3", "3+ datasets"]], String(filters.min),
    (v) => { filters.min = +v; draw(); });
  draw();
  // #/languages?q=Swahili opens the map with that language searched (used by the Classify page).
  const q = new URLSearchParams(location.hash.split("?")[1] || "").get("q");
  countryMap(el.querySelector("#cmap"), o.countries, { query: q || "Arabic" });
  if (q) setTimeout(() => el.querySelector("#cmap").scrollIntoView({ behavior: "smooth" }), 300);
}

// Home: what the project is, headline numbers, where the languages are spoken, best results.
import { overview } from "../api.js";
import { animateCounts, barList, esc, growBars, icon, loading, statTile } from "../ui.js";
import { countryMap } from "../map.js";

// Floating greetings in the banner: [word, language, x %, y %].
const HELLOS = [["Muraho", "Kinyarwanda", 8, 4], ["Sannu", "Hausa", 58, 0], ["Habari", "Swahili", 30, 30],
  ["ሰላም", "Amharic", 74, 38], ["Sawubona", "isiZulu", 4, 58], ["مرحبا", "Arabic", 46, 66], ["Ẹ n lẹ", "Yoruba", 70, 84]];
const GREETINGS = ["Kinyarwanda", "Hausa", "Swahili", "Amharic", "isiZulu", "Yoruba", "Arabic", "Kirundi", "Setswana"];

export async function render(el) {
  el.innerHTML = loading("Loading the overview…");
  const o = await overview();
  const s = o.stats;

  el.innerHTML = `
    <section class="hero">
      <div class="blob b1"></div><div class="blob b2"></div><div class="blob b3"></div>
      <div class="orbit" aria-hidden="true">${HELLOS.map(([w, l, x, y], i) =>
        `<span style="left:${x}%;top:${y}%;animation-delay:${-i * 0.9}s">${w}<small>${l}</small></span>`).join("")}</div>
      <div class="hero-content">
      <div class="eyebrow">Low-resource NLP · LoRA adapters · zero-shot &amp; few-shot</div>
      <h1>Understand news and messages in <span class="rotating" id="rot">${GREETINGS[0]}</span></h1>
      <p>Multilingual transformers (AfriBERTa, XLM-R) are adapted with LoRA, which trains less than 1% of the weights.
         An adapter trained in one language classifies others it never saw labelled data for, and every text gets
         its meaning in English.</p>
      <div class="actions">
        <a class="btn light" href="#/classify">${icon("sparkles")} Try the classifier</a>
        <a class="btn ghost" href="#/results">${icon("chart")} See the results</a>
      </div>
      </div>
    </section>

    <div class="grid cols-5">
      ${statTile("globe", s.african, "African languages")}
      ${statTile("translate", s.arabic, "Arabic varieties")}
      ${statTile("database", s.datasets, "Datasets")}
      ${statTile("layers", s.adapters, "Trained adapters")}
      ${statTile("flask", s.runs, "Experiment runs")}
    </div>

    <div class="spacer"></div>
    <div class="section-title"><h2>What you can do</h2></div>
    <div class="grid cols-4">
      ${card("#/classify", "tag", "Classify text", "What a text means in any language: crime, threats, jokes, topics or your own labels, with its English meaning.")}
      ${card("#/languages", "globe", "Explore languages", "Every language across five datasets, where it is spoken and how well transfer works.")}
      ${card("#/results", "chart", "Compare results", "Zero-shot scores across languages and few-shot learning curves against a baseline.")}
      ${card("#/train", "rocket", "Train adapters", "Start a zero-shot or few-shot run and watch it live.")}
    </div>

    <div class="spacer"></div>
    <div class="card">
      <div class="section-title"><h2>Languages and research by country</h2>
        <p>Search a language to see every country where it is official or widely spoken</p></div>
      <div id="map">${loading("Drawing the map…")}</div>
    </div>

    <div class="spacer"></div>
    <div class="split">
        <div class="card">
          <div class="section-title"><h2>Languages per dataset</h2></div>
          ${barList(o.datasets.slice().sort((a, b) => b.n_languages - a.n_languages).map((d) => ({
            name: d.name, sub: d.description, value: d.n_languages / 65, text: d.n_languages, tip: esc(d.full_name),
          })))}
          <p class="muted" style="margin:14px 0 0;font-size:.85rem">Each dataset was built by a different team for its own
            languages, so none has them all. Together they cover every language on the map.</p>
        </div>
        <div class="card">
          <div class="section-title"><h2>How it works</h2></div>
          <div class="steps">
            <div class="step"><div><b>Start from a multilingual model</b><p>AfriBERTa (11 African languages) or XLM-R (100 languages).</p></div></div>
            <div class="step"><div><b>Train a small LoRA adapter</b><p>About 0.3–0.8% of the weights, on one source language.</p></div></div>
            <div class="step"><div><b>Transfer and explain</b><p>Classify other languages zero-shot, add a few examples (few-shot), and translate to English.</p></div></div>
          </div>
        </div>
    </div>

    <div class="spacer"></div>
    <div class="card">
      <div class="section-title"><h2>Best zero-shot transfer</h2><p>Held-out test data, no labelled examples in the target language</p></div>
      ${o.top_zero_shot.length ? barList(o.top_zero_shot.map((r) => ({
        name: r.language, sub: `${r.dataset} · ${r.model} trained on ${r.source}`, value: r.macro_f1 / 100,
        text: r.macro_f1.toFixed(1), tip: `Macro-F1 ${r.macro_f1.toFixed(1)}`,
      }))) : `<p class="muted">Results appear here when the first zero-shot run finishes.</p>`}
    </div>`;

  animateCounts(el);
  growBars(el);
  rotateLanguages(el.querySelector("#rot"));
  await countryMap(el.querySelector("#map"), o.countries, { pick: "Rwanda" });
}

const card = (href, iconName, title, text) => `
  <a class="card" href="${href}"><div class="card-icon">${icon(iconName)}</div>
    <h3>${title}</h3><p class="muted" style="margin:0">${text}</p>
    <span class="more">Open ${icon("arrow")}</span></a>`;

// Cycle the highlighted language name in the banner.
function rotateLanguages(span) {
  let i = 0;
  const timer = setInterval(() => {
    if (!document.body.contains(span)) return clearInterval(timer);
    span.classList.add("out");
    setTimeout(() => { i = (i + 1) % GREETINGS.length; span.textContent = GREETINGS[i]; span.classList.remove("out"); }, 350);
  }, 2200);
}

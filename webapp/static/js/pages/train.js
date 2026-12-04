// Train: start a zero-shot, few-shot or baseline run and follow it live.
import { get, overview, post } from "../api.js";
import { esc, icon, options, pageHead, segmented, toast } from "../ui.js";

const MODELS = [["afriberta", "AfriBERTa-base (African languages)"], ["xlmr", "XLM-R base (100 languages)"],
  ["afriberta-small", "AfriBERTa-small (fast)"], ["puoberta", "PuoBERTa (Setswana only)"]];
const form = { task: "few-shot", dataset: "kinnews", model: "afriberta", source: null, targets: ["kin"],
  shots: ["5", "20"], seeds: [1], max_steps: 150, max_test: 500, save: true };
let poller = null;

export async function render(el) {
  const o = await overview();
  el.innerHTML = pageHead("rocket", "Train", "Train a new LoRA adapter or a baseline. The run happens in the " +
    "background; results appear on the Results page and saved adapters on the Classify page.") + `
    <div class="split">
      <div class="card">
        <div id="task" style="margin-bottom:16px"></div>
        <p class="muted" id="task-help" style="margin-top:0"></p>
        <div class="grid cols-2">
          <label class="field">Dataset<select id="dataset">${options(o.datasets.map((d) => [d.id, d.name]), form.dataset)}</select></label>
          <label class="field" id="model-field">Model<select id="model">${options(MODELS, form.model)}</select></label>
          <label class="field" id="source-field">Train on (source language)<select id="source"></select></label>
          <div class="field" style="grid-column:1/-1">Languages to test <span class="muted" style="font-weight:400">— click to choose one or more</span><div class="chip-picker" id="targets"></div></div>
        </div>
        <div id="fewshot-fields" class="grid cols-2" style="margin-top:14px">
          <div class="field">Examples per class (k)<div id="shots"></div></div>
          <div class="field">Random seeds (repeats)<div id="seeds"></div></div>
        </div>
        <div class="grid cols-2" style="margin-top:14px">
          <label class="field">Training steps (more = better but slower)<input type="number" id="steps" min="0" step="50" value="${form.max_steps}"></label>
          <label class="field">Test examples per language<input type="number" id="test" min="0" step="100" value="${form.max_test}"></label>
        </div>
        <label class="check" style="margin-top:14px" id="save-field"><input type="checkbox" id="save" checked> Save the adapters so they appear on the Classify page</label>
        <div style="margin-top:16px"><div class="muted" style="font-size:.8rem;font-weight:600;margin-bottom:6px">THE COMMAND THIS RUNS</div><pre class="log" id="cmd" style="max-height:none"></pre></div>
        <button class="btn wide" id="start" style="margin-top:14px">${icon("rocket")} Start training</button>
      </div>
      <div class="card" id="status"><div class="empty">No run started yet.</div></div>
    </div>`;

  const ds = () => o.datasets.find((d) => d.id === form.dataset);
  const names = Object.fromEntries(o.languages.flatMap((l) => Object.values(l.codes).map((c) => [c, l.name])));
  const langOptions = () => ds().languages.map((c) => [c, `${names[c] || c} · ${c}`]);

  const sync = async () => {  // show/hide fields for the chosen task and refresh the command preview
    const zero = form.task === "zero-shot";
    el.querySelector("#task-help").textContent = {
      "zero-shot": "Train on one language, then test on languages the adapter never saw labelled data for.",
      "few-shot": "Train on only k labelled examples per class in the target language, to see how little data is needed.",
      baseline: "A simple TF-IDF + logistic regression classifier on the same samples, to compare against.",
    }[form.task];
    el.querySelector("#source-field").hidden = !zero;
    el.querySelector("#fewshot-fields").hidden = zero;
    el.querySelector("#model-field").hidden = form.task === "baseline";
    el.querySelector("#save-field").hidden = form.task !== "few-shot";
    try {
      const r = await post("/api/train/preview", form);
      el.querySelector("#cmd").textContent = r.command;
    } catch { el.querySelector("#cmd").textContent = "Pick the languages first."; }
  };
  const fillLanguages = () => {
    const langs = ds().languages;
    form.source = langs.includes(form.source) ? form.source : langs.find((l) => ["kir", "swa", "eng_Latn", "eng"].includes(l)) || langs[0];
    form.targets = form.targets.filter((t) => langs.includes(t));
    if (!form.targets.length) form.targets = [langs.find((l) => l.startsWith("kin")) || langs[0]];
    el.querySelector("#source").innerHTML = options(langOptions(), form.source);
    el.querySelector("#targets").innerHTML = langOptions().map(([v, l]) =>
      `<button type="button" data-v="${esc(v)}" class="${form.targets.includes(v) ? "active" : ""}">${esc(l)}</button>`).join("");
  };

  segmented(el.querySelector("#task"), [["zero-shot", "Zero-shot"], ["few-shot", "Few-shot"], ["baseline", "Baseline (TF-IDF)"]],
    form.task, (v) => { form.task = v; sync(); });
  multiToggle(el.querySelector("#shots"), ["5", "10", "20", "50", "all"], form.shots, (v) => { form.shots = v; sync(); });
  multiToggle(el.querySelector("#seeds"), ["1", "2", "3"], form.seeds.map(String), (v) => { form.seeds = v.map(Number); sync(); });
  el.querySelector("#dataset").onchange = (e) => { form.dataset = e.target.value; fillLanguages(); sync(); };
  el.querySelector("#model").onchange = (e) => { form.model = e.target.value; sync(); };
  el.querySelector("#source").onchange = (e) => { form.source = e.target.value; sync(); };
  el.querySelector("#targets").onclick = (e) => {
    const b = e.target.closest("button");
    if (!b) return;
    b.classList.toggle("active");
    form.targets = [...el.querySelectorAll("#targets button.active")].map((x) => x.dataset.v);
    sync();
  };
  el.querySelector("#steps").onchange = (e) => { form.max_steps = +e.target.value; sync(); };
  el.querySelector("#test").onchange = (e) => { form.max_test = +e.target.value; sync(); };
  el.querySelector("#save").onchange = (e) => { form.save = e.target.checked; sync(); };
  // The public demo switches training off: say so instead of failing on click.
  get("/api/health").then((h) => {
    if (h.training !== false) return;
    const start = el.querySelector("#start");
    start.disabled = true;
    start.dataset.locked = "1";
    start.insertAdjacentHTML("afterend", `<p class="muted" style="margin:10px 0 0;font-size:.88rem">${icon("info")}
      Training is switched off on the public demo, because a run takes the whole server for a long time.
      Run the app on your own computer (start_app.bat) to train adapters. The rest of the page shows the exact command.</p>`);
  }).catch(() => {});
  el.querySelector("#start").onclick = async () => {
    if (form.task !== "zero-shot" && (!form.shots.length || !form.seeds.length)) return toast("Pick at least one k and one seed.", "error");
    await post("/api/train", form);
    toast("Training started", "good");
    poll(el);
  };
  fillLanguages();
  sync();
  poll(el);
}

// Several toggle buttons where more than one can be on.
function multiToggle(container, values, selected, onChange) {
  container.className = "segmented";
  container.innerHTML = values.map((v) => `<button type="button" class="${selected.includes(v) ? "active" : ""}" data-v="${v}">${v}</button>`).join("");
  container.onclick = (e) => {
    const b = e.target.closest("button");
    if (!b) return;
    b.classList.toggle("active");
    onChange([...container.querySelectorAll("button.active")].map((x) => x.dataset.v));
  };
}

// Ask the server for the run's status every 2 seconds while this page is open.
function poll(el) {
  clearInterval(poller);
  const tick = async () => {
    const box = el.querySelector("#status");
    if (!box) return clearInterval(poller);   // user left the page
    const s = await get("/api/train");
    el.querySelector("#start").disabled = s.state === "running" || !!el.querySelector("#start").dataset.locked;
    if (s.state === "idle") return;
    const badge = { running: `<span class="chip primary"><span class="spinner" style="width:12px;height:12px"></span> Running</span>`,
      finished: `<span class="chip good">${icon("check")} Finished</span>`, failed: `<span class="chip bad">${icon("x")} Stopped or failed</span>` }[s.state];
    box.innerHTML = `
      <div class="section-title"><div class="row">${badge}<span class="muted">${Math.floor(s.elapsed / 60)} min ${s.elapsed % 60} s</span></div>
        ${s.state === "running" ? `<button class="btn danger" id="stop">${icon("stop")} Stop</button>` : ""}</div>
      ${s.results.length ? `<div class="table-wrap" style="margin-bottom:12px"><table><thead><tr><th>Language</th><th>Method</th><th>k</th><th>Macro-F1</th></tr></thead><tbody>
        ${s.results.map((r) => `<tr><td>${esc(r.target)}</td><td>${esc(r.method)}</td><td>${esc(r.shots ?? "—")}</td><td class="num"><b>${Number(r.macro_f1).toFixed(1)}</b></td></tr>`).join("")}
      </tbody></table></div>` : ""}
      <pre class="log">${esc(s.log.join("\n") || "Starting…")}</pre>`;
    box.querySelector("#stop")?.addEventListener("click", () => post("/api/train/stop"));
    if (s.state !== "running") clearInterval(poller);
  };
  tick();
  poller = setInterval(tick, 2000);
}

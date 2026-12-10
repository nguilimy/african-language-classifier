// Voice translator: speak (or type) in one of the project's languages, check the transcript, translate it into
// another, and listen to both. Its own server endpoints (/api/voice/*) and models: classification is not involved.
//
//   microphone / audio file -> /api/voice/recognize  (MMS: which language, and the words in its own script)
//   text                    -> /api/voice/translate  (NLLB-200, any project language to any other)
//   text                    -> /api/voice/speak      (MMS-TTS voice; else the browser's own voice; else a message)
import { get, post } from "../api.js";
import { esc, icon, loading, pageHead, toast } from "../ui.js";
import { to16k, wav } from "../voice.js";

const RATE = 16000;
const MAX_SECONDS = 60;
const INTRO = "Speak or type in one of the project's languages: the spoken language is detected, the words are written " +
  "in its own script for you to check, then translated into the language you choose. Listen to both sides.";

// Kept between visits to the page (the languages also between sessions).
const state = {
  from: localStorage.getItem("voice-from") || "auto",
  to: localStorage.getItem("voice-to") || "eng",
  text: "", spoken: null, detected: [], uncertain: false, result: null, recording: null,
};

let table = null;   // GET /api/voice/languages
if ("speechSynthesis" in window) speechSynthesis.getVoices();   // the browser loads its voice list in the background

export async function render(el) {
  el.innerHTML = pageHead("mic", "Voice translator", INTRO) + loading("Loading the languages…");
  try {
    table = table || await get("/api/voice/languages");
  } catch {
    el.innerHTML = pageHead("mic", "Voice translator", INTRO) +
      `<div class="card empty">The voice translator is not available on this server.</div>`;
    return;
  }
  const langs = table.languages;
  const byCode = Object.fromEntries(langs.map((l) => [l.code, l]));
  if (!byCode[state.from]) state.from = "auto";
  if (!byCode[state.to]?.nllb) state.to = "eng";

  const groups = (filter, label) => ["African", "Arabic", "Other"].map((g) => {
    const items = langs.filter((l) => (l.group === g || (g === "Other" && !["African", "Arabic"].includes(l.group))) && filter(l));
    return items.length ? `<optgroup label="${g === "Other" ? "Also supported" : g}">${items.map((l) =>
      `<option value="${l.code}">${esc(label(l))}</option>`).join("")}</optgroup>` : "";
  }).join("");

  el.innerHTML = pageHead("mic", "Voice translator", INTRO) + `
    <div class="card vt-bar">
      <label class="field">From
        <select id="vt-from"><option value="auto">Detect the language</option>
          ${groups(() => true, (l) => l.asr ? l.name : `${l.name} (typing only)`)}</select>
      </label>
      <button type="button" class="icon-btn vt-swap" id="vt-swap" title="Swap the languages" aria-label="Swap the languages">${icon("swap")}</button>
      <label class="field">To
        <select id="vt-to">${groups((l) => l.nllb, (l) => l.name)}</select>
      </label>
    </div>
    <div class="spacer" style="height:18px"></div>
    <div class="grid cols-2 vt-panes">
      <section class="card vt-pane">
        <div class="vt-head"><h3>Original</h3><div id="vt-from-caps" class="chips"></div></div>
        <div class="vt-mic">
          <button type="button" class="btn vt-rec" id="vt-rec">${icon("mic")}<span>Start recording</span></button>
          <label class="btn secondary">${icon("upload")}<span>Audio file</span><input id="vt-file" type="file" accept="audio/*" hidden></label>
          <span class="voice-level" id="vt-level" hidden><i></i></span>
          <audio id="vt-playback" controls hidden></audio>
        </div>
        <div id="vt-status" class="vt-status" role="status" aria-live="polite"></div>
        <div id="vt-detected"></div>
        <label class="field">Transcript: check it and correct it if needed
          <textarea id="vt-text" maxlength="5000" placeholder="Your words appear here, or type them."></textarea>
        </label>
        <div class="row vt-actions">
          <button type="button" class="btn" id="vt-translate">${icon("translate")}<span>Translate</span></button>
          <button type="button" class="btn secondary" id="vt-listen-src">${icon("volume")}<span>Listen</span></button>
          <button type="button" class="btn secondary" id="vt-clear">${icon("x")}<span>Clear</span></button>
        </div>
      </section>
      <section class="card vt-pane">
        <div class="vt-head"><h3>Translation</h3><div id="vt-to-caps" class="chips"></div></div>
        <div id="vt-result" class="vt-result"></div>
        <div class="row vt-actions">
          <button type="button" class="btn secondary" id="vt-listen-tgt" disabled>${icon("volume")}<span>Listen</span></button>
          <button type="button" class="btn secondary" id="vt-copy" disabled>${icon("copy")}<span>Copy</span></button>
        </div>
      </section>
    </div>
    <div class="spacer" style="height:18px"></div>
    <details class="card vt-coverage">
      <summary><b>What works in each language</b> <span class="muted">${coverageSummary(langs)}</span></summary>
      <div class="table-wrap">${coverageTable(langs)}</div>
      <p class="muted vt-credits">Speech recognition and speech output: Meta MMS (CC-BY-NC 4.0); Whisper-small (MIT) for languages MMS
        lacks. Translation: NLLB-200 (CC-BY-NC). Amharic and Tigrinya voices use uroman, the universal romanizer by
        Ulf Hermjakob (USC ISI).</p>
    </details>`;

  const $ = (s) => el.querySelector(s);
  const from = $("#vt-from"), to = $("#vt-to"), text = $("#vt-text"), status = $("#vt-status");
  from.value = state.from;
  to.value = state.to;
  text.value = state.text;
  const say = (html, kind = "") => { status.className = `vt-status ${kind}`; status.innerHTML = html; };

  // --------------------------------------------------------------- capabilities of the chosen languages
  const caps = (l, side) => {
    if (!l) return `<span class="chip">${icon("search")} detected from your voice</span>`;
    const chip = (ok, what, how) => `<span class="chip ${ok ? "good" : "warn"}" data-tip="${esc(how)}">${icon(ok ? "check" : "x")} ${what}</span>`;
    return (side === "from" ? chip(l.asr, "speech input", l.asr ? (l.asr === "mms" ? "MMS-1b-all" : "Whisper-small") : "no speech model: type the text") : "") +
      (l.tts ? chip(true, "voice", "MMS-TTS")
        : l.browser_voice ? `<span class="chip" data-tip="No server voice: your browser's own voice is used if it has one">${icon("volume")} browser voice</span>`
        : chip(false, "voice", "no voice available: the text is shown only")) +
      (l.note ? `<span class="chip" data-tip="${esc(l.note)}">${icon("info")} note</span>` : "");
  };
  const paintCaps = () => {
    $("#vt-from-caps").innerHTML = caps(byCode[state.from === "auto" ? state.spoken : state.from], "from");
    $("#vt-to-caps").innerHTML = caps(byCode[state.to], "to");
    const canSpeak = state.from === "auto" || byCode[state.from]?.asr;
    $("#vt-rec").disabled = !canSpeak || !navigator.mediaDevices?.getUserMedia;
    $("#vt-rec").title = !navigator.mediaDevices?.getUserMedia ? "The microphone needs a secure (https) page"
      : canSpeak ? "" : `There is no speech recognition for ${byCode[state.from].name}: type the text instead.`;
    if (!canSpeak) say(`${icon("info")} There is no speech recognition model for <b>${esc(byCode[state.from].name)}</b> yet. Type or paste the text; it can still be translated and read aloud.`, "warn");
  };
  from.onchange = () => {
    state.from = from.value; localStorage.setItem("voice-from", state.from);
    if (state.from !== "auto") { state.detected = []; drawDetected(); }
    say("");
    paintCaps();
  };
  to.onchange = () => {
    state.to = to.value; localStorage.setItem("voice-to", state.to);
    paintCaps();
    if (state.result && text.value.trim()) translate();
  };
  $("#vt-swap").onclick = () => {
    const source = state.from === "auto" ? (state.result?.source || state.spoken) : state.from;
    if (!source || !byCode[source]?.nllb) return toast("Choose the source language first, then swap.");
    const translated = state.result?.translation;
    state.from = state.to; state.to = source;
    from.value = state.from; to.value = state.to;
    localStorage.setItem("voice-from", state.from); localStorage.setItem("voice-to", state.to);
    state.spoken = null; state.detected = []; drawDetected();
    if (translated) { text.value = state.text = translated; state.result = null; drawResult(); }
    paintCaps();
    if (text.value.trim()) translate();
  };
  text.oninput = () => { state.text = text.value; if (!text.value.trim()) { state.spoken = null; state.detected = []; drawDetected(); } };
  text.onkeydown = (e) => { if (e.key === "Enter" && (e.ctrlKey || e.metaKey)) translate(); };
  $("#vt-clear").onclick = () => {
    text.value = state.text = ""; state.spoken = null; state.detected = []; state.result = null;
    drawDetected(); drawResult(); say(""); paintCaps(); text.focus();
  };

  // --------------------------------------------------------------- recording
  const rec = $("#vt-rec"), level = $("#vt-level"), playback = $("#vt-playback");
  let session = null;
  rec.onclick = () => (session ? stop() : start());

  async function start() {
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: { channelCount: 1, echoCancellation: true, noiseSuppression: true } });
      const ctx = new AudioContext();
      const source = ctx.createMediaStreamSource(stream);
      const node = ctx.createScriptProcessor(4096, 1, 1);
      const chunks = [];
      node.onaudioprocess = (e) => {
        const d = e.inputBuffer.getChannelData(0);
        chunks.push(new Float32Array(d));
        let sum = 0;
        for (let i = 0; i < d.length; i += 16) sum += d[i] * d[i];
        level.firstElementChild.style.transform = `scaleX(${Math.min(1, Math.sqrt(sum / (d.length / 16)) * 6).toFixed(3)})`;
      };
      source.connect(node);
      node.connect(ctx.destination);
      const t0 = Date.now();
      const timer = setInterval(() => {
        const s = Math.floor((Date.now() - t0) / 1000);
        rec.querySelector("span").textContent = `Stop · ${Math.floor(s / 60)}:${String(s % 60).padStart(2, "0")}`;
        if (s >= MAX_SECONDS) stop();
      }, 250);
      session = { stream, ctx, source, node, chunks, timer };
      rec.classList.add("recording");
      rec.querySelector("span").textContent = "Stop · 0:00";
      level.hidden = false; playback.hidden = true;
      say("Listening… speak clearly, then press <b>Stop</b>.");
    } catch (e) {
      toast(e.name === "NotAllowedError" ? "Allow microphone access in the browser to speak." : "No microphone was found.");
    }
  }

  async function stop() {
    const s = session;
    session = null;
    clearInterval(s.timer);
    s.source.disconnect(); s.node.disconnect();
    s.stream.getTracks().forEach((t) => t.stop());
    const rate = s.ctx.sampleRate;
    s.ctx.close();
    rec.classList.remove("recording");
    rec.querySelector("span").textContent = "Start recording";
    level.hidden = true;
    const all = new Float32Array(s.chunks.reduce((n, c) => n + c.length, 0));
    let at = 0;
    for (const c of s.chunks) { all.set(c, at); at += c.length; }
    await recognize(await to16k(all, rate));
  }

  $("#vt-file").onchange = async (e) => {
    const file = e.target.files[0];
    e.target.value = "";
    if (!file) return;
    say(`<span class="spinner"></span> Reading ${esc(file.name)}…`);
    try {
      const decoded = await new AudioContext().decodeAudioData(await file.arrayBuffer());
      let mono = new Float32Array(decoded.getChannelData(0));
      for (let c = 1; c < decoded.numberOfChannels; c++) decoded.getChannelData(c).forEach((v, i) => { mono[i] += v; });
      if (decoded.numberOfChannels > 1) mono = mono.map((v) => v / decoded.numberOfChannels);
      let samples = await to16k(mono, decoded.sampleRate);
      if (samples.length > MAX_SECONDS * RATE) {
        samples = samples.slice(0, MAX_SECONDS * RATE);
        toast(`Only the first ${MAX_SECONDS} seconds are used.`);
      }
      await recognize(samples);
    } catch {
      say("This file could not be read as audio. Try an MP3, WAV, M4A or OGG file.", "bad");
    }
  };

  // Send the audio; `language` forces a language (used by the "not this language?" choices).
  async function recognize(samples, language = state.from) {
    if (samples.length < RATE * 0.5) return say("That was too short: speak for at least a second.", "warn");
    state.recording = samples;
    const audio = wav(samples);
    if (playback.src) URL.revokeObjectURL(playback.src);
    playback.src = URL.createObjectURL(audio);
    playback.hidden = false;
    rec.disabled = true;
    say(`<span class="spinner"></span> ${language === "auto" ? "Detecting the language and writing" : "Writing"} out
      ${(samples.length / RATE).toFixed(1)} s of speech… <span class="muted">(the first time takes up to a minute while the speech models load)</span>`);
    try {
      const res = await fetch(`/api/voice/recognize?language=${encodeURIComponent(language)}`, {
        method: "POST", headers: { "Content-Type": "audio/wav" }, body: audio,
      });
      const r = await res.json().catch(() => ({}));
      if (!res.ok) throw new Error(r.detail || "Speech recognition failed.");
      text.value = state.text = r.text;
      state.spoken = r.language;
      if (language === "auto") { state.detected = r.detected; state.uncertain = r.uncertain; }
      drawDetected();
      paintCaps();
      say(`${icon("check")} Heard ${r.seconds} s of <b>${esc(r.name)}</b> in ${r.time} s (${esc(r.engine)}). Check the text, then press <b>Translate</b>.`, "good");
      text.focus();
    } catch (e) {
      say(esc(e.message), "bad");
    } finally {
      rec.disabled = false;
      paintCaps();
    }
  }

  function drawDetected() {
    const box = $("#vt-detected");
    if (state.from !== "auto" || !state.detected.length) { box.innerHTML = ""; return; }
    const [best, ...others] = state.detected;
    const shown = byCode[state.spoken]?.name || best.name;
    box.innerHTML = `
      <div class="vt-detected ${state.uncertain ? "uncertain" : ""}">
        <div>${icon(state.uncertain ? "info" : "target")} Detected <b>${esc(shown)}</b>
          <span class="muted">${Math.round(best.score * 100)}% sure</span>
          ${state.uncertain ? `<div class="vt-warn">Not sure about the language. If it is wrong, pick the right one:</div>` : ""}</div>
        ${others.length ? `<div class="chips">${state.uncertain ? "" : `<span class="muted">Not it?</span>`}${others.map((d) =>
          `<button type="button" class="chip vt-alt" data-code="${d.code}" ${byCode[d.code]?.asr ? "" : "disabled"}>${esc(d.name)} · ${Math.round(d.score * 100)}%</button>`).join("")}
          <button type="button" class="chip vt-alt" data-code="">Other…</button></div>` : ""}
      </div>`;
    box.querySelectorAll(".vt-alt").forEach((b) => b.onclick = () => {
      if (!b.dataset.code) { from.focus(); return say("Choose the spoken language under <b>From</b>, then record again.", "warn"); }
      state.spoken = b.dataset.code;
      recognize(state.recording, b.dataset.code);
    });
  }

  // --------------------------------------------------------------- translation
  const result = $("#vt-result");
  async function translate() {
    const value = text.value.trim();
    if (!value) return toast("Speak or type something to translate first.");
    // The spoken language (from the audio) is more reliable than guessing from a short text.
    const source = state.from === "auto" ? (state.spoken || "auto") : state.from;
    $("#vt-translate").disabled = true;
    result.innerHTML = `<div class="vt-loading"><span class="spinner"></span> Translating…</div><div class="skeleton"></div><div class="skeleton" style="width:70%"></div>`;
    try {
      state.result = await post("/api/voice/translate", { text: value, source, target: state.to });
    } catch (e) {
      state.result = null;
      result.innerHTML = `<div class="vt-error">${icon("x")} ${esc(e.message)}</div>`;
      return;
    } finally {
      $("#vt-translate").disabled = false;
    }
    drawResult();
  }
  function drawResult() {
    const r = state.result;
    $("#vt-listen-tgt").disabled = $("#vt-copy").disabled = !r;
    if (!r) { result.innerHTML = `<p class="muted vt-empty">The translation appears here.</p>`; return; }
    result.innerHTML = `
      <p class="vt-translation" lang="${esc(r.target)}">${esc(r.translation)}</p>
      <div class="chips">
        <span class="chip primary">${icon("translate")} ${esc(r.source_name)} → ${esc(r.target_name)}</span>
        ${r.detected ? `<span class="chip" data-tip="Detected from the text">${icon("search")} detected ${Math.round(r.detected[0].score * 100)}%</span>` : ""}
        <span class="chip">${r.time} s · NLLB-200</span>
        ${r.partial ? `<span class="chip warn">${icon("info")} only the first 12 sentences</span>` : ""}
      </div>`;
  }
  $("#vt-translate").onclick = translate;
  $("#vt-copy").onclick = async () => {
    try { await navigator.clipboard.writeText(state.result.translation); toast("Translation copied."); } catch { toast("Copy is not allowed here."); }
  };

  // --------------------------------------------------------------- listening
  listen($("#vt-listen-src"), () => text.value.trim(), () => (state.from === "auto" ? state.spoken : state.from), byCode);
  listen($("#vt-listen-tgt"), () => state.result?.translation, () => state.result?.target, byCode);

  paintCaps();
  drawDetected();
  drawResult();
}

// A Listen button: server voice (MMS-TTS) if there is one, else the browser's voice for the language, else a message.
// Press again to pause, again to resume; new text or language makes new audio.
const players = new Set();
function listen(button, getText, getLang, byCode) {
  let audio = null, key = "", browser = false;
  const label = (playing) => { button.innerHTML = `${icon(playing ? "pause" : "volume")}<span>${playing ? "Pause" : "Listen"}</span>`; };
  const stopOthers = () => players.forEach((p) => p !== player && p.pause());
  const player = {
    pause() {
      if (audio && !audio.paused) audio.pause();
      if (browser && speechSynthesis.speaking) speechSynthesis.cancel();
      label(false);
    },
  };
  players.add(player);

  button.onclick = async () => {
    const text = getText(), lang = getLang();
    if (!text) return toast("There is no text to read yet.");
    if (!lang) return toast("Choose the language under From so the right voice is used.");
    const k = `${lang}\n${text}`;
    if (audio && k === key) {            // same text: pause / resume
      if (audio.paused) { stopOthers(); audio.play(); label(true); } else { audio.pause(); label(false); }
      return;
    }
    if (browser && speechSynthesis.speaking) { speechSynthesis.cancel(); label(false); return; }
    stopOthers();
    const l = byCode[lang];
    if (l?.tts) {
      button.disabled = true;
      button.innerHTML = `<span class="spinner"></span><span>Preparing…</span>`;
      try {
        const res = await fetch("/api/voice/speak", { method: "POST", headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ text, language: lang }) });
        if (!res.ok) throw new Error((await res.json().catch(() => ({}))).detail || "The voice is not available.");
        if (audio) URL.revokeObjectURL(audio.src);
        audio = new Audio(URL.createObjectURL(await res.blob()));
        audio.onended = () => label(false);
        key = k;
        audio.play();
        label(true);
        return;
      } catch (e) {
        if (!browserVoice(l)) { label(false); return toast(e.message, "error"); }
      } finally {
        button.disabled = false;
      }
    }
    const voice = browserVoice(l);
    if (!voice) { label(false); return toast(`There is no voice for ${l?.name || lang} yet: the text can still be read on screen.`); }
    const u = new SpeechSynthesisUtterance(text);
    u.voice = voice; u.lang = voice.lang;
    u.onend = u.onerror = () => label(false);
    browser = true;
    speechSynthesis.speak(u);
    label(true);
  };
  label(false);
}

function browserVoice(l) {
  if (!l?.browser_voice || !("speechSynthesis" in window)) return null;
  const tag = l.browser_voice.toLowerCase();
  return speechSynthesis.getVoices().find((v) => v.lang.toLowerCase().replace("_", "-").startsWith(tag)) || null;
}

// --------------------------------------------------------------- coverage table
function coverageSummary(langs) {
  const n = (f) => langs.filter(f).length;
  return `speech input ${n((l) => l.asr)} · translation ${n((l) => l.nllb)} · voice ${n((l) => l.tts)} of ${langs.length} languages`;
}

function coverageTable(langs) {
  const yes = (v, text) => v ? `<span class="yes">${icon("check")} ${esc(text)}</span>` : `<span class="no">${icon("x")} none</span>`;
  return `<table><thead><tr><th>Language</th><th>Code</th><th>Detect from voice</th><th>Speech to text</th>
      <th>Translation</th><th>Speech output</th><th>Note</th></tr></thead><tbody>
    ${langs.map((l) => `<tr><td>${esc(l.name)}</td><td><code>${esc(l.code)}</code></td>
      <td>${yes(l.lid, "MMS-LID")}</td>
      <td>${yes(l.asr, l.asr === "mms" ? "MMS" : "Whisper")}</td>
      <td>${l.nllb ? yes(true, l.nllb) : `<span class="no">${icon("info")} read as English</span>`}</td>
      <td>${l.tts ? yes(true, "MMS-TTS") : l.browser_voice ? `<span class="muted">browser voice</span>` : yes(false)}</td>
      <td class="muted">${esc(l.note)}</td></tr>`).join("")}
    </tbody></table>`;
}

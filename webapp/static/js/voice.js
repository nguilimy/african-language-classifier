// Voice input for a text box: record from the microphone (or pick an audio file), have the server write it out
// with Whisper (/api/transcribe), put the text in the box and run the form, so speech is classified exactly
// like typed text. The browser converts the audio to 16 kHz mono WAV itself, so the server needs no audio tools.
import { esc, icon, toast } from "./ui.js";

const RATE = 16000;
const MAX_SECONDS = 60;

// opts.language(): the page's language choice ("auto" or a code) - a hint for Whisper.
export function voiceInput(textarea, { language = () => "auto" } = {}) {
  const form = textarea.closest("form");
  const bar = document.createElement("div");
  bar.className = "voice";
  bar.innerHTML = `
    <button type="button" class="btn secondary voice-rec">${icon("mic")}<span>Speak</span></button>
    <label class="btn secondary voice-file">${icon("upload")}<span>Audio file</span><input type="file" accept="audio/*" hidden></label>
    <span class="voice-level" hidden><i></i></span>
    <span class="voice-status">Speak in any language: it is written out here, then classified.</span>`;
  (textarea.closest("label") || textarea).after(bar);

  const rec = bar.querySelector(".voice-rec");
  const status = bar.querySelector(".voice-status");
  const level = bar.querySelector(".voice-level");
  const say = (html) => { status.innerHTML = html; };
  if (!navigator.mediaDevices?.getUserMedia) {
    rec.disabled = true;
    rec.title = "The microphone needs a secure (https) page";
  }

  let session = null;   // the recording in progress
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
      node.connect(ctx.destination);   // needed for the browser to run the node; it outputs silence
      const t0 = Date.now();
      const timer = setInterval(() => {
        const s = Math.floor((Date.now() - t0) / 1000);
        rec.querySelector("span").textContent = `Stop · ${Math.floor(s / 60)}:${String(s % 60).padStart(2, "0")}`;
        if (s >= MAX_SECONDS) stop();
      }, 250);
      session = { stream, ctx, source, node, chunks, timer };
      rec.classList.add("recording");
      rec.querySelector("span").textContent = "Stop · 0:00";
      level.hidden = false;
      say("Listening… click <b>Stop</b> when you have finished.");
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
    rec.querySelector("span").textContent = "Speak";
    level.hidden = true;
    const all = new Float32Array(s.chunks.reduce((n, c) => n + c.length, 0));
    let at = 0;
    for (const c of s.chunks) { all.set(c, at); at += c.length; }
    await send(await to16k(all, rate));
  }

  bar.querySelector(".voice-file input").onchange = async (e) => {
    const file = e.target.files[0];
    e.target.value = "";
    if (!file) return;
    say(`<span class="spinner"></span> Reading ${esc(file.name)}…`);
    try {
      const decoded = await new AudioContext().decodeAudioData(await file.arrayBuffer());
      let mono = decoded.getChannelData(0);
      if (decoded.numberOfChannels > 1) {
        mono = new Float32Array(mono);
        for (let c = 1; c < decoded.numberOfChannels; c++) decoded.getChannelData(c).forEach((v, i) => { mono[i] += v; });
        mono = mono.map((v) => v / decoded.numberOfChannels);
      }
      let samples = await to16k(mono, decoded.sampleRate);
      if (samples.length > MAX_SECONDS * RATE) {
        samples = samples.slice(0, MAX_SECONDS * RATE);
        toast(`Only the first ${MAX_SECONDS} seconds are used.`);
      }
      await send(samples);
    } catch {
      say("This file could not be read as audio. Try an MP3, WAV, M4A or OGG file.");
    }
  };

  async function send(samples) {
    if (samples.length < RATE * 0.3) return say("That was too short: speak for at least a second.");
    rec.disabled = true;
    say(`<span class="spinner"></span> Writing out ${(samples.length / RATE).toFixed(1)} s of speech…`);
    try {
      const res = await fetch(`/api/transcribe?language=${encodeURIComponent(language())}`, {
        method: "POST", headers: { "Content-Type": "audio/wav" }, body: wav(samples),
      });
      const r = await res.json();
      if (!res.ok) throw new Error(r.detail || "Speech recognition failed.");
      textarea.value = r.text;
      textarea.dispatchEvent(new Event("input"));   // the page keeps the text when switching tabs
      say(`${icon("check")} Heard ${r.seconds} s${r.language ? ` of <b>${esc(r.language.name)}</b>` : ""}: written out above and classified.`);
      form?.requestSubmit();
    } catch (e) {
      say(esc(e.message));
    } finally {
      rec.disabled = !navigator.mediaDevices?.getUserMedia;
    }
  }
}

// Resample to 16 kHz with the browser's own (good quality) resampler.
export async function to16k(samples, rate) {
  if (rate === RATE) return samples;
  const ctx = new OfflineAudioContext(1, Math.ceil(samples.length * RATE / rate), RATE);
  const buffer = ctx.createBuffer(1, samples.length, rate);
  buffer.copyToChannel(samples, 0);
  const node = ctx.createBufferSource();
  node.buffer = buffer;
  node.connect(ctx.destination);
  node.start();
  return (await ctx.startRendering()).getChannelData(0);
}

// 16-bit PCM WAV.
export function wav(samples) {
  const view = new DataView(new ArrayBuffer(44 + samples.length * 2));
  const text = (at, s) => [...s].forEach((c, i) => view.setUint8(at + i, c.charCodeAt(0)));
  text(0, "RIFF"); view.setUint32(4, 36 + samples.length * 2, true); text(8, "WAVE");
  text(12, "fmt "); view.setUint32(16, 16, true); view.setUint16(20, 1, true); view.setUint16(22, 1, true);
  view.setUint32(24, RATE, true); view.setUint32(28, RATE * 2, true); view.setUint16(32, 2, true); view.setUint16(34, 16, true);
  text(36, "data"); view.setUint32(40, samples.length * 2, true);
  samples.forEach((v, i) => view.setInt16(44 + i * 2, Math.max(-1, Math.min(1, v)) * 0x7fff, true));
  return new Blob([view], { type: "audio/wav" });
}

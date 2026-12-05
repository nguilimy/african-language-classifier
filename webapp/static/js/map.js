// Interactive country map: search a language, see every country where it is official or widely spoken,
// and click a country to see its languages with the research results for each.
//
//   countryMap(element, countries, { query })
//
// `countries` comes from /api/overview: [{name, island, best, n_with_data,
//   languages: [{code, name, role, datasets, runs, results: [{dataset, macro_f1, model, source}], best}]}]
import { esc, icon } from "./ui.js";

let regionPromise = null;
const SUGGESTIONS = ["Arabic", "French", "English", "Swahili", "Portuguese", "Hausa", "Amharic", "Zulu"];

export async function countryMap(el, countries, { query = "", pick = null } = {}) {
  regionPromise ||= fetch("/static/data/region.json").then((r) => r.json());
  const shapes = await regionPromise;
  const byName = Object.fromEntries(countries.map((c) => [c.name, c]));
  const state = { query, pick };
  const withResults = countries.filter((c) => c.best != null).length;

  el.innerHTML = `
    <div class="cmap">
      <div class="cmap-top">
        <div class="cmap-search">
          ${icon("search")}
          <input type="search" placeholder="Search a language, e.g. Arabic, French, Swahili…" value="${esc(query)}" aria-label="Search a language">
          <kbd>/</kbd>
        </div>
        <div class="cmap-count">
          <div><b data-n="countries">0</b><span>Countries</span></div>
          <div><b data-n="second">0</b><span data-n-label>With results</span></div>
        </div>
      </div>
      <div class="chips cmap-suggest">${SUGGESTIONS.map((s) => `<button class="chip" data-q="${s}">${s}</button>`).join("")}</div>
      <div class="cmap-summary" aria-live="polite"></div>
      <div class="cmap-body">
        <div class="map-wrap cmap-svg">
          ${drawSvg(shapes, byName)}
          <div class="map-hint">Scroll or pinch to zoom · drag to move</div>
          <div class="map-ctrl">
            <button type="button" data-zoom="in" aria-label="Zoom in">+</button>
            <button type="button" data-zoom="out" aria-label="Zoom out">−</button>
            <button type="button" data-zoom="reset" aria-label="Show the whole map">${icon("globe")}</button>
          </div>
          <div class="map-badge"></div>
        </div>
        <div class="cmap-card card"></div>
      </div>
      <div class="legend">
        <span>Best zero-shot score <i class="scale"></i> higher</span>
        <span><i class="sw" style="background:var(--surface-3)"></i>Languages known, no experiment yet</span>
        <span><i class="sw" style="background:var(--s2)"></i>Matches your search</span>
      </div>
    </div>`;

  const input = el.querySelector("input");
  const svg = el.querySelector(".cmap-svg svg");
  const summary = el.querySelector(".cmap-summary");
  const card = el.querySelector(".cmap-card");
  const badge = el.querySelector(".map-badge");
  const zoom = panZoom(svg);

  // Countries whose languages match the search (name or code, case-insensitive).
  // "Arabic" matches Modern Standard Arabic, Chadian Arabic, Moroccan Arabic, ...
  const matching = (q) => {
    q = q.trim().toLowerCase();
    if (!q) return new Map();
    const out = new Map();
    countries.forEach((c) => {
      const hits = c.languages.filter((l) => l.name.toLowerCase().includes(q) || l.code === q ||
        (l.family || "").toLowerCase().includes(q));
      if (hits.length) out.set(c.name, hits);
    });
    return out;
  };

  // The two counters above the map count up to their new value.
  const setCount = (key, value, label) => {
    const b = el.querySelector(`[data-n="${key}"]`);
    if (label) el.querySelector("[data-n-label]").textContent = label;
    if (b.textContent === String(value)) return;
    const from = Number(b.textContent) || 0, start = performance.now();
    const step = (now) => {
      const t = Math.min(1, (now - start) / 500);
      b.textContent = Math.round(from + (value - from) * (1 - Math.pow(1 - t, 3)));
      if (t < 1) requestAnimationFrame(step);
    };
    requestAnimationFrame(step);
    b.classList.remove("bump"); void b.offsetWidth; b.classList.add("bump");
  };

  const update = () => {
    const hits = matching(state.query);
    const searching = state.query.trim() !== "";
    svg.classList.toggle("searching", searching);
    let i = 0;
    svg.querySelectorAll("[data-country]").forEach((p) => {
      const m = hits.has(p.dataset.country);
      p.classList.toggle("match", m);
      if (m) p.style.setProperty("--md", `${Math.min(i++, 30) * 14}ms`);
    });
    el.querySelectorAll(".cmap-suggest [data-q]").forEach((b) =>
      b.classList.toggle("on", b.dataset.q.toLowerCase() === state.query.trim().toLowerCase()));

    if (!searching) {
      setCount("countries", countries.length); setCount("second", withResults, "With results");
      summary.innerHTML = `<span class="muted">${countries.length} countries · ${withResults}
        with research results. Hover a country for a summary, click it for details.</span>`;
    } else if (!hits.size) {
      setCount("countries", 0); setCount("second", 0, "Languages");
      summary.innerHTML = `<span class="muted">No country lists a language matching “${esc(state.query)}”.</span>`;
    } else {
      const names = [...new Set([...hits.values()].flat().map((l) => l.name))];
      setCount("countries", hits.size); setCount("second", names.length, names.length > 1 ? "Languages" : "Language");
      summary.innerHTML = `<div><b>${esc(names.join(", "))}</b> — official, national or widely spoken in <b>${hits.size}</b>
        ${hits.size > 1 ? "countries" : "country"}:
        <div class="chips" style="margin-top:8px">${[...hits.keys()].sort().map((n, k) =>
          `<button class="chip ${n === state.pick ? "primary" : ""}" style="--i:${k}" data-pick="${esc(n)}">${esc(n)}</button>`).join("")}</div></div>`;
      if (!state.pick || !hits.has(state.pick)) state.pick = [...hits.keys()].sort()[0];
    }
    showCard(hits);
  };

  let shown = null;
  const showCard = (hits) => {
    let picked = null;
    svg.querySelectorAll("[data-country]").forEach((p) => {
      const on = p.dataset.country === state.pick;
      p.classList.toggle("picked", on);
      if (on) picked = p;
    });
    // Bring the picked country to the front (so its outline is not hidden) and add a pulsing ring.
    svg.querySelector(".pulse")?.remove();
    if (picked) {
      picked.parentNode.appendChild(picked);
      const ring = picked.cloneNode(false);
      ring.removeAttribute("data-country"); ring.removeAttribute("data-tip"); ring.removeAttribute("style");
      ring.setAttribute("class", "pulse");
      picked.parentNode.appendChild(ring);
    }
    summary.querySelectorAll("[data-pick]").forEach((b) => b.classList.toggle("primary", b.dataset.pick === state.pick));
    const c = byName[state.pick];
    card.innerHTML = c ? countryCard(c, hits.get(c.name) || []) : `
      <div class="empty-card">${icon("globe")}<h3>Pick a country</h3>
        <p class="muted">Search a language or click a country to see its official and widely spoken languages
        and the research results for each.</p></div>`;
    if (shown !== state.pick) { card.classList.remove("swap"); void card.offsetWidth; card.classList.add("swap"); }
    shown = state.pick;
    // Score bars grow from zero.
    card.querySelectorAll(".bar-fill").forEach((f) => { const w = f.style.width; f.style.width = "0"; requestAnimationFrame(() => requestAnimationFrame(() => { f.style.width = w; })); });
    if (innerWidth <= 960 && c && el.dataset.ready) card.scrollIntoView({ behavior: "smooth", block: "nearest" });
  };

  let timer;
  input.oninput = () => { clearTimeout(timer); timer = setTimeout(() => { state.query = input.value; update(); }, 150); };
  el.querySelector(".cmap-suggest").onclick = (e) => {
    const b = e.target.closest("[data-q]");
    if (!b) return;
    // Clicking the active suggestion again clears the search.
    const same = state.query.trim().toLowerCase() === b.dataset.q.toLowerCase();
    input.value = state.query = same ? "" : b.dataset.q;
    state.pick = same ? state.pick : null;
    zoom.reset(); update();
  };
  summary.onclick = (e) => {
    const b = e.target.closest("[data-pick]");
    if (!b) return;
    state.pick = b.dataset.pick;
    showCard(matching(state.query));
    const p = svg.querySelector(`[data-country="${CSS.escape(state.pick)}"]`);
    if (p) zoom.flyTo(p);
  };
  svg.addEventListener("click", (e) => {
    if (zoom.dragged()) return;                       // the pointer was dragging the map, not clicking
    const p = e.target.closest("[data-country]");
    if (p) { state.pick = p.dataset.country; showCard(matching(state.query)); }
  });
  svg.addEventListener("mouseover", (e) => {
    const p = e.target.closest("[data-country]");
    const c = p && byName[p.dataset.country];
    badge.innerHTML = c ? `<b>${esc(c.name)}</b> · ${c.languages.length} language${c.languages.length > 1 ? "s" : ""}
      · ${c.best != null ? `best <b>${c.best.toFixed(1)}</b>` : "no experiment yet"}` : "";
  });
  svg.addEventListener("mouseleave", () => { badge.innerHTML = ""; });
  el.querySelector(".map-ctrl").onclick = (e) => {
    const b = e.target.closest("[data-zoom]");
    if (b) ({ in: () => zoom.by(1.5), out: () => zoom.by(1 / 1.5), reset: () => zoom.reset() })[b.dataset.zoom]();
  };
  // Press "/" anywhere to jump to the language search.
  const onKey = (e) => {
    if (!document.body.contains(el)) return removeEventListener("keydown", onKey);
    if (e.key === "/" && !/INPUT|TEXTAREA|SELECT/.test(document.activeElement?.tagName)) { e.preventDefault(); input.focus(); }
  };
  addEventListener("keydown", onKey);
  update();
  el.dataset.ready = "1";
}

// --------------------------------------------------------------------------- where a detected language is spoken
// languages: [{ name, code, geo }] - one per detected language; geo comes from geography.language_geo():
//   { name, family, n_africa, countries: [{ name, role, africa, home, varieties, share }] }
export async function spokenMap(el, countries, languages) {
  regionPromise ||= fetch("/static/data/region.json").then((r) => r.json());
  const shapes = await regionPromise;
  const byName = Object.fromEntries(countries.map((c) => [c.name, c]));
  let current = 0, picked = null;

  el.innerHTML = `
    <div class="card spoken">
      <div class="section-title"><h2>${icon("globe")} Where it is spoken</h2>
        <p>Every country where the detected language is official, national or widely spoken</p></div>
      ${languages.length > 1 ? `<div class="segmented spoken-tabs">${languages.map((l, i) =>
        `<button type="button" data-i="${i}" data-code="${esc(l.code)}" class="${i ? "" : "active"}">${esc(l.name)}</button>`).join("")}</div>` : ""}
      <div class="spoken-body">
        <div class="map-wrap cmap-svg">
          ${drawSvg(shapes, byName)}
          <div class="map-ctrl">
            <button type="button" data-zoom="in" aria-label="Zoom in">+</button>
            <button type="button" data-zoom="out" aria-label="Zoom out">−</button>
            <button type="button" data-zoom="fit" aria-label="Fit the language's countries">${icon("target")}</button>
            <button type="button" data-zoom="reset" aria-label="Show the whole map">${icon("globe")}</button>
          </div>
        </div>
        <div class="spoken-side"></div>
      </div>
      <div class="legend">
        <span><i class="sw" style="background:var(--s2)"></i>Official</span>
        <span><i class="sw" style="background:color-mix(in srgb, var(--s2) 62%, var(--surface))"></i>National</span>
        <span><i class="sw" style="background:color-mix(in srgb, var(--s2) 30%, var(--surface))"></i>Widely spoken</span>
        <span class="home-legend"><i class="sw home-sw"></i>Home of the detected variety</span>
        <span class="muted">Sources: Unicode CLDR, national language laws, project data</span>
      </div>
    </div>`;

  const svg = el.querySelector(".cmap-svg svg");
  svg.classList.add("spoken-svg");
  const side = el.querySelector(".spoken-side");
  const zoom = panZoom(svg);
  const shapeOf = (n) => svg.querySelector(`[data-country="${CSS.escape(n)}"]`);

  const ROLE_CLASS = { official: "off", national: "nat", "widely spoken": "wide" };
  const draw = () => {
    const l = languages[current], g = l.geo;
    const byCountry = Object.fromEntries(g.countries.map((c) => [c.name, c]));
    const family = g.family && g.countries.some((c) => !c.home);   // a variety shown with its whole family
    let i = 0;
    svg.querySelectorAll("[data-country]").forEach((p) => {
      const c = byCountry[p.dataset.country];
      Object.values(ROLE_CLASS).forEach((k) => p.classList.toggle(k, c ? ROLE_CLASS[c.role] === k : false));
      p.classList.toggle("home", !!(c && family && c.home));
      if (c) p.style.setProperty("--md", `${Math.min(i++, 24) * 35}ms`);
    });
    el.querySelector(".home-legend").hidden = !family;
    const africa = g.countries.filter((c) => c.africa), outside = g.countries.filter((c) => !c.africa);
    const count = (role) => africa.filter((c) => c.role === role).length;
    const chip = (c, k) => `<button class="chip ${c.home && family ? "home" : ""}" style="--i:${k}" data-pick="${esc(c.name)}"
      data-tip="${esc(c.name)}: ${c.role}${c.share ? ` · about ${c.share}% of people` : ""}<br>${esc(c.varieties.join(", "))}">${esc(c.name)}</button>`;
    const group = (role, title) => {
      const list = africa.filter((c) => c.role === role);
      return list.length ? `<h3>${title} <span>${list.length}</span></h3><div class="chips">${list.map(chip).join("")}</div>` : "";
    };
    side.innerHTML = `
      <div class="spoken-hero">
        <div class="spoken-count" data-count="${africa.length}">0</div>
        <div><b>${esc(l.name)}</b><div class="muted">African ${africa.length === 1 ? "country" : "countries"} ·
          ${[["official", count("official")], ["national", count("national")], ["widely spoken", count("widely spoken")]]
            .filter(([, n]) => n).map(([r, n]) => `${r} in ${n}`).join(" · ")}</div></div>
      </div>
      ${family ? `<p class="spoken-family">${icon("info")} ${esc(l.name)} is a variety of <b>${esc(g.family)}</b>: the map shows every
        country where ${esc(g.family)} is spoken; outlined = where ${esc(l.name)} itself is spoken
        (${esc(g.countries.filter((c) => c.home).map((c) => c.name).join(", "))}).</p>` : ""}
      ${!g.countries.length ? `<p class="muted">This language is not linked to a country on the map yet.</p>` : ""}
      ${group("official", "Official language")}
      ${group("national", "National language")}
      ${group("widely spoken", "Widely spoken")}
      ${outside.length ? `<h3>Also outside Africa <span>${outside.length}</span></h3><div class="chips small">${outside.map(chip).join("")}</div>` : ""}
      <div class="spoken-info"></div>
      <a class="btn secondary" style="margin-top:14px" href="#/languages?q=${encodeURIComponent(g.family || l.name)}">${icon("arrow")} Explore ${esc(g.family || l.name)} on the full map</a>`;
    countUp(side.querySelector(".spoken-count"));
    picked = null; info();
    const mine = (africa.length ? africa : g.countries).map((c) => shapeOf(c.name)).filter(Boolean);
    requestAnimationFrame(() => mine.length ? zoom.fit(mine) : zoom.reset());
  };

  // A short summary of the picked country: its languages and its best research result.
  const info = () => {
    svg.querySelectorAll("[data-country]").forEach((p) => p.classList.toggle("picked", p.dataset.country === picked));
    side.querySelectorAll("[data-pick]").forEach((b) => b.classList.toggle("primary", b.dataset.pick === picked));
    const c = byName[picked], box = side.querySelector(".spoken-info");
    box.innerHTML = c ? `<div class="spoken-country"><b>${esc(c.name)}</b>
      ${c.best != null ? `<span class="chip primary">best zero-shot ${c.best.toFixed(1)}</span>` : ""}
      <div class="muted" style="font-size:.86rem;margin-top:4px">${c.languages.map((x) => `${esc(x.name)}${x.role === "official" ? " (official)" : ""}`).join(", ")}</div></div>` : "";
  };

  el.querySelector(".spoken-tabs")?.addEventListener("click", (e) => {
    const b = e.target.closest("[data-i]");
    if (!b) return;
    el.querySelectorAll(".spoken-tabs button").forEach((x) => x.classList.toggle("active", x === b));
    current = +b.dataset.i; draw();
  });
  side.addEventListener("click", (e) => {
    const b = e.target.closest("[data-pick]");
    if (!b) return;
    picked = b.dataset.pick; info();
    const sh = shapeOf(picked);
    if (sh) zoom.flyTo(sh);
  });
  svg.addEventListener("click", (e) => {
    if (zoom.dragged()) return;
    const p = e.target.closest("[data-country]");
    if (p) { picked = p.dataset.country; info(); }
  });
  el.querySelector(".map-ctrl").onclick = (e) => {
    const b = e.target.closest("[data-zoom]");
    if (!b) return;
    const g = languages[current].geo, africa = g.countries.filter((c) => c.africa);
    const mine = (africa.length ? africa : g.countries).map((c) => shapeOf(c.name)).filter(Boolean);
    ({ in: () => zoom.by(1.5), out: () => zoom.by(1 / 1.5), reset: () => zoom.reset(), fit: () => zoom.fit(mine) })[b.dataset.zoom]();
  };
  draw();
}

function countUp(b) {
  const target = Number(b.dataset.count), start = performance.now();
  const step = (now) => {
    const t = Math.min(1, (now - start) / 700);
    b.textContent = Math.round(target * (1 - Math.pow(1 - t, 3)));
    if (t < 1) requestAnimationFrame(step);
  };
  requestAnimationFrame(step);
}

// --------------------------------------------------------------------------- zoom and pan (viewBox based)
function panZoom(svg) {
  const [, , W, H] = svg.getAttribute("viewBox").split(" ").map(Number);
  let vb = { x: 0, y: 0, w: W, h: H }, anim = 0, moved = false, drag = null;
  const pointers = new Map();
  const apply = () => svg.setAttribute("viewBox", `${vb.x.toFixed(1)} ${vb.y.toFixed(1)} ${vb.w.toFixed(1)} ${vb.h.toFixed(1)}`);
  const clamp = (v) => {
    const w = Math.min(W, Math.max(W / 8, v.w)), h = w * H / W;
    return { w, h, x: Math.min(W - w, Math.max(0, v.x)), y: Math.min(H - h, Math.max(0, v.y)) };
  };
  const tween = (to, ms = 550) => {
    cancelAnimationFrame(anim);
    const from = { ...vb }, start = performance.now();
    to = clamp(to);
    const step = (now) => {
      const t = Math.min(1, (now - start) / ms), e = 1 - Math.pow(1 - t, 3);
      vb = { x: from.x + (to.x - from.x) * e, y: from.y + (to.y - from.y) * e, w: from.w + (to.w - from.w) * e, h: from.h + (to.h - from.h) * e };
      apply();
      if (t < 1) anim = requestAnimationFrame(step);
    };
    anim = requestAnimationFrame(step);
  };
  const toSvg = (cx, cy) => {
    const r = svg.getBoundingClientRect();
    return { x: vb.x + (cx - r.left) / r.width * vb.w, y: vb.y + (cy - r.top) / r.height * vb.h, r };
  };
  const zoomAt = (factor, cx, cy, animate = false) => {
    const p = toSvg(cx, cy), w = vb.w / factor, h = vb.h / factor;
    const fx = (p.x - vb.x) / vb.w, fy = (p.y - vb.y) / vb.h;
    const to = { x: p.x - fx * w, y: p.y - fy * h, w, h };
    if (animate) tween(to, 300); else { vb = clamp(to); apply(); }
  };

  svg.addEventListener("wheel", (e) => {
    e.preventDefault();
    zoomAt(e.deltaY < 0 ? 1.18 : 1 / 1.18, e.clientX, e.clientY);
  }, { passive: false });
  svg.addEventListener("pointerdown", (e) => {
    pointers.set(e.pointerId, { x: e.clientX, y: e.clientY });
    moved = false;
    drag = { x: e.clientX, y: e.clientY, vb: { ...vb }, dist: null };
  });
  svg.addEventListener("pointermove", (e) => {
    if (!pointers.has(e.pointerId) || !drag) return;
    pointers.set(e.pointerId, { x: e.clientX, y: e.clientY });
    const r = svg.getBoundingClientRect();
    if (pointers.size === 2) {                       // two fingers: pinch to zoom, move together to pan
      const [a, b] = [...pointers.values()];
      const d = Math.hypot(a.x - b.x, a.y - b.y), mx = (a.x + b.x) / 2, my = (a.y + b.y) / 2;
      if (drag.dist) {
        zoomAt(d / drag.dist, mx, my);
        vb = clamp({ ...vb, x: vb.x - (mx - drag.mx) / r.width * vb.w, y: vb.y - (my - drag.my) / r.height * vb.h });
        apply();
      }
      Object.assign(drag, { dist: d, mx, my }); moved = true; return;
    }
    const dx = e.clientX - drag.x, dy = e.clientY - drag.y;
    if (!moved && Math.hypot(dx, dy) < 5) return;
    if (!moved && e.pointerType === "touch" && Math.abs(dy) > Math.abs(dx)) return;   // an up/down swipe scrolls the page
    if (!moved) svg.setPointerCapture(e.pointerId);
    moved = true; svg.classList.add("dragging");
    vb = clamp({ ...drag.vb, x: drag.vb.x - dx / r.width * vb.w, y: drag.vb.y - dy / r.height * vb.h });
    apply();
  });
  const end = (e) => {
    pointers.delete(e.pointerId);
    if (!pointers.size) { drag = null; svg.classList.remove("dragging"); return; }
    // one finger lifted after a pinch: carry on panning from where the other finger is, without a jump
    const [rest] = pointers.values();
    drag = { x: rest.x, y: rest.y, vb: { ...vb }, dist: null };
  };
  svg.addEventListener("pointerup", end);
  svg.addEventListener("pointercancel", end);
  svg.addEventListener("dblclick", (e) => zoomAt(1.8, e.clientX, e.clientY, true));

  return {
    dragged: () => { const m = moved; moved = false; return m; },
    reset: () => tween({ x: 0, y: 0, w: W, h: H }),
    by: (f) => { const r = svg.getBoundingClientRect(); zoomAt(f, r.left + r.width / 2, r.top + r.height / 2, true); },
    fit: (shapes, ms = 900) => {
      if (!shapes.length) return;
      const bs = shapes.map((sh) => sh.getBBox());
      const x0 = Math.min(...bs.map((b) => b.x)), y0 = Math.min(...bs.map((b) => b.y));
      const x1 = Math.max(...bs.map((b) => b.x + b.width)), y1 = Math.max(...bs.map((b) => b.y + b.height));
      const w = Math.max((x1 - x0) * 1.35, (y1 - y0) * 1.35 * W / H, W / 3.2), h = w * H / W;
      tween({ x: (x0 + x1) / 2 - w / 2, y: (y0 + y1) / 2 - h / 2, w, h }, ms);
    },
    flyTo: (shape) => {
      const b = shape.getBBox();
      const w = Math.max(b.width * 2.6, b.height * 2.6 * W / H, W / 4.5), h = w * H / W;
      tween({ x: b.x + b.width / 2 - w / 2, y: b.y + b.height / 2 - h / 2, w, h }, 800);
    },
  };
}

// --------------------------------------------------------------------------- drawing
function drawSvg(shapes, byName) {
  const [lon0, lon1, lat0, lat1] = [-26, 62, -37, 40];
  const W = 760, H = Math.round(W * (lat1 - lat0) / (lon1 - lon0) * 1.08);
  const X = (lon) => ((lon - lon0) / (lon1 - lon0)) * W;
  const Y = (lat) => ((lat1 - lat) / (lat1 - lat0)) * H;
  const ring = (r) => "M" + r.map(([x, y]) => `${X(x).toFixed(1)},${Y(y).toFixed(1)}`).join("L") + "Z";

  let svg = `<svg viewBox="0 0 ${W} ${H}" role="img" aria-label="Map of Africa and the Middle East by language">`;
  // Latitude / longitude lines every 10 degrees, for a sense of place.
  let grid = "";
  for (let lon = -20; lon <= 60; lon += 10) grid += `M${X(lon).toFixed(1)},0V${H}`;
  for (let lat = -30; lat <= 40; lat += 10) grid += `M0,${Y(lat).toFixed(1)}H${W}`;
  svg += `<path class="graticule" d="${grid}"/>`;
  shapes.forEach((s) => {
    const c = byName[s.name];
    const d = s.polys.map((p) => p.map(ring).join("")).join("");
    if (!c) { svg += `<path class="land bg" d="${d}"/>`; return; }
    svg += `<path class="land country" d="${d}" data-country="${esc(c.name)}" style="${fill(c)}" data-tip="${tipFor(c)}"/>`;
  });
  // Small island countries have no outline at this scale: draw them as markers.
  Object.values(byName).filter((c) => c.island).forEach((c) => {
    const [lat, lon] = c.island;
    svg += `<circle class="land country island" r="6" cx="${X(lon).toFixed(1)}" cy="${Y(lat).toFixed(1)}"
      data-country="${esc(c.name)}" style="${fill(c)}" data-tip="${tipFor(c)}"/>`;
  });
  return svg + "</svg>";
}

// Sequential blue: one hue, light (low score) to dark (high score). Grey when nothing was tested yet.
function fill(c) {
  if (c.best == null) return "--f:var(--surface-3)";
  const t = Math.max(0, Math.min(1, (c.best - 30) / 60));   // 30 → lightest, 90 → darkest
  return `--f:color-mix(in srgb, var(--s1) ${Math.round(22 + t * 78)}%, var(--surface))`;
}

function tipFor(c) {
  const langs = c.languages.map((l) => esc(l.name)).join(", ");
  return `<b>${esc(c.name)}</b><br>${langs}<br>` +
    (c.best != null ? `best zero-shot macro-F1 <b>${c.best.toFixed(1)}</b>` : "no experiment yet");
}

// --------------------------------------------------------------------------- the country card
function countryCard(c, hits) {
  const hitCodes = new Set(hits.map((l) => l.code));
  const groups = [["official", "Official languages"], ["national", "National languages"], ["widely spoken", "Also widely spoken"]];
  return `
    <div class="section-title"><h2>${esc(c.name)}</h2>
      ${c.best != null ? `<span class="chip primary" data-tip="Best zero-shot macro-F1 for any of its languages">best ${c.best.toFixed(1)}</span>` : ""}</div>
    <p class="muted" style="margin-top:0">${c.languages.length} language${c.languages.length > 1 ? "s" : ""} ·
      ${c.n_with_data} with labelled data in the project</p>
    ${groups.map(([role, title]) => {
      const ls = c.languages.filter((l) => l.role === role);
      return ls.length ? `<h3>${title}</h3>${ls.map((l) => languageRow(l, hitCodes.has(l.code))).join("")}` : "";
    }).join("")}`;
}

function languageRow(l, hit) {
  const research = l.results.length
    ? l.results.map((r) => `
        <div class="cmap-res" data-tip="${esc(r.model)} trained on ${esc(r.source)} · accuracy ${r.accuracy.toFixed(1)}">
          <span>${esc(r.dataset)}</span>
          <div class="bar-track"><div class="bar-fill" style="width:${r.macro_f1}%"></div></div>
          <b>${r.macro_f1.toFixed(1)}</b>
        </div>`).join("")
    : `<p class="muted cmap-note">${["eng", "fra"].includes(l.code)
        ? "High-resource source language: adapters are trained on it, then transferred to the others."
        : l.datasets.length
        ? `In ${esc(l.datasets.join(", "))} — no zero-shot run yet.`
        : "No labelled dataset yet — it can still be classified by meaning (translated to English first)."}</p>`;
  return `
    <div class="cmap-lang ${hit ? "hit" : ""}">
      <div class="cmap-lang-head"><b>${esc(l.name)}</b> <span class="muted">${esc(l.code)}</span>
        ${l.datasets.map((d) => `<span class="chip">${esc(d)}</span>`).join("")}</div>
      ${research}
    </div>`;
}

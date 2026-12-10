// Small building blocks shared by every page: icons, page headers, stat tiles, bars, charts, map, toasts.
// Pages build HTML with template strings; esc() makes any text from the server safe to insert.

export const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) =>
  ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));

export const pct = (p, digits = 0) => `${(p * 100).toFixed(digits)}%`;

// --------------------------------------------------------------------------- icons (inline SVG, no downloads)
const PATHS = {
  home: "M3 11l9-8 9 8M5 10v10h14V10",
  tag: "M20.6 13.4l-7.2 7.2a2 2 0 0 1-2.8 0L3 13V3h10l7.6 7.6a2 2 0 0 1 0 2.8zM7.5 7.5h.01",
  globe: "M12 3a9 9 0 1 0 0 18 9 9 0 0 0 0-18zM3 12h18M12 3a14 14 0 0 1 0 18M12 3a14 14 0 0 0 0 18",
  chart: "M3 3v18h18M8 17v-6M13 17V7M18 17v-4",
  database: "M12 3c4.4 0 8 1.3 8 3s-3.6 3-8 3-8-1.3-8-3 3.6-3 8-3zM4 6v12c0 1.7 3.6 3 8 3s8-1.3 8-3V6M4 12c0 1.7 3.6 3 8 3s8-1.3 8-3",
  rocket: "M5 15c-1.5 1.3-2 5-2 5s3.7-.5 5-2c.7-.8.7-2.1-.1-2.9a2.2 2.2 0 0 0-2.9-.1zM12 15l-3-3a22 22 0 0 1 2-4A13 13 0 0 1 22 2c0 2.7-.8 7.5-6 11a22 22 0 0 1-4 2zM9 12H4s.6-3 2-4c1.6-1.1 5 0 5 0M12 15v5s3-.6 4-2c1.1-1.6 0-5 0-5",
  sun: "M12 8a4 4 0 1 0 0 8 4 4 0 0 0 0-8zM12 2v2M12 20v2M4.9 4.9l1.4 1.4M17.7 17.7l1.4 1.4M2 12h2M20 12h2M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4",
  moon: "M21 12.8A9 9 0 1 1 11.2 3a7 7 0 0 0 9.8 9.8z",
  sparkles: "M12 3l1.9 5.1L19 10l-5.1 1.9L12 17l-1.9-5.1L5 10l5.1-1.9zM19 15l.9 2.1L22 18l-2.1.9L19 21l-.9-2.1L16 18l2.1-.9z",
  translate: "M4 5h7M7.5 3v2M5 9c1.5 3 4 5 6 6M10 5c-1 4-3.5 7-6 9M13 21l4-10 4 10M14.5 17.5h5",
  check: "M20 6L9 17l-5-5",
  x: "M18 6L6 18M6 6l12 12",
  arrow: "M5 12h14M13 6l6 6-6 6",
  upload: "M12 16V4M7 9l5-5 5 5M4 20h16",
  mic: "M12 3a3 3 0 0 0-3 3v6a3 3 0 0 0 6 0V6a3 3 0 0 0-3-3zM19 11a7 7 0 0 1-14 0M12 18v3",
  download: "M12 4v12M7 11l5 5 5-5M4 20h16",
  play: "M7 4v16l13-8z",
  stop: "M6 6h12v12H6z",
  info: "M12 3a9 9 0 1 0 0 18 9 9 0 0 0 0-18zM12 16v-4M12 8h.01",
  target: "M12 3a9 9 0 1 0 0 18 9 9 0 0 0 0-18zM12 7a5 5 0 1 0 0 10 5 5 0 0 0 0-10zM12 11a1 1 0 1 0 0 2 1 1 0 0 0 0-2z",
  flask: "M9 3h6M10 3v6l-5.5 9.5A2 2 0 0 0 6.2 21.5h11.6a2 2 0 0 0 1.7-3L14 9V3",
  search: "M11 4a7 7 0 1 0 0 14 7 7 0 0 0 0-14zM21 21l-4.3-4.3",
  layers: "M12 2L2 7l10 5 10-5zM2 17l10 5 10-5M2 12l10 5 10-5",
  message: "M21 15a2 2 0 0 1-2 2H7l-4 4V5a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2z",
  trophy: "M8 21h8M12 17v4M7 4h10v5a5 5 0 0 1-10 0zM17 5h3v2a3 3 0 0 1-3 3M7 5H4v2a3 3 0 0 0 3 3",
  heart: "M20.8 4.6a5.5 5.5 0 0 0-7.8 0L12 5.7l-1-1.1a5.5 5.5 0 0 0-7.8 7.8L12 21l8.8-8.6a5.5 5.5 0 0 0 0-7.8z",
  landmark: "M3 22h18M6 18v-7M10 18v-7M14 18v-7M18 18v-7M12 2l9 5H3z",
  briefcase: "M3 7h18v13H3zM8 7V4h8v3M3 13h18",
  cpu: "M6 6h12v12H6zM10 10h4v4h-4zM9 2v4M15 2v4M9 18v4M15 18v4M2 9h4M2 15h4M18 9h4M18 15h4",
  music: "M9 18V5l12-2v13M9 18a3 3 0 1 1-6 0 3 3 0 0 1 6 0zM21 16a3 3 0 1 1-6 0 3 3 0 0 1 6 0z",
  plane: "M2 16l20-7-20-7 4 7zM6 9h16",
  book: "M4 19.5A2.5 2.5 0 0 1 6.5 17H20V3H6.5A2.5 2.5 0 0 0 4 5.5zM4 19.5A2.5 2.5 0 0 0 6.5 22H20v-5",
  utensils: "M3 2v7c0 1.1.9 2 2 2h2a2 2 0 0 0 2-2V2M6 2v20M21 15V2a5 5 0 0 0-5 5v6c0 1.1.9 2 2 2h3zM21 15v7",
  leaf: "M11 20A7 7 0 0 1 4 13c0-6 5-9 16-10-1 11-4 16-10 16zM4 21c3-6 7-9 11-11",
  shield: "M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10z",
  users: "M16 21v-2a4 4 0 0 0-4-4H6a4 4 0 0 0-4 4v2M9 3a4 4 0 1 0 0 8 4 4 0 0 0 0-8zM22 21v-2a4 4 0 0 0-3-3.9M16 3.1a4 4 0 0 1 0 7.8",
  star: "M12 2l3 7 7 .6-5.3 4.6L18.2 22 12 18.3 5.8 22l1.5-7.8L2 9.6 9 9z",
  pause: "M7 4h3v16H7zM14 4h3v16h-3z",
  swap: "M7 4L3 8l4 4M3 8h14M17 20l4-4-4-4M21 16H7",
  volume: "M11 5L6 9H2v6h4l5 4zM15.5 8.5a5 5 0 0 1 0 7M19 5a10 10 0 0 1 0 14",
  copy: "M9 9h11v11H9zM5 15H4V4h11v1",
};
export const icon = (name) =>
  `<svg class="icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="${PATHS[name] || PATHS.tag}"/></svg>`;

// An icon for each kind of label, so predictions are recognisable at a glance.
const LABEL_ICONS = {
  sports: "trophy", sport: "trophy", health: "heart", politics: "landmark", business: "briefcase",
  economy: "briefcase", economy_business_and_finance: "briefcase", technology: "cpu", "science/technology": "cpu",
  entertainment: "music", arts_culture_entertainment_and_media: "music", religion: "star", religion_and_belief: "star",
  travel: "plane", tourism: "plane", geography: "globe", environment: "leaf", education: "book", history: "book",
  culture: "users", fashion: "sparkles", relationship: "heart", crime_law_and_justice: "shield",
  disaster_accident_and_emergency_incident: "shield", society: "users",
};
const GROUP_ICONS = { Banking: "briefcase", Travel: "plane", "Food & dining": "utensils", "Home & phone": "home" };
export const labelIcon = (info) => icon(LABEL_ICONS[info.label] || GROUP_ICONS[info.group] || "tag");

// --------------------------------------------------------------------------- page pieces
export function pageHead(iconName, title, text) {
  return `<div class="page-head"><h1><span class="badge-icon">${icon(iconName)}</span><span class="title-text">${esc(title)}</span></h1><p>${esc(text)}</p></div>`;
}

export function statTile(iconName, value, label) {
  return `<div class="card stat"><div class="card-icon">${icon(iconName)}</div>
    <div><div class="value" data-count="${value}">0</div><div class="label">${esc(label)}</div></div></div>`;
}

// Numbers count up from 0 when they appear.
export function animateCounts(root) {
  root.querySelectorAll("[data-count]").forEach((el) => {
    const target = Number(el.dataset.count);
    if (!Number.isFinite(target)) { el.textContent = el.dataset.count; return; }
    const start = performance.now();
    const step = (now) => {
      const t = Math.min(1, (now - start) / 900);
      el.textContent = Math.round(target * (1 - Math.pow(1 - t, 3))).toLocaleString();
      if (t < 1) requestAnimationFrame(step);
    };
    requestAnimationFrame(step);
  });
}

// Bars start at width 0 and grow to data-w once on screen (CSS animates the change).
export function growBars(root) {
  requestAnimationFrame(() => requestAnimationFrame(() =>
    root.querySelectorAll("[data-w]").forEach((el) => { el.style.width = el.dataset.w; })));
}

// A segmented control (row of toggle buttons). Calls onChange(value) on click.
export function segmented(container, options, value, onChange) {
  container.classList.add("segmented");
  container.innerHTML = options.map(([v, label]) =>
    `<button type="button" data-v="${esc(v)}" class="${v === value ? "active" : ""}">${label}</button>`).join("");
  container.onclick = (e) => {
    const b = e.target.closest("button");
    if (!b) return;
    container.querySelectorAll("button").forEach((x) => x.classList.toggle("active", x === b));
    onChange(b.dataset.v);
  };
}

export const options = (items, selected) => items.map(([v, label]) =>
  `<option value="${esc(v)}" ${v === selected ? "selected" : ""}>${esc(label)}</option>`).join("");

// --------------------------------------------------------------------------- horizontal bars (one value per row)
// items: [{name, sub, value (0..1), text, tip, color}]
export function barList(items) {
  return `<div class="bars">${items.map((it, i) => `
    <div class="bar-row ${i === 0 ? "top" : ""}" ${it.tip ? `data-tip="${esc(it.tip)}"` : ""}>
      <div class="name">${it.html || esc(it.name)}${it.sub ? `<small class="muted">${esc(it.sub)}</small>` : ""}</div>
      <div class="bar-track"><div class="bar-fill" data-w="${(it.value * 100).toFixed(1)}%" ${it.color ? `style="background:${it.color}"` : ""}></div></div>
      <div class="val">${esc(it.text)}</div>
    </div>`).join("")}</div>`;
}

// --------------------------------------------------------------------------- line chart (learning curves)
// series: [{name, color, points: [{x, y, lo, hi, tip}]}], refs: [{y, label}]; x on a log scale, y from 0 to 100.
export function lineChart({ series, refs = [], xLabel, yLabel }) {
  const W = 820, H = 360, m = { l: 48, r: 150, t: 16, b: 46 };
  const xs = [...new Set(series.flatMap((s) => s.points.map((p) => p.x)))].sort((a, b) => a - b);
  const lx = (x) => Math.log(x);
  const [x0, x1] = [lx(xs[0]), lx(xs[xs.length - 1])];
  const X = (x) => m.l + (x1 === x0 ? 0.5 : (lx(x) - x0) / (x1 - x0)) * (W - m.l - m.r);
  const Y = (y) => m.t + (1 - y / 100) * (H - m.t - m.b);

  let svg = `<svg viewBox="0 0 ${W} ${H}" role="img" aria-label="${esc(yLabel)} against ${esc(xLabel)}">`;
  for (let y = 0; y <= 100; y += 20) {
    svg += `<line class="gridline" x1="${m.l}" x2="${W - m.r}" y1="${Y(y)}" y2="${Y(y)}"/>
            <text class="axis-text" x="${m.l - 8}" y="${Y(y) + 4}" text-anchor="end">${y}</text>`;
  }
  xs.forEach((x) => { svg += `<text class="axis-text" x="${X(x)}" y="${H - m.b + 18}" text-anchor="middle">${x}</text>`; });
  svg += `<text class="axis-text" x="${(m.l + W - m.r) / 2}" y="${H - 6}" text-anchor="middle">${esc(xLabel)}</text>`;
  svg += `<text class="axis-text" transform="translate(12 ${(m.t + H - m.b) / 2}) rotate(-90)" text-anchor="middle">${esc(yLabel)}</text>`;
  refs.forEach((r) => {
    svg += `<line class="ref" x1="${m.l}" x2="${W - m.r}" y1="${Y(r.y)}" y2="${Y(r.y)}" data-tip="${esc(r.label)}: ${r.y.toFixed(1)}"/>`;
  });
  series.forEach((s) => {
    const pts = s.points;
    if (pts.some((p) => p.lo !== undefined)) {
      const top = pts.map((p) => `${X(p.x)},${Y(Math.min(100, p.hi))}`);
      const bottom = pts.slice().reverse().map((p) => `${X(p.x)},${Y(Math.max(0, p.lo))}`);
      svg += `<polygon class="band" fill="${s.color}" points="${top.concat(bottom).join(" ")}"/>`;
    }
    const d = pts.map((p, i) => `${i ? "L" : "M"}${X(p.x)},${Y(p.y)}`).join("");
    svg += `<path class="line" stroke="${s.color}" d="${d}" style="--len:2000"/>`;
    pts.forEach((p) => {
      svg += `<circle class="marker" cx="${X(p.x)}" cy="${Y(p.y)}" r="5" fill="${s.color}"/>
              <circle cx="${X(p.x)}" cy="${Y(p.y)}" r="14" fill="transparent" data-tip="${esc(p.tip)}"/>`;
    });
    const last = pts[pts.length - 1];
    if (series.length <= 4) {  // direct labels at the end of each line
      svg += `<text class="direct-label" x="${X(last.x) + 10}" y="${Y(last.y) + 4}">${esc(s.short || s.name)}</text>`;
    }
  });
  return svg + "</svg>";
}

// --------------------------------------------------------------------------- tooltips and toasts
// Any element with data-tip="..." shows a tooltip on hover.
const tip = document.getElementById("tooltip");
document.addEventListener("mouseover", (e) => {
  const el = e.target.closest?.("[data-tip]");
  if (!el) { tip.classList.remove("show"); return; }
  tip.innerHTML = el.dataset.tip;
  tip.classList.add("show");
});
document.addEventListener("mousemove", (e) => {
  const x = Math.min(e.clientX + 14, innerWidth - tip.offsetWidth - 10);
  tip.style.left = `${x}px`;
  tip.style.top = `${e.clientY + 16}px`;
});

export function toast(message, kind = "") {
  const t = document.createElement("div");
  t.className = `toast ${kind}`;
  t.textContent = message;
  document.getElementById("toasts").appendChild(t);
  setTimeout(() => t.remove(), 4500);
}

export const loading = (text = "Loading…") => `
  <div class="card loader"><div class="orb"></div><div>${esc(text)}</div>
    <div class="lines"><div class="skeleton"></div><div class="skeleton"></div></div></div>`;

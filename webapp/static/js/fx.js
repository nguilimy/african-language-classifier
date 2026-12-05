// Visual polish only - nothing here changes what the app does.
//   * cards fade/slide in as they scroll into view (staggered)
//   * a soft spotlight follows the pointer over cards
//   * buttons and chips ripple when pressed
//   * the top bar gains a border + reading-progress line once you scroll
//   * the navigation has a sliding highlight, and a menu button on small screens
const reduced = matchMedia("(prefers-reduced-motion: reduce)").matches;

// --------------------------------------------------------------------------- scroll reveal
const seen = new IntersectionObserver((entries) => {
  let i = 0;
  entries.forEach((e) => {
    if (!e.isIntersecting) return;
    e.target.style.setProperty("--d", `${Math.min(i++, 6) * 60}ms`);
    e.target.classList.add("in");
    seen.unobserve(e.target);
    // Remove the helper classes after the animation so hover transforms work normally.
    setTimeout(() => e.target.classList.remove("reveal", "in"), 1100);
  });
}, { rootMargin: "0px 0px -6% 0px" });

function reveal(root) {
  if (reduced) return;
  root.querySelectorAll(".card:not([data-rv]), .hero:not([data-rv])").forEach((el) => {
    el.dataset.rv = "1";
    el.classList.add("reveal");
    seen.observe(el);
  });
}

// Watch the page area: anything a page draws later (results, filters) is revealed too.
export function watch(main) {
  new MutationObserver(() => reveal(main)).observe(main, { childList: true, subtree: true });
}

// --------------------------------------------------------------------------- pointer spotlight + ripple
document.addEventListener("pointermove", (e) => {
  if (e.pointerType !== "mouse") return;            // touch screens have no hover: skip the work
  const card = e.target.closest?.(".card");
  if (!card) return;
  const r = card.getBoundingClientRect();
  card.style.setProperty("--mx", `${e.clientX - r.left}px`);
  card.style.setProperty("--my", `${e.clientY - r.top}px`);
}, { passive: true });

document.addEventListener("pointerdown", (e) => {
  const b = e.target.closest?.(".btn, .segmented button, button.chip, .map-ctrl button");
  if (!b || b.disabled || reduced) return;
  const r = b.getBoundingClientRect();
  const size = Math.max(r.width, r.height) * 2;
  const s = document.createElement("span");
  s.className = "ripple";
  Object.assign(s.style, { width: `${size}px`, height: `${size}px`, left: `${e.clientX - r.left - size / 2}px`, top: `${e.clientY - r.top - size / 2}px` });
  b.appendChild(s);
  setTimeout(() => s.remove(), 650);
});

// --------------------------------------------------------------------------- top bar
const bar = document.querySelector(".topbar");
const onScroll = () => {
  const max = document.documentElement.scrollHeight - innerHeight;
  bar.classList.toggle("scrolled", scrollY > 6);
  bar.style.setProperty("--scroll", max > 0 ? (scrollY / max).toFixed(3) : 0);
};
addEventListener("scroll", onScroll, { passive: true });
onScroll();

// --------------------------------------------------------------------------- navigation
const nav = document.getElementById("nav");
const ink = document.createElement("span");
ink.className = "nav-ink";
nav.prepend(ink);

export function moveInk() {
  const a = nav.querySelector("a.active");
  if (!a) { ink.style.opacity = 0; return; }
  ink.style.opacity = 1;
  ink.style.left = `${a.offsetLeft}px`;
  ink.style.width = `${a.offsetWidth}px`;
}
addEventListener("resize", moveInk);
document.fonts?.ready.then(moveInk);

const menu = document.getElementById("menu-toggle");
menu.addEventListener("click", () => {
  const open = nav.classList.toggle("open");
  menu.setAttribute("aria-expanded", open);
});
nav.addEventListener("click", (e) => { if (e.target.closest("a")) nav.classList.remove("open"); });
document.addEventListener("click", (e) => {
  if (nav.classList.contains("open") && !e.target.closest("#nav, #menu-toggle")) nav.classList.remove("open");
});

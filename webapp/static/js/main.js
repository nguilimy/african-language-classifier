// Entry point: picks the page from the URL (#/classify, #/results, ...) and draws it into <main>.
import { icon } from "./ui.js";
import { moveInk, watch } from "./fx.js";
import * as home from "./pages/home.js";
import * as classify from "./pages/classify.js";
import * as voice from "./pages/voice.js";
import * as languages from "./pages/languages.js";
import * as results from "./pages/results.js";
import * as data from "./pages/data.js";
import * as train from "./pages/train.js";

const PAGES = { "": home, classify, voice, languages, results, data, train };

let routeId = 0;
async function route() {
  const id = ++routeId;
  const name = location.hash.replace(/^#\/?/, "").split("?")[0];
  const page = PAGES[name] || home;
  document.querySelectorAll("#nav a").forEach((a) =>
    a.classList.toggle("active", a.getAttribute("href") === "#/" + name));
  moveInk();

  const main = document.getElementById("app");
  // Let the old page fade out briefly before the new one comes in.
  const old = main.querySelector(".page");
  if (old) { old.classList.add("leaving"); await new Promise((r) => setTimeout(r, 160)); }
  if (id !== routeId) return;   // the user clicked another page meanwhile
  main.innerHTML = "";
  const el = document.createElement("div");
  el.className = "page";
  main.appendChild(el);
  window.scrollTo({ top: 0 });
  await page.render(el);   // every page module exports render(element)
}

// Light / dark theme, remembered in the browser.
function setupTheme() {
  const button = document.getElementById("theme-toggle");
  const paint = () => {
    button.innerHTML = icon(document.documentElement.dataset.theme === "dark" ? "sun" : "moon");
  };
  button.addEventListener("click", () => {
    const next = document.documentElement.dataset.theme === "dark" ? "light" : "dark";
    document.documentElement.dataset.theme = next;
    localStorage.setItem("theme", next);
    paint();
  });
  paint();
}

// Nav icons come from the same icon set as the rest of the app.
document.querySelectorAll("#nav a[data-icon]").forEach((a) => a.insertAdjacentHTML("afterbegin", icon(a.dataset.icon)));

// Installable app: browsers that support it fire "beforeinstallprompt"; the Install button appears only then
// (and never inside the installed app window).
function setupInstall() {
  if ("serviceWorker" in navigator) navigator.serviceWorker.register("/sw.js").catch(() => {});
  const button = document.getElementById("install-app");
  let prompt = null;
  button.innerHTML = `${icon("download")}<span>Install app</span>`;
  addEventListener("beforeinstallprompt", (e) => {
    e.preventDefault();
    prompt = e;
    button.hidden = false;
  });
  button.addEventListener("click", async () => {
    if (!prompt) return;
    prompt.prompt();
    await prompt.userChoice;
    prompt = null;
    button.hidden = true;
  });
  addEventListener("appinstalled", () => { button.hidden = true; });
}

setupTheme();
setupInstall();
watch(document.getElementById("app"));
window.addEventListener("hashchange", route);
route();

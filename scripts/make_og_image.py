"""Render the link-preview image (webapp/static/og-image.jpg, 1200x630) and the app icons
(apple-touch-icon.png, icon-192.png, icon-512.png, icon-maskable-512.png).

    .venv/Scripts/python -m pip install playwright             # once; not part of requirements.txt
    .venv/Scripts/python -m playwright install chromium        # once, if no Playwright browser is on this PC yet
    .venv/Scripts/python scripts/make_og_image.py

Run it again if the site name changes: the address is printed on the image and set in index.html.
"""
import json, tempfile
from pathlib import Path
from playwright.sync_api import sync_playwright

root = Path(__file__).resolve().parents[1]; static = root / "webapp" / "static"
regions = json.loads((static / "data" / "region.json").read_text(encoding="utf-8"))

# Africa only, equirectangular, fitted into a 470x520 box.
lon0, lon1, lat0, lat1 = -18.5, 52.5, -35.5, 38.5
W, H = 470, 520
s = min(W / (lon1 - lon0), H / (lat1 - lat0))
def pt(lon, lat): return f"{(lon - lon0) * s:.1f},{(lat1 - lat) * s:.1f}"
gold = {"Rwanda", "Kenya", "Tanzania", "Nigeria", "Ethiopia", "Somalia", "Burundi", "Uganda", "Ghana", "Senegal", "Morocco", "Egypt", "South Africa", "Dem. Rep. Congo", "Chad"}
paths = []
for r in regions:
    if not r.get("africa"): continue
    d = "".join("M" + "L".join(pt(*c) for c in ring) + "Z" for poly in r["polys"] for ring in poly)
    cls = "hi" if r["name"] in gold else ""
    paths.append(f'<path class="{cls}" d="{d}"/>')
svg = f'<svg viewBox="0 0 {(lon1-lon0)*s:.0f} {(lat1-lat0)*s:.0f}" width="{(lon1-lon0)*s:.0f}">{"".join(paths)}</svg>'
logo = (static / "icon.svg").read_text(encoding="utf-8")

html = f"""<!DOCTYPE html><html><head><meta charset="utf-8">
<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600&family=Sora:wght@600;700;800&display=swap">
<style>
* {{ box-sizing: border-box; margin: 0; }}
body {{ width: 1200px; height: 630px; overflow: hidden; font-family: Inter, sans-serif; color: #fff;
  background: linear-gradient(125deg, #04241a 0%, #064e3b 38%, #047857 72%, #0f766e 100%); position: relative; }}
.glow {{ position: absolute; border-radius: 50%; filter: blur(70px); opacity: .55; }}
.g1 {{ width: 420px; height: 420px; background: #10b981; right: 80px; top: -120px; }}
.g2 {{ width: 300px; height: 300px; background: #facc15; opacity: .22; right: 330px; bottom: -150px; }}
.g3 {{ width: 380px; height: 380px; background: #14b8a6; left: -160px; bottom: -180px; opacity: .4; }}
.grid {{ position: absolute; inset: 0; background-image: radial-gradient(rgba(255,255,255,.09) 1px, transparent 1px); background-size: 26px 26px; }}
.left {{ position: absolute; left: 72px; top: 64px; width: 640px; }}
.brand {{ display: flex; align-items: center; gap: 16px; font: 700 26px Sora; letter-spacing: -.01em; }}
.brand svg {{ width: 62px; height: 62px; filter: drop-shadow(0 8px 18px rgba(0,0,0,.25)); }}
.brand .logo {{ background: #fff; border-radius: 18px; width: 62px; height: 62px; display: grid; place-items: center; }}
h1 {{ font: 800 56px/1.06 Sora; letter-spacing: -.035em; margin-top: 40px; }}
h1 em {{ font-style: normal; background: linear-gradient(90deg, #fde68a, #facc15 45%, #5eead4); -webkit-background-clip: text; color: transparent; }}
p.sub {{ font-size: 23px; line-height: 1.45; color: rgba(255,255,255,.84); margin-top: 22px; max-width: 590px; }}
.pills {{ display: flex; flex-wrap: wrap; gap: 10px; margin-top: 30px; }}
.pill {{ padding: 7px 14px; border-radius: 999px; background: rgba(255,255,255,.13); border: 1px solid rgba(255,255,255,.28); font: 600 17px Inter; }}
.pill small {{ opacity: .65; font-weight: 500; margin-left: 6px; }}
.url {{ position: absolute; left: 72px; bottom: 44px; display: flex; align-items: center; gap: 10px; font: 600 20px Inter; color: rgba(255,255,255,.9); }}
.url i {{ width: 10px; height: 10px; border-radius: 50%; background: #4ade80; box-shadow: 0 0 0 5px rgba(74,222,128,.25); }}
.map {{ position: absolute; right: 70px; top: 52px; }}
.map path {{ fill: rgba(255,255,255,.16); stroke: rgba(255,255,255,.55); stroke-width: 1; stroke-linejoin: round; }}
.map path.hi {{ fill: #facc15; fill-opacity: .9; stroke: #fff7d6; }}
.badge {{ position: absolute; right: 64px; bottom: 44px; padding: 10px 18px; border-radius: 14px; background: rgba(4,36,26,.55); border: 1px solid rgba(255,255,255,.25); font: 600 17px Inter; }}
.badge b {{ color: #facc15; font: 800 22px Sora; margin-right: 6px; }}
</style></head><body>
<div class="glow g1"></div><div class="glow g2"></div><div class="glow g3"></div><div class="grid"></div>
<div class="map">{svg}</div>
<div class="left">
  <div class="brand"><span class="logo">{logo}</span>African Language Classifier</div>
  <h1>Understand news &amp; messages in <em>African languages</em></h1>
  <p class="sub">Topic, tone and meaning in English, for 52 African languages and 9 Arabic varieties.</p>
  <div class="pills"><span class="pill">Habari<small>Swahili</small></span><span class="pill">Muraho<small>Kinyarwanda</small></span>
    <span class="pill">Sannu<small>Hausa</small></span><span class="pill">Salaam<small>Arabic</small></span></div>
</div>
<div class="url"><i></i>african-language-classifier.duckdns.org</div>
<div class="badge"><b>61</b>languages · AI classifier</div>
</body></html>"""
tmp = Path(tempfile.mkdtemp()) / "og.html"; tmp.write_text(html, encoding="utf-8")

# Square app icons. "bleed": the gradient fills the square (home screens and maskable icons crop it themselves);
# otherwise a rounded tile on a transparent background (desktop app icon, taskbar).
MARK = ('<path d="M15 33 L24 13 L33 33 M18.5 26 H29.5" stroke="#fff" stroke-width="3.2" fill="none" '
        'stroke-linecap="round" stroke-linejoin="round"/><circle cx="35" cy="14" r="3" fill="#FACC15"/>')
GRAD = "linear-gradient(135deg,#047857,#10a36f,#14b8a6)"
def icon_page(size: int, bleed: bool, mark: float) -> str:
    tile = (f"width:{size}px;height:{size}px;background:{GRAD}" if bleed else
            f"width:{size * .88:.0f}px;height:{size * .88:.0f}px;border-radius:{size * .22:.0f}px;background:{GRAD};"
            f"box-shadow:0 {size * .02:.0f}px {size * .05:.0f}px rgba(0,0,0,.25)")
    m = size * mark
    return (f'<!DOCTYPE html><html><body style="margin:0;width:{size}px;height:{size}px;display:grid;place-items:center;background:transparent">'
            f'<div style="{tile};display:grid;place-items:center"><svg width="{m:.0f}" height="{m:.0f}" viewBox="6 6 36 36">{MARK}</svg></div></body></html>')
ICONS = {  # file: (size, bleed, mark size as a share of the icon)
    "apple-touch-icon.png": (180, True, .83),
    "icon-192.png": (192, False, .7),
    "icon-512.png": (512, False, .7),
    "icon-maskable-512.png": (512, True, .6),   # logo inside the 80% safe zone
}

with sync_playwright() as p:
    b = p.chromium.launch()
    pg = b.new_page(viewport={"width": 1200, "height": 630})
    pg.goto(tmp.as_uri()); pg.wait_for_timeout(1500)
    pg.screenshot(path=str(static / "og-image.jpg"), type="jpeg", quality=88)
    for name, (size, bleed, mark) in ICONS.items():
        page_file = tmp.with_name(f"icon-{size}.html"); page_file.write_text(icon_page(size, bleed, mark), encoding="utf-8")
        pg = b.new_page(viewport={"width": size, "height": size})
        pg.goto(page_file.as_uri()); pg.wait_for_timeout(200)
        pg.screenshot(path=str(static / name), omit_background=True)
    b.close()
print("ok", (static / "og-image.jpg").stat().st_size // 1024, "KB +", ", ".join(ICONS))

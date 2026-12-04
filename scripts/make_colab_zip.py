"""Bundle the code for colab_run.ipynb: writes dist/lrlc_project.zip (upload it in the notebook's second cell).

    python scripts/make_colab_zip.py

Contains what the experiments need (src/, scripts/, requirements, results so far) - not the web app,
the virtual environment, caches or the saved adapters.
"""
from __future__ import annotations

import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
INCLUDE = ["src", "scripts", "requirements.txt", "colab_run.ipynb", "results/results.jsonl"]


def main() -> None:
    out = ROOT / "dist" / "lrlc_project.zip"
    out.parent.mkdir(exist_ok=True)
    n = 0
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        for item in INCLUDE:
            path = ROOT / item
            files = [path] if path.is_file() else sorted(p for p in path.rglob("*") if p.is_file())
            for f in files:
                if "__pycache__" in f.parts or f.suffix == ".pyc":
                    continue
                z.write(f, f.relative_to(ROOT).as_posix())
                n += 1
    print(f"{out.relative_to(ROOT)}: {n} files, {out.stat().st_size / 1e6:.1f} MB")


if __name__ == "__main__":
    main()

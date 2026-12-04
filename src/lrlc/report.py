"""Turn results.jsonl into summary tables (Markdown + CSV) and learning-curve plots."""
from __future__ import annotations

import json
from pathlib import Path

import pandas as pd

# Fixed colour per method (validated categorical palette, slots 1-3, light mode).
METHOD_COLORS = {"few-shot": "#257de0", "zero+few": "#f47230", "tfidf-lr": "#00b894"}
METHOD_LABELS = {"few-shot": "LoRA few-shot", "zero+few": "LoRA zero-shot → few-shot",
                 "tfidf-lr": "TF-IDF + LR baseline", "zero-shot": "LoRA zero-shot (k=0)"}
TEXT, TEXT_2, GRID = "#191919", "#666666", "#e6e6e6"


def load(path: Path) -> pd.DataFrame:
    rows = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]
    df = pd.DataFrame(rows)
    df["shots"] = df["shots"].astype(str)
    df["dataset"] = df["dataset"].fillna("masakhanews") if "dataset" in df else "masakhanews"
    df["source"] = df.get("source").fillna("-") if "source" in df else "-"
    return df


def _shot_key(s: str) -> float:
    return float("inf") if s == "all" else float(s)


def summarise(df: pd.DataFrame) -> pd.DataFrame:
    g = df.groupby(["dataset", "model", "method", "source", "target", "shots", "n_test"], dropna=False)
    out = g.agg(macro_f1_mean=("macro_f1", "mean"), macro_f1_std=("macro_f1", "std"),
                acc_mean=("accuracy", "mean"), runs=("macro_f1", "size")).reset_index()
    out["macro_f1_std"] = out["macro_f1_std"].fillna(0.0)
    out["_k"] = out["shots"].map(_shot_key)
    return out.sort_values(["dataset", "model", "target", "method", "_k"]).drop(columns="_k").round(2)


def to_markdown(summary: pd.DataFrame) -> str:
    lines = ["| dataset | model | method | source | target | k / class | macro-F1 (mean ± std) | accuracy | runs | n_test |",
             "|---|---|---|---|---|---|---|---|---|---|"]
    for r in summary.itertuples():
        lines.append(f"| {r.dataset} | {r.model} | {r.method} | {r.source} | {r.target} | {r.shots} | "
                     f"{r.macro_f1_mean:.1f} ± {r.macro_f1_std:.1f} | {r.acc_mean:.1f} | {r.runs} | {r.n_test} |")
    return "\n".join(lines) + "\n"


def plot(summary: pd.DataFrame, out_dir: Path) -> list[Path]:
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    plt.rcParams.update({"font.size": 10, "text.color": TEXT, "axes.labelcolor": TEXT_2,
                         "xtick.color": TEXT_2, "ytick.color": TEXT_2, "axes.edgecolor": GRID})
    paths = []
    numeric = summary[summary["shots"] != "all"].copy()
    numeric["k"] = numeric["shots"].astype(int)
    pairs = numeric[["dataset", "model"]].drop_duplicates().itertuples(index=False)
    for dataset, model in sorted(pairs):
        if model == "tfidf-char":
            continue
        sub = numeric[(numeric["dataset"] == dataset) & numeric["model"].isin([model, "tfidf-char"])]
        # Learning curves only for languages that have few-shot runs for this model.
        targets = sorted(sub.loc[(sub["model"] == model) & (sub["k"] > 0), "target"].unique())
        if not targets:
            continue
        fig, axes = plt.subplots(1, len(targets), figsize=(3.6 * len(targets), 3.4), sharey=True, squeeze=False)
        handles = {}
        for ax, tgt in zip(axes[0], targets):
            t = sub[sub["target"] == tgt]
            for method, color in METHOD_COLORS.items():
                m = t[(t["method"] == method) & (t["k"] > 0)].sort_values("k")
                if m.empty:
                    continue
                (h,) = ax.plot(m["k"], m["macro_f1_mean"], color=color, lw=2, marker="o", ms=5,
                               markeredgecolor="white", markeredgewidth=1.5, label=METHOD_LABELS[method])
                ax.fill_between(m["k"], m["macro_f1_mean"] - m["macro_f1_std"],
                                m["macro_f1_mean"] + m["macro_f1_std"], color=color, alpha=0.15, lw=0)
                handles[method] = h
            zs = t[t["method"] == "zero-shot"]
            for r in zs.itertuples():
                h = ax.axhline(r.macro_f1_mean, color=TEXT_2, lw=1.5, ls="--", label=METHOD_LABELS["zero-shot"])
                ax.annotate(f"zero-shot from {r.source}: {r.macro_f1_mean:.1f}", (0.02, r.macro_f1_mean),
                            xycoords=("axes fraction", "data"), xytext=(0, 4), textcoords="offset points",
                            fontsize=8, color=TEXT_2)
                handles["zero-shot"] = h
            ax.set_xscale("log")
            ks = sorted(t.loc[t["k"] > 0, "k"].unique())
            ax.set_xticks(ks, [str(k) for k in ks])
            ax.minorticks_off()
            ax.set_title(tgt, color=TEXT, fontsize=11, loc="left")
            ax.set_xlabel("examples per class (k)")
            ax.grid(axis="y", color=GRID, lw=0.8)
            for s in ("top", "right", "left"):
                ax.spines[s].set_visible(False)
            ax.tick_params(length=0)
        axes[0][0].set_ylabel("macro-F1 (%)")
        axes[0][0].set_ylim(0, 100)
        fig.suptitle(f"{dataset} · {model}: macro-F1 vs. labelled examples per class (mean ± std over seeds)",
                     x=0.01, ha="left", fontsize=11, color=TEXT)
        fig.legend(handles.values(), [METHOD_LABELS[k] for k in handles], loc="lower center",
                   ncol=len(handles), frameon=False, bbox_to_anchor=(0.5, -0.02))
        fig.tight_layout(rect=(0, 0.08, 1, 0.95))
        p = out_dir / f"learning_curve_{dataset}_{model.replace('/', '_')}.png"
        fig.savefig(p, dpi=150, facecolor="white")
        plt.close(fig)
        paths.append(p)
    return paths


ZS_COLORS = ["#257de0", "#f47230", "#00b894"]  # categorical slots 1-3, fixed order


def plot_zero_shot(df: pd.DataFrame, out_dir: Path) -> list[Path]:
    """One horizontal bar chart per dataset: zero-shot macro-F1 for every target language."""
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    paths = []
    zs = df[df["method"] == "zero-shot"]
    for dataset in sorted(zs["dataset"].unique()):
        d = zs[zs["dataset"] == dataset].copy()
        d["series"] = d["model"] + " (trained on " + d["source"].astype(str) + ")"
        series = sorted(d["series"].unique())[:3]
        piv = d.pivot_table(index="target", columns="series", values="macro_f1_mean").reindex(columns=series)
        piv = piv.loc[piv.max(axis=1).sort_values().index]
        n, m = len(piv), len(series)
        bar_h = 0.8 / m
        fig, ax = plt.subplots(figsize=(7.5, max(2.5, 0.22 * n * m + 1.2)))
        for j, (name, color) in enumerate(zip(series, ZS_COLORS)):
            ys = [i + (j - (m - 1) / 2) * bar_h for i in range(n)]
            ax.barh(ys, piv[name].values, height=bar_h * 0.85, color=color, label=name)
        ax.set_yticks(range(n), piv.index, fontsize=8)
        ax.set_xlim(0, 100)
        ax.set_xlabel("zero-shot macro-F1 (%)")
        ax.grid(axis="x", color=GRID, lw=0.8)
        ax.set_axisbelow(True)
        for sp in ("top", "right", "left"):
            ax.spines[sp].set_visible(False)
        ax.tick_params(length=0)
        ax.set_title(f"{dataset}: zero-shot transfer to {n} languages (no target-language labels)",
                     loc="left", fontsize=11, color=TEXT)
        ax.legend(frameon=False, loc="lower right", fontsize=8)
        fig.tight_layout()
        p = out_dir / f"zero_shot_{dataset}.png"
        fig.savefig(p, dpi=150, facecolor="white")
        plt.close(fig)
        paths.append(p)
    return paths


def make_report(results: Path, out_dir: Path) -> None:
    if not results.exists():
        raise SystemExit(f"No results yet: {results}")
    out_dir.mkdir(parents=True, exist_ok=True)
    summary = summarise(load(results))
    summary.to_csv(out_dir / "summary.csv", index=False)
    md = to_markdown(summary)
    (out_dir / "summary.md").write_text(md, encoding="utf-8")
    print(md)
    for p in plot(summary, out_dir) + plot_zero_shot(summary, out_dir):
        print(f"Plot written: {p}")
    print(f"Tables written: {out_dir / 'summary.csv'}, {out_dir / 'summary.md'}")

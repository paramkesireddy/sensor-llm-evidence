"""Paper figures, strictly from paper/numbers.json (which traces every value to a run).

Usage: uv run python scripts/make_figures.py [--numbers paper/numbers.json] [--out paper/figures]

F0  framework diagram (no data): generic LLM-sensor pipeline with the evidence channels it
    places in the prompt (left) and the audit -> intervene -> measure loop (right).
F1  har3 per-arm raw accuracy with bootstrap CIs (Mistral-7B), chance 1/3, nearest-exemplar.
F2  har2 gtfirst_full vs randorder_full with CIs, last-listed-option rate annotated.
F3  Qwen 7B/14B descriptive scale readout (two of three registered scale points; NOT the P6
    metric, which is unevaluated; the 32B slot is marked "not run").

Each PDF's metadata ``Subject`` lists the numbers.json keys and run dirs it plots.
Colours: reference categorical slots 1 (blue #2a78d6) and 2 (orange #eb6834); reference
lines in neutral ink. No seaborn.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import matplotlib

matplotlib.use("pdf")
import matplotlib.pyplot as plt

BLUE, ORANGE, INK, MUTED, GRID = "#2a78d6", "#eb6834", "#0b0b0b", "#52514e", "#d9d8d4"
AQUA = "#1baf7a"
YELLOW = "#c98500"  # reference slot 4 (dark step, for contrast on white); used only with a circled number  # reference categorical slot 3 (slots 1-3 validated all-pairs)
HAR3_ARMS = ["their_full", "their_full_perm", "demos_only", "demos_only_heldout",
             "demos_only_shuffled", "seq_stats", "stats_only", "seq_only"]

plt.rcParams.update({
    "font.family": "serif", "font.size": 7.5, "axes.titlesize": 8, "axes.labelsize": 7.5,
    "xtick.labelsize": 7, "ytick.labelsize": 7, "axes.edgecolor": MUTED,
    "axes.labelcolor": INK, "xtick.color": MUTED, "ytick.color": INK, "pdf.fonttype": 42,
})


class Numbers:
    def __init__(self, path: Path):
        d = json.loads(path.read_text())
        self.n, self.sources, self.used = d["numbers"], d["sources"], []

    def __call__(self, key: str):
        if key not in self.n:
            raise SystemExit(f"numbers.json has no key {key!r} — refusing to plot")
        e = self.n[key]
        self.used.append((key, self.sources[e["run"]]["run_dir"]))
        return e["value"]

    def subject(self) -> str:
        return "; ".join(f"{k} <- {r}" for k, r in self.used)


def _style(ax):
    ax.spines[["top", "right"]].set_visible(False)
    ax.grid(axis="x", color=GRID, linewidth=0.5)
    ax.set_axisbelow(True)


def f1(N: Numbers, out: Path):
    fig, ax = plt.subplots(figsize=(3.35, 2.3))
    arms = HAR3_ARMS[::-1]
    for y, a in enumerate(arms):
        k = f"har3.mistral7b.arms.{a}"
        v, lo, hi = (100 * N(f"{k}.{s}") for s in ("raw_acc", "raw_acc_lo", "raw_acc_hi"))
        ax.barh(y, v, height=0.62, color=BLUE, zorder=2)
        ax.errorbar(v, y, xerr=[[v - lo], [hi - v]], fmt="none", ecolor=INK, elinewidth=0.8,
                    capsize=1.8, zorder=3)
    ne = 100 * N("har3.classical.matched/nearest_exemplar.accuracy")
    ax.axvline(100 / 3, color=MUTED, linestyle=(0, (3, 2)), linewidth=0.8)
    ax.axvline(ne, color=INK, linewidth=0.9)
    ax.text(100 / 3 + 1, -0.55, "chance 1/3", color=MUTED, fontsize=6.5)
    ax.text(ne - 1, len(arms) - 0.35, f"nearest-exemplar {ne:.1f}", color=INK, fontsize=6.5,
            ha="right")
    ax.set_yticks(range(len(arms)), arms,
                  fontfamily="monospace", fontsize=6.3)
    ax.set_xlim(0, 100)
    ax.set_ylim(-0.8, len(arms) + 0.2)
    ax.set_xlabel("raw accuracy, % (95% paired-bootstrap CI)")
    _style(ax)
    fig.tight_layout(pad=0.3)
    fig.savefig(out / "f1_har3_arms.pdf", metadata={"CreationDate": None, "Subject": N.subject(),
                                                     "Title": "F1 har3 per-arm accuracy"})
    plt.close(fig)


def f2(N: Numbers, out: Path):
    fig, ax = plt.subplots(figsize=(3.35, 1.45))
    for y, (a, c) in enumerate([("randorder_full", ORANGE), ("gtfirst_full", BLUE)]):
        k = f"har2.mistral7b.arms.{a}"
        v, lo, hi = (100 * N(f"{k}.{s}") for s in ("raw_acc", "raw_acc_lo", "raw_acc_hi"))
        last = 100 * N(f"har2.mistral7b.diagnostics.last_listed.{a}.p_last_listed")
        ax.barh(y, v, height=0.45, color=c, zorder=2)
        ax.errorbar(v, y, xerr=[[v - lo], [hi - v]], fmt="none", ecolor=INK, elinewidth=0.8,
                    capsize=1.8, zorder=3)
        ax.text(1, y + 0.36, f"{v:.1f}% correct; picks the last-listed option {last:.1f}%",
                va="bottom", fontsize=6.3, color=INK)
    ax.axvline(50, color=MUTED, linestyle=(0, (3, 2)), linewidth=0.8)
    ax.text(50.8, -0.5, "chance 1/2", color=MUTED, fontsize=6.5)
    ax.set_yticks([0, 1], ["randorder_full", "gtfirst_full"], fontfamily="monospace",
                  fontsize=6.3)
    ax.set_xlim(0, 100)
    ax.set_ylim(-0.6, 1.75)
    ax.set_xlabel("raw accuracy, % (95% paired-bootstrap CI)")
    _style(ax)
    fig.tight_layout(pad=0.3)
    fig.savefig(out / "f2_har2_order.pdf", metadata={"CreationDate": None, "Subject": N.subject(),
                                                      "Title": "F2 har2 option order"})
    plt.close(fig)


def f3(N: Numbers, out: Path):
    """Descriptive 7B vs 14B readout (rows = quantities quoted in the paper's P6 paragraph)."""
    rows = [  # top to bottom
        ("transplanted sequence\nfollowed (conflict_seq)", "har3.{m}.P2_conflict.conflict_seq.pooled.p_donor"),
        ("transplanted statistics\nfollowed (conflict_stats)",
         "har3.{m}.P2_conflict.conflict_stats.pooled.p_donor"),
        ("P(LTS | LTS listed third)", "har3.{m}.P7.p_lts_given_lts_third"),
    ]
    models = [("qwen7b", "Qwen2.5-7B", BLUE, "o"), ("qwen14b", "Qwen2.5-14B", ORANGE, "s")]
    fig, ax = plt.subplots(figsize=(3.35, 1.6))
    for y, (_, key) in enumerate(reversed(rows)):
        vals = [100 * N(key.format(m=m)) for m, *_ in models]
        ax.plot(vals, [y, y], color=GRID, linewidth=1.5, zorder=1)
        for (_, _, col, mk), v in zip(models, vals, strict=True):
            ax.scatter([v], [y], color=col, marker=mk, s=26, edgecolor="white", linewidth=0.8,
                       zorder=3)
        for v in vals:
            ax.annotate(f"{v:.1f}", (v, y), xytext=(0, 5.5), textcoords="offset points",
                        ha="center", va="bottom", fontsize=6.5, color=INK)
    for _, name, col, mk in models:
        ax.scatter([], [], color=col, marker=mk, s=26, edgecolor="white", linewidth=0.8, label=name)
    ax.scatter([], [], color="none", label="32B: not run")
    ax.set_yticks(range(len(rows)), [r for r, _ in reversed(rows)])
    ax.set_ylim(-0.6, len(rows) - 0.25)
    ax.set_xlim(-4, 100)
    ax.set_xlabel("% of HAR-3cls items (descriptive)")
    _style(ax)
    ax.legend(loc="lower center", bbox_to_anchor=(0.3, 1.0), ncol=3, frameon=False,
              fontsize=6.5, handletextpad=0.2, columnspacing=0.8)
    fig.tight_layout(pad=0.3)
    fig.savefig(out / "f3_scale_two_points.pdf",
                metadata={"CreationDate": None, "Subject": N.subject(),
                          "Title": "F3 Qwen 7B/14B descriptive scale readout (32B not run)"})
    plt.close(fig)


def f0(out: Path):
    """Framework diagram. Plots no numbers. Channel identity is carried by circled numbers and
    line style as well as colour, so nothing is colour-only."""
    from matplotlib.patches import FancyArrowPatch, FancyBboxPatch

    plt.rcParams["font.family"] = "STIXGeneral"  # serif with circled digits; restored below
    fig = plt.figure(figsize=(7.0, 2.35))
    ax = fig.add_axes([0, 0, 1, 1])
    ax.set_xlim(0, 100)
    ax.set_ylim(0, 34)
    ax.axis("off")

    def box(x, y, w, h, text, ec=MUTED, fc="white", ls="-", fs=6.3, weight="normal", ha="center"):
        ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0.25,rounding_size=0.8",
                                    ec=ec, fc=fc, lw=0.8, ls=ls))
        tx = x + w / 2 if ha == "center" else x + 0.8
        ax.text(tx, y + h / 2, text, ha=ha, va="center", fontsize=fs, color=INK, weight=weight,
                linespacing=1.15)

    def arrow(x0, y0, x1, y1, col=MUTED, ls="-", rad=0.0, lw=0.9):
        ax.add_patch(FancyArrowPatch((x0, y0), (x1, y1), arrowstyle="-|>", mutation_scale=7,
                                     color=col, lw=lw, ls=ls,
                                     connectionstyle=f"arc3,rad={rad}", shrinkA=0, shrinkB=0))

    ax.text(1, 32.6, "(a) Generic LLM-sensor pipeline and its evidence channels", fontsize=7,
            weight="bold", color=INK, va="center")
    ax.text(67.5, 32.6, "(b) Our audit \u2192 intervene \u2192 measure loop", fontsize=7,
            weight="bold", color=INK, va="center")
    # sources (left column)
    src = [(26.0, "Sensor stream\n(IMU / ECG window)"), (19.5, "Preprocessing tool\n(per-axis statistics)"),
           (13.0, "Retrieval of labelled\ndemonstrations"), (5.5, "Domain-knowledge\nretrieval")]
    for y, t in src:
        box(1, y - 2.6, 15, 5.2, t, ls="--" if "Domain" in t else "-")
    # prompt template with slots
    ax.add_patch(FancyBboxPatch((22, 1.6), 21, 28.4, boxstyle="round,pad=0.3,rounding_size=1",
                                ec=INK, fc="#f4f4f2", lw=0.9))
    ax.text(32.5, 28.6, "Prompt template", ha="center", va="center", fontsize=6.8, weight="bold")
    slots = [(24.4, "\u2460 signal: raw sequences", BLUE, "-"),
             (19.5, "\u2461 external statistics", ORANGE, "-"),
             (13.0, "\u2462 demonstrations (labelled)", AQUA, "-"),
             (8.8, "\u2463 format: role, options\n    and their order, scaffold", YELLOW, "-"),
             (3.6, "domain knowledge (KB not\nreleased; not evaluated)", MUTED, "--")]
    for y, t, col, ls in slots:
        box(23.2, y - 1.75, 18.6, 3.5, t, ec=col, ls=ls, fs=5.9, ha="left")
    # source -> slot arrows (signal also feeds the preprocessing tool)
    arrow(16.6, 26.0, 22.9, 24.4, BLUE)
    arrow(8.5, 23.2, 8.5, 22.4, MUTED)
    arrow(16.6, 19.5, 22.9, 19.5, ORANGE)
    arrow(16.6, 13.0, 22.9, 13.0, AQUA)
    arrow(16.6, 5.5, 22.9, 3.9, MUTED, ls="--")
    # LLM -> parser -> score
    box(47, 13.2, 6.6, 6.0, "LLM", fs=6.8, weight="bold")
    box(56.2, 13.2, 6.6, 6.0, "answer\nparser", fs=6.2)
    box(56.2, 4.8, 6.6, 5.0, "score\n(accuracy)", fs=6.0)
    arrow(43.6, 16.2, 46.6, 16.2, INK)
    arrow(54.0, 16.2, 55.8, 16.2, INK)
    arrow(59.5, 12.8, 59.5, 10.2, INK)
    ax.text(55.0, 23.0, "scaffold around the\nreasoning model", ha="center", fontsize=5.6, color=MUTED,
            style="italic")
    # right panel: loop
    ax.plot([65.2, 65.2], [1.5, 33.5], color=GRID, lw=0.8)
    loop = [(68, 22.5, 14, 6.4, "Pinned-commit audit\n(anchor search,\noracle tests)"),
            (85, 22.5, 14, 6.4, "Validity threats\n(leakage, format,\nscoring)"),
            (85, 9.0, 14, 7.4, "Intervention operators:\nremove / replace / permute\nexactly one channel ①–④"),
            (68, 9.0, 14, 7.4, "Paired estimates under\npre-registration (same\nitems; McNemar, boot-\nstrap, Holm)")]
    for x, y, w, h, t in loop:
        box(x, y, w, h, t, fs=5.8)
    arrow(82.4, 25.7, 84.6, 25.7, INK)
    arrow(92.0, 22.1, 92.0, 16.8, INK)
    arrow(84.6, 12.7, 82.4, 12.7, INK)
    box(70.5, 1.0, 9, 4.2, "verdicts", fs=6.0, weight="bold")
    arrow(75.0, 8.6, 75.0, 5.6, INK)
    arrow(75.0, 16.8, 75.0, 22.1, MUTED, ls=":")  # findings feed the next audit
    fig.savefig(out / "f0_framework.pdf", metadata={"CreationDate": None,
                "Subject": "diagram; no numbers", "Title": "F0 framework"})
    plt.close(fig)
    plt.rcParams["font.family"] = "serif"


def f4(N: Numbers, out: Path):
    """Cross-family sign flip: randorder_full - gtfirst_full raw-accuracy delta (pts, 95% paired
    bootstrap CI) per model, HAR-2cls."""
    models = [("mistral7b", "Mistral-7B"), ("qwen7b", "Qwen2.5-7B"), ("llama8b", "Llama-3.1-8B"),
              ("qwen14b", "Qwen2.5-14B")]
    key = "har2.{m}.diagnostics.mcnemar_gtfirst_vs_randorder.delta_raw_b_minus_a.{x}"
    fig, ax = plt.subplots(figsize=(3.35, 1.25))
    for y, (m, name) in enumerate(reversed(models)):
        est, lo, hi = (100 * N(key.format(m=m, x=x)) for x in ("est", "lo", "hi"))
        ax.plot([lo, hi], [y, y], color=BLUE, lw=1.6, solid_capstyle="round", zorder=2)
        ax.scatter([est], [y], color=BLUE, s=22, edgecolor="white", linewidth=0.8, zorder=3)
        ax.annotate(f"{est:+.1f}".replace("-", "\u2212"), (hi, y), xytext=(4, 0), textcoords="offset points", va="center",
                    fontsize=6.5, color=INK)
    ax.axvline(0, color=MUTED, lw=0.8, zorder=1)
    ax.set_yticks(range(len(models)), [n for _, n in reversed(models)])
    ax.set_xlabel("randomised \u2212 GT-first raw accuracy, pts (95% CI)")
    ax.set_ylim(-0.6, len(models) - 0.4)
    _style(ax)
    fig.tight_layout(pad=0.3)
    fig.savefig(out / "f4_signflip.pdf", metadata={"CreationDate": None, "Subject": N.subject(),
                                                    "Title": "F4 cross-family sign flip"})
    plt.close(fig)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--numbers", type=Path, default=Path("paper/numbers.json"))
    ap.add_argument("--out", type=Path, default=Path("paper/figures"))
    a = ap.parse_args()
    a.out.mkdir(parents=True, exist_ok=True)
    f0(a.out)
    print("f0: framework diagram (no numbers)")
    for fn in (f1, f2, f3, f4):
        N = Numbers(a.numbers)
        fn(N, a.out)
        print(f"{fn.__name__}: {len(N.used)} numbers from "
              f"{sorted({r for _, r in N.used})}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

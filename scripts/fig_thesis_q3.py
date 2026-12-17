#!/usr/bin/env python3
"""論文 7 章(問い 3)の図。記録の control_summary.csv から描く。r5 を除く 7 台・2 巡の合計。

fig_delay_sweep.png  遅れ 0・15・30・60 秒での 80℃ を超えた時間(20261127_delay_sweep)
fig_risk_real.png    稼働率と 80℃ を超えた時間(20261129_risk_real、一気と徐々)
"""
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import pandas as pd  # noqa: E402

plt.rcParams.update({"font.family": ["Hiragino Sans", "sans-serif"], "font.size": 8, "axes.spines.top": False,
                     "axes.spines.right": False, "axes.edgecolor": "#9c9c9c", "xtick.color": "#666666",
                     "ytick.color": "#666666", "axes.labelcolor": "#191919", "text.color": "#191919"})
FIG = Path("thesis/figures")
EXP = Path("experiments")
BLUE, ORANGE, AQUA = "#257de0", "#f47230", "#00b894"


def total(path):
    d = pd.read_csv(path / "results" / "control_summary.csv")
    d = d[d.host != "raspi5"]
    return d.groupby("cond").agg(duty=("duty", "mean"), over=("over80_s", "sum"))


def delay():
    ds = [0, 15, 30, 60]
    t = {d: total(EXP / f"20261127_delay_sweep/d{d:02d}") for d in ds}
    fig, ax = plt.subplots(figsize=(4.6, 2.6))
    for c, lab, col, mk in [("threshold", "しきい値 75/70℃", ORANGE, "s"), ("proposed", "予測(固定マージン)", BLUE, "o")]:
        y = [t[d].over[c] for d in ds]
        print(lab, [round(v) for v in y], [round(t[d].duty[c] * 100, 1) for d in ds])
        ax.plot(ds, y, color=col, marker=mk, ms=6, lw=2, label=lab, clip_on=False)
        ax.annotate(lab, (60, y[-1]), xytext=(8, 0), textcoords="offset points", va="center")
    ax.set(xticks=ds, xlim=(0, 60), ylim=(0, 2600), xlabel="ファンの指令の遅れ [秒]",
           ylabel="80℃ を超えた時間 [秒]\n(7 台・2 巡の合計)")
    ax.grid(axis="y", color="#e6e6e6", lw=0.6)
    ax.set_axisbelow(True)
    fig.savefig(FIG / "fig_delay_sweep.png", dpi=300, bbox_inches="tight")


def risk():
    groups = [("しきい値 70/65℃", ["th70"], ORANGE, "s"), ("予測 + 固定マージン(δ = 3, 6℃)", ["pd3", "pd6"], AQUA, "^"),
              ("負荷リスク(ε = 10, 2, 0.5%)", ["pr10", "pr2", "pr0p5"], BLUE, "o")]
    name = {"th70": "", "pd3": "3℃", "pd6": "6℃", "pr10": "10%", "pr2": "2%", "pr0p5": "0.5%"}
    fig, axs = plt.subplots(1, 2, figsize=(6.3, 2.7))
    for ax, (d, title) in zip(axs, [("step", "(a) 一気に上がる負荷"), ("ramp", "(b) 徐々に上がる負荷")]):
        t = total(EXP / "20261129_risk_real" / d)
        print(d, t.round(3).to_dict("index"))
        for lab, cs, col, mk in groups:
            x, y = t.duty[cs] * 100, t.over[cs]
            ax.plot(x, y, color=col, marker=mk, ms=6, lw=1.5, label=lab, clip_on=False, zorder=3)
            for c in cs:
                if name[c]:
                    ax.annotate(name[c], (t.duty[c] * 100, t.over[c]), xytext=(5, 5), textcoords="offset points", fontsize=7)
        ax.set_title(title, fontsize=8, loc="left")
        ax.set(xlabel="ファン稼働率 [%]", ylim=(0, None), xlim=(46, 68))
        ax.grid(color="#e6e6e6", lw=0.6)
        ax.set_axisbelow(True)
    axs[0].set_ylabel("80℃ を超えた時間 [秒]\n(7 台・2 巡の合計)")
    fig.legend(*axs[0].get_legend_handles_labels(), loc="lower center", ncol=3, frameon=False, fontsize=7, bbox_to_anchor=(0.5, -0.07))
    fig.tight_layout()
    fig.savefig(FIG / "fig_risk_real.png", dpi=300, bbox_inches="tight")


delay()
risk()

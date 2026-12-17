#!/usr/bin/env python3
"""論文の流れ図 2 枚(12/17)。

fig_method_flow_risk.png  提案手法の流れ(負荷リスク)
fig_system8.png           システム構成(8 台)
"""
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.patches import FancyBboxPatch, Rectangle  # noqa: E402

plt.rcParams.update({"font.family": ["Hiragino Sans", "sans-serif"], "font.size": 8, "mathtext.fontset": "stixsans"})
FIG = Path("thesis/figures")
INK, BLUE, GRAY = "#191919", "#257de0", "#666666"


def box(ax, x, y, w, h, s, ec=BLUE, fc="#eef5fd", fs=8):
    ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0,rounding_size=0.06", ec=ec, fc=fc, lw=1.1))
    ax.text(x + w / 2, y + h / 2, s, ha="center", va="center", color=INK, fontsize=fs, linespacing=1.5)


def arrow(ax, p, q):
    ax.annotate("", q, p, arrowprops=dict(arrowstyle="-|>", color=INK, lw=1.1, shrinkA=0, shrinkB=0))


def canvas(w, h):
    fig, ax = plt.subplots(figsize=(w, h))
    ax.set(xlim=(0, w), ylim=(0, h), aspect="equal")
    ax.axis("off")
    fig.subplots_adjust(0, 0, 1, 1)
    return fig, ax


def flow():
    fig, ax = canvas(6.5, 2.35)
    t = ["1 観測\n(5 秒平均)\n温度・使用率・\nファン・室温・\n周りの温度", "2 推定\nカルマン\nフィルタで\n$T$ と $H$",
         "3 予測\nファン OFF の\nままのときの\n先の温度と $\\sigma$", "4 確率の計算\n負荷の急増も\n含めて 80℃ を\n超える確率 $P_{ex}$",
         "5 判断\n$P_{ex} > \\varepsilon$\nなら ON"]
    w, g = 1.12, 0.2
    for i, s in enumerate(t):
        x = 0.05 + i * (w + g)
        box(ax, x, 1.1, w, 1.15, s)
        if i:
            arrow(ax, (x - g, 1.675), (x, 1.675))
    box(ax, 1.75, 0.08, 3.0, 0.45, "ノード(Raspberry Pi 4B + PoE+ HAT のファン)", ec=GRAY, fc="#f6f6f6")
    xl, xr = 0.05 + w / 2, 0.05 + 4 * (w + g) + w / 2
    ax.plot([xr, xr], [1.1, 0.305], color=INK, lw=1.1)
    arrow(ax, (xr, 0.305), (4.75, 0.305))
    ax.plot([1.75, xl], [0.305, 0.305], color=INK, lw=1.1)
    arrow(ax, (xl, 0.305), (xl, 1.1))
    ax.text(xr - 0.06, 0.7, "ON/OFF の指令", ha="right", va="center", fontsize=7)
    ax.text(xl + 0.06, 0.7, "計測値(1 秒ごと)", ha="left", va="center", fontsize=7)
    fig.savefig(FIG / "fig_method_flow_risk.png", dpi=300)


def system():
    fig, ax = canvas(6.5, 2.75)
    ax.add_patch(Rectangle((0.08, 0.95), 3.3, 1.72, ec=GRAY, fc="none", lw=0.9, ls="--"))
    ax.text(0.16, 2.54, "10 インチラック(正面から見た配置)", fontsize=7, color=GRAY, va="center")
    for i in range(8):
        box(ax, 0.16 + (i % 4) * 0.8, 1.72 - (i // 4) * 0.69, 0.74, 0.62, f"raspi{i + 1}", fs=7.5)
    box(ax, 0.6, 0.12, 2.26, 0.5, "PoE スイッチ(給電とネットワーク)", ec=GRAY, fc="#f6f6f6")
    ax.plot([1.73, 1.73], [0.62, 0.95], color=INK, lw=1.1)
    box(ax, 4.45, 1.2, 1.95, 1.47, "制御用 PC\nMQTT ブローカ\n収集・記録(CSV)\n推定・ファンの判断\n負荷の指令(実験時)", ec="#c65a17", fc="#fef3ec")
    box(ax, 4.45, 0.12, 1.95, 0.62, "SwitchBot 温湿度計・ハブ 2\n(室温と囲いの中、60 秒ごと)", ec=GRAY, fc="#f6f6f6", fs=7)
    arrow(ax, (5.425, 0.74), (5.425, 1.2))
    arrow(ax, (3.38, 2.15), (4.45, 2.15))
    ax.text(3.915, 2.2, "計測値(1 秒ごと)", ha="center", va="bottom", fontsize=6.5)
    arrow(ax, (4.45, 1.6), (3.38, 1.6))
    ax.text(3.915, 1.55, "ファン・負荷の指令", ha="center", va="top", fontsize=6.5)
    fig.savefig(FIG / "fig_system8.png", dpi=300)


flow()
system()

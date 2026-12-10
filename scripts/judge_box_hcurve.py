#!/usr/bin/env python3
"""box_hcurve の判定(experiments/20261210_box_hcurve/README.md で実行前に決めた決まり。2026-12-10 作成)。

負荷リスク ε = 0.5・2・10% × H あり(pr)/ H なし(prn)。r5 を除く 7 台・2 巡の合計で、稼働 → 80℃ 超えの曲線を作る。
H ありの各点の稼働で H なしの曲線(点の間は直線で補間、範囲外は使わない)を読み、比 = H あり / H なし の中央値。

使い方:python scripts/judge_box_hcurve.py experiments/20261210_box_hcurve/ctrl
"""
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from judge_box_hcheck import bias_table, control_table  # noqa: E402


def main(exp: Path):
    df = control_table(exp, ["raspi5"])
    agg = df.groupby("cond").agg(duty=("duty", "mean"), over80_s=("over80_s", "sum"), max_temp=("max_temp", "max"),
                                 failsafe_s=("failsafe_s", "sum"), n=("duty", "size"))
    print(f"# {exp}(7 台、raspi5 を除く)")
    print(agg.round(2).to_string())
    print("\n巡ごと")
    print(df.groupby(["cond", "round"]).agg(duty=("duty", "mean"), over80_s=("over80_s", "sum")).round(1).to_string())
    H = agg[agg.index.str.fullmatch(r"pr\d+(p\d+)?")].sort_values("duty")
    N = agg[agg.index.str.fullmatch(r"prn\d+(p\d+)?")].sort_values("duty")
    ratios, small, out = [], [], []
    for c, r in H.iterrows():
        if not (N.duty.min() <= r.duty <= N.duty.max()):
            out.append(c)
            continue
        n80 = float(np.interp(r.duty, N.duty, N.over80_s))
        if n80 < 60:
            small.append(f"{c}: H なし {n80:.0f} 秒・H あり {r.over80_s:.0f} 秒")
            continue
        ratios.append((c, r.over80_s / n80))
    med = float(np.median([x for _, x in ratios])) if ratios else float("nan")
    v = ("H で交換関係が良くなる" if med <= 0.7 else "良くならない" if med >= 1.0 else "はっきりしない") \
        if med == med else "比べられない"
    print(f"\n同じ稼働での比(H あり / H なし):{[(c, round(x, 2)) for c, x in ratios]}、範囲外 {out}、"
          f"H なしが 60 秒未満 {small}")
    print(f"判定:比の中央値 {med:.2f} → {v}")
    for (c1, r1), (c2, r2) in [((f"pr{e}", None), (f"prn{e}", None)) for e in ("0p5", "2", "10")]:
        if c1 in agg.index and c2 in agg.index:
            a, b = agg.loc[c1], agg.loc[c2]
            print(f"参考 同じ ε:{c1} {a.duty:.1f}% / {a.over80_s:.0f} 秒  {c2} {b.duty:.1f}% / {b.over80_s:.0f} 秒")
    bt = bias_table(exp, ["raspi5"])
    if len(bt):
        print("\n副:実際の最高 − 予測 [℃](ファン OFF・負荷一定の 90 秒)の中央値")
        print(bt.groupby("cond").err.median().round(2).to_string())


if __name__ == "__main__":
    main(Path(sys.argv[1]))

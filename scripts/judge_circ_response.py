#!/usr/bin/env python3
"""サーキュレーターの応答の判定(experiments/20261211_circ_response/README.md で実行前に決めた決まり。2026-12-11 作成)。

ON の切り替えごと(circ_on#k:turnOn の API が返った時刻、hat_on#k:phase_start の時刻を 0)に、0〜600 秒の CPU 温度へ
むだ時間 + 一次遅れ T = T0 − K (1 − exp(−(t − L)/τ))(t ≥ L)をあてはめる。L は 0〜120 秒を 1 秒刻み、
τ は 5〜2000 秒の対数の格子、T0・K は最小二乗(L・τ を決めれば線形)。

使い方:python scripts/judge_circ_response.py experiments/20261211_circ_response/resp
"""
import sys
from pathlib import Path

import numpy as np
import pandas as pd

WIN_S = 600
L_GRID = np.arange(0, 121, 1.0)
TAU_GRID = np.geomspace(5, 2000, 80)


def fit_fopdt(t: np.ndarray, y: np.ndarray):
    best = (np.inf, None)
    for L in L_GRID:
        s = np.clip(t - L, 0, None)
        for tau in TAU_GRID:
            g = 1 - np.exp(-s / tau)
            X = np.column_stack([np.ones_like(t), -g])
            coef, *_ = np.linalg.lstsq(X, y, rcond=None)
            sse = float(np.sum((X @ coef - y) ** 2))
            if sse < best[0]:
                best = (sse, (L, tau, coef[0], coef[1]))
    L, tau, T0, K = best[1]
    return {"L_s": L, "tau_s": tau, "T0": T0, "K": K, "rmse": np.sqrt(best[0] / len(t))}


def step_starts(exp: Path) -> list[tuple[str, float]]:
    ev = pd.read_csv(exp / "events.csv")
    ps = ev[ev.event == "phase_start"]
    out = []
    circ = pd.read_csv(exp / "circulator.csv") if (exp / "circulator.csv").exists() else None
    for _, r in ps.iterrows():
        if r.phase.startswith("circ_on"):
            t0 = r.ts
            if circ is not None:
                on = circ[(circ.phase == r.phase) & circ.command.str.startswith("turnOn")]
                if len(on):
                    t0 = float(on.ts_reply.iloc[0])
            out.append((r.phase, t0))
        elif r.phase.startswith("hat_on"):
            out.append((r.phase, r.ts))
    return out


def main(exp: Path):
    tel = pd.read_csv(exp / "raw" / "telemetry.csv", usecols=["ts", "host", "temp", "fan", "failsafe"])
    rows = []
    for phase, t0 in step_starts(exp):
        for h, g in tel.groupby("host"):
            w = g[(g.ts >= t0) & (g.ts < t0 + WIN_S)]
            if len(w) < 100:
                continue
            fs = int(w.failsafe.max()) if phase.startswith("circ") else 0  # サーキュレーター中に HAT の強制 ON が入ったか
            f = fit_fopdt((w.ts - t0).to_numpy(), w.temp.to_numpy())
            rows.append({"kind": phase.split("_")[0], "phase": phase, "host": h, "failsafe": fs, **f})
    df = pd.DataFrame(rows)
    print(f"# {exp}")
    print(df.round(2).to_string(index=False))
    c = df[(df.kind == "circ") & (df.failsafe == 0)]
    hat = df[df.kind == "hat"]
    print(f"\n強制 ON が入ってサーキュレーターの値から外したもの:{len(df[(df.kind == 'circ') & (df.failsafe == 1)])} 個")
    print("\n中央値")
    print(df[df.failsafe == 0].groupby("kind")[["L_s", "tau_s", "K", "rmse"]].median().round(2).to_string())
    if (exp / "circulator.csv").exists():
        cc = pd.read_csv(exp / "circulator.csv")
        print("\nAPI の遅れ [s](送ってから返るまで)")
        print((cc.ts_reply - cc.ts_send).describe().round(2).to_string())
        bad = cc[~cc.result.astype(str).str.startswith("100")]
        print(f"失敗した API の呼び出し:{len(bad)} 個")
    if len(c) == 0:
        print("\n判定:サーキュレーターの値がない → 判定できない")
        return
    Lm, Km = float(c.L_s.median()), float(c.K.median())
    v = "遅れの実例になる" if Lm >= 15 else "むだ時間では実例にならない"
    print(f"\n判定:サーキュレーターの L の中央値 {Lm:.0f} 秒(n={len(c)})→ {v}")
    if Km < 2:
        print(f"注:K の中央値 {Km:.2f}℃ < 2℃ → 効きが小さすぎる。L は参考値")
    if len(hat):
        r = float(c.tau_s.median()) / float(hat.tau_s.median())
        print(f"副:τ の比(サーキュレーター / HAT)= {r:.2f} → {'効き方が遅い冷却' if r >= 2 else '効き方の遅さは HAT と同程度'}")


if __name__ == "__main__":
    main(Path(sys.argv[1]))

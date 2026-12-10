#!/usr/bin/env python3
"""H あり/なしを、マージンを振った交換関係の曲線で比べるシミュレーション(2026-12-10、experiments/20261210_sim_hcurve)。

実機役:箱の中の 8 台 + 箱の空気の状態 A(温度計 1 − 部屋)。ident2(昨夜の箱のデータ)で同定する。
  θ_i(t+1) = a_i θ_i + b_i u_i + e_i f_i + g_i A + d_i
  A(t+1)   = r A + s mean_i(θ_i) + d_A
制御側:実機と同じ FanController と control_params_box4.json、指令の遅れ 60 秒、82℃ で強制 ON。

  python scripts/sim_hcurve.py stage1   # 実機(ctrl2)の再現の確認
  python scripts/sim_hcurve.py stage2   # 曲線の比較
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts"))
from etc.control import ControlConfig, controller_from_dict  # noqa: E402
from run_experiment import expand_phases, split_mode  # noqa: E402

DT = 5.0
B = ROOT / "experiments" / "20261128_box_hcheck"
OUT = ROOT / "experiments" / "20261210_sim_hcurve" / "results"
HOSTS = [f"raspi{i}" for i in range(1, 9)]
ROLE = {f"r{i}": f"raspi{i}" for i in range(1, 9)}
NOISE = 0.3
TAMB = 20.5
DELAY_STEPS = 12  # 60 秒


def load5(exp: Path):
    tel = pd.read_csv(exp / "raw" / "telemetry.csv", low_memory=False)
    ev = pd.read_csv(exp / "events.csv")
    amb = pd.read_csv(exp / "raw" / "ambient.csv")
    amb["name"] = amb["name"].astype(str)
    room = amb[amb.name.str.contains("ハブ")].sort_values("ts")
    box = amb[amb.name.str.contains("温湿度計 1")].sort_values("ts")
    t0 = float(ev[ev.event == "phase_start"].ts.iloc[0])
    t1 = float(ev[ev.event.isin(["phase_end", "aborted"])].ts.max())
    n = int((t1 - t0) // DT)
    tk = t0 + np.arange(n) * DT + DT / 2
    Ta = np.interp(tk, room.ts, room.temperature)
    A = np.interp(tk, box.ts, box.temperature) - Ta
    D = {}
    for h in HOSTS:
        g = tel[tel.host == h]
        k = ((g.ts - t0) // DT).astype(int)
        D[h] = g[(k >= 0) & (k < n)].groupby(k).agg(T=("temp", "mean"), u=("cpu", "mean"), f=("fan", "mean"),
                                                     clk=("clock", "min")).reindex(range(n)).ffill().bfill()
    return D, Ta, A, t0


def fit_plant():
    D, Ta, A, _ = load5(B / "ident2")
    th = {h: D[h]["T"].to_numpy() - Ta for h in HOSTS}
    P = {"nodes": {}}
    for h in HOSTS:
        x, u, f = th[h], D[h].u.to_numpy() / 100, D[h].f.to_numpy()
        ok = D[h].clk.to_numpy() >= 1790e6
        m = ok[:-1] & ok[1:]
        cols = [x[:-1], u[:-1]] + ([f[:-1]] if f.max() > 0 else []) + [A[:-1], np.ones(len(x) - 1)]
        X = np.column_stack(cols)[m]
        y = x[1:][m]
        th_, *_ = np.linalg.lstsq(X, y, rcond=None)
        res = y - X @ th_
        if f.max() > 0:
            a, b, e, g, d = th_
        else:
            a, b, g, d = th_
            e = 0.0
        P["nodes"][h] = dict(a=a, b=b, e=e, g=g, d=d, sd=float(res.std()))
    mth = np.mean([th[h] for h in HOSTS], axis=0)
    X = np.column_stack([A[:-1], mth[:-1], np.ones(len(A) - 1)])
    (r, s, dA), *_ = np.linalg.lstsq(X, A[1:], rcond=None)
    res = A[1:] - X @ np.array([r, s, dA])
    P["A"] = dict(r=r, s=s, d=dA, sd=float(res.std()))
    return P


def risk_p_from_ident(sc: dict | None = None):
    """先読み 90 秒の間に負荷が 0.25 以上上がる割合(同定の負荷の表から。評価とは別のデータ)。"""
    if sc is None:
        sc = json.loads((B / "ident2" / "config.json").read_text())["scenario"]
    ph = expand_phases(sc["phases"])
    seq = {r: [] for r in ROLE}
    cur = {r: 0 for r in ROLE}
    for p in ph:
        for r, v in p.get("load", {}).items():
            cur[r] = int(v)
        steps = int(p.get("duration_s", p.get("max_s", 0)) // DT)
        for r in ROLE:
            seq[r] += [cur[r] / 4] * steps
    m = int(90 // DT)
    hits = []
    for r in ROLE:
        if r == "r5":
            continue
        u = np.array(seq[r])
        for k in range(len(u) - m):
            hits.append(u[k + 1:k + m + 1].max() - u[k] >= 0.25)
    return float(np.mean(hits))


class Sim:
    def __init__(self, plant, cparams, cfg0: ControlConfig, T0: dict, A0: float, seed: int):
        self.P, self.C, self.cfg0 = plant, cparams, cfg0
        self.rng = np.random.default_rng(seed)
        self.th = {h: T0[h] - TAMB for h in HOSTS}
        self.A = A0
        self.load = {h: 0 for h in HOSTS}
        self.applied = {h: 0 for h in HOSTS}
        self.f_eff = {h: 0.0 for h in HOSTS}
        self.ctrl, self.mode, self.cmd, self.pending = {}, {}, {}, []
        self.k = 0
        self.log = []

    def set_phase(self, ph: dict):
        for r, v in ph.get("load", {}).items():
            self.load[ROLE[r]] = int(v)
        for r, v in ph.get("fan", {}).items():
            h = ROLE[r]
            self.pending = [x for x in self.pending if x[1] != h]
            if isinstance(v, str):
                base, cfg = split_mode(v, self.cfg0)
                self.ctrl[h] = controller_from_dict(base, self.C["nodes"][h], cfg)
                self.mode[h] = v + f"#{self.k}"
                self.cmd[h] = 0
                self.applied[h] = 0
            else:
                self.ctrl.pop(h, None)
                self.mode[h] = None
                self.cmd[h] = int(v)
                self.applied[h] = int(v)

    def step(self, phase: str):
        T_meas = {h: self.th[h] + TAMB + self.rng.normal(0, NOISE) for h in HOSTS}
        u = {h: min(1.0, self.load[h] * 0.25 + 0.01) for h in HOSTS}
        for h, c in self.ctrl.items():
            nb = self.C["nodes"][h].get("neighbors")
            T_nbr = float(np.mean([T_meas[x] for x in nb])) if nb else None
            d = c.step(self.k * DT, T_meas[h], u[h], self.f_eff[h], TAMB, T_nbr)
            if d.fan != self.cmd[h]:
                self.cmd[h] = d.fan
                self.pending.append((self.k + DELAY_STEPS, h, d.fan, self.mode[h]))
        due = [x for x in self.pending if x[0] <= self.k]
        self.pending = [x for x in self.pending if x[0] > self.k]
        for _, h, v, mode in due:
            if self.mode.get(h) == mode:
                self.applied[h] = v
        mean_th = float(np.mean(list(self.th.values())))
        new = {}
        for h in HOSTS:
            p = self.P["nodes"][h]
            f = 1.0 if self.th[h] + TAMB >= 82 else float(self.applied[h])
            self.f_eff[h] = f
            new[h] = (p["a"] * self.th[h] + p["b"] * u[h] + p["e"] * f + p["g"] * self.A + p["d"]
                      + self.rng.normal(0, p["sd"]))
            self.log.append((self.k, phase, h, T_meas[h], f, self.load[h]))
        pa = self.P["A"]
        self.A = pa["r"] * self.A + pa["s"] * mean_th + pa["d"] + self.rng.normal(0, pa["sd"])
        self.th = new
        self.k += 1

    def run(self, phases):
        for ph in phases:
            self.set_phase(ph)
            for _ in range(int(ph["duration_s"] // DT)):
                self.step(ph["name"])
        return pd.DataFrame(self.log, columns=["k", "phase", "host", "T", "fan", "load"])


def summarize(log: pd.DataFrame):
    m = log.phase.str.extract(r"^c(\d+)_(.+)_s\d+$")
    log = log.assign(round=m[0], cond=m[1]).dropna(subset=["cond"])
    log = log[log.host != "raspi5"]
    g = log.groupby(["cond", "round", "host"]).agg(duty=("fan", "mean"), over80=("T", lambda s: (s > 80).sum() * DT))
    return g.groupby("cond").agg(duty=("duty", "mean"), over80_s=("over80", "sum")).assign(duty=lambda d: d.duty * 100)


def start_state():
    D, Ta, A, _ = load5(B / "ctrl2")
    return {h: float(D[h]["T"].iloc[0]) for h in HOSTS}, float(A[0])


def setup():
    plant = fit_plant()
    cparams = json.loads((ROOT / "scripts" / "control_params_box4.json").read_text())
    sc = json.loads((ROOT / "scripts" / "scenarios" / "box_hcheck_d60.json").read_text())
    cfg0 = ControlConfig(**sc["control"])
    return plant, cparams, sc, cfg0


def stage1():
    plant, cparams, sc, cfg0 = setup()
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "plant.json").write_text(json.dumps(plant, indent=1, default=float))
    T0, A0 = start_state()
    phases = expand_phases(sc["phases"])
    res = []
    for seed in (0, 1):
        s = summarize(Sim(plant, cparams, cfg0, T0, A0, seed).run(phases))
        res.append(s.assign(seed=seed))
    sim = pd.concat(res).groupby(level=0).mean()
    real = {"threshold": (45.29, 2088.0), "pnoh": (43.00, 2026.0), "proposed": (47.34, 1667.0)}
    rows = []
    for c, (rd, ro) in real.items():
        sd, so = sim.loc[c, "duty"], sim.loc[c, "over80_s"]
        ok = abs(sd - rd) <= 5 and 0.5 <= so / ro <= 2
        rows.append(dict(cond=c, real_duty=rd, sim_duty=round(sd, 1), real_over80=ro, sim_over80=round(so),
                         ratio=round(so / ro, 2), ok=ok))
    df = pd.DataFrame(rows)
    df.to_csv(OUT / "stage1.csv", index=False)
    print("実機役:", json.dumps({h: {k: round(v, 3) for k, v in p.items()} for h, p in plant["nodes"].items()}))
    print("箱の空気:", {k: round(v, 4) for k, v in plant["A"].items()})
    print(df.to_string(index=False))
    print("再現:", "できた" if df.ok.all() else "できない")


def block_phases(sc, mode_str: str):
    """1 つの設定を、実機と同じ負荷の表で 2 巡(間に 12 分の休み)。"""
    ph = expand_phases(sc["phases"])
    blk = [p for p in ph if p["name"].startswith("c1_proposed_s")]
    rest = next(p for p in ph if p["name"] == "c1_proposed_rest")
    out = [ph[0]]
    for r in (1, 2):
        for i, p in enumerate(blk):
            q = {**p, "name": p["name"].replace("c1_proposed", f"c{r}_X")}
            if i == 0:
                q["fan"] = {k: mode_str for k in p["fan"]}
            out.append(q)
        out.append({**rest, "name": f"c{r}_X_rest"})
    return out


def curve_ratio(P: pd.DataFrame, N: pd.DataFrame):
    """H ありの各点の稼働で H なしの曲線を読み、比の中央値。"""
    N = N.sort_values("duty")
    ratios, small = [], []
    for _, r in P.iterrows():
        if not (N.duty.min() <= r.duty <= N.duty.max()):
            continue
        n80 = float(np.interp(r.duty, N.duty, N.over80_s))
        if n80 < 60:
            small.append((round(r.duty, 1), round(r.over80_s), round(n80)))
            continue
        ratios.append(r.over80_s / n80)
    return (float(np.median(ratios)) if ratios else float("nan")), ratios, small


def stage2():
    plant, cparams, sc, cfg0 = setup()
    OUT.mkdir(parents=True, exist_ok=True)
    T0, A0 = start_state()
    p = risk_p_from_ident()
    print(f"負荷リスクの p(ident2 の負荷の表から)= {p:.3f}")
    settings = []
    for dm in (0, 0.5, 1, 2, 3, 4, 6):
        settings += [("fixed", "H", dm, f"proposed@delta_margin={dm}"),
                     ("fixed", "noH", dm, f"proposed@delta_margin={dm},use_h=0")]
    for eps in (0.005, 0.01, 0.02, 0.05, 0.1, 0.2):
        settings += [("risk", "H", eps, f"proposed_risk@risk_eps={eps},risk_p={p:.3f}"),
                     ("risk", "noH", eps, f"proposed_risk@risk_eps={eps},risk_p={p:.3f},use_h=0")]
    for ton in range(60, 79, 2):
        settings += [("threshold", "-", ton, f"threshold@t_on={ton},t_off={ton - 5}")]
    rows = []
    for fam, h, val, mode in settings:
        res = []
        for seed in (0, 1):
            s = summarize(Sim(plant, cparams, cfg0, T0, A0, seed).run(block_phases(sc, mode)))
            res.append(s.loc["X"])
        r = pd.DataFrame(res).mean()
        rows.append(dict(family=fam, H=h, value=val, duty=round(r.duty, 2), over80_s=round(r.over80_s, 1)))
        print(rows[-1], flush=True)
    df = pd.DataFrame(rows)
    df.to_csv(OUT / "stage2.csv", index=False)
    lines = [f"p = {p:.3f}"]
    for fam in ("fixed", "risk"):
        P, N = df[(df.family == fam) & (df.H == "H")], df[(df.family == fam) & (df.H == "noH")]
        med, ratios, small = curve_ratio(P, N)
        v = ("H で交換関係が良くなる" if med <= 0.7 else "良くならない" if med >= 1.0 else "はっきりしない") \
            if med == med else "比べられない"
        lines.append(f"{fam}: 比の中央値 {med:.2f}(比 {np.round(ratios, 2).tolist()}、"
                     f"H なしが 60 秒未満の点 {small})→ {v}")
    txt = "\n".join(lines)
    (OUT / "judge.txt").write_text(txt + "\n")
    print(txt)


if __name__ == "__main__":
    {"stage1": stage1, "stage2": stage2}[sys.argv[1]]()

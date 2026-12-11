#!/usr/bin/env python3
"""SwitchBot のサーキュレーター(Battery Circulator Fan、「知念研サーキュレーター」)を Web API v1.1 で操作する(収集用 PC で実行)。

  python scripts/circulator.py status
  python scripts/circulator.py on --speed 100      # 直進モード・風量 100 で ON
  python scripts/circulator.py off
  python scripts/circulator.py follow --exp experiments/XXX/resp   # run_experiment.py と並べて動かす

follow:<exp>/events.csv の phase_start を見て、フェーズ名が "circ_on" で始まれば ON、"circ_off" で始まれば OFF を送る。
送った時刻と API が返した時刻を <exp>/circulator.csv に追記する(生ログ)。run_experiment.py が終わったら OFF にして終わる。
トークンは ambient_logger.py と同じ .env(SWITCHBOT_TOKEN / SWITCHBOT_SECRET)。2026-12-11 作成。
"""
from __future__ import annotations

import argparse
import csv
import json
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from ambient_logger import API, auth_headers, get, load_env  # noqa: E402

DEVICE_TYPE = "Battery Circulator Fan"


def find_device(token: str, secret: str) -> str:
    devs = [d for d in get("/devices", token, secret).get("deviceList", []) if d.get("deviceType") == DEVICE_TYPE]
    if len(devs) != 1:
        raise SystemExit(f"サーキュレーターが 1 台に決まらない:{devs}")
    return devs[0]["deviceId"]


def command(did: str, token: str, secret: str, cmd: str, param="default") -> dict:
    body = json.dumps({"command": cmd, "parameter": param, "commandType": "command"}).encode()
    req = urllib.request.Request(f"{API}/devices/{did}/commands", data=body, method="POST",
                                 headers=auth_headers(token, secret))
    with urllib.request.urlopen(req, timeout=10) as r:
        return json.loads(r.read())


def turn(did, token, secret, on: bool, speed: int) -> list[tuple[str, float, float, str]]:
    """(コマンド, 送った時刻, 返った時刻, 結果) のリスト。ON は 風量 → ON の順(ON の瞬間から決めた風量で回す)。"""
    plan = [("setWindMode", "direct"), ("setWindSpeed", str(speed)), ("turnOn", "default")] if on \
        else [("turnOff", "default")]
    out = []
    for cmd, p in plan:
        t0 = time.time()
        try:
            r = command(did, token, secret, cmd, p)
            res = f"{r.get('statusCode')} {r.get('message', '')}"
        except Exception as e:  # 失敗も記録して続ける
            res = f"error {e}"
        out.append((f"{cmd}:{p}", t0, time.time(), res))
    return out


def follow(exp: Path, did, token, secret, speed: int):
    ev = exp / "events.csv"
    log = exp / "circulator.csv"
    new = not log.exists()
    fp = open(log, "a", newline="")
    w = csv.writer(fp)
    if new:
        w.writerow(["phase", "command", "ts_send", "ts_reply", "result"])
    seen = 0

    def run_alive() -> bool:
        return subprocess.run(["pgrep", "-f", f"run_experiment.py.*--out {exp}( |$)"],
                              capture_output=True).returncode == 0

    while not ev.exists():
        time.sleep(1)
    while True:
        rows = list(csv.DictReader(open(ev, newline="")))
        for r in rows[seen:]:
            if r["event"] == "phase_start" and r["phase"].startswith(("circ_on", "circ_off")):
                for row in turn(did, token, secret, r["phase"].startswith("circ_on"), speed):
                    w.writerow([r["phase"], *row])
                fp.flush()
            if r["event"] in ("end", "aborted", "interrupted"):
                for row in turn(did, token, secret, False, speed):
                    w.writerow(["end", *row])
                fp.close()
                return
        seen = len(rows)
        if not run_alive() and seen > 0:
            for row in turn(did, token, secret, False, speed):
                w.writerow(["run_experiment が終了", *row])
            fp.close()
            return
        time.sleep(0.5)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("action", choices=["status", "on", "off", "follow"])
    ap.add_argument("--speed", type=int, default=100, help="風量 1〜100")
    ap.add_argument("--exp", type=Path)
    ap.add_argument("--env", default=str(Path(__file__).resolve().parents[1] / ".env"))
    a = ap.parse_args()
    env = load_env(Path(a.env))
    token, secret = env["SWITCHBOT_TOKEN"], env["SWITCHBOT_SECRET"]
    did = find_device(token, secret)
    if a.action == "status":
        print(get(f"/devices/{did}/status", token, secret))
    elif a.action in ("on", "off"):
        for row in turn(did, token, secret, a.action == "on", a.speed):
            print(row)
    else:
        follow(a.exp, did, token, secret, a.speed)


if __name__ == "__main__":
    main()

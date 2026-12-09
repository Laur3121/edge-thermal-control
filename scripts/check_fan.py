"""ファンの効きの確認:同じ負荷をかけ、ファンを OFF → ON → OFF → ON と切り替えて温度の変化を比べる(収集用 PC で実行)。

例: python scripts/check_fan.py --hosts raspi5 raspi7 --out experiments/20261209_r5_fan_check
先に各ノードの etc-agent を起動しておく。終了時は負荷 0・ファンは OS の自動制御に戻す(指令 2)。
"""
import argparse
import csv
import json
import time
from pathlib import Path

import paho.mqtt.client as mqtt


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--hosts", nargs="+", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--broker", default="localhost")
    ap.add_argument("--load", type=int, default=2, help="負荷をかけるコア数")
    ap.add_argument("--phases", nargs="+", default=["0:240", "1:150", "0:100", "1:80"], help="ファン:秒")
    args = ap.parse_args()
    out = Path(args.out)
    (out / "raw").mkdir(parents=True, exist_ok=True)
    path = out / "raw" / "telemetry.csv"
    if path.exists():
        raise SystemExit(f"{path} がすでにある(生ログは上書きしない)")

    rows = []

    def on_message(client, userdata, msg):
        r = json.loads(msg.payload)
        r["recv_ts"] = time.time()
        rows.append(r)

    try:
        c = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2)
    except AttributeError:
        c = mqtt.Client()
    c.on_message = on_message
    c.connect(args.broker)
    c.subscribe([(f"etc/{h}/telemetry", 0) for h in args.hosts])
    c.loop_start()

    def send(kind, v):
        for h in args.hosts:
            c.publish(f"etc/{h}/{kind}/set", str(v), qos=1)

    marks = []
    try:
        for p in args.phases:
            fan, sec = (int(x) for x in p.split(":"))
            t0 = time.time()
            marks.append((t0, fan, sec))
            while time.time() - t0 < sec:  # 指令が 10 秒途絶えると強制 ON になるので送り続ける
                send("load", args.load)
                send("fan", fan)
                time.sleep(2)
    finally:
        for _ in range(3):
            send("load", 0)
            send("fan", 2)
            time.sleep(1)
        c.loop_stop()
        if rows:
            keys = ["recv_ts"] + [k for k in rows[0] if k != "recv_ts"]
            with path.open("w", newline="") as f:
                w = csv.DictWriter(f, keys, extrasaction="ignore")
                w.writeheader()
                w.writerows(rows)

    def at(h, t, w=5):
        v = [float(r["temp"]) for r in rows if r["host"] == h and abs(r["recv_ts"] - t) <= w]
        return sum(v) / len(v) if v else float("nan")

    for h in args.hosts:
        for t0, fan, sec in marks:
            a, b, e = at(h, t0), at(h, t0 + 60), at(h, t0 + sec - 5)
            print(f"{h} fan={'ON ' if fan else 'OFF'} {sec:4d}s  開始 {a:.1f}  60秒後 {b:.1f} ({b - a:+.1f})  終わり {e:.1f} ℃")
        fs = sum(int(r.get("failsafe") or 0) for r in rows if r["host"] == h)
        print(f"{h} 強制 ON {fs} 行、記録 {sum(r['host'] == h for r in rows)} 行")


if __name__ == "__main__":
    main()

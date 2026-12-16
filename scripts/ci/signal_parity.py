"""Lab 02. Compare compiled MQL5 decisions with entry_path using sealed synthetic M15 inputs."""
import argparse
import csv
import hashlib
import json
import math
from pathlib import Path

import entry_path
from market_structure import Bar

INPUT = "marketiris-parity-bars.csv"
OUTPUT = "marketiris-parity-native.csv"
WINDOW = 107
SIZE = 320
DIGESTS = (
    "37c3d16d39228ec9320cbf26faba56bd7a1c39409c1494c4cef4d9d2fe11c437",
    "ebb0d4a80628a0806da723b9eab825f305f51c685e05151135add04121f523bb",
)
# Fixed local bar indices. The second sample contains a missing interval at 180.
CROSSES = (
    {110:1, 130:-1, 150:1, 170:-1, 190:1, 210:-1, 230:1, 250:-1, 270:1, 290:-1, 310:1},
    {127:-1, 156:1, 185:-1, 214:1, 243:-1, 272:1, 301:-1},
)
INSTRUMENT = dict(tick_size=.01, digits=2, min_distance=0.)


def require(ok, message):
    if not ok:
        raise ValueError(message)


def fixture(block):
    period = (40, 58)[block]
    rows = []
    for i in range(SIZE):
        t = 1704067200 + block*864000 + i*900 + (900 if block and i >= 180 else 0)
        price = 200000 + abs(i % period - period//2)*25 + ((i*17 + block*13) % 7)*5
        rows.append((t, price, price+35+(i % 5)*5, price-30-(i % 3)*10))
    return rows


def payload(blocks):
    parts = []
    require(len(blocks) == 2, "Two separate fixture blocks required")
    require(blocks[0][-1][0] < blocks[1][0][0], "Overlapping fixture calendars")
    for rows, digest in zip(blocks, DIGESTS):
        raw = "".join("%d,%d,%d,%d\n" % r for r in rows).encode("ascii")
        require(hashlib.sha256(raw).hexdigest() == digest, "Changed fixture")
        parts.append(raw)
    return b"".join(parts).replace(b"\n", b"\r\n")


def reference(rows, block):
    bars = [Bar(t, c/100, h/100, l/100, c/100) for t,c,h,l in rows]
    for i in range(WINDOW-1, SIZE):
        window = bars[i-WINDOW+1:i+1]
        decision = entry_path.signal(window, WINDOW-1)
        gap = block == 1 and 180 <= i < 203
        require((decision is None) == gap, f"Unexpected lab eligibility at {block}/{i}")
        action = CROSSES[block].get(i, 0)
        if gap:
            yield i, window[-1].t, action, None
            continue
        require(decision["ema"] == action, f"Lab cross changed at {block}/{i}")
        closes = [b.close for b in window]
        fast, slow = (entry_path.ema_pair(closes, n)[1] for n in (9,21))
        atr = decision["atr"]
        bid = window[-1].close
        levels = entry_path.stops(action, bid, (rows[i][1]+15)/100, atr, INSTRUMENT) if action else (0.,0.,0.)
        require(levels is not None, "Lab rejected synthetic levels")
        yield i, window[-1].t, action, (fast, slow, atr, *levels)


def compare(blocks, native):
    payload(blocks)
    stream = iter(native)
    summaries = []
    for block, bars in enumerate(blocks):
        counts = dict(buy=0, sell=0, none=0, excluded_gap=0, native_cross_in_gap=0)
        for i, t, action, expected in reference(bars, block):
            row = next(stream, None)
            label = f"{block}/{i}"
            require(row is not None and len(row) == 10, "Missing or malformed native row "+label)
            require(tuple(map(int, row[:4])) == (block,i,t,action), "Native identity or action mismatch "+label)
            actual = tuple(map(float, row[4:]))
            require(all(map(math.isfinite, actual)), "Invalid native metric "+label)
            if expected is None:
                counts["excluded_gap"] += 1
                counts["native_cross_in_gap"] += int(action != 0)
                continue
            for key, x, y in zip(("fast","slow","atr","entry","sl","tp"), actual, expected):
                require(abs(x-y) <= 1e-8, f"{key} mismatch at {label}")
            counts[{0:"none",1:"buy",-1:"sell"}[action]] += 1
        summaries.append(counts)
    require(next(stream, None) is None, "Unexpected extra native decision")
    return dict(schema=1, fixture_sha256=DIGESTS, synthetic=True, actual_trades=False,
                blocks=summaries, shared_inputs="MATCH", eligibility="DIFFERS_ON_GAPS",
                full_execution_parity_proven=False)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("mode", choices=["prepare","check"])
    parser.add_argument("folder", type=Path)
    parser.add_argument("--report", type=Path)
    args = parser.parse_args()
    blocks = [fixture(0), fixture(1)]
    raw = payload(blocks)
    source, result = args.folder/INPUT, args.folder/OUTPUT
    if args.mode == "prepare":
        require(not result.exists(), "Stale native parity output")
        with source.open("xb") as f:
            f.write(raw)
        return
    require(args.report and source.read_bytes() == raw, "Report path and frozen input required")
    with result.open(encoding="ascii", newline="") as f:
        report = compare(blocks, csv.reader(f))
    with args.report.open("x", encoding="utf-8") as f:
        json.dump(report, f, indent=2, allow_nan=False)
    print("M15 PARITY:", json.dumps(report))


if __name__ == "__main__":
    main()

"""08R-01 fixed development frame. No quote responses, entry rules or future filters."""
from collections import Counter
import hashlib
import json
from pathlib import Path
import subprocess

import market_structure as ms
import tight_channel as tight
import trading_range as ranges

DIGEST = "22a905872ff1063144bdc3a7602e2adbdd5ca9b114a2eff001c5d8c3c7a944bc"
WIDTH = 40
SEED = 3801
NEGATIVES = 25


def source_digest(days):
    dev = [r for r in days if r["day"][:7] in ms.MONTHS]
    if [r["day"] for r in dev] != list(ms.expected_dates()):
        raise ValueError("Invalid 08R date inventory")
    lines = "".join(f"{r['day']} {r['bar_sha256']} {r['tick_sha256']}\n" for r in dev)
    return hashlib.sha256(lines.encode("ascii")).hexdigest()


def group(t, r):
    if t in tight.NARROW:
        return "both" if r in ranges.RANGE else "tight_only"
    return "range_only" if r in ranges.RANGE else "neither"


def frame(bars, rng):
    """Emit disjoint endpoints, counting excluded starts separately from grid thinning."""
    ts, rs = tight.labels(bars), ranges.labels(bars)
    counts, grid = Counter(), []
    start = 0
    for i, bar in enumerate(bars):
        if not i or bar.t != bars[i-1].t + 300:
            start = i
            first = start + WIDTH - 1 + int(rng.integers(WIDTH))
        if ts[i] is None or rs[i] is None:
            continue
        r = rs[i][0]
        counts[group(ts[i], r)] += 1
        counts["common"] += 1
        if i - start + 1 < WIDTH:
            counts["short_context"] += 1
            continue
        if i >= first and (i-first) % WIDTH == 0:
            grid.append((i, ts[i], r))
    return counts, grid


def choose(grid, rng):
    negative = [i for i,t,r in grid if group(t,r) == "neither"]
    n = min(NEGATIVES, len(negative))
    keep = set(rng.choice(negative, size=n, replace=False)) if n else set()
    for i,t,r in grid:
        if group(t,r) != "neither":
            yield i,t,r,1.0
        elif i in keep:
            yield i,t,r,len(negative)/n


def normalized(window, r):
    """Quantized silhouette on a per-chart scale. No absolute prices or epochs."""
    low, high = min(b.low for b in window), max(b.high for b in window)

    def scale(p):
        return round(100*(p-low)/(high-low), 2) if high > low else 50.0

    candles = [[scale(p) for p in (b.open,b.high,b.low,b.close)] for b in window]
    levels = None
    if r in ranges.RANGE:
        prior = window[-22:-1]
        levels = [scale(min(b.low for b in prior)), scale(max(b.high for b in prior))]
    return candles, levels


def sample(months):
    import numpy as np
    rng = np.random.Generator(np.random.PCG64(SEED))
    frames = {m: frame(months[m],rng) for m in ms.MONTHS}
    summary, cases = {}, []
    for m,(counts,grid) in frames.items():
        strata = Counter(group(t,r) for i,t,r in grid)
        kept = list(choose(grid,rng))
        selected = Counter(group(t,r) for i,t,r,w in kept)
        summary[m] = dict(common=dict(counts), grid=dict(strata), selected=dict(selected),
                          total=len(kept), population=len(grid))
        for i,t,r,w in kept:
            window = months[m][i-WIDTH+1:i+1]
            candles, levels = normalized(window,r)
            week = (window[-1].t//86400+3)//7
            cases.append(dict(month=m, week=week, weight=w, tight=t, range=r,
                              bars=candles, bounds=levels))
    return summary, cases


def prepare(source, structural, days):
    result = dict(schema=1, seed=SEED, width=WIDTH, negatives_per_month=NEGATIVES,
                  observed_development_only=True, automatic_promotion=False,
                  accuracy=None, human_votes=0)
    gates = structural["data_gates"]
    if set(gates) != set(ms.MONTHS) or not all(g["pass_gate"] for g in gates.values()):
        return dict(**result,status="DATA_INADEQUATE"), []
    digest = source_digest(days)
    if digest != DIGEST:
        return dict(**result,status="SOURCE_MISMATCH",source_digest=digest), []
    months = {m: ms.complete_bars(source.minutes[m],300)[0] for m in ms.MONTHS}
    summary, cases = sample(months)
    return dict(**result,status="AWAITING_HUMAN_REVIEW",source_digest=digest,
                monthly=summary, sample_size=len(cases)), cases


def seal(cases, certificate):
    """CMS envelope for a private offline review. Only ciphertext can reach disk."""
    payload = json.dumps(dict(protocol="08R-01",source=DIGEST,cases=cases),
                         allow_nan=False, separators=(",",":")).encode()
    return subprocess.run(["openssl","cms","-encrypt","-binary","-aes-256-gcm",
                           "-outform","DER",str(certificate)], input=payload,
                          stdout=subprocess.PIPE, check=True, timeout=30).stdout


def write_report(folder, commit, source, structural, days):
    result, cases = prepare(source,structural,days)
    result["source_commit"] = commit
    cert = Path(__file__).with_name("08r01-review.crt")
    if cases and cert.is_file():
        sealed = seal(cases,cert)
        result["envelope_sha256"] = hashlib.sha256(sealed).hexdigest()
        (folder/"08r01-review.cms").write_bytes(sealed)
    (folder/"cycle-audit.json").write_text(json.dumps(result,indent=2,allow_nan=False)+"\n",
                                           encoding="utf-8")
    return ["", "## 08R-01 blind M5 construct audit", "",
            f"Status: **{result['status']}**. Selected: {len(cases)}. No recognition score or trading approval."]

"""09A: one sealed, prospective M15 quote comparison. No account or order access."""
import hashlib
import io
import json
import subprocess
import zipfile
from datetime import datetime, timezone
from itertools import groupby
from pathlib import Path

import data_audit as audit
import entry_path as paths
import market_structure as market
import prospective_batch as batch

PROTOCOL = "3c34ecc76a3fa83e957e14149c3dd82c61304267"
DAYS = tuple(audit.days("2026-12-17", "2027-02-10"))
UNSEAL = datetime(2027, 2, 17, 1, tzinfo=timezone.utc)
REPO = "DenaSon/market-iris"
INSTRUMENT = dict(point=.01, tick_size=.01, digits=2, min_distance=0.0)


def api(endpoint, binary=False):
    data = subprocess.check_output(["gh", "api", f"repos/{REPO}/actions/{endpoint}"])
    return data if binary else json.loads(data)


def locate(day):
    name = f"marketiris-native-{day}"
    page = api(f"artifacts?name={name}&per_page=100")
    if page["total_count"] != 1 or len(page["artifacts"]) != 1:
        raise ValueError(f"{day}: missing or ambiguous archive")
    item = page["artifacts"][0]
    if item["expired"] or item["name"] != name:
        raise ValueError(f"{day}: invalid archive identity")
    run = item["workflow_run"]
    return dict(artifact=int(item["id"]), run_id=str(int(run["id"])), source_commit=run["head_sha"])


def producing_attempt(day, source, attempt):
    # A later rerun can skip an existing archive. Check the original producer.
    if not isinstance(attempt, str) or not attempt.isascii() or not attempt.isdecimal() or int(attempt) < 1:
        raise ValueError(f"{day}: invalid attempt")
    run = api(f"runs/{int(source['run_id'])}/attempts/{int(attempt)}")
    if not (run["path"] == ".github/workflows/prospective-daily.yml"
            and run["head_branch"] == "master" and run["conclusion"] == "success"
            and run["event"] in ("schedule", "workflow_dispatch")
            and run["repository"]["full_name"] == REPO
            and str(run["id"]) == source["run_id"] and str(run["run_attempt"]) == attempt
            and run["head_sha"] == source["source_commit"]):
        raise ValueError(f"{day}: invalid collection run")
    return attempt


def load_day(day, source):
    import numpy as np
    raw = api(f"artifacts/{source['artifact']}/zip", binary=True)
    with zipfile.ZipFile(io.BytesIO(raw)) as archive:
        if sorted(archive.namelist()) != ["manifest.json", "native.npz"]:
            raise ValueError(f"{day}: unexpected archive contents")
        manifest = json.loads(archive.read("manifest.json"))
        payload = archive.read("native.npz")
    expected = dict(schema=1, day=day.isoformat(), server=audit.SERVER,
                    window_start=batch.START.isoformat(), window_end_exclusive=batch.END.isoformat(),
                    symbol="XAUUSD_o", chart_mode="bid", point=.01, smoke=False,
                    source_kind="native_history_retrieved_after_close", live_observation=False,
                    run_id=source["run_id"],
                    source_commit=source["source_commit"], native_sha256=hashlib.sha256(payload).hexdigest())
    if any(manifest.get(k) != v for k, v in expected.items()):
        raise ValueError(f"{day}: manifest or digest mismatch")
    source["run_attempt"] = producing_attempt(day, source, manifest["run_attempt"])
    batch.allowed_day(day, datetime.fromisoformat(manifest["captured_utc"]))
    with np.load(io.BytesIO(payload), allow_pickle=False) as data:
        rates, ticks = data["rates"], data["ticks"]
    row = audit.describe_day(day, rates, ticks, point=.01)
    status = batch.quality(row)
    if status == "QUALITY_INADEQUATE" or manifest["status"] != status or row != manifest["audit"]:
        raise ValueError(f"{day}: failed native re-audit")
    return (market.native_minutes(rates, ticks),
            tuple(ticks[k].copy() for k in ("time_msc", "bid", "ask")), expected["native_sha256"])


def metrics(studies):
    result = paths.summarize(studies, include_spread=True)["ema"]
    if result["retained"]:
        result["allowance_scenarios"] = [
            dict(extra_round_trip_r=cost, barrier_r=result["mean_barrier_r"]-cost,
                 horizon_r=result["mean_horizon_r"]-cost) for cost in (.05, .10)]
        result["delta_if_only_barriers_cost_extra_005r"] = result["mean_difference_r"]-.05
    return result


def compare(studies, empty):
    monthly = {month: metrics([study]) for month, study in studies.items()}
    pooled = metrics(list(studies.values()))
    omitted = {m: metrics([s for key, s in studies.items() if key != m]) for m in studies}
    weekdays = [d for d in DAYS if d.weekday() < 5]
    gates = dict(active_weekdays=sum(d not in empty for d in weekdays)/len(weekdays) >= .9,
                 pairs=pooled["retained"] >= 60, january=monthly["2027-01"]["retained"] >= 30,
                 segments=all(v["retained"] and v["path_fraction"] >= .85 for v in monthly.values()))
    checks = None
    verdict = "INCONCLUSIVE"
    if all(gates.values()):
        checks = dict(positive_delta=pooled["mean_difference_r"] > 0,
                      survives_allowance=pooled["mean_barrier_r"] > .05,
                      stable_delta=all(v["mean_difference_r"] > 0 for v in omitted.values()))
        verdict = "RESEARCH_LEAD_ONLY" if all(checks.values()) else "DO_NOT_ADVANCE"
    return dict(protocol=PROTOCOL, status=verdict, actual_trades=False, automatic_promotion=False,
                measured_execution_costs=False, spread_included=True, instrument_proxy=INSTRUMENT,
                empty_unverified=[d.isoformat() for d in empty], adequacy=gates, checks=checks,
                pooled=pooled, monthly=monthly, excluding_month=omitted)


def run():
    if datetime.now(timezone.utc) < UNSEAL:
        raise ValueError("09A sealed until 2027-02-17 01:00 UTC")
    import numpy as np
    sources = {d: locate(d) for d in DAYS}
    if len({s["artifact"] for s in sources.values()}) != len(DAYS):
        raise ValueError("Duplicate daily artifact")
    studies, empty = {}, []
    for month, group in groupby(DAYS, key=lambda d: d.isoformat()[:7]):
        minutes, parts = [], []
        for day in group:
            rows, part, digest = load_day(day, sources[day])
            sources[day]["native_sha256"] = digest
            if not rows:
                empty.append(day)
            minutes.extend(rows)
            parts.append(part)
        arrays = tuple(np.concatenate(column) for column in zip(*parts))
        studies[month] = paths.evaluate_month(minutes, arrays, INSTRUMENT, seconds=900)
        del arrays, parts
    return dict(compare(studies, empty), inventory={d.isoformat(): s for d, s in sources.items()})


if __name__ == "__main__":
    report = run()
    audit.write_json(Path("paired-exits.json"), report)
    print("09A paired quote study:", report["status"])

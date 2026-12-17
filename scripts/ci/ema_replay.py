"""Candidate 01. Chronological replay on the four audited development months."""
from collections import Counter
from datetime import datetime, timezone
from math import isclose, sqrt
from statistics import fmean, stdev

import entry_path
import market_structure as structure
from ema_sessions import bucket
from ema_sides import COSTS, metrics

START = 100.
RISK = .25
HORIZON = 7_200_000
DAY = 86_400_000


def day_key(ms):
    return datetime.fromtimestamp(int(ms)//1000, timezone.utc).date().isoformat()


class Equity:
    def __init__(self, cost):
        self.cost = cost
        self.balance = self.peak = START
        self.drawdown = 0.
        self.closes = {}

    def mark(self, times, path_r, closed):
        """Open marks are relative to the same pre-entry balance across all chunks."""
        import numpy as np
        marks = self.balance + RISK * (path_r - self.cost)
        highs = np.maximum.accumulate(np.maximum(marks, self.peak))
        self.peak = float(highs[-1])
        self.drawdown = max(self.drawdown, float(((highs-marks)/highs).max()))
        for i in np.r_[np.flatnonzero(np.diff(times//DAY)), len(times)-1]:
            self.closes[day_key(times[i])] = float(marks[i])
        if closed:
            self.balance = float(marks[-1])

    def summary(self, trades):
        levels = {}
        returns = []
        previous = START
        for day in structure.expected_dates():
            close = self.closes.get(day, previous)
            levels[day] = close
            returns.append(close/previous-1)
            previous = close
        values = [value-self.cost for month, value in trades]
        stats = metrics(values) if values else None
        if not (isclose(previous, self.balance) and
                isclose(previous, START + RISK * sum(values), abs_tol=1e-9)):
            raise ValueError("Unreconciled replay equity")
        monthly = {}
        for m in structure.MONTHS:
            sample = [v-self.cost for month,v in trades if month == m]
            monthly[m] = metrics(sample) if sample else None
        sd = stdev(returns)
        return dict(total=stats, monthly=monthly, daily_equity=levels,
                    return_pct=100*(previous/START-1), max_drawdown_pct=100*self.drawdown,
                    sharpe=sqrt(365)*fmean(returns)/sd if sd else None)


class Ledger:
    def __init__(self, overlap, shift_minutes=0):
        self.shift_minutes = shift_minutes
        self.overlap = overlap
        self.trades = []
        self.counts = Counter()
        self.curves = {k: Equity(v) for k,v in COSTS.items()}
        self.deadline = -1
        self.position = None
        self.last = None

    def in_session(self, stamp):
        # A shifted window is still on the original UTC date. Do not wrap midnight.
        shifted = stamp - self.shift_minutes * 60000
        return (shifted//DAY == stamp//DAY and
                bucket(datetime.fromtimestamp(shifted//1000, timezone.utc)) == "overlap")

    def enter(self, start, stamp, bid, ask, side, atr, instrument):
        self.counts["quoted"] += 1
        if self.overlap and not self.in_session(stamp):
            self.counts["session_blocked"] += 1
            return
        if self.position or stamp < self.deadline:
            self.counts["reserved"] += 1
            return
        if (ask-bid)/instrument["point"] > 30 + 1e-8:
            self.counts["spread_blocked"] += 1
            return
        levels = entry_path.stops(side, bid, ask, atr, instrument)
        if not levels:
            self.counts["invalid_stops"] += 1
            return
        self.counts["buy" if side == 1 else "sell"] += 1
        self.deadline = start + HORIZON
        self.position = (day_key(stamp)[:7], side, *levels)
        self.last = None

    def advance(self, arrays, first, stop):
        """Consume only quotes preceding the next decision, including its execution tick."""
        import numpy as np
        if self.position is None or stop <= first:
            return
        month, side, entry, sl, tp = self.position
        stamps, bids, asks = arrays
        times = stamps[first:stop]
        end = int(np.searchsorted(times, self.deadline))
        timed = end < len(times)
        times = times[:end+1]
        quotes = (bids if side == 1 else asks)[first:first+len(times)]
        path = side*(quotes-entry)/abs(entry-sl)
        target = abs(tp-entry)/abs(entry-sl)
        hits = np.flatnonzero((path <= -1.) | (path >= target))
        event = None
        if len(hits):
            i = int(hits[0])
            event = "stop" if path[i] < 0 else "target"
            times, path = times[:i+1], path[:i+1]
            path[-1] = min(path[-1], target)
        elif timed:
            event = "timeout"
        if self.last is not None and int(times[0])-self.last > 60000:
            self.counts["gaps_over_60s"] += 1
        self.counts["gaps_over_60s"] += int(np.count_nonzero(np.diff(times) > 60000))
        self.last = int(times[-1])
        for curve in self.curves.values():
            curve.mark(times, path, bool(event))
        if event:
            self.counts[event] += 1
            if self.last > self.deadline:
                self.counts["late_exit"] += 1
            self.trades.append((month, float(path[-1])))
            self.position = None

    def summary(self):
        if self.position:
            return dict(counts=dict(self.counts), unfinished=True)
        return dict(counts=dict(self.counts), unfinished=False,
                    scenarios={k:v.summary(self.trades) for k,v in self.curves.items()})


class Replay:
    def __init__(self, *, delay_ms=0, periods=(9, 21), shift_minutes=0, overlap_only=False):
        self.delay_ms = delay_ms
        self.periods = periods
        self.books = {} if overlap_only else {"all_hours": Ledger(False)}
        self.books["overlap"] = Ledger(True, shift_minutes)
        self.seen = []
        self.pending = []
        self.detected = self.missing = 0

    def month(self, month, minutes, arrays, instrument):
        """No lookahead eligibility. Consume an open position across monthly boundaries."""
        import numpy as np
        self.seen.append(month)
        bars, _, _ = structure.complete_bars(minutes)
        times, bids, asks = arrays
        events, self.pending = self.pending, []
        for i, bar in enumerate(bars):
            f = entry_path.signal(bars, i)
            if f and self.periods != (9, 21):
                closes = [b.close for b in bars[i-106:i+1]]
                fp, fast = entry_path.ema_pair(closes, self.periods[0])
                sp, slow = entry_path.ema_pair(closes, self.periods[1])
                f["ema"] = 1 if fp <= sp and fast > slow else -1 if fp >= sp and fast < slow else 0
            if f and f["ema"]:
                self.detected += 1
                events.append(((bar.t+900)*1000, f["ema"], f["atr"]))
        cursor = 0
        for start, side, atr in events:
            if day_key(start)[:7] > month:
                self.pending.append((start, side, atr))
                continue
            idx = int(np.searchsorted(times, start))
            if self.delay_ms and idx < len(times):
                idx = int(np.searchsorted(times, int(times[idx]) + self.delay_ms))
            if idx == len(times) or times[idx]-start >= 60000:
                self.missing += 1
                continue
            for book in self.books.values():
                book.advance(arrays, cursor, idx+1)
                book.enter(start, int(times[idx]), float(bids[idx]), float(asks[idx]),
                           side, atr, instrument)
            # If a new position opened, include its entry mark. An older position
            # that is still open has already consumed this tick.
            for book in self.books.values():
                if book.position and book.last is None:
                    book.advance(arrays, idx, idx+1)
            cursor = idx+1
        for book in self.books.values():
            book.advance(arrays, cursor, len(times))

    def report(self, structural):
        out = dict(schema=1, status="INCONCLUSIVE", observed_development_only=True,
                   simulated=True, actual_trades=False, automatic_promotion=False,
                   initial_equity=START, fixed_risk=RISK, extra_cost_r=COSTS)
        if (tuple(self.seen) != structure.MONTHS or
                not all(structural["data_gates"][m]["pass_gate"] for m in structure.MONTHS)):
            return dict(out, reason="data_gate")
        out.update(detected=self.detected, missing_quote=self.missing, beyond_sample=len(self.pending),
                   ledgers={k:v.summary() for k,v in self.books.items()})
        if "all_hours" not in self.books:
            return dict(out, status="DIAGNOSTIC_ONLY")
        return dict(out, **decision(out["ledgers"]))


def decision(ledgers):
    for book in ledgers.values():
        if book["unfinished"]:
            return dict(status="INCONCLUSIVE", reason="open_position")
        primary = book["scenarios"]["primary"]
        if (not primary["total"] or primary["total"]["profit_factor"] is None
                or primary["sharpe"] is None):
            return dict(status="INCONCLUSIVE", reason="undefined_metrics")
    ref = ledgers["all_hours"]["scenarios"]["primary"]["total"]
    candidate = ledgers["overlap"]["scenarios"]
    main = candidate["primary"]
    stats, months = main["total"], main["monthly"].values()
    if stats["n"] < 30 or any(not v or v["n"] < 5 for v in months):
        return dict(status="INCONCLUSIVE", reason="sample_floor")
    tests = dict(pf=stats["profit_factor"] >= 1.30, positive=stats["sum_r"] > 0,
                 stable=sum(v["sum_r"] > 0 for v in months) >= 3,
                 drawdown=main["max_drawdown_pct"] <= 5, better=stats["mean_r"] > ref["mean_r"],
                 stress=candidate["stress"]["total"]["sum_r"] > 0)
    return dict(status="REPLAY_LEAD_ONLY" if all(tests.values()) else "DO_NOT_ADVANCE", checks=tests)


def lines(out):
    def fmt(x):
        return "n/a" if x is None else f"{x:.5f}"

    result = ["", "### Candidate 01 (simulated quotes, observed dates only)",
              out["status"] + " " + str(out.get("reason", out.get("checks", ""))),
              "Fixed risk 0.25 per initial 100. Extra costs 0, 0.05 and 0.10 R.",
              "", "|Window|Cost|N|Sum R|Mean R|PF|Win %|Loss run|Net %|Max DD %|Sharpe|",
              "|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|"]
    for name, book in out.get("ledgers", {}).items():
        for key, scenario in book.get("scenarios", {}).items():
            v = scenario["total"]
            if v:
                result.append(f"|{name}|{key}|{v['n']}|{fmt(v['sum_r'])}|{fmt(v['mean_r'])}|"
                              f"{fmt(v['profit_factor'])}|{fmt(100*v['win_rate'])}|{v['max_consecutive_losses']}|"
                              f"{fmt(scenario['return_pct'])}|{fmt(scenario['max_drawdown_pct'])}|{fmt(scenario['sharpe'])}|")
    for name, book in out.get("ledgers", {}).items():
        result.append(f"\n{name} diagnostics {book['counts']}")
        for key, scenario in book.get("scenarios", {}).items():
            result.append(f"\n{name} {key} monthly R " + " ".join(
                f"{m}={fmt(v['sum_r'])}({v['n']})" if v else f"{m}=empty"
                for m,v in scenario["monthly"].items()))
    return result

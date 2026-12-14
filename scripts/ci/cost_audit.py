"""Audit native tester deals and entry execution; research only, no trading calls."""
import argparse
import csv
import json
import re
from datetime import datetime
from decimal import Decimal, InvalidOperation
from html.parser import HTMLParser
from pathlib import Path

ZERO = Decimal("0")
CENT = Decimal("0.02")
TRADE_TYPES = {"DEAL_TYPE_BUY", "DEAL_TYPE_SELL"}
COMMISSION_TYPES = {
    "DEAL_TYPE_COMMISSION", "DEAL_TYPE_COMMISSION_DAILY",
    "DEAL_TYPE_COMMISSION_MONTHLY", "DEAL_TYPE_COMMISSION_AGENT_DAILY",
    "DEAL_TYPE_COMMISSION_AGENT_MONTHLY",
}


def number(value):
    try:
        n = Decimal(str(value).replace(" ", "").replace("\u00a0", ""))
    except InvalidOperation as exc:
        raise ValueError(f"Invalid numeric evidence: {value!r}") from exc
    if not n.is_finite():
        raise ValueError("Nonfinite numeric evidence")
    return n


def integer(value):
    n = number(value)
    if n != n.to_integral_value() or n < 0:
        raise ValueError("Invalid count")
    return int(n)


def close_enough(a, b, label):
    if abs(a - b) > CENT:
        raise ValueError(f"{label} mismatch: {a} versus {b}")


def csv_rows(path, fields):
    with path.open(encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream, delimiter=";")
        if reader.fieldnames != fields:
            raise ValueError(f"Unexpected CSV schema: {path.name}")
        rows = list(reader)
        if any(None in row or None in row.values() for row in rows):
            raise ValueError(f"Incomplete CSV: {path.name}")
        return rows


DEAL_FIELDS = [
    "ticket", "order", "position", "time_msc", "symbol", "type", "entry", "reason",
    "volume", "price", "profit", "commission", "swap", "fee",
]
FILL_FIELDS = ["deal", "side", "requested", "bid", "ask", "point"]
QUOTE_FIELDS = [
    "run_id", "spread_samples", "invalid_quotes", "spread_sum_points",
    "spread_max_points", "fill_count",
]


def audit_execution(row, deals, fills, quotes):
    if quotes["run_id"] != row["run_id"]:
        raise ValueError("Wrong audit run ID")
    deposit = number(row["deposit"])
    seen = set()
    trades = {}
    entry_deals = set()
    initial_balance = ZERO
    balance_seen = False
    profit = commission = standalone_commission = swap = fee = adjustments = ZERO
    for deal in deals:
        ticket = integer(deal["ticket"])
        if ticket == 0 or ticket in seen:
            raise ValueError("Duplicate or invalid deal ticket")
        seen.add(ticket)
        p, c, s, f = (number(deal[k]) for k in ("profit", "commission", "swap", "fee"))
        kind = deal["type"]
        if kind == "DEAL_TYPE_BALANCE":
            if balance_seen or trades or p != deposit or any((c, s, f)):
                raise ValueError("Unexpected balance operation")
            balance_seen = True
            initial_balance = p
            continue
        if kind == "DEAL_TYPE_CREDIT":
            raise ValueError("Unexpected credit operation")
        commission += c
        swap += s
        fee += f
        if kind in TRADE_TYPES:
            if deal["symbol"] != row["symbol"] or number(deal["volume"]) <= 0 or number(deal["price"]) <= 0:
                raise ValueError("Unexpected trading deal")
            trades[ticket] = deal
            profit += p
            if deal["entry"] == "DEAL_ENTRY_IN":
                entry_deals.add(ticket)
            elif deal["entry"] not in {"DEAL_ENTRY_OUT", "DEAL_ENTRY_OUT_BY"}:
                raise ValueError("Unexpected deal direction for flat-only strategy")
        elif kind in COMMISSION_TYPES:
            standalone_commission += p
        else:
            adjustments += p
    if len(trades) != integer(row["deals"]):
        raise ValueError("Trade deal count mismatch")
    # Signed amounts: negative charges, positive credits. Never subtract them twice.
    net = profit + commission + standalone_commission + swap + fee + adjustments
    close_enough(net, number(row["net_profit"]), "Native net profit")
    if not row["execution_enabled"] and (trades or fills or any((profit, commission, standalone_commission, swap, fee, adjustments))):
        raise ValueError("Control contains trading activity or charges")

    slip = []
    entry_spreads = []
    recorded = set()
    for fill in fills:
        ticket = integer(fill["deal"])
        if ticket not in entry_deals or ticket in recorded:
            raise ValueError("Missing or duplicate entry fill reference")
        recorded.add(ticket)
        deal = trades[ticket]
        side = "buy" if deal["type"] == "DEAL_TYPE_BUY" else "sell"
        if fill["side"] != side:
            raise ValueError("Fill side mismatch")
        requested, bid, ask, point = (number(fill[k]) for k in ("requested", "bid", "ask", "point"))
        if point <= 0 or bid <= 0 or ask < bid or requested <= 0:
            raise ValueError("Invalid recorded entry quote")
        expected = ask if side == "buy" else bid
        if abs(requested - expected) > point / 10:
            raise ValueError("Requested price differs from recorded entry quote")
        actual = number(deal["price"])
        slip.append((actual - requested if side == "buy" else requested - actual) / point)
        entry_spreads.append((ask - bid) / point)
    if recorded != entry_deals or len(fills) != integer(quotes["fill_count"]):
        raise ValueError("Incomplete entry execution evidence")

    samples, invalid = (integer(quotes[k]) for k in ("spread_samples", "invalid_quotes"))
    spread_sum, spread_max = (number(quotes[k]) for k in ("spread_sum_points", "spread_max_points"))
    if samples == 0 or samples + invalid != integer(row["ticks"]):
        raise ValueError("Incomplete quote sampling")
    spread_mean = spread_sum / samples
    if spread_mean < 0 or spread_max < 0 or spread_mean > spread_max + Decimal("0.000001"):
        raise ValueError("Invalid spread statistics")

    def mean(values):
        return float(sum(values, ZERO) / len(values)) if values else None

    return {
        "trade_deal_count": len(trades),
        "entry_fill_count": len(fills),
        "initial_balance_entry": float(initial_balance) if balance_seen else None,
        "price_profit_usd": float(profit),
        "commission_usd": float(commission + standalone_commission),
        "deal_commission_usd": float(commission),
        "standalone_commission_usd": float(standalone_commission),
        "swap_usd": float(swap),
        "fee_usd": float(fee),
        "other_adjustments_usd": float(adjustments),
        "net_reconciled_usd": float(net),
        "net_difference_usd": float(net - number(row["net_profit"])),
        "spread_samples": samples,
        "invalid_quotes": invalid,
        "mean_tick_spread_points": float(spread_mean),
        "max_tick_spread_points": float(spread_max),
        "mean_entry_spread_points": mean(entry_spreads),
        "mean_entry_slippage_points_signed": mean(slip),
        "mean_entry_slippage_points_absolute": mean([abs(v) for v in slip]),
        "max_adverse_entry_slippage_points": float(max([ZERO] + slip)) if slip else None,
        "adverse_entry_fill_count": sum(v > Decimal("0.000001") for v in slip),
    }


class ReportParser(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.rows = []
        self.row = None
        self.cell = None

    def handle_starttag(self, tag, attrs):
        if tag == "tr":
            self.row = []
        elif tag in {"td", "th"} and self.row is not None:
            self.cell = []

    def handle_data(self, text):
        if self.cell is not None:
            self.cell.append(text)

    def handle_endtag(self, tag):
        if tag in {"td", "th"} and self.cell is not None:
            self.row.append(" ".join("".join(self.cell).split()))
            self.cell = None
        elif tag == "tr" and self.row is not None:
            self.rows.append(self.row)
            self.row = None


def read_html(path):
    raw = path.read_bytes()
    if raw.startswith((b"\xff\xfe", b"\xfe\xff")):
        return raw.decode("utf-16")
    return raw.decode("utf-8-sig", errors="strict")


def history_evidence(html, journal, row):
    parser = ReportParser()
    parser.feed(html)
    values = {}
    for cells in parser.rows:
        for i, cell in enumerate(cells[:-1]):
            if cell in {"History Quality:", "Ticks:", "Bars:"}:
                values.setdefault(cell, cells[i + 1])
    quality_text = values.get("History Quality:", "")
    match = re.fullmatch(r"([0-9]+(?:\.[0-9]+)?)\s*%(?:\s+real ticks)?", quality_text, re.I)
    if not match or not 0 <= number(match[1]) <= 100:
        raise ValueError("Missing or invalid MT5 history quality")
    if integer(values.get("Ticks:", "-1")) != integer(row["ticks"]):
        raise ValueError("HTML/native tick count mismatch")
    bars = integer(values.get("Bars:", "-1"))
    if bars == 0:
        raise ValueError("Missing tested bars")
    real = row["model"] == "every_tick_real_requested"
    lines = journal.splitlines()
    # Restrict evidence to the exact broker symbol, not conversion symbols.
    symbol_pattern = re.compile(r"(?<![A-Za-z0-9._#-])" + re.escape(row["symbol"]) + r"(?=[:,\s])")
    symbol_lines = [line for line in lines if symbol_pattern.search(line)]
    real_mode = [line for line in symbol_lines if re.search(r"generating based on real ticks|every tick based on real ticks|real ticks generating", line, re.I)]
    start_dates = []
    for line in symbol_lines:
        m = re.search(r"(?:real ticks begin from|ticks data begins from)\s+(\d{4}\.\d{2}\.\d{2})", line, re.I)
        if m:
            start_dates.append(m[1])
    warnings = [
        line for line in symbol_lines
        if re.search(r"ticks? (?:absent|discarded|not found|not matched|missing|unavailable)|tick volumes not matched|last prices absent|every tick generation (?:was )?used|no real ticks", line, re.I)
    ]
    first_real = min(start_dates) if start_dates else None
    explicit_pct = number(match[1]) if "real ticks" in quality_text.lower() and real else None
    full_fallback = False
    for line in symbol_lines:
        m = re.search(r"(\d{4}\.\d{2}\.\d{2})\s+00:00(?:\:00)?\s*-\s*(\d{4}\.\d{2}\.\d{2})\s+00:00(?:\:00)?\s+no real ticks,\s*every tick generation used", line, re.I)
        if m and m[1] <= row["from_requested"] and m[2] >= row["to_requested_exclusive"]:
            full_fallback = True
    coverage = "generated_ticks"
    if real:
        if not real_mode:
            raise ValueError("Real-tick mode not confirmed by fresh native journal")
        if full_fallback:
            if explicit_pct is not None and explicit_pct > ZERO:
                raise ValueError("Contradictory real-tick report and full fallback journal")
            coverage = "generated_fallback_no_real_ticks"
        else:
            if explicit_pct == ZERO or re.search(r"(?<![\d.])0(?:\.0+)?\s*%\s+real ticks\b", "\n".join(symbol_lines), re.I):
                raise ValueError("No real ticks reported without matching full-window fallback evidence")
            if (first_real is None or first_real >= row["to_requested_exclusive"]) and not (explicit_pct is not None and explicit_pct > ZERO):
                raise ValueError("No native evidence of real tick history within/before the window")
            coverage = (
                "partial_or_warnings" if warnings or (first_real and first_real > row["from_requested"])
                else "availability_indicated_not_full_coverage_proven"
            )
    # Generic History Quality is not the fraction of real ticks. Keep the explicit
    # native label separately; it is not an independently measured coverage ratio.
    return {
        "history_quality_pct": float(number(match[1])),
        "history_quality_label": quality_text,
        "bars": bars,
        "real_tick_mode_confirmed": bool(real and real_mode),
        "real_ticks_begin_date": first_real if real else None,
        "real_tick_warning_count": len(warnings) if real else None,
        "real_tick_coverage": coverage,
        "reported_real_tick_pct": float(explicit_pct) if explicit_pct is not None else None,
        "real_tick_fraction": None,
    }


def actual_real_evidence(generated, real):
    if not real["real_tick_mode_confirmed"] or real["real_tick_coverage"] not in {
        "partial_or_warnings", "availability_indicated_not_full_coverage_proven"
    }:
        return False
    pct = real["reported_real_tick_pct"]
    if pct is not None:
        return pct > 0
    # A history start date alone is not proof of actual replay. Require a
    # different native tick count for the matched generated-mode case as well.
    first = real["real_ticks_begin_date"]
    return bool(first and first < real["to_requested_exclusive"] and real["ticks"] != generated["ticks"])


def require_recent_coverage(comparisons):
    recent = [row for row in comparisons if row["window"] == "recent-coverage"]
    return (
        {row["scenario"] for row in recent} == {"signal-only", "baseline", "comparison"}
        and len(recent) == 3
        and all(row["actual_real_tick_evidence"] for row in recent)
    )


def audit_case(directory, row):
    deals = csv_rows(directory / "audit-deals.csv", DEAL_FIELDS)
    fills = csv_rows(directory / "audit-fills.csv", FILL_FIELDS)
    quotes = csv_rows(directory / "audit-quotes.csv", QUOTE_FIELDS)
    if len(quotes) != 1:
        raise ValueError("Expected one quote audit row")
    reports = list(directory.glob("*.htm"))
    if len(reports) != 1:
        raise ValueError("Expected one native HTML report")
    return {
        **row,
        **audit_execution(row, deals, fills, quotes[0]),
        **history_evidence(
            read_html(reports[0]),
            (directory / "history-evidence.log").read_text(encoding="utf-8-sig"),
            row,
        ),
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--reports", type=Path, required=True)
    parser.add_argument("--commit", required=True)
    args = parser.parse_args()
    from evaluation_report import collect, load_json

    plan = load_json(Path(__file__).with_name("evaluation-plan.json"))
    all_rows = []
    for model in ("every_tick_generated", "every_tick_real_requested"):
        def window_dir(w):
            if model == "every_tick_real_requested":
                return args.reports / "real-ticks" / w["id"]
            return args.reports / ("backtests" if w["id"] == "development" else "evaluation/" + w["id"])

        summaries = {w["id"]: load_json(window_dir(w) / "summary.json") for w in plan["windows"]}
        rows = collect(plan, summaries, args.commit, model=model)
        windows = {w["id"]: w for w in plan["windows"]}
        for row in rows:
            try:
                audited = audit_case(window_dir(windows[row["window"]]) / row["scenario"], row)
            except ValueError as exc:
                raise ValueError(f'{row["window"]}/{row["model"]}/{row["scenario"]}: {exc}') from exc
            all_rows.append(audited)
    expected = len(plan["windows"]) * len(plan["scenarios"]) * 2
    if len(all_rows) != expected or len({r["run_id"] for r in all_rows}) != expected:
        raise ValueError("Incomplete or duplicate cross-model evidence")
    lookup = {(r["window"], r["scenario"], r["model"]): r for r in all_rows}
    comparisons = []
    for w in plan["windows"]:
        for case in plan["scenarios"]:
            generated = lookup[w["id"], case["name"], "every_tick_generated"]
            real = lookup[w["id"], case["name"], "every_tick_real_requested"]
            for key in ("server", "symbol", "compiler_version", "currency", "deposit", "leverage", "fast_ema", "slow_ema", "risk_pct", "daily_loss_pct", "max_lots", "stop_atr", "reward_ratio"):
                if generated[key] != real[key]:
                    raise ValueError(f"Cross-model setting differs: {key}")
            real_verified = actual_real_evidence(generated, real)
            comparisons.append({
                "window": w["id"], "scenario": case["name"],
                "generated_net_usd": generated["net_profit"], "real_mode_net_usd": real["net_profit"],
                "net_difference_usd": real["net_profit"] - generated["net_profit"] if real_verified else None,
                "generated_trades": generated["trades"], "real_mode_trades": real["trades"],
                "generated_drawdown_pct": generated["max_equity_drawdown_pct"],
                "real_mode_drawdown_pct": real["max_equity_drawdown_pct"],
                "real_tick_coverage": real["real_tick_coverage"],
                "actual_real_tick_evidence": real_verified,
            })
    coverage_pass = require_recent_coverage(comparisons)
    out = args.reports / "cost-audit"
    out.mkdir(parents=True, exist_ok=True)
    (out / "audit.json").write_text(json.dumps({
        "schema": 1, "source_commit": args.commit, "runs": all_rows, "comparison": comparisons,
        "live_execution_validated": False, "full_real_tick_coverage_proven": False,
        "history_snapshot_pinned": False,
        "recent_real_tick_gate_passed": coverage_pass,
        "historical_real_tick_comparison_complete": all(r["actual_real_tick_evidence"] for r in comparisons if r["window"] != "recent-coverage"),
    }, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    for filename, rows in (("audit.csv", all_rows), ("comparison.csv", comparisons)):
        with (out / filename).open("w", newline="", encoding="utf-8") as file:
            writer = csv.DictWriter(file, fieldnames=list(rows[0]))
            writer.writeheader()
            writer.writerows(rows)
    lines = [
        "# MVP-02B — execution cost and tick-model audit", "",
        "All costs are simulated tester amounts. Signed charges are negative.",
        "Spread is measured in broker points, already embedded in fill prices; do not subtract it again.",
        "Entry slippage is actual simulated deal price minus requested price, direction adjusted; positive is adverse.",
        "No-delay tester results do not establish live slippage. Exit slippage is not measured.",
        "MT5 History Quality is not the fraction of real ticks. Mode 4 may synthesize ticks for missing history.",
        "N/A model differences mean no verified real-tick comparison, not zero difference.",
        "The recent diagnostic is not a holdout. Historical fallback rows remain unvalidated as real-tick comparisons.",
        f"Recent real-tick evidence gate: {'PASS' if coverage_pass else 'BLOCKED'}",
        "", "| Window | Scenario | Generated net USD | Real mode net USD | Difference USD | Real-tick evidence |",
        "| --- | --- | ---: | ---: | ---: | --- |",
    ]
    for r in comparisons:
        delta = "N/A" if r["net_difference_usd"] is None else f'{r["net_difference_usd"]:.2f}'
        lines.append(f'| {r["window"]} | {r["scenario"]} | {r["generated_net_usd"]:.2f} | {r["real_mode_net_usd"]:.2f} | {delta} | {r["real_tick_coverage"]} |')
    lines += ["", "| Window | Model | Scenario | Commission USD | Swap USD | Fee USD | Mean spread (points) | Mean adverse-signed entry slippage (points) |",
              "| --- | --- | --- | ---: | ---: | ---: | ---: | ---: |"]
    for r in all_rows:
        slip = r["mean_entry_slippage_points_signed"]
        slip_text = "N/A" if slip is None else f"{slip:.3f}"
        lines.append(f'| {r["window"]} | {r["model"]} | {r["scenario"]} | {r["commission_usd"]:.2f} | {r["swap_usd"]:.2f} | {r["fee_usd"]:.2f} | {r["mean_tick_spread_points"]:.3f} | {slip_text} |')
    (out / "audit.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"COST RECONCILIATION PASS: {len(all_rows)} native runs")
    if not coverage_pass:
        raise SystemExit("REAL_TICK_DATA_BLOCKED: recent diagnostic lacks actual real-tick evidence; use a verified data source")
    print(f"COST AUDIT PASS: {len(all_rows)} native runs; {sum(r['actual_real_tick_evidence'] for r in comparisons)} verified real-mode comparisons")


if __name__ == "__main__":
    main()

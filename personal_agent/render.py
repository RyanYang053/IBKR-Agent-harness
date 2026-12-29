"""Draw command results on a terminal. Reads the same dictionaries the JSON output prints."""

import re
from decimal import Decimal, InvalidOperation

from rich import box
from rich.console import Console, Group
from rich.panel import Panel
from rich.table import Table
from rich.text import Text

GOOD, BAD, WARN, DIM = "green", "red", "yellow", "bright_black"
_STATUS = {"ok": GOOD, "error": BAD, "warn": WARN, "off": DIM}
_PERCENT = re.compile(
    r"(weight|return|twr|xirr|drawdown|cagr|var_95|cvar|volatility|_vol\b|yield|variance_share|surprise|growth|"
    r"roic|margin|dilution|discount|protection|prob|nav_impact_pct|alpha_pct)"
)
_LABELS = {"nav": "NAV", "acb": "ACB", "twr": "TWR", "xirr": "XIRR", "id": "ID", "dcf": "DCF", "pnl": "P&L"}


# --- formatting ----------------------------------------------------------------------------------


def _num(value):
    if isinstance(value, bool) or value is None:
        return None
    try:
        n = Decimal(str(value))
    except InvalidOperation:
        return None
    return n if n.is_finite() else None


def money(value, currency="", places=0):
    n = _num(value)
    return "–" if n is None else f"{n:,.{places}f}" + (f" {currency}" if currency else "")


def pct(value, places=1, signed=False):
    n = _num(value)
    return "–" if n is None else f"{n * 100:{'+' if signed else ''}.{places}f}%"


def toned(text, value, *, flip=False):
    n = _num(value)
    if not n:
        return Text(text)
    return Text(text, style=GOOD if (n > 0) != flip else BAD)


def label(key):
    words = str(key).replace("_base", "").replace("_", " ").split()
    text = " ".join(_LABELS.get(w.lower(), w) for w in words)
    return text[:1].upper() + text[1:]


def _value(key, value):
    if value is None:
        return Text("–", style=DIM)
    if isinstance(value, bool):
        return Text("yes" if value else "no")
    if isinstance(value, list):
        return Text(", ".join(str(v) for v in value[:8]) + (" …" if len(value) > 8 else ""))
    n = _num(value)
    if n is None or re.search(r"(_id|hash|accession|cik|year|date|conid|symbol)$", str(key)):
        return Text(str(value))
    if _PERCENT.search(str(key)) and abs(n) <= 5:
        return Text(pct(n, 2))
    if n == n.to_integral_value() and abs(n) < 10**15:
        return Text(f"{int(n):,}")
    return Text(f"{n:,.2f}" if abs(n) >= 100 else f"{n:,.4f}".rstrip("0").rstrip("."))


def spark(values, width=48):
    """A one-line chart. Averages neighbouring points when there are more than ``width``."""
    if len(values) < 2:
        return ""
    step = max(1, len(values) / width)
    points, i = [], 0.0
    while int(i) < len(values):
        chunk = values[int(i) : max(int(i) + 1, int(i + step))]
        points.append(sum(chunk) / len(chunk))
        i += step
    low, high = min(points), max(points)
    return "".join("▁▂▃▄▅▆▇█"[int((p - low) / ((high - low) or 1) * 7)] for p in points)


def bar(fraction, width=16, style="blue"):
    filled = round(max(0.0, min(1.0, float(fraction))) * width)
    return Text("█" * filled, style=style) + Text("░" * (width - filled), style=DIM)


def table(columns, rows, title=None):
    """``columns``: names; a trailing ``>`` right-aligns."""
    t = Table(box=box.SIMPLE_HEAD, title=title, title_justify="left", title_style="bold", pad_edge=False)
    for name in columns:
        t.add_column(name.rstrip(">"), justify="right" if name.endswith(">") else "left")
    for row in rows:
        t.add_row(*[c if isinstance(c, Text) else Text(str(c)) for c in row])
    return t


def facts(pairs):
    t = Table.grid(padding=(0, 3))
    t.add_column(style=DIM)
    t.add_column()
    for name, value in pairs:
        t.add_row(name, value if isinstance(value, Text) else Text(str(value)))
    return t


# --- one view per command --------------------------------------------------------------------------


def _portfolio(d):
    if "nav" not in d:
        return _generic(d)
    cur, nav = d["currency"], _num(d["nav"])
    cash = sum((_num(a["cash"]) or 0 for a in d["accounts"]), Decimal(0))
    head = Text(f"{money(nav, cur)}", style="bold")
    head.append(f"   cash {pct(cash / nav)}   as of {d['as_of']}", style=DIM)
    if d["stale"]:
        head.append("   stale", style=WARN)
    rows = []
    for p in d["positions"]:
        if p["asset"] == "CASH":
            continue
        value, cost = _num(p["value_base"]), _num(p.get("cost_basis"))
        gain = value - cost * _num(p.get("fx_rate") or 1) if cost is not None else None
        share = value / nav if nav else 0
        rows.append(
            (
                Text(p["symbol"], style="bold"),
                p["account"],
                _value("q", p["quantity"]),
                money(value),
                pct(share),
                bar(abs(share) / Decimal("0.25"), 12),
                toned(money(gain), gain) if gain is not None else "–",
                toned(pct(gain / (value - gain), 1, True), gain)
                if gain is not None and value != gain
                else "–",
            )
        )
    parts = [
        head,
        table(["Symbol", "Account", "Shares>", f"Value {cur}>", "Weight>", "", "Unrealized>", ">"], rows),
    ]
    if d.get("has_more"):
        parts.append(Text(f"Showing {len(d['positions'])} of {d['position_count']}.", style=DIM))
    return Group(*parts)


def _performance(d):
    if d.get("twr") is None:
        return _generic(d)
    level, curve = 1.0, [1.0]
    for i in d["intervals"]:
        level *= 1 + float(i["interval_return"])
        curve.append(level)
    line = Text(spark(curve), style=GOOD if curve[-1] >= 1 else BAD)
    if d["intervals"]:
        line.append(f"  {d['intervals'][0]['from']} → {d['as_of']}", style=DIM)
    rows = [
        ("Time-weighted return", toned(pct(d["twr"], 2, True), d["twr"])),
        ("Money-weighted (XIRR)", toned(pct(d["xirr"], 2, True), d["xirr"]) if d["xirr"] else "–"),
        ("Money in / out", f"{money(d['contributions'])} / {money(d['withdrawals'])} {d['currency']}"),
        (
            "Deposits reconciled",
            Text("yes", style=GOOD) if d["flow_check"] == "ok" else Text("no, see notes", style=WARN),
        ),
    ]
    return Group(line, Text(), facts(rows))


def _acb(d):
    if "acb_pools" not in d:
        return _generic(d)
    parts = [
        table(
            ["Symbol", "Shares>", "ACB total>", "ACB / share>"],
            [
                (
                    Text(p["symbol"], style="bold"),
                    p["shares_held"],
                    money(p["pooled_acb_base"], places=2),
                    money(p["acb_per_unit_base"], places=4),
                )
                for p in d["acb_pools"]
            ],
            f"Average cost, {d['base_currency']}",
        )
    ]
    if d["realized_dispositions"]:
        parts.append(
            table(
                ["Date", "Symbol", "Sold>", "Proceeds>", "ACB>", "Gain>", "Denied loss>", "of which lost>"],
                [
                    (
                        r["date"],
                        Text(r["symbol"], style="bold"),
                        r["sold_qty"],
                        money(r["proceeds_base"], places=2),
                        money(r["acb_relieved_base"], places=2),
                        toned(money(r["realized_gain_base"], places=2), r["realized_gain_base"]),
                        Text(money(r["superficial_loss_denied_base"], places=2), style=WARN)
                        if "superficial_loss_denied_base" in r
                        else "",
                        money(r["permanently_denied_base"], places=2)
                        if "permanently_denied_base" in r
                        else "",
                    )
                    for r in d["realized_dispositions"]
                ],
                "Sales",
            )
        )
        parts.append(
            table(
                ["Tax year", "Gains>", "Allowed losses>", "Net>", "Superficial, denied>"],
                [
                    (
                        str(y["tax_year"]),
                        money(y["capital_gains_base"], places=2),
                        money(y["allowed_losses_base"], places=2),
                        toned(money(y["net_capital_gain_base"], places=2), y["net_capital_gain_base"]),
                        money(y["superficial_losses_denied_base"], places=2),
                    )
                    for y in d["by_tax_year"]
                ],
            )
        )
    if d["warnings"]:
        names = ", ".join(sorted({w["symbol"] for w in d["warnings"]}))
        parts.append(
            Text(f"Sold more than this ledger ever bought: {names}. Import older statements.", style=WARN)
        )
    return Group(*parts)


_RULES = {
    "max_single_stock_weight": "Single stock",
    "min_cash_reserve": "Cash reserve",
    "max_economic_leverage": "Net exposure",
    "max_gross_economic_leverage": "Gross exposure",
    "core_allocation_below_target": "Core holdings",
    "tactical_max_weight_exceeded": "Tactical holdings",
    "max_drawdown_budget_exceeded": "Drawdown",
}


def _policy(d):
    if "exposure_summary" not in d:
        return _generic(d)
    limits, seen, risk = d["policy_targets"], d["exposure_summary"], d["risk_budget"]
    broken = {b["rule"] for b in d["breaches"]}

    def line(name, actual, limit, is_floor, rule):
        ok = rule not in broken
        return (
            name,
            pct(actual),
            f"{'≥' if is_floor else '≤'} {pct(limit, 0)}",
            Text("ok", style=GOOD)
            if ok
            else Text("over the limit" if not is_floor else "below target", style=BAD),
        )

    singles = [b for b in d["breaches"] if b["rule"] == "max_single_stock_weight"]
    cap = limits["max_single_stock_weight"]
    rows = [
        (f"{b['symbol']} weight", pct(b["actual"]), f"≤ {pct(cap, 0)}", Text("over the limit", style=BAD))
        for b in singles
    ] or [("Largest stock", "within", f"≤ {pct(cap, 0)}", Text("ok", style=GOOD))]
    rows += [
        line("Cash reserve", seen["cash_weight"], limits["min_cash_reserve"], True, "min_cash_reserve"),
        line(
            "Core holdings",
            seen["core_weight"],
            limits["core_min_weight"],
            True,
            "core_allocation_below_target",
        ),
        line(
            "Tactical holdings",
            seen["tactical_weight"],
            limits["tactical_max_weight"],
            False,
            "tactical_max_weight_exceeded",
        ),
        line(
            "Net exposure",
            seen["economic_equity_exposure"],
            limits["max_economic_leverage"],
            False,
            "max_economic_leverage",
        ),
        (
            "Worst drawdown",
            pct(risk["max_drawdown_realized"]),
            f"≥ {pct(limits['max_drawdown_budget'], 0)}",
            Text("over the limit", style=BAD)
            if "max_drawdown_budget_exceeded" in broken
            else Text("ok", style=GOOD),
        ),
    ]
    parts = [table(["Rule", "Now>", "Limit>", ""], rows)]
    parts += [
        Text(f"Blocked: {b.get('detail') or b['rule']}", style=BAD)
        for b in d["hard_blocks"]
        if b.get("detail")
    ]
    return Group(*parts)


def _factor_risk(d):
    if "risk_attribution" not in d:
        return _generic(d)
    m = d["portfolio_metrics"]
    beta_key = next((k for k in d["risk_attribution"][0] if k.startswith("empirical_beta")), "")
    top = max(r["variance_share"] for r in d["risk_attribution"]) or 1
    return Group(
        facts(
            [
                ("Volatility, yearly", pct(m["annualized_nav_volatility"])),
                (f"Beta to {d['benchmark_proxy']}", _value("", m["portfolio_empirical_beta_nav_scaled"])),
                ("Independent bets", _value("", m["effective_number_of_bets_hhi"])),
                ("Diversification ratio", _value("", m["diversification_ratio"])),
            ]
        ),
        table(
            ["Symbol", "Weight>", "Share of risk>", "", "Volatility>", "Beta>"],
            [
                (
                    Text(r["symbol"], style="bold"),
                    pct(r["weight_of_nav"]),
                    pct(r["variance_share"]),
                    bar(r["variance_share"] / top, 14, "magenta"),
                    pct(r["annualized_vol"], 0),
                    _value("", r[beta_key]),
                )
                for r in d["risk_attribution"]
            ],
        ),
        Text(
            "Move together: "
            + ", ".join(f"{c['pair']} ({c['correlation']:.2f})" for c in d["high_correlation_clusters"][:4]),
            style=DIM,
        )
        if d["high_correlation_clusters"]
        else Text(),
    )


def _options(d):
    if not d.get("greeks"):
        return _generic(d)
    g = d["greeks"]
    payoff = next(
        (d[k] for k in ("covered_call_payoff", "leaps_efficiency", "long_put_payoff") if k in d), {}
    )
    title = f"{label(d['strategy'])}: spot {d['spot']:g}, strike {d['strike']:g}, {d['days_to_expiry']} days"
    vol = pct(d["implied_vol_used"]) + (
        " implied by the premium" if d["solved_iv_from_premium"] else " assumed"
    )
    left = facts(
        [
            (
                "Premium",
                f"{d['option_premium_per_share']:.4g} per share, {money(d['contract_cash_100sh'], places=2)} per contract",
            ),
            ("Volatility", vol),
            ("Delta / gamma", f"{g['delta']:.3f} / {g['gamma']:.4f}"),
            ("Theta / vega", f"{g['theta_per_day']:.4f} a day / {g['vega_per_1pct_iv']:.4f} per vol point"),
            ("Ends in the money", pct(g["nd2_itm_prob"], 0) + " (risk-neutral)"),
        ]
    )
    return Group(
        Text(title, style="bold"), left, Text(), facts([(label(k), _value(k, v)) for k, v in payoff.items()])
    )


_STRATEGIES = {
    "A_100pct_buy_and_hold": "Buy and hold",
    "B_70_core_30_drawdown_dip_buy": "70% in, 30% buys dips",
    "C_periodic_dca_10d": "Average in every 10 days",
    "D_80_core_20_daily_3x_sleeve": "80% + 20% in 3x daily",
}


def _backtest(d):
    if "strategies" not in d:
        return _generic(d)
    w = d["window"]
    return Group(
        Text(f"{d['symbol']}, {w['from']} → {w['to']}, {money(w['initial_capital'])} invested", style="bold"),
        table(
            ["Strategy", "Ends at>", "Per year>", "Worst drop>", "Sharpe>", "Days underwater>"],
            [
                (
                    _STRATEGIES.get(k, k),
                    money(v["terminal_wealth"]),
                    toned(pct(v["cagr"], 1, True), v["cagr"]),
                    pct(v["max_drawdown"]),
                    _value("", v["sharpe_4pct_rf"]),
                    str(v["max_underwater_days"]),
                )
                for k, v in d["strategies"].items()
            ],
        ),
    )


def _attribution(d):
    if "wealth_comparison" not in d:
        return _generic(d)
    w, b, cur = d["wealth_comparison"], d["attribution_breakdown"], d["currency"]
    alpha = w["net_active_trading_alpha_base"]
    parts = [
        Text(f"Your trades since {d['window']['from']} changed the outcome by ")
        + toned(money(alpha, cur), alpha)
        + Text(" versus not trading."),
        Text(),
        facts(
            [
                ("Now", money(w["actual_ending_nav_base"], cur)),
                ("Without the trades", money(w["counterfactual_static_buy_and_hold_nav_base"], cur)),
                (
                    "From buys / from sells",
                    f"{money(b['buy_entry_timing_alpha_base'])} / {money(b['sell_exit_discipline_alpha_base'])}",
                ),
                ("Commissions", money(b["commission_friction_drag_base"], places=2)),
            ]
        ),
    ]
    trades = d["best_decisions"][:3] + [
        t for t in d["costliest_decisions"][:3] if t not in d["best_decisions"][:3]
    ]
    if trades:
        parts.append(
            table(
                ["Date", "Trade", "Shares>", "Paid>", "Now>", "Effect>"],
                [
                    (
                        t["date"],
                        f"{t['side']} {t['symbol']}",
                        _value("", t["quantity"]),
                        money(t["exec_unit_base"], places=2),
                        money(t["end_unit_base"], places=2),
                        toned(money(t["decision_alpha_base"]), t["decision_alpha_base"]),
                    )
                    for t in trades
                ],
            )
        )
    return Group(*parts)


def _brief(d):
    if "capital" not in d:
        return _generic(d)
    c, r, cur = d["capital"], d["risk_summary"], d["currency"]
    parts = [
        facts(
            [
                ("Value", Text(money(c["combined_nav"], cur), style="bold")),
                ("Cash", pct(c["cash_weight_of_nav"])),
                ("Return (TWR)", toned(pct(c["twr_daily_approx"], 1, True), c["twr_daily_approx"])),
                ("Worst drawdown", pct(r["max_drawdown"])),
                ("Bad day (VaR 95%)", pct(r["var_95"])),
                ("Sharpe", _value("", r["sharpe"])),
            ]
        ),
        table(
            ["Top holdings", "Weight>", "Unrealized>", ""],
            [
                (
                    Text(p["symbol"], style="bold"),
                    pct(p["weight_of_nav"]),
                    toned(money(p["unrealized_pl_base"]), p["unrealized_pl_base"]),
                    Text("30-day tax rule", style=WARN)
                    if p["superficial_loss_watch"] and (_num(p["unrealized_pl_base"]) or 0) < 0
                    else "",
                )
                for p in d["top_holdings"]
            ],
        ),
    ]
    focus = d["recursive_coaching"]["next_focus"]
    if focus:
        parts.append(Text("Worth a look", style="bold"))
        parts += [Text(f"  • {f['rule']}") for f in focus]
    return Group(*parts)


def _doctor(d):
    mark = {"ok": "✓", "error": "✗", "warn": "!", "off": "·"}
    return table(
        ["", "Check", "Found", "To fix"],
        [
            (
                Text(mark[c["status"]], style=_STATUS[c["status"]]),
                c["check"],
                c["detail"],
                Text(c.get("fix", ""), style=DIM if c["status"] == "off" else ""),
            )
            for c in d["checks"]
        ],
    )


def _demo(d):
    return Text(
        f"Synthetic portfolio ready: {money(d['nav'], d['currency'])} in {d['positions'] - 2} positions."
    ) + Text(f"\n{d['home']}", style=DIM)


def _approvals(d):
    if not d:
        return Text("Nothing is waiting for you.")
    rows = []
    for r in d:
        p = r.get("proposed_action") or {}
        what = (
            f"{p['action']} {p['symbol']} for {money(p['amount_base'])} in {p['account']}"
            if p.get("action")
            else p.get("title") or p.get("thesis") or r["workflow_id"]
        )
        rows.append(
            (
                Text(r["run_id"], style="bold"),
                what,
                label(p.get("gate_verdict") or r["status"]),
                r["created_at"][:10],
            )
        )
    return Group(
        table(["Run", "Proposal", "Check", "Since"], rows),
        Text("ibkr-agent approve RUN   or   ibkr-agent reject RUN --reason …", style=DIM),
    )


def _workflows(d):
    return table(
        ["Workflow", "What it does"], [(Text(w["workflow_id"], style="bold"), w["objective"]) for w in d]
    )


def _mcp(d):
    if "entry" not in d and "command" not in d:
        import json

        return Text(json.dumps({"mcpServers": d["mcpServers"]}, indent=2))
    where = d.get("config_file") or " ".join(d["command"])
    verb = {"installed": "Connected", "dry_run": "Would connect", "unavailable": "Not connected:"}[
        d["status"]
    ]
    text = Text(f"{verb} {d['client']} as “{d['server']}”.\n") + Text(where, style=DIM)
    if d.get("reason"):
        text += Text("\n" + d["reason"], style=WARN)
    if d.get("backup"):
        text += Text(f"\nPrevious file kept at {d['backup']}", style=DIM)
    return text


VIEWS = {
    "portfolio": _portfolio,
    "performance": _performance,
    "acb": _acb,
    "policy": _policy,
    "factor-risk": _factor_risk,
    "options": _options,
    "backtest": _backtest,
    "attribution": _attribution,
    "brief": _brief,
    "doctor": _doctor,
    "demo": _demo,
    "approvals": _approvals,
    "workflows": _workflows,
    "mcp": _mcp,
}


def _generic(d):
    """Readable output for any result: scalars as a list, nested parts as sections and tables."""
    if isinstance(d, list):
        if d and all(isinstance(x, dict) for x in d):
            flat = [k for k in d[0] if not any(isinstance(x.get(k), (dict, list)) for x in d)][:7]
            return table([label(k) for k in flat], [[_value(k, x.get(k)) for k in flat] for x in d[:40]])
        return Text("\n".join(f"• {x}" for x in d) or "Nothing to show.")
    if not isinstance(d, dict):
        return Text(str(d))
    parts, pairs = [], []
    for k, v in d.items():
        if k in {"limitations", "next_steps", "try_next", "orders", "intervals", "env"}:
            continue
        if isinstance(v, dict) and v:
            parts += [Text(label(k), style="bold"), _generic(v)]
        elif isinstance(v, list) and v and isinstance(v[0], dict):
            parts += [Text(label(k), style="bold"), _generic(v)]
        elif v not in ({}, []):
            pairs.append((label(k), _value(k, v)))
    return Group(*([facts(pairs)] if pairs else []), *parts)


def show(command, result, console=None):
    console = console or Console(highlight=False)
    console.print()
    console.print(VIEWS.get(command, _generic)(result))
    if isinstance(result, dict):
        steps = result.get("next_steps") or result.get("try_next")
        if steps:
            console.print()
            console.print(
                Panel("\n".join(steps), title="Next", title_align="left", border_style=DIM, expand=False)
            )
        notes = result.get("limitations") or []
        if notes:
            console.print()
        for note in notes:
            console.print(Text(note, style=DIM))
    console.print()

"""Local Streamlit dashboard. Start it with ``ibkr-agent dashboard`` (add ``--demo`` to look around)."""

import altair as alt
import pandas as pd
import streamlit as st

from personal_agent import core, decision, finance, knowledge, ops, quant, tearsheet

BLUE, ORANGE, GREY = "#257de0", "#f47230", "#9a9a96"
PAGES = ("Overview", "Risk", "Tax", "Trades", "Research", "Decisions")
RULES = {
    "max_single_stock_weight": "Single stock",
    "min_cash_reserve": "Cash reserve",
    "max_economic_leverage": "Net exposure",
    "max_gross_economic_leverage": "Gross exposure",
    "core_allocation_below_target": "Core holdings",
    "tactical_max_weight_exceeded": "Tactical holdings",
    "max_drawdown_budget_exceeded": "Worst drawdown",
}


# --- helpers ---------------------------------------------------------------------------------------


def money(value, places=0):
    return "–" if value is None else f"{float(value):,.{places}f}"


def pct(value, places=1, signed=False):
    return "–" if value is None else f"{float(value) * 100:{'+' if signed else ''}.{places}f}%"


def frame(rows, columns):
    """``columns``: {source key: shown name}. Numeric text becomes numbers so tables sort correctly."""
    out = pd.DataFrame([{name: r.get(key) for key, name in columns.items()} for r in rows])
    for name in out.columns:
        converted = pd.to_numeric(out[name], errors="coerce")
        if converted.notna().sum() == out[name].notna().sum() and out[name].notna().any():
            out[name] = converted
    return out.dropna(axis="columns", how="all")


def show(table, **columns):
    st.dataframe(table, hide_index=True, width="stretch", column_config=columns)


def amount(label, places=0):
    return st.column_config.NumberColumn(label, format=f"%,.{places}f")


def percent(label, places=1):
    return st.column_config.NumberColumn(label, format=f"%.{places}f%%")


def version():
    """Changes whenever a database is written, so cached results never go stale."""
    names = ("finance", "market", "knowledge", "ops")
    files = [core.home() / f"{n}.sqlite3{suffix}" for n in names for suffix in ("", "-wal")]
    return tuple(f.stat().st_mtime_ns if f.exists() else 0 for f in [*files, core.config_path()])


@st.cache_data(show_spinner=False, max_entries=64)
def cached(name, args, stamp, home):
    module, function = name.split(".")
    return getattr({"decision": decision, "quant": quant, "tearsheet": tearsheet}[module], function)(*args)


def load(name, *args):
    return cached(name, args, version(), str(core.home()))


def line(data, y, *, height=280, colors=None, fmt=".0f", zero=False, area=False):
    """A line per series with a shared crosshair and tooltip."""
    names = [c for c in data.columns if c != "Date"]
    long = data.melt("Date", var_name="Series", value_name=y).dropna()
    hover = alt.selection_point(fields=["Date"], nearest=True, on="pointermove", empty=False)
    base = alt.Chart(long).encode(
        x=alt.X("Date:T", title=None, axis=alt.Axis(format="%b %Y", tickCount=6, grid=False)),
        y=alt.Y(f"{y}:Q", title=None, scale=alt.Scale(zero=zero), axis=alt.Axis(format=fmt, tickCount=5)),
        color=alt.Color(
            "Series:N",
            sort=names,
            scale=alt.Scale(domain=names, range=(colors or [BLUE, GREY])[: len(names)]),
            legend=alt.Legend(orient="top", title=None) if len(names) > 1 else None,
        ),
    )
    layers = [base.mark_area(opacity=0.12)] if area else []
    layers.append(base.mark_line(strokeWidth=2))
    layers.append(
        alt.Chart(data)
        .mark_rule(color=GREY)
        .encode(
            x="Date:T",
            opacity=alt.condition(hover, alt.value(0.6), alt.value(0)),
            tooltip=[
                alt.Tooltip("Date:T", format="%d %b %Y"),
                *(alt.Tooltip(f"{n}:Q", format=fmt) for n in names),
            ],
        )
        .add_params(hover)
    )
    st.altair_chart(alt.layer(*layers).properties(height=height), width="stretch")


def bars(rows, *, series, fmt=".0%", height=None):
    """Horizontal bars per symbol. ``series``: {key: (label, colour)}."""
    long = pd.DataFrame(
        [
            {"Symbol": r["symbol"], "Series": label, "Value": r[key]}
            for r in rows
            for key, (label, _) in series.items()
            if r.get(key) is not None
        ]
    )
    labels = [v[0] for v in series.values()]
    chart = (
        alt.Chart(long)
        .mark_bar(size=9, cornerRadiusEnd=4)
        .encode(
            y=alt.Y("Symbol:N", sort=[r["symbol"] for r in rows], title=None),
            yOffset=alt.YOffset("Series:N", sort=labels),
            x=alt.X("Value:Q", title=None, axis=alt.Axis(format=fmt, tickCount=5)),
            color=alt.Color(
                "Series:N",
                sort=labels,
                scale=alt.Scale(domain=labels, range=[v[1] for v in series.values()]),
                legend=alt.Legend(orient="top", title=None) if len(labels) > 1 else None,
            ),
            tooltip=["Symbol", "Series", alt.Tooltip("Value:Q", format=".1%")],
        )
        .properties(height=height or max(120, len(rows) * (34 if len(labels) > 1 else 24)))
    )
    st.altair_chart(chart, width="stretch")


def notes(result):
    text = " ".join(result.get("limitations") or [])
    if text:
        st.caption(text)


def policy_rows(policy):
    now, limits = policy["exposure_summary"], policy["policy_targets"]
    broken = {b["rule"] for b in policy["breaches"]}
    rows = [
        (f"{b['symbol']} weight", b["actual"], f"≤ {limits['max_single_stock_weight']:.0%}", False)
        for b in policy["breaches"]
        if b["rule"] == "max_single_stock_weight"
    ]
    rows += [
        (RULES[rule], actual, limit, rule not in broken)
        for rule, actual, limit in (
            ("min_cash_reserve", now["cash_weight"], f"≥ {limits['min_cash_reserve']:.0%}"),
            ("core_allocation_below_target", now["core_weight"], f"≥ {limits['core_min_weight']:.0%}"),
            (
                "tactical_max_weight_exceeded",
                now["tactical_weight"],
                f"≤ {limits['tactical_max_weight']:.0%}",
            ),
            (
                "max_economic_leverage",
                now["economic_equity_exposure"],
                f"≤ {limits['max_economic_leverage']:.0%}",
            ),
            (
                "max_drawdown_budget_exceeded",
                policy["risk_budget"]["max_drawdown_realized"],
                f"≥ {limits['max_drawdown_budget']:.0%}",
            ),
        )
    ]
    return pd.DataFrame(
        [
            {"Rule": n, "Now": pct(v), "Limit": lim, "": "✓ kept" if ok else "✗ broken"}
            for n, v, lim, ok in rows
        ]
    )


# --- pages -----------------------------------------------------------------------------------------


def overview(snap, account, data):
    currency = snap["currency"]
    rows = [a for a in snap["accounts"] if account in (None, a["account"])]
    nav = sum(float(a["nav"]) for a in rows)
    cash = sum(float(a["cash"] or 0) for a in rows)
    policy = load("quant.policy_compliance", account)
    k = st.columns(5)
    k[0].metric(f"Net asset value, {currency}", money(nav))
    if data["status"] == "ok":
        bench = data["benchmark"]
        gap = data["twr"] - (bench[-1] / 100 - 1) if bench else None
        k[1].metric(
            "Return (TWR)",
            pct(data["twr"], signed=True),
            f"{gap * 100:+.1f} pts vs {data['benchmark_symbol']}" if gap is not None else None,
            help="Time-weighted, all accounts, deposits removed.",
        )
        k[2].metric(
            "Per year (XIRR)",
            pct(data["xirr"], signed=True),
            help="What your own money earned, with its timing.",
        )
        k[3].metric("Worst drawdown", pct(min(data["drawdown"])))
    k[4].metric("Cash", pct(cash / nav if nav else 0), help=f"{money(cash)} {currency}")

    left, right = st.columns([3, 2], gap="large")
    with left:
        st.subheader("Growth of 100")
        if data["status"] == "ok":
            chart = pd.DataFrame({"Date": pd.to_datetime(data["dates"]), "Portfolio": data["curve"]})
            if data["benchmark"]:
                chart[data["benchmark_symbol"]] = data["benchmark"]
            line(chart, "Level")
            st.caption(f"All accounts, in {currency}. The benchmark is its price return in US dollars.")
        else:
            st.info("The return is withheld: " + (data["reasons"] or [data["status"]])[-1])
    with right:
        st.subheader("Your rules")
        if "exposure_summary" in policy:
            show(policy_rows(policy))
            st.caption("Change them in investment_policy.json, next to your config.")

    st.subheader("Holdings")
    held = load("decision.tax_positions", account).get("positions") or []
    table = pd.DataFrame(
        [
            {
                "Symbol": p["symbol"],
                "Weight": float(p["total_value_base"]) / nav * 100 if nav else 0,
                "Value": float(p["total_value_base"]),
                "Gain": float(g) if (g := p["unrealized_pl_base_statement_fx"]) is not None else None,
                "Gain %": float(g) / (float(p["total_value_base"]) - float(g)) * 100
                if g is not None and float(p["total_value_base"]) != float(g)
                else None,
                "Accounts": ", ".join(lot["account"] for lot in p["lots"]),
                "Note": "30-day tax rule"
                if p["superficial_loss_watch"] and g is not None and float(g) < 0
                else "",
            }
            for p in held
        ]
    )
    if table.empty:
        st.info("No positions on this statement.")
    else:
        show(
            table,
            Weight=st.column_config.ProgressColumn(
                "Weight", format="%.1f%%", min_value=0, max_value=max(25.0, table["Weight"].max())
            ),
            Value=amount(f"Value, {currency}"),
            Gain=amount("Unrealized"),
            **{"Gain %": percent("Gain")},
        )


def risk(snap, account, data):
    factor = load("decision.portfolio_factor_risk", "QQQ", 90, account)
    tail = load("quant.advanced_tail_and_regime_risk", "QQQ", account)
    base = load("decision.risk")
    if factor.get("status") != "ok":
        st.info("Risk needs price history. Run `ibkr-agent market-sync`, then reload.")
        return
    m = factor["portfolio_metrics"]
    k = st.columns(5)
    k[0].metric("Volatility, yearly", pct(m["annualized_nav_volatility"]))
    k[1].metric("Beta to QQQ", f"{m['portfolio_empirical_beta_nav_scaled'] or 0:.2f}")
    k[2].metric("Bad day (VaR 95%)", pct(base.get("var_95")), help="One day in twenty was worse than this.")
    k[3].metric("Average bad day (CVaR)", pct(tail["tail_risk"]["cvar_95_daily"]))
    k[4].metric(
        "Independent bets",
        f"{m['effective_number_of_bets_hhi']:.1f}",
        help="How many equal positions this is worth.",
    )

    left, right = st.columns(2, gap="large")
    with left:
        st.subheader("Size and risk")
        st.caption("A holding whose orange bar is longer adds more risk than its size suggests.")
        bars(
            factor["risk_attribution"][:15],
            series={
                "weight_of_nav": ("Share of the portfolio", BLUE),
                "variance_share": ("Share of the risk", ORANGE),
            },
        )
    with right:
        st.subheader("Below the previous high")
        if data["status"] == "ok":
            line(
                pd.DataFrame({"Date": pd.to_datetime(data["dates"]), "Below peak": data["drawdown"]}),
                "Drawdown",
                height=220,
                fmt=".0%",
                zero=True,
                area=True,
            )
        pairs = factor["high_correlation_clusters"]
        if pairs:
            st.caption("Move together (correlation above 0.65)")
            show(
                frame(
                    pairs,
                    {
                        "pair": "Pair",
                        "correlation": "Correlation",
                        "combined_weight_of_nav": "Combined weight",
                    },
                ).assign(**{"Combined weight": lambda t: t["Combined weight"] * 100}),
                **{"Combined weight": percent("Combined weight")},
            )

    st.subheader("What if")
    a, b, c = st.columns([2, 2, 3], gap="large")
    shock = a.slider("QQQ moves by", -50, 30, -20, format="%d%%")
    fx = b.slider("Foreign currency moves by", -20, 20, 0, format="%d%%")
    test = load("decision.factor_stress_test", str(shock / 100), str(fx / 100), "QQQ", account)
    c.metric(
        "Portfolio changes by about",
        f"{money(test.get('portfolio_pnl_impact_base'))} {snap['currency']}",
        pct(test.get("portfolio_nav_impact_pct"), signed=True),
    )
    notes(test)


def tax_page(snap, account, data):
    result = load("decision.compute_canadian_acb", None, account)
    st.caption(
        "Canadian rules: one average cost per share across your taxable accounts, with superficial losses."
    )
    if "acb_pools" not in result:
        st.info(" ".join(result.get("limitations") or [result["status"]]))
        return
    if result["warnings"]:
        names = ", ".join(sorted({w["symbol"] for w in result["warnings"]}))
        st.warning(
            f"The ledger shows more {names} sold than bought. Import older statements to complete the cost."
        )
    if result["by_tax_year"]:
        year = st.selectbox("Tax year", [y["tax_year"] for y in reversed(result["by_tax_year"])])
        y = next(r for r in result["by_tax_year"] if r["tax_year"] == year)
        k = st.columns(4)
        k[0].metric("Net capital gain", money(y["net_capital_gain_base"], 2))
        k[1].metric("Gains", money(y["capital_gains_base"], 2))
        k[2].metric("Allowed losses", money(y["allowed_losses_base"], 2))
        k[3].metric(
            "Denied losses", money(y["superficial_losses_denied_base"], 2), help="Superficial (30-day rule)."
        )
        st.subheader("Sales")
        sales = [r for r in result["realized_dispositions"] if r["tax_year"] == year]
        show(
            frame(
                sales,
                {
                    "date": "Date",
                    "symbol": "Symbol",
                    "sold_qty": "Sold",
                    "proceeds_base": "Proceeds",
                    "acb_relieved_base": "Cost",
                    "realized_gain_base": "Gain",
                    "superficial_loss_denied_base": "Denied loss",
                    "permanently_denied_base": "Lost for good",
                    "provisional_until": "Final on",
                },
            ).fillna({"Denied loss": 0, "Lost for good": 0, "Final on": ""}),
            **{n: amount(n, 2) for n in ("Proceeds", "Cost", "Gain", "Denied loss", "Lost for good")},
        )
    else:
        st.info("No sales in a taxable account yet.")
    left, right = st.columns(2, gap="large")
    with left:
        st.subheader("Average cost")
        show(
            frame(
                [p for p in result["acb_pools"] if p["shares_held"] != "0"],
                {
                    "symbol": "Symbol",
                    "shares_held": "Shares",
                    "pooled_acb_base": "ACB",
                    "acb_per_unit_base": "Per share",
                },
            ),
            ACB=amount("ACB", 2),
            **{"Per share": amount("Per share", 4)},
        )
    with right:
        st.subheader("Selling at a loss today")
        held = load("decision.tax_positions", account).get("positions") or []
        losers = [
            {
                "Symbol": p["symbol"],
                "Unrealized": float(lot["unrealized_pl_base_statement_fx"]),
                "30-day rule": "may apply" if p["superficial_loss_watch"] else "clear",
            }
            for p in held
            for lot in p["lots"]
            if lot["tax_bucket"] == "taxable" and float(lot["unrealized_pl_base_statement_fx"] or 0) < 0
        ]
        if losers:
            show(pd.DataFrame(losers), Unrealized=amount("Unrealized"))
            st.caption(
                "“May apply”: you bought it in the last 30 days, or a registered account holds it too."
            )
        else:
            st.info("No taxable holding is below its cost.")
    notes(result)


def trades(snap, account, data):
    days = st.select_slider("Look back", [30, 60, 90, 180, 365], value=365, format_func=lambda d: f"{d} days")
    result = load("decision.counterfactual_attribution", days, account)
    if "wealth_comparison" in result:
        w, b = result["wealth_comparison"], result["attribution_breakdown"]
        k = st.columns(4)
        k[0].metric("Your trades added", f"{money(w['net_active_trading_alpha_base'])} {snap['currency']}")
        k[1].metric("From buying", money(b["buy_entry_timing_alpha_base"]))
        k[2].metric("From selling", money(b["sell_exit_discipline_alpha_base"]))
        k[3].metric("Commissions", money(b["commission_friction_drag_base"], 2))
        st.caption("Compared with holding what you had at the start and never trading.")
        scored = {
            (t["date"], t["account"], t["symbol"], t["side"], t["quantity"]): t
            for t in result["best_decisions"] + result["costliest_decisions"]
        }
        rows = sorted(scored.values(), key=lambda t: -float(t["decision_alpha_base"]))
        if rows:
            st.subheader("What mattered most")
            show(
                frame(
                    rows,
                    {
                        "date": "Date",
                        "side": "Side",
                        "symbol": "Symbol",
                        "quantity": "Shares",
                        "exec_unit_base": "Price then",
                        "end_unit_base": "Price now",
                        "decision_alpha_base": "Effect",
                    },
                ),
                Effect=amount("Effect"),
                **{n: amount(n, 2) for n in ("Price then", "Price now")},
            )
    habits = load("decision.trading_habits", account)
    if habits.get("findings"):
        st.subheader("Habits worth a look")
        for f in habits["findings"]:
            st.markdown(f"- {f['action']}".replace("$", "\\$"))
    st.subheader("Ledger")
    a, b = st.columns([1, 3])
    category = a.selectbox(
        "Records", list(finance.RECORD_TAGS), format_func=lambda c: c.replace("_", " ").capitalize()
    )
    page = b.number_input("Page", 1, value=1)
    rows = finance.transactions(category, account, limit=50, offset=(page - 1) * 50)
    if rows:
        fields = (
            "reportDate",
            "tradeDate",
            "symbol",
            "type",
            "buySell",
            "quantity",
            "tradePrice",
            "amount",
            "currency",
        )
        used = [f for f in fields if any(r["fields"].get(f) for r in rows)]
        show(pd.DataFrame([{"account": r["account"], **{f: r["fields"].get(f) for f in used}} for r in rows]))
    else:
        st.info("No records here.")


def research(snap, account, data):
    value, options, replay, filings = st.tabs(["Valuation", "Options", "Backtest", "Filings"])
    with value:
        a, b, c = st.columns(3)
        fcff = a.number_input(
            "Free cash flow, last year", value=180.0, help="Same unit as net debt and shares."
        )
        shares = a.number_input("Diluted shares", min_value=0.01, value=100.0)
        debt = a.number_input("Net debt", value=0.0)
        growth = b.slider("Growth, first stage", -20, 60, 15, format="%d%%") / 100
        years = b.slider("Years", 1, 15, 5)
        price = b.number_input("Market price", min_value=0.0, value=45.0)
        wacc = c.slider("Discount rate (WACC)", 4.0, 20.0, 10.0, 0.5, format="%.1f%%") / 100
        terminal = c.slider("Growth afterwards", 0.0, 5.0, 2.5, 0.25, format="%.2f%%") / 100
        try:
            args = (str(terminal), str(debt), str(shares))
            dcf = decision.multi_stage_dcf(str(fcff), str(wacc), str(growth), *args, years=years)
            k = st.columns(3)
            fair = float(dcf["per_share"])
            k[0].metric(
                "Value per share",
                money(fair, 2),
                pct(fair / price - 1, signed=True) + " vs price" if price else None,
            )
            k[1].metric(
                "From the years after",
                pct(dcf["terminal_share_of_ev"]),
                help="Share of value beyond the forecast.",
            )
            if price:
                implied = decision.reverse_dcf(
                    str(fcff), str(wacc), *args, reference_price=str(price), years=years
                )
                found = implied.get("implied_stage1_fcff_growth")
                k[2].metric("Growth the price assumes", pct(found) if found else "outside −60% to 180%")
            grid = pd.DataFrame(dcf["sensitivity_3x3"]).astype(float)
            grid = grid.pivot(index="wacc", columns="terminal_growth", values="per_share")
            grid.index = [pct(v) for v in grid.index]
            grid.columns = [pct(v, 2) for v in grid.columns]
            st.caption("Value per share by discount rate (down) and growth afterwards (across)")
            st.dataframe(grid.rename_axis("Discount rate"), width="stretch")
        except ValueError as exc:
            st.warning(str(exc))
    with options:
        a, b, c = st.columns(3)
        kinds = {
            "Covered call": "covered_call",
            "Long call": "long_call",
            "LEAPS call": "leaps_call",
            "Long put": "long_put",
        }
        kind = kinds[a.selectbox("Strategy", list(kinds))]
        spot = a.number_input("Share price", min_value=0.01, value=100.0)
        strike = b.number_input("Strike", min_value=0.01, value=105.0)
        left = b.number_input("Days to expiry", 1, 1095, 45)
        premium = c.number_input(
            "Market premium per share", min_value=0.0, value=0.0, help="Leave at 0 to use the volatility."
        )
        vol = c.slider("Volatility", 5, 150, 30, format="%d%%", disabled=premium > 0) / 100
        out = quant.analyze_option_strategy(kind, spot, strike, left, premium or "", vol)
        if out["greeks"]:
            g = out["greeks"]
            k = st.columns(5)
            k[0].metric("Premium per contract", money(out["contract_cash_100sh"], 2))
            k[1].metric("Implied volatility", pct(out["implied_vol_used"]))
            k[2].metric("Delta", f"{g['delta']:.2f}")
            k[3].metric("Theta a day", f"{g['theta_per_day']:.3f}")
            k[4].metric("Ends in the money", pct(g["nd2_itm_prob"], 0), help="Risk-neutral probability.")
            paid = out["option_premium_per_share"]
            prices = [spot * (0.6 + 0.8 * i / 80) for i in range(81)]
            profit = {
                "covered_call": lambda s: min(s, strike) - spot + paid,
                "long_put": lambda s: max(strike - s, 0) - paid,
            }.get(kind, lambda s: max(s - strike, 0) - paid)
            chart = pd.DataFrame({"Price": prices, "Profit": [profit(s) * 100 for s in prices]})
            curve = (
                alt.Chart(chart)
                .mark_line(color=BLUE, strokeWidth=2)
                .encode(
                    x=alt.X("Price:Q", title="Share price at expiry", scale=alt.Scale(zero=False)),
                    y=alt.Y("Profit:Q", title="Profit per contract"),
                    tooltip=[alt.Tooltip("Price:Q", format=".2f"), alt.Tooltip("Profit:Q", format=",.0f")],
                )
            )
            zero = alt.Chart(pd.DataFrame({"y": [0]})).mark_rule(color=GREY).encode(y="y:Q")
            st.altair_chart((zero + curve).properties(height=260), width="stretch")
        else:
            st.warning("No volatility gives that premium: it is outside the no-arbitrage range.")
        notes(out)
    with replay:
        a, b = st.columns(2)
        symbol = a.text_input("Symbol", "QQQ")
        capital = b.number_input("Amount", min_value=100.0, value=10000.0)
        result = load("quant.backtest_strategies", symbol, str(capital))
        if "strategies" in result:
            names = {
                "A_100pct_buy_and_hold": "Buy and hold",
                "B_70_core_30_drawdown_dip_buy": "70% in, 30% buys dips",
                "C_periodic_dca_10d": "Average in every 10 days",
                "D_80_core_20_daily_3x_sleeve": "80% + 20% in 3x daily",
            }
            rows = [{"strategy": names[k], **v} for k, v in result["strategies"].items()]
            table = frame(
                rows,
                {
                    "strategy": "Strategy",
                    "terminal_wealth": "Ends at",
                    "cagr": "Per year",
                    "max_drawdown": "Worst drop",
                    "sharpe_4pct_rf": "Sharpe",
                },
            )
            table[["Per year", "Worst drop"]] *= 100
            window = result["window"]
            st.caption(f"{window['from']} to {window['to']}")
            show(
                table,
                **{
                    "Ends at": amount("Ends at"),
                    "Per year": percent("Per year"),
                    "Worst drop": percent("Worst drop"),
                },
            )
        else:
            st.info(f"No price history for {symbol.upper()}. Run `ibkr-agent market-sync`.")
        notes(result)
    with filings:
        symbol = st.text_input("Company", "", placeholder="MSFT")
        if symbol.strip():
            audit = load("decision.filing_red_flag_audit", symbol)
            if audit["status"] != "ok":
                st.info(
                    f"Nothing stored for {symbol.upper()}. Run `ibkr-agent filing-delta {symbol.upper()} --sync`."
                )
            for flag in audit["red_flags"]:
                st.markdown(f"**{flag['severity'].capitalize()}** · {flag['detail']}".replace("$", "\\$"))
            if audit["status"] == "ok" and not audit["red_flags"]:
                st.success("No red flags in the stored filings.")
            changed = (audit.get("risk_factor_delta") or {}).get("newly_added_paragraphs") or []
            if changed:
                st.subheader("New in the risk factors")
                for p in changed:
                    st.text(p["excerpt"])


def decisions(snap, account, data):
    waiting = ops.list_workflow_runs("awaiting_approval", 20)
    st.subheader("Waiting for you")
    if not waiting:
        st.info("Nothing to approve.")
    for run in waiting:
        p = run.get("proposed_action") or {}
        with st.container(border=True):
            title = (
                f"{p['action'].capitalize()} {p['symbol']} for {money(p['amount_base'])} in {p['account']}"
                if p.get("action")
                else p.get("title") or p.get("thesis") or run["workflow_id"]
            )
            st.markdown(f"**{title}**".replace("$", "\\$"))
            if p.get("action"):
                st.text(f"Why: {p['thesis']}\nWrong if: {p['falsifier'] or 'not stated'}")
                gate = ops.get_workflow_run(run["run_id"])["checkpoint"].get("pre_trade_gate") or {}
                for flag in gate.get("gate_flags") or []:
                    st.markdown(f"- {flag['detail']}".replace("$", "\\$"))
            note = st.text_input(
                "Note", key="note" + run["run_id"], label_visibility="collapsed", placeholder="Note"
            )
            yes, no, _ = st.columns([1, 1, 4])
            if yes.button("Approve", key="yes" + run["run_id"], type="primary"):
                act(lambda run=run, note=note: ops.approve_workflow(run["run_id"], note))
            if no.button("Reject", key="no" + run["run_id"]):
                act(
                    lambda run=run, note=note: ops.reject_workflow(
                        run["run_id"], note or "rejected_in_dashboard"
                    )
                )
            st.caption("Approving logs the decision. No order is sent; you place it yourself.")

    left, right = st.columns(2, gap="large")
    with left, st.form("check", clear_on_submit=False):
        st.markdown("**Check a trade idea**")
        a, b = st.columns(2)
        symbol = a.text_input("Symbol")
        action = b.selectbox("Action", ["BUY", "ADD", "TRIM", "SELL"])
        size = a.number_input(f"Amount, {snap['currency']}", min_value=1.0, value=2500.0)
        where = b.selectbox("Account", [x["account"] for x in snap["accounts"]])
        why = st.text_area("Why", height=80)
        wrong = st.text_input("What would prove it wrong")
        if st.form_submit_button("Check") and symbol.strip():
            params = {
                "symbol": symbol,
                "action": action,
                "amount_base": str(size),
                "account": where,
                "thesis": why,
                "falsifier": wrong,
            }
            act(lambda: ops.run_workflow("tax_aware_pre_trade_approval", params))
    with right, st.form("lesson", clear_on_submit=True):
        st.markdown("**Record a lesson**")
        kind = st.selectbox("Kind", ["mistake", "lesson", "goal"])
        title = st.text_input("Title")
        detail = st.text_area("What happened", height=80)
        rule = st.text_input("Rule for next time")
        about = st.text_input("Symbol (optional)")
        if st.form_submit_button("Save"):
            act(
                lambda: knowledge.save_lesson(
                    kind, title, detail, "dashboard", symbol=about, action_rule=rule
                )
            )

    review = load("decision.improvement_loop", None)
    st.subheader("Forecasts")
    score = review["thesis_calibration"]
    k = st.columns(3)
    k[0].metric("Decisions logged", score["logged_theses"])
    k[1].metric("With an exit condition", score["with_explicit_falsifier"])
    k[2].metric(
        "Brier score",
        score["brier_score"] if score["brier_score"] is not None else "–",
        help="0 is perfect, 0.25 is a coin flip.",
    )
    if review["thesis_audit"]:
        show(
            frame(
                review["thesis_audit"],
                {
                    "symbol": "Symbol",
                    "thesis": "Thesis",
                    "falsifier": "Wrong if",
                    "confidence": "Confidence",
                    "outcome_hit": "Came true",
                },
            ).assign(
                **{
                    "Came true": [
                        {1: "yes", 0: "no"}.get(t["outcome_hit"], "open") for t in review["thesis_audit"]
                    ]
                }
            )
        )
    remembered = [*review["past_mistakes"], *review["active_goals"], *review["case_lessons"]]
    if remembered:
        st.subheader("Your rules from experience")
        for item in remembered:
            d = item["data"] if isinstance(item["data"], dict) else {"title": str(item["data"])}
            st.markdown(f"- **{d.get('title', '')}** {d.get('action_rule') or ''}".replace("$", "\\$"))


def act(change):
    """Run one write, then redraw; show the reason if it is refused."""
    try:
        change()
    except ValueError as exc:
        st.error(str(exc))
    else:
        st.rerun()


# --- frame -----------------------------------------------------------------------------------------


def main():
    st.set_page_config(page_title="IBKR Agent Harness", page_icon="📊", layout="wide")
    try:
        snap = finance.portfolio()
    except core.ConfigNotFoundError as exc:
        st.title("IBKR Agent Harness")
        st.info(f"{exc} The quickest way to look around is `ibkr-agent dashboard --demo`.")
        st.stop()
    if "nav" not in snap:
        st.title("IBKR Agent Harness")
        st.info(
            "No complete statement yet. Run `ibkr-agent init --statement flex.xml`, or `ibkr-agent doctor` to see "
            f"what is missing ({snap.get('status', 'unavailable')})."
        )
        st.stop()
    with st.sidebar:
        st.markdown("### IBKR Agent Harness")
        page = st.radio("Page", PAGES, label_visibility="collapsed")
        names = [a["account"] for a in snap["accounts"]]
        chosen = st.selectbox("Account", ["All accounts", *names]) if len(names) > 1 else names[0]
        account = chosen if chosen in names and len(names) > 1 else None
        st.caption(f"Statement of {snap['as_of']}. Reads only; never places orders.")
    st.title(page)
    if core.config().get("demo"):
        st.info(
            "Demo mode: a synthetic portfolio and synthetic prices. Not real results or a recommendation."
        )
    if snap["stale"]:
        st.warning(f"This statement is from {snap['as_of']}. Import a newer one before you act on it.")
    if not snap["positions_complete"]:
        st.warning("The statement has no Open Positions section, so holdings and risk are missing.")
    draw = {
        "Overview": overview,
        "Risk": risk,
        "Tax": tax_page,
        "Trades": trades,
        "Research": research,
        "Decisions": decisions,
    }
    draw[page](snap, account, load("tearsheet.collect", account))


main()

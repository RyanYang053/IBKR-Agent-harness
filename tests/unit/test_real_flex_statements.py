"""Shapes that real IBKR Flex statements have and hand-written fixtures tend to miss."""

import json
from datetime import date
from decimal import Decimal

import pytest

from personal_agent import decision, finance, knowledge, market, quant, sessions, tax


def statement(nav, body="", *, account="U1", currency="USD", generated="20260201;010101", positions=""):
    """A single-account statement. ``nav`` is a list of (yyyymmdd, total)."""
    rows = "".join(
        f'<EquitySummaryByReportDateInBase currency="{currency}" reportDate="{d}" total="{v}" cash="{v}"/>'
        for d, v in nav
    )
    return (
        f'<FlexStatement accountId="{account}" fromDate="{nav[0][0]}" toDate="{nav[-1][0]}" '
        f'whenGenerated="{generated}"><EquitySummaryInBase>{rows}</EquitySummaryInBase>'
        f"<OpenPositions>{positions}</OpenPositions>{body}</FlexStatement>"
    )


def load(tmp_path, *statements, name="s.xml"):
    path = tmp_path / name
    path.write_text(
        "<FlexQueryResponse><FlexStatements>" + "".join(statements) + "</FlexStatements></FlexQueryResponse>",
        encoding="utf-8",
    )
    return finance.import_xml(path)


def configure(tmp_path, **finance_cfg):
    cfg = json.loads((tmp_path / "config.json").read_text(encoding="utf-8"))
    cfg["finance"].update({"max_snapshot_age_days": 9999, **finance_cfg})
    (tmp_path / "config.json").write_text(json.dumps(cfg), encoding="utf-8")


def cash(kind, amount, day="20260106", extra=""):
    return (
        f'<CashTransactions><CashTransaction transactionID="c1" type="{kind}" reportDate="{day}" '
        f'currency="USD" fxRateToBase="1" amount="{amount}" {extra}/></CashTransactions>'
    )


NAV_DOUBLES = [("20260105", 1000), ("20260106", 2000), ("20260107", 2000)]


@pytest.mark.parametrize(
    "kind", ["Deposits &amp; Withdrawals", "Deposits/Withdrawals", "deposits &amp;  withdrawals"]
)
def test_deposit_is_not_a_return_in_either_spelling(tmp_path, kind):
    load(tmp_path, statement(NAV_DOUBLES, cash(kind, 1000)))
    perf = finance.performance()
    assert Decimal(perf["twr"]) == 0
    assert perf["contributions"] == "1000"


def test_deposit_counts_on_the_day_it_reaches_nav(tmp_path):
    """Sent on Friday evening, in the reported NAV on Monday: no phantom loss or gain in between."""
    nav = [("20260108", 1000), ("20260109", 1000), ("20260112", 2000)]
    load(
        tmp_path,
        statement(nav, cash("Deposits &amp; Withdrawals", 1000, "20260112", 'dateTime="20260109;203000"')),
    )
    assert [Decimal(i["interval_return"]) for i in finance.performance()["intervals"]] == [0, 0]


def test_shares_transferred_in_are_a_contribution(tmp_path):
    body = (
        '<Transfers><Transfer transactionID="t1" type="ACATS" direction="IN" assetCategory="STK" symbol="MSFT" '
        'currency="USD" fxRateToBase="1" reportDate="20260106" quantity="2" positionAmount="1000" '
        'positionAmountInBase="1000" cashTransfer="0"/></Transfers>'
    )
    load(tmp_path, statement(NAV_DOUBLES, body))
    perf = finance.performance()
    assert Decimal(perf["twr"]) == 0 and Decimal(perf["contributions"]) == 1000


def test_transfer_between_own_accounts_is_neither_contribution_nor_withdrawal(tmp_path):
    configure(tmp_path, accounts={"U1": "taxable", "U2": "tfsa"})

    def leg(account, direction, nav):
        sign = "" if direction == "IN" else "-"
        body = (
            f'<Transfers><Transfer transactionID="{account}" type="INTERNAL" direction="{direction}" symbol="MSFT" '
            f'assetCategory="STK" currency="USD" fxRateToBase="1" reportDate="20260106" quantity="{sign}2" '
            f'positionAmountInBase="{sign}400" cashTransfer="0"/></Transfers>'
        )
        return statement(nav, body, account=account)

    load(
        tmp_path,
        leg("U1", "OUT", [("20260105", 1000), ("20260106", 600)]),
        leg("U2", "IN", [("20260105", 100), ("20260106", 500)]),
    )
    perf = finance.performance()
    assert (Decimal(perf["twr"]), perf["contributions"], perf["withdrawals"]) == (0, "0", "0")


def test_cash_transfer_listed_in_two_sections_counts_once(tmp_path):
    body = cash("Deposits &amp; Withdrawals", 1000) + (
        '<Transfers><Transfer transactionID="t9" type="INTERNAL" direction="IN" assetCategory="CASH" symbol="--" '
        'currency="USD" fxRateToBase="1" reportDate="20260106" cashTransfer="1000"/></Transfers>'
    )
    load(tmp_path, statement(NAV_DOUBLES, body))
    assert finance.performance()["contributions"] == "1000"


def test_unrecognised_flow_is_reported_against_change_in_nav(tmp_path):
    """IBKR states a 1000 deposit but the query left Cash Transactions out."""
    body = (
        '<ChangeInNAV currency="USD" fromDate="20260105" toDate="20260107" startingValue="1000" '
        'endingValue="2000" depositsWithdrawals="1000"/>'
    )
    load(tmp_path, statement(NAV_DOUBLES, body))
    perf = finance.performance()
    assert perf["flow_check"][0]["stated_by_ibkr"] == "1000"
    assert any("flow_check" in text for text in perf["limitations"])


def test_matching_change_in_nav_passes_the_check(tmp_path):
    body = cash("Deposits &amp; Withdrawals", 1000) + (
        '<ChangeInNAV currency="USD" fromDate="20260105" toDate="20260107" startingValue="1000" '
        'endingValue="2000" depositsWithdrawals="1000"/>'
    )
    load(tmp_path, statement(NAV_DOUBLES, body))
    assert finance.performance()["flow_check"] == "ok"


def test_days_before_first_funding_are_skipped(tmp_path):
    nav = [("20260105", 0), ("20260106", 0), ("20260107", 1000), ("20260108", 1100)]
    load(tmp_path, statement(nav, cash("Deposits &amp; Withdrawals", 1000, "20260107")))
    perf = finance.performance()
    assert perf["status"] != "invalid_nav"
    assert Decimal(perf["twr"]) == Decimal("0.1")


def test_lot_rows_do_not_double_count_positions(tmp_path):
    row = (
        '<OpenPosition levelOfDetail="{}" reportDate="20260107" conid="1" symbol="MSFT" assetCategory="STK" '
        'currency="USD" position="{}" positionValue="{}"/>'
    )
    positions = row.format("SUMMARY", 3, 300) + row.format("LOT", 1, 100) + row.format("LOT", 2, 200)
    load(tmp_path, statement(NAV_DOUBLES, positions=positions))
    assert [p["quantity"] for p in finance.portfolio()["positions"]] == ["3"]


@pytest.mark.parametrize(
    "raw",
    [
        "20260105",
        "2026-01-05",
        "20260105;093000",
        "20260105,093000",
        "2026-01-05 09:30:00",
        "2026-01-05T09:30",
    ],
)
def test_flex_date_formats(raw):
    assert finance.day(raw) == "2026-01-05"


@pytest.mark.parametrize("raw", ["01/05/2026", "05-Jan-26", "", "2026010"])
def test_other_date_formats_say_what_to_change(raw):
    with pytest.raises(ValueError, match="yyyyMMdd"):
        finance.day(raw)


def test_transaction_filter_handles_iso_dates_and_trade_only_rows(tmp_path):
    trades = (
        '<Trades><Trade tradeID="1" symbol="A" conid="1" tradeDate="2026-01-05" currency="USD" buySell="BUY"/>'
        '<Trade tradeID="2" symbol="B" conid="2" reportDate="2026-01-07" currency="USD" buySell="BUY"/>'
        '<Trade tradeID="" transactionID="77" symbol="C" conid="3" reportDate="20260107" currency="USD"/></Trades>'
    )
    load(tmp_path, statement(NAV_DOUBLES, trades))
    found = finance.transactions("trade", start="20260106", end="2026-01-07")
    assert [r["fields"]["symbol"] for r in found] == ["B", "C"]


def test_real_split_description_is_understood():
    text = "NVDA(US67066G1040) SPLIT 10 FOR 1 (NVDA, NVIDIA CORP, US67066G1040)"
    assert tax.split_ratio({"type": "FS", "description": text}) == 10
    assert tax.split_ratio({"description": "XYZ(US1) SPLIT 1 FOR 20 (XYZ, XYZ INC, US1)"}) == Decimal("0.05")
    assert tax.split_ratio({"description": "XYZ(US1) CASH DIVIDEND USD 0.24 PER SHARE"}) is None


def test_counterfactual_restates_trades_made_before_a_split(tmp_path):
    configure(tmp_path)
    body = (
        '<Trades><Trade tradeID="1" symbol="NVDA" conid="1" assetCategory="STK" currency="USD" buySell="BUY" '
        'tradeDate="20260106" quantity="1" tradePrice="1000" ibCommission="0"/></Trades>'
        '<CorporateActions><CorporateAction transactionID="9" symbol="NVDA" conid="1" reportDate="20260107" '
        'type="FS" description="NVDA(US67066G1040) SPLIT 10 FOR 1 (NVDA, NVIDIA CORP)"/></CorporateActions>'
    )
    position = (
        '<OpenPosition levelOfDetail="SUMMARY" reportDate="20260108" conid="1" symbol="NVDA" assetCategory="STK" '
        'currency="USD" position="10" positionValue="1100"/>'
    )
    nav = [("20260105", 1000), ("20260108", 1100)]
    load(tmp_path, statement(nav, body, positions=position))
    out = decision.counterfactual_attribution(30)
    assert out["wealth_comparison"]["net_active_trading_alpha_base"] == "100.00"


def test_counterfactual_does_not_invent_an_exchange_rate(tmp_path):
    body = (
        '<Trades><Trade tradeID="1" symbol="SAP" conid="1" assetCategory="STK" currency="EUR" buySell="BUY" '
        'tradeDate="20260106" quantity="1" tradePrice="100"/></Trades>'
    )
    load(tmp_path, statement(NAV_DOUBLES, body))
    out = decision.counterfactual_attribution(30)
    assert out["attribution_breakdown"]["scored_trades_count"] == 0
    assert out["unpriced_closed_trades"][0]["reason"] == "no EUR/USD rate"


def test_proposed_trade_adds_up_every_account(tmp_path):
    configure(tmp_path, accounts={"U1": "taxable", "U2": "tfsa"})
    today = finance.previous_session(date.today()).strftime("%Y%m%d")
    position = (
        f'<OpenPosition levelOfDetail="SUMMARY" reportDate="{today}" conid="1" symbol="MSFT" assetCategory="STK" '
        'currency="USD" position="1" positionValue="400"/>'
    )
    load(
        tmp_path,
        statement([(today, 1000)], account="U1", positions=position),
        statement([(today, 1000)], account="U2", positions=position),
    )
    out = decision.hypothetical_trade("1", "1", "400", "USD")
    assert out["current_value_base"] == "800" and out["combined_value_base"] == "1200"


def test_statement_from_before_a_market_holiday_is_fresh(monkeypatch):
    class Monday(date):
        @classmethod
        def today(cls):
            return cls(2026, 12, 28)

    monkeypatch.setattr(finance, "date", Monday)
    assert finance._stale("2026-12-24", {"max_snapshot_age_days": 7}) is False  # Friday was Christmas
    assert finance._stale("2026-12-23", {"max_snapshot_age_days": 7}) is True


def test_nyse_holidays_match_the_published_calendar():
    published = {
        2025: "0101 0120 0217 0418 0526 0619 0704 0901 1127 1225",
        2026: "0101 0119 0216 0403 0525 0619 0703 0907 1126 1225",
        2027: "0101 0118 0215 0326 0531 0618 0705 0906 1125 1224",
    }
    for year, days in published.items():
        assert {d.strftime("%m%d") for d in sessions.nyse_holidays(year)} == set(days.split())


def test_forget_deletes_memory_as_well_as_documents():
    knowledge.save("fact", "likes index funds", "chat-2026-01")
    kept = knowledge.save("fact", "reports in USD", "operator")
    out = knowledge.forget_source("chat-2026-01")
    assert out["memories_removed"] == 1
    assert knowledge.recall("index funds") == []
    assert [m["id"] for m in knowledge.list_memory()] == [kept]


def test_implied_vol_of_a_cheap_option_is_not_rounded_away():
    raw = quant._bsm(100, 150, 60, 0.04, 0.25, "call")["raw_price"]
    solved = quant.analyze_option_strategy("long_call", 100, 150, 60, premium=repr(raw))
    assert solved["solved_iv_from_premium"] == pytest.approx(0.25, abs=1e-4)


def test_benchmark_and_portfolio_returns_cover_the_same_days(monkeypatch):
    """Bars that start mid-ledger must not be compared with the whole ledger's return."""
    days = [f"2026-01-{d:02d}" for d in range(5, 9)]
    intervals = [
        {"from": a, "to": b, "external_flow": "0", "interval_return": r}
        for (a, b), r in zip(zip(days, days[1:]), ["1", "0.1", "0.1"])
    ]
    monkeypatch.setattr(quant, "performance", lambda: {"intervals": intervals, "twr": "1.42"})
    monkeypatch.setattr(quant, "policy_compliance", lambda account=None: {})
    monkeypatch.setattr(decision, "portfolio_factor_risk", lambda **k: {})
    monkeypatch.setattr(
        market,
        "bars",
        lambda s, n: [{"date": d, "close": c} for d, c in zip(days[1:], ["100", "100", "110"])],
    )
    out = quant.advanced_tail_and_regime_risk()["beta_adjusted_attribution"]
    assert out["portfolio_return_cad_approx"] == 0.21 and out["benchmark_usd_price_return"] == 0.1


def test_page_text_survives_a_missing_head_close_tag():
    parser = market._TextExtractor()
    parser.feed("<html><head><title>t</title><body><p>one<br>two</p></body></html>")
    assert "".join(parser.parts).split() == ["one", "two"]


def test_rebuild_picks_up_what_an_older_version_ignored(tmp_path):
    from personal_agent import core, doctor

    body = (
        '<Transfers><Transfer transactionID="t1" type="ACATS" direction="IN" symbol="MSFT" currency="USD" '
        'fxRateToBase="1" reportDate="20260106" positionAmountInBase="1000"/></Transfers>'
    )
    load(tmp_path, statement(NAV_DOUBLES, body))
    with core.db("finance") as c:  # what a ledger written by the previous release looks like
        c.execute("DELETE FROM records WHERE category='transfer'")
        c.execute("UPDATE imports SET reader=1")
    assert Decimal(finance.performance()["twr"]) == 1
    assert "ibkr-agent rebuild" in doctor.run()["next_steps"]
    assert finance.rebuild() == {"status": "ok", "statements_read": 1, "failed": []}
    assert Decimal(finance.performance()["twr"]) == 0
    assert finance.outdated_imports() == 0


def test_a_ledger_from_the_previous_release_opens(tmp_path):
    """The old tables had no multiplier, contract or reader column."""
    import sqlite3

    from personal_agent import core

    core.private_dir(core.home())
    with sqlite3.connect(core.home() / "finance.sqlite3") as c:
        c.executescript("""
        CREATE TABLE imports(hash TEXT PRIMARY KEY, imported_at TEXT);
        CREATE TABLE positions(account TEXT, date TEXT, conid TEXT, symbol TEXT, asset TEXT, currency TEXT,
            quantity TEXT, value_base TEXT, PRIMARY KEY(account,date,conid));
        INSERT INTO imports VALUES('old', '2026-01-01');
        """)
    load(tmp_path, statement(NAV_DOUBLES))
    assert finance.outdated_imports() == 1
    assert finance.load_full_portfolio_snapshot().nav == 2000

"""Synthetic, fully offline demo data.

``seed_demo_home`` writes a self-consistent synthetic IBKR Flex statement (two accounts:
a taxable margin account and a TFSA, CAD base currency, USD stocks) plus synthetic daily
price bars into an isolated ``PERSONAL_AGENT_HOME`` so the CLI, MCP servers and Streamlit
dashboard can be explored without a brokerage account, API keys or network access.

Every number is generated from a fixed random seed. Nothing here is real market data,
a real account, a forecast or a recommendation.
"""

from __future__ import annotations

import json
import os
import random
import shutil
from datetime import date, timedelta
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path
from typing import NamedTuple

DEMO_ACCOUNTS = {"U0000001": "taxable", "U0000002": "tfsa"}
DEMO_BASE_CURRENCY = "CAD"
DEMO_USD_CAD = Decimal("1.3500")
DEMO_PROVIDER = "synthetic_demo"
DEMO_TRADING_DAYS = 500  # two synthetic years of bars
DEMO_STATEMENT_DAYS = 250  # one year of daily NAV inside the statement


class _Stock(NamedTuple):
    start: float  # USD
    beta: float  # to the synthetic market factor
    drift: float  # daily, on top of beta * market
    noise: float  # idiosyncratic daily volatility
    dividend: float = 0.0  # USD per share and quarter


_UNIVERSE = {
    "SPY": _Stock(510, 1.00, 0.0000, 0.002, 1.75),
    "QQQ": _Stock(440, 1.15, 0.0001, 0.004, 0.70),
    "MSFT": _Stock(410, 1.05, 0.0001, 0.010, 0.75),
    "NVDA": _Stock(95, 1.70, 0.0010, 0.020),
    "AAPL": _Stock(190, 0.95, 0.0001, 0.011, 0.25),
    "GOOGL": _Stock(160, 1.05, 0.0004, 0.012, 0.20),
    "COST": _Stock(850, 0.70, 0.0002, 0.009, 1.15),
    "JPM": _Stock(200, 0.90, 0.0003, 0.010, 1.15),
    "XOM": _Stock(118, 0.45, -0.0011, 0.012, 0.95),
}
_INITIAL_DEPOSIT_CAD = {"taxable": Decimal("175000"), "tfsa": Decimal("65000")}
_MID_DEPOSIT_CAD = Decimal("7000")  # TFSA contribution half-way through the statement
# (statement day, account, side, symbol, quantity)
_TRADES = [
    (0, "taxable", "BUY", "QQQ", 40),
    (0, "taxable", "BUY", "MSFT", 25),
    (0, "taxable", "BUY", "NVDA", 170),
    (0, "taxable", "BUY", "AAPL", 40),
    (0, "taxable", "BUY", "COST", 10),
    (0, "taxable", "BUY", "JPM", 45),
    (0, "taxable", "BUY", "XOM", 90),
    (0, "tfsa", "BUY", "SPY", 35),
    (0, "tfsa", "BUY", "QQQ", 15),
    (0, "tfsa", "BUY", "GOOGL", 45),
    (95, "taxable", "SELL", "NVDA", 40),
    (126, "tfsa", "BUY", "SPY", 5),
    # Sold at a loss, then bought back in the TFSA eight sessions later: a superficial loss.
    (180, "taxable", "SELL", "XOM", 60),
    (188, "tfsa", "BUY", "XOM", 30),
    (215, "taxable", "BUY", "JPM", 15),
]
_DIVIDEND_DAYS = (50, 112, 174, 236)
_COMMISSION_USD = Decimal("1.00")
_CONIDS = {sym: str(900000 + i) for i, sym in enumerate(sorted(_UNIVERSE))}


def _q(value, places="0.01"):
    return Decimal(value).quantize(Decimal(places), rounding=ROUND_HALF_UP)


def _business_days(end: date, count: int) -> list[date]:
    days: list[date] = []
    cursor = end
    while len(days) < count:
        if cursor.weekday() < 5:
            days.append(cursor)
        cursor -= timedelta(days=1)
    return list(reversed(days))


def _last_business_day(today: date | None = None) -> date:
    d = today or date.today()
    while d.weekday() >= 5:
        d -= timedelta(days=1)
    return d


def synthetic_prices(
    end: date | None = None, seed: int = 42
) -> dict[str, list[tuple[date, Decimal, Decimal]]]:
    """Deterministic one-factor GBM bars: {symbol: [(day, open, close), ...]} in USD."""
    rng = random.Random(seed)
    days = _business_days(_last_business_day(end), DEMO_TRADING_DAYS)
    market = [rng.gauss(0.0005, 0.0105) for _ in days]
    out: dict[str, list[tuple[date, Decimal, Decimal]]] = {}
    for sym in sorted(_UNIVERSE):
        stock = _UNIVERSE[sym]
        price = stock.start
        rows = []
        for i, d in enumerate(days):
            ret = 0.0 if i == 0 else stock.beta * market[i] + stock.drift + rng.gauss(0.0, stock.noise)
            prev = price
            price = max(1.0, price * (1.0 + ret))
            gap = rng.gauss(0.0, 0.002)
            open_px = prev * (1.0 + gap) if i else price
            rows.append((d, _q(open_px, "0.0001"), _q(price, "0.0001")))
        out[sym] = rows
    return out


def _flex_date(d: date) -> str:
    return d.strftime("%Y%m%d")


def _account_statement(account_id, alias, stmt_days, close) -> str:
    """One account's Flex statement: replay the scripted trades and dividends over the synthetic prices."""
    first, last = stmt_days[0], stmt_days[-1]
    mid = stmt_days[len(stmt_days) // 2]
    cash = Decimal(0)
    holdings: dict[str, int] = {}
    cost_usd: dict[str, Decimal] = {}
    trades, cash_rows = [], []

    def book_cash(kind, day, currency, amount, sym=""):
        nonlocal cash
        in_base = amount * (DEMO_USD_CAD if currency == "USD" else 1)
        cash += in_base
        ident = f' symbol="{sym}" conid="{_CONIDS[sym]}"' if sym else ""
        cash_rows.append(
            f'<CashTransaction transactionID="C-{account_id}-{len(cash_rows) + 1:03d}" type="{kind}"{ident} '
            f'dateTime="{_flex_date(day)}" reportDate="{_flex_date(day)}" currency="{currency}" '
            f'fxRateToBase="{DEMO_USD_CAD if currency == "USD" else 1}" amount="{amount}"/>'
        )

    book_cash("Deposits &amp; Withdrawals", first, "CAD", _INITIAL_DEPOSIT_CAD[alias])
    nav_rows = []
    for i, d in enumerate(stmt_days):
        if alias == "tfsa" and d == mid:
            book_cash("Deposits &amp; Withdrawals", d, "CAD", _MID_DEPOSIT_CAD)
        if i in _DIVIDEND_DAYS:
            for sym, qty in sorted(holdings.items()):
                paid = _q(Decimal(str(_UNIVERSE[sym].dividend)) * qty)
                if paid:
                    book_cash("Dividends", d, "USD", paid, sym)
                    book_cash("Withholding Tax", d, "USD", -_q(paid * Decimal("0.15")), sym)
        for _, _, side, sym, qty in [t for t in _TRADES if t[0] == i and t[1] == alias]:
            px = close[sym][d]
            gross_usd = Decimal(qty) * px
            if side == "BUY":
                holdings[sym] = holdings.get(sym, 0) + qty
                cost_usd[sym] = cost_usd.get(sym, Decimal(0)) + gross_usd + _COMMISSION_USD
                cash -= (gross_usd + _COMMISSION_USD) * DEMO_USD_CAD
            else:
                cost_usd[sym] -= cost_usd[sym] * qty / holdings[sym]
                holdings[sym] -= qty
                cash += (gross_usd - _COMMISSION_USD) * DEMO_USD_CAD
            trades.append(
                f'<Trade tradeID="T-{account_id}-{len(trades) + 1:03d}" conid="{_CONIDS[sym]}" symbol="{sym}" assetCategory="STK" '
                f'currency="USD" fxRateToBase="{DEMO_USD_CAD}" tradeDate="{_flex_date(d)}" '
                f'reportDate="{_flex_date(d)}" buySell="{side}" quantity="{qty if side == "BUY" else -qty}" '
                f'tradePrice="{px}" multiplier="1" ibCommission="-{_COMMISSION_USD}" ibCommissionCurrency="USD"/>'
            )
        invested = sum((Decimal(q) * close[s][d] * DEMO_USD_CAD for s, q in holdings.items()), Decimal(0))
        nav_rows.append(
            f'<EquitySummaryByReportDateInBase currency="CAD" reportDate="{_flex_date(d)}" '
            f'total="{_q(cash + invested)}" cash="{_q(cash)}"/>'
        )
        if cash < 0:
            raise AssertionError(f"demo account {alias} would hold negative cash on {d}")
    positions = [
        f'<OpenPosition levelOfDetail="SUMMARY" reportDate="{_flex_date(last)}" conid="{_CONIDS[sym]}" '
        f'currency="USD" fxRateToBase="{DEMO_USD_CAD}" symbol="{sym}" assetCategory="STK" position="{qty}" '
        f'multiplier="1" positionValue="{_q(Decimal(qty) * close[sym][last])}" '
        f'costBasisMoney="{_q(cost_usd[sym])}"/>'
        for sym, qty in sorted(holdings.items())
        if qty
    ]
    positions.append(
        f'<OpenPosition levelOfDetail="SUMMARY" reportDate="{_flex_date(last)}" conid="CASH-{account_id}" '
        f'currency="CAD" symbol="CASH" assetCategory="CASH" position="{_q(cash)}" positionValue="{_q(cash)}"/>'
    )
    return (
        f'<FlexStatement accountId="{account_id}" fromDate="{_flex_date(first)}" toDate="{_flex_date(last)}" '
        f'whenGenerated="{_flex_date(last)};235959">\n'
        + "\n".join(nav_rows)
        + "\n<OpenPositions>\n"
        + "\n".join(positions)
        + "\n</OpenPositions>"
        + "\n<Trades>\n"
        + "\n".join(trades)
        + "\n</Trades>"
        + "\n<CashTransactions>\n"
        + "\n".join(cash_rows)
        + "\n</CashTransactions>"
        + "\n</FlexStatement>"
    )


def build_statement(prices: dict[str, list[tuple[date, Decimal, Decimal]]]) -> bytes:
    """Build a Flex-style activity statement consistent with ``prices`` (NAV = cash + positions)."""
    stmt_days = [d for d, _, _ in prices["SPY"]][-DEMO_STATEMENT_DAYS:]
    close = {sym: {d: c for d, _, c in rows} for sym, rows in prices.items()}
    statements = [_account_statement(acct, alias, stmt_days, close) for acct, alias in DEMO_ACCOUNTS.items()]
    body = "\n".join(statements)
    return (
        '<?xml version="1.0"?>\n<!-- SYNTHETIC DEMO DATA: not a real account, statement or market history. -->\n'
        f"<FlexQueryResponse>\n<FlexStatements>\n{body}\n</FlexStatements>\n</FlexQueryResponse>\n"
    ).encode()


def demo_config() -> dict:
    return {
        "timezone": "America/Toronto",
        "knowledge_roots": [],
        "finance": {
            "accounts": dict(DEMO_ACCOUNTS),
            "account_tax_types": {"taxable": "taxable", "tfsa": "tfsa"},
            "base_currency": DEMO_BASE_CURRENCY,
            "flex_queries": [],
            "max_snapshot_age_days": 4000,
            "risk_free_rate": "0.03",
        },
        "market": {"watchlist": sorted(_UNIVERSE), "edgar_contact": ""},
        "policy": {"max_file_bytes": 10000000, "max_tool_rows": 50},
        "demo": True,
    }


def _reset_demo_workspace(root: Path, cfg_path: Path) -> None:
    """Clear a previous demo workspace; refuse to touch any directory that is not one."""
    if cfg_path.exists():
        try:
            is_demo = json.loads(cfg_path.read_text(encoding="utf-8")).get("demo") is True
        except (ValueError, OSError):
            is_demo = False
        if not is_demo:
            raise FileExistsError(
                f"{root} holds a non-demo config.json; choose an empty directory for the demo"
            )
        for stale in root.glob("*.sqlite3*"):
            stale.unlink()
        shutil.rmtree(root / "raw", ignore_errors=True)
    elif any(root.iterdir()):
        raise FileExistsError(f"{root} is not empty and is not a demo workspace; choose an empty directory")


def _seed_notes() -> None:
    """A few journal entries and one proposal waiting for approval, so every screen has something to show."""
    from . import knowledge, ops, quant

    knowledge.save_journal(
        "NVDA",
        "Data-centre demand outgrows supply for two more years.",
        "demo",
        risk="Two quarters of falling data-centre revenue",
        confidence="0.65",
    )
    knowledge.save_journal(
        "XOM", "Oil stays above 80.", "demo", risk="Oil below 65", confidence="0.70", outcome_hit="0"
    )
    knowledge.save_journal(
        "JPM",
        "Net interest income holds up.",
        "demo",
        risk="CET1 below 12%",
        confidence="0.60",
        outcome_hit="1",
    )
    knowledge.save_lesson(
        "mistake",
        "Bought back a loss in the TFSA",
        "Sold XOM at a loss and bought it again in the TFSA eight sessions later.",
        "demo",
        symbol="XOM",
        action_rule="Check the 30-day window across every account before harvesting a loss.",
    )
    knowledge.save_lesson(
        "goal",
        "Write the exit first",
        "Every buy needs a falsifier.",
        "demo",
        action_rule="No falsifier, no buy.",
    )
    quant.upsert_living_thesis(
        "NVDA",
        "Accelerator share above 80%;Software lock-in",
        "Data-centre revenue growth;Gross margin",
        "Next earnings report",
        "gross margin below 70%;export ban",
    )
    ops.run_workflow(
        "tax_aware_pre_trade_approval",
        {
            "symbol": "MSFT",
            "action": "BUY",
            "amount_base": "4000",
            "account": "taxable",
            "thesis": "Add to a below-target position after the pullback.",
            "falsifier": "Cloud growth below 20% for two quarters",
            "confidence": "0.6",
        },
    )


def seed_demo_home(home: str | os.PathLike, *, end: date | None = None, seed: int = 42) -> dict:
    """Create (or refresh) a synthetic demo workspace and point this process at it.

    Writes ``config.json`` and the SQLite stores under ``home``. Returns the paths and
    a short summary. Sets ``PERSONAL_AGENT_HOME`` / ``PERSONAL_AGENT_CONFIG`` for the
    current process so subsequent library calls use the demo workspace.
    """
    root = Path(home).expanduser().resolve()
    root.mkdir(parents=True, exist_ok=True)
    cfg_path = root / "config.json"
    _reset_demo_workspace(root, cfg_path)
    cfg_path.write_text(json.dumps(demo_config(), indent=2), encoding="utf-8")
    os.environ["PERSONAL_AGENT_HOME"] = str(root)
    os.environ["PERSONAL_AGENT_CONFIG"] = str(cfg_path)
    os.environ.pop("INVESTMENT_OS_PUBLIC_ONLY", None)

    from . import core, finance, market

    prices = synthetic_prices(end=end, seed=seed)
    for sym, rows in prices.items():
        market._cache_bars(
            sym,
            [{"ts": d.isoformat(), "open": str(o), "close": str(c), "currency": "USD"} for d, o, c in rows],
            DEMO_PROVIDER,
        )
    with core.db("market") as c:
        market.schema(c)
        for d, _, _ in prices["SPY"][-30:]:
            c.execute(
                "INSERT OR REPLACE INTO fx VALUES(?,?,?,?,?)",
                ("FXUSDCAD", d.isoformat(), str(DEMO_USD_CAD), DEMO_PROVIDER, core.now()),
            )
    statement = root / "demo_statement.xml"
    statement.write_bytes(build_statement(prices))
    imported = finance.import_xml(statement)
    snap = finance.portfolio()
    _seed_notes()
    return {
        "status": "ok",
        "home": str(root),
        "config": str(cfg_path),
        "statement": str(statement),
        "import_status": imported.get("status"),
        "as_of": snap.get("as_of"),
        "nav": snap.get("nav"),
        "currency": snap.get("currency"),
        "positions": snap.get("position_count"),
        "symbols": sorted(_UNIVERSE),
        "data": "synthetic (fixed seed); not real market data or a real account",
    }

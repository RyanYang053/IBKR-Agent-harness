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

DEMO_ACCOUNTS = {"U0000001": "taxable", "U0000002": "tfsa"}
DEMO_BASE_CURRENCY = "CAD"
DEMO_USD_CAD = Decimal("1.3500")
DEMO_PROVIDER = "synthetic_demo"
DEMO_TRADING_DAYS = 260  # one synthetic year of bars (risk tools need >= 100)
DEMO_STATEMENT_DAYS = 120  # daily NAV history inside the statement

# symbol: (start price USD, beta to the synthetic market factor, idiosyncratic daily vol)
_UNIVERSE = {
    "QQQ": (440.0, 1.10, 0.004),
    "SPY": (510.0, 1.00, 0.002),
    "MSFT": (410.0, 1.05, 0.010),
    "NVDA": (115.0, 1.70, 0.022),
    "AAPL": (190.0, 0.95, 0.011),
}
# account alias -> list of (symbol, quantity bought on the first statement day)
_INITIAL_BUYS = {
    "taxable": [("QQQ", 40), ("MSFT", 25), ("NVDA", 120), ("AAPL", 40)],
    "tfsa": [("SPY", 30), ("QQQ", 10)],
}
_INITIAL_DEPOSIT_CAD = {"taxable": Decimal("100000"), "tfsa": Decimal("40000")}
_MID_DEPOSIT_CAD = Decimal("7000")  # TFSA contribution part-way through the statement
_PARTIAL_SELL = ("taxable", "NVDA", 40)  # realized disposition for the ACB demo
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
    end: date | None = None, seed: int = 7
) -> dict[str, list[tuple[date, Decimal, Decimal]]]:
    """Deterministic one-factor GBM bars: {symbol: [(day, open, close), ...]} in USD."""
    rng = random.Random(seed)
    days = _business_days(_last_business_day(end), DEMO_TRADING_DAYS)
    market = [rng.gauss(0.0005, 0.0105) for _ in days]
    out: dict[str, list[tuple[date, Decimal, Decimal]]] = {}
    for sym in sorted(_UNIVERSE):
        start, beta, idio = _UNIVERSE[sym]
        price = start
        rows = []
        for i, d in enumerate(days):
            ret = 0.0 if i == 0 else beta * market[i] + rng.gauss(0.0, idio)
            prev = price
            price = max(1.0, price * (1.0 + ret))
            gap = rng.gauss(0.0, 0.002)
            open_px = prev * (1.0 + gap) if i else price
            rows.append((d, _q(open_px, "0.0001"), _q(price, "0.0001")))
        out[sym] = rows
    return out


def _flex_date(d: date) -> str:
    return d.strftime("%Y%m%d")


def build_statement(prices: dict[str, list[tuple[date, Decimal, Decimal]]]) -> bytes:
    """Build a Flex-style activity statement consistent with ``prices`` (NAV = cash + positions)."""
    all_days = [d for d, _, _ in prices["SPY"]]
    stmt_days = all_days[-DEMO_STATEMENT_DAYS:]
    close = {sym: {d: c for d, _, c in rows} for sym, rows in prices.items()}
    first, last = stmt_days[0], stmt_days[-1]
    mid = stmt_days[len(stmt_days) // 2]
    sell_day = stmt_days[(len(stmt_days) * 3) // 4]
    trade_seq = 0
    statements = []
    for account_id, alias in DEMO_ACCOUNTS.items():
        cash = _INITIAL_DEPOSIT_CAD[alias]
        holdings: dict[str, int] = {}
        trades, cash_rows = [], []
        cash_rows.append(
            f'<CashTransaction transactionID="D-{account_id}-1" type="Deposits/Withdrawals" '
            f'dateTime="{_flex_date(first)}" currency="CAD" amount="{cash}"/>'
        )
        events: dict[date, list[tuple[str, str, int]]] = {
            first: [("BUY", s, q) for s, q in _INITIAL_BUYS[alias]]
        }
        if alias == _PARTIAL_SELL[0]:
            events.setdefault(sell_day, []).append(("SELL", _PARTIAL_SELL[1], _PARTIAL_SELL[2]))
        nav_rows = []
        for d in stmt_days:
            if alias == "tfsa" and d == mid:
                cash += _MID_DEPOSIT_CAD
                cash_rows.append(
                    f'<CashTransaction transactionID="D-{account_id}-2" type="Deposits/Withdrawals" '
                    f'dateTime="{_flex_date(d)}" currency="CAD" amount="{_MID_DEPOSIT_CAD}"/>'
                )
            for side, sym, qty in events.get(d, []):
                trade_seq += 1
                px = close[sym][d]
                gross_cad = Decimal(qty) * px * DEMO_USD_CAD
                fee_cad = _COMMISSION_USD * DEMO_USD_CAD
                if side == "BUY":
                    holdings[sym] = holdings.get(sym, 0) + qty
                    cash -= gross_cad + fee_cad
                    signed_qty = qty
                else:
                    holdings[sym] -= qty
                    cash += gross_cad - fee_cad
                    signed_qty = -qty
                trades.append(
                    f'<Trade tradeID="T{trade_seq:05d}" conid="{_CONIDS[sym]}" symbol="{sym}" assetCategory="STK" '
                    f'currency="USD" fxRateToBase="{DEMO_USD_CAD}" tradeDate="{_flex_date(d)}" buySell="{side}" '
                    f'quantity="{signed_qty}" tradePrice="{px}" multiplier="1" ibCommission="-{_COMMISSION_USD}" '
                    f'ibCommissionCurrency="USD"/>'
                )
            invested = sum((Decimal(q) * close[s][d] * DEMO_USD_CAD for s, q in holdings.items()), Decimal(0))
            nav_rows.append(
                f'<EquitySummaryByReportDateInBase currency="CAD" reportDate="{_flex_date(d)}" '
                f'total="{_q(cash + invested)}" cash="{_q(cash)}"/>'
            )
        if cash < 0:
            raise AssertionError(f"demo account {alias} would hold negative cash")
        positions = []
        for sym in sorted(holdings):
            qty = holdings[sym]
            if not qty:
                continue
            bought = sum(q for s, q in _INITIAL_BUYS[alias] if s == sym)
            lot_cost = Decimal(bought) * close[sym][first] + _COMMISSION_USD
            positions.append(
                f'<OpenPosition levelOfDetail="SUMMARY" reportDate="{_flex_date(last)}" conid="{_CONIDS[sym]}" '
                f'currency="USD" fxRateToBase="{DEMO_USD_CAD}" symbol="{sym}" assetCategory="STK" position="{qty}" '
                f'positionValue="{_q(Decimal(qty) * close[sym][last])}" '
                f'costBasisMoney="{_q(lot_cost * Decimal(qty) / Decimal(bought))}"/>'
            )
        positions.append(
            f'<OpenPosition levelOfDetail="SUMMARY" reportDate="{_flex_date(last)}" conid="CASH-{account_id}" '
            f'currency="CAD" symbol="CASH" assetCategory="CASH" position="{_q(cash)}" positionValue="{_q(cash)}"/>'
        )
        statements.append(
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


def seed_demo_home(home: str | os.PathLike, *, end: date | None = None, seed: int = 7) -> dict:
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

    from . import finance, market

    prices = synthetic_prices(end=end, seed=seed)
    for sym, rows in prices.items():
        market._cache_bars(
            sym,
            [{"ts": d.isoformat(), "open": str(o), "close": str(c), "currency": "USD"} for d, o, c in rows],
            DEMO_PROVIDER,
        )
    statement = root / "demo_statement.xml"
    statement.write_bytes(build_statement(prices))
    imported = finance.import_xml(statement)
    snap = finance.portfolio()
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

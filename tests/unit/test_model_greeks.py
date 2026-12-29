"""Options on a Flex statement get a delta without TWS."""

from decimal import Decimal

import pytest

from personal_agent import finance, greeks, market, quant
from tests.unit.test_real_flex_statements import configure, load, statement

DAY, EXPIRY = "20260107", "20260206"  # 30 days
STOCK = (
    f'<OpenPosition levelOfDetail="SUMMARY" reportDate="{DAY}" conid="1" symbol="NVDA" assetCategory="STK" '
    'currency="USD" position="100" positionValue="10000"/>'
)


def option(mark, *, right="C", strike="100", qty=-1, terms=True):
    contract = (
        f'strike="{strike}" expiry="{EXPIRY}" putCall="{right}" underlyingSymbol="NVDA"' if terms else ""
    )
    return (
        f'<OpenPosition levelOfDetail="SUMMARY" reportDate="{DAY}" conid="2" underlyingConid="1" '
        f'symbol="NVDA  260206C00100000" assetCategory="OPT" currency="USD" position="{qty}" multiplier="100" '
        f'positionValue="{qty * 100 * mark}" {contract}/>'
    )


@pytest.fixture
def book(tmp_path):
    configure(tmp_path)

    def build(*positions):
        load(tmp_path, statement([("20260106", 20000), (DAY, 20000)], positions="".join(positions)))
        return {p.asset: p for p in finance.load_full_portfolio_snapshot().positions}

    return build


def test_covered_call_offsets_the_stock_it_covers(book):
    """100 shares at 100 and one short at-the-money call priced at 30% volatility.

    Black-Scholes delta at s=k=100, 30 days, 4%: N(d1), d1 = 0.0812 -> 0.5324. Net = 100 - 53.24 shares.
    """
    mark = quant._bsm(100, 100, 30, 0.04, 0.30, "call")["raw_price"]
    held = book(STOCK, option(mark))
    assert float(held["OPT"].delta) == pytest.approx(0.5324, abs=2e-4)
    assert held["OPT"].underlying_price == 100 and held["OPT"].source.endswith(greeks.SOURCE)
    policy = quant.evaluate_policy(mode="AUDIT")
    assert policy["risk_coverage_complete"] is True
    assert policy["exposure_summary"]["economic_equity_exposure"] == pytest.approx(
        (10000 - 5324) / 20000, abs=2e-4
    )
    assert not [b for b in policy["hard_blocks"] if b["rule"] == "option_delta_notional_unavailable"]


def test_put_delta_is_negative_and_spot_can_come_from_price_history(book):
    market._cache_bars("NVDA", [{"ts": "2026-01-07", "close": "100"}], "test")
    mark = quant._bsm(100, 95, 30, 0.04, 0.40, "put")["raw_price"]
    held = book(option(mark, right="P", strike="95", qty=2))
    assert -0.5 < float(held["OPT"].delta) < 0


def test_deep_in_the_money_mark_just_under_the_floor_moves_with_the_stock(book):
    assert book(STOCK, option(59.9, strike="40"))["OPT"].delta == Decimal("1.0")


@pytest.mark.parametrize(
    "position", [option(3.6, terms=False), option(250.0)], ids=["no terms", "impossible mark"]
)
def test_no_guess_when_the_data_does_not_support_one(book, position):
    assert book(STOCK, position)["OPT"].delta is None
    blocks = quant.evaluate_policy(mode="AUDIT")["hard_blocks"]
    assert any(b["rule"] == "option_delta_notional_unavailable" for b in blocks)

"""Cross-check the finance engines against textbook / spreadsheet reference values."""

import math
from datetime import date
from decimal import Decimal

import pytest

from personal_agent import decision, finance, quant


# Hull, Options, Futures and Other Derivatives, Example 15.6: S=42, K=40, r=10%, sigma=20%, T=0.5
@pytest.mark.parametrize("kind,expected", [("call", 4.7594), ("put", 0.8086)])
def test_black_scholes_matches_hull_example(kind, expected):
    out = quant._bsm(42, 40, 182.5, 0.10, 0.20, kind)
    assert out["theoretical_price"] == pytest.approx(expected, abs=1e-4)


@pytest.mark.parametrize(
    "spot,strike,days,rate,vol",
    [(100, 105, 30, 0.04, 0.35), (250, 200, 400, 0.05, 0.6), (10, 12, 7, 0.0, 0.9)],
)
def test_put_call_parity(spot, strike, days, rate, vol):
    c = quant._bsm(spot, strike, days, rate, vol, "call")["theoretical_price"]
    p = quant._bsm(spot, strike, days, rate, vol, "put")["theoretical_price"]
    assert c - p == pytest.approx(spot - strike * math.exp(-rate * days / 365), abs=2e-4)


def test_greeks_signs_and_put_delta_relation():
    c = quant._bsm(100, 100, 90, 0.03, 0.25, "call")
    p = quant._bsm(100, 100, 90, 0.03, 0.25, "put")
    assert 0 < c["delta"] < 1 and -1 < p["delta"] < 0
    assert c["delta"] - p["delta"] == pytest.approx(1.0, abs=1e-4)
    assert c["gamma"] == pytest.approx(p["gamma"]) and c["gamma"] > 0
    assert c["theta_per_day"] < 0


@pytest.mark.parametrize("strategy", ["covered_call", "long_call", "long_put"])
def test_implied_vol_round_trip(strategy):
    kind = "put" if "put" in strategy else "call"
    price = quant._bsm(100, 95 if kind == "put" else 105, 45, 0.04, 0.42, kind)["theoretical_price"]
    out = quant.analyze_option_strategy(
        strategy, "100", "95" if kind == "put" else "105", "45", premium=str(price), risk_free_rate="0.04"
    )
    assert out["iv_solver_status"] == "solved"
    assert out["solved_iv_from_premium"] == pytest.approx(0.42, abs=5e-4)


def test_option_premium_outside_no_arbitrage_bounds_is_refused():
    out = quant.analyze_option_strategy("long_call", "100", "50", "30", premium="10")  # call worth >= ~50
    assert out["iv_solver_status"] == "outside_no_arbitrage_bounds"
    assert out["greeks"] is None


def test_covered_call_and_long_put_payoffs():
    cc = quant.analyze_option_strategy("covered_call", "100", "105", "30", premium="2", cost_basis="90")[
        "covered_call_payoff"
    ]
    assert cc["breakeven_stock_price"] == pytest.approx(88)
    assert cc["max_profit_per_share_if_called"] == pytest.approx(17)
    lp = quant.analyze_option_strategy("long_put", "100", "95", "45", premium="3")["long_put_payoff"]
    assert lp["breakeven_at_expiry"] == pytest.approx(92)
    assert lp["max_loss_100sh"] == pytest.approx(300)
    assert lp["max_profit_100sh_if_underlying_to_zero"] == pytest.approx(9200)


def test_gordon_growth_dcf():
    out = decision.dcf("100", "0.10", "0.02", "50", "10")
    assert Decimal(out["enterprise_value"]) == Decimal("1250")
    assert Decimal(out["per_share"]) == Decimal("120")
    with pytest.raises(ValueError):
        decision.dcf("100", "0.02", "0.02", "0", "10")


def test_multi_stage_dcf_matches_hand_schedule():
    out = decision.multi_stage_dcf(
        "100", "0.09", "0.12", "0.025", "200", "50", years=5, fade=False, include_grid=False
    )
    cf, pv = 100.0, 0.0
    for year in range(1, 6):
        cf *= 1.12
        pv += cf / 1.09**year
    terminal = cf * 1.025 / (0.09 - 0.025) / 1.09**5
    assert float(out["per_share"]) == pytest.approx((pv + terminal - 200) / 50, rel=1e-6)
    assert float(out["terminal_share_of_ev"]) == pytest.approx(terminal / (pv + terminal), abs=1e-4)


def test_reverse_dcf_recovers_growth():
    target = decision.multi_stage_dcf(
        "100", "0.10", "0.18", "0.025", "0", "10", years=7, fade=True, include_grid=False
    )["per_share"]
    out = decision.reverse_dcf("100", "0.10", "0.025", "0", "10", reference_price=target, years=7, fade=True)
    assert out["status"] == "ok"
    assert float(out["implied_stage1_fcff_growth"]) == pytest.approx(0.18, abs=5e-4)


def test_xirr_matches_excel_documentation_example():
    # Microsoft Excel XIRR help example; documented result 0.373362535
    flows = [
        (date(2008, 1, 1), Decimal(-10000)),
        (date(2008, 3, 1), Decimal(2750)),
        (date(2008, 10, 30), Decimal(4250)),
        (date(2009, 2, 15), Decimal(3250)),
        (date(2009, 4, 1), Decimal(2750)),
    ]
    assert float(finance.xirr(flows)) == pytest.approx(0.373362535, abs=1e-6)


def test_xirr_simple_and_degenerate_cases():
    assert float(
        finance.xirr([(date(2023, 1, 1), Decimal(-1000)), (date(2024, 1, 1), Decimal(1100))])
    ) == pytest.approx(0.10, abs=1e-6)
    assert (
        finance.xirr([(date(2023, 1, 1), Decimal(-1000)), (date(2023, 1, 1), Decimal(1100))]) is None
    )  # same day
    assert (
        finance.xirr([(date(2023, 1, 1), Decimal(1000)), (date(2024, 1, 1), Decimal(1100))]) is None
    )  # no sign change

"""ACB and superficial losses. Expected values are worked out by hand in each docstring."""

from datetime import date
from decimal import Decimal

import pytest

from personal_agent import tax
from personal_agent.finance import day

_seq = iter(range(1, 10_000))


def trade(side, when, qty, price, account="taxable", symbol="XYZ", **extra):
    return {
        "account": account,
        "category": "trade",
        "record_id": str(next(_seq)),
        "fields": {
            "symbol": symbol,
            "assetCategory": "STK",
            "buySell": side,
            "tradeDate": when,
            "quantity": str(qty),
            "tradePrice": str(price),
            "currency": "CAD",
            **extra,
        },
    }


def split(when, text, account="taxable", symbol="XYZ"):
    return {
        "account": account,
        "category": "corporate_action",
        "record_id": str(next(_seq)),
        "fields": {
            "symbol": symbol,
            "reportDate": when,
            "type": "FS",
            "description": f"{symbol}(X) SPLIT {text} (X)",
        },
    }


def acb(*records, as_of=date(2026, 12, 31), **kw):
    return tax.compute_acb(
        list(records), base_currency="CAD", bucket_of=tax.tax_bucket, parse_day=day, as_of=as_of, **kw
    )


def test_partial_superficial_loss():
    """Buy 100 @ 10, sell 100 @ 8 (loss 200), buy back 40 nine days later and keep them.

    S=100, P=40, B=40: denied 200*40/100 = 80, allowed loss 120. New ACB = 40*8 + 80 = 400.
    """
    out = acb(
        trade("BUY", "20260105", 100, 10), trade("SELL", "20260601", 100, 8), trade("BUY", "20260610", 40, 8)
    )
    sale = out["realized_dispositions"][0]
    assert sale["realized_gain_base"] == "-120.00"
    assert sale["superficial_loss_denied_base"] == "80.00"
    assert out["acb_pools"][0]["pooled_acb_base"] == "400.00"
    assert out["by_tax_year"] == [
        {
            "tax_year": 2026,
            "capital_gains_base": "0.00",
            "allowed_losses_base": "-120.00",
            "net_capital_gain_base": "-120.00",
            "superficial_losses_denied_base": "80.00",
        }
    ]


def test_nothing_is_lost_overall_when_the_loss_moves_into_acb():
    """The denied part comes back when the replacement shares are sold: total gain = cash out - cash in."""
    out = acb(
        trade("BUY", "20260105", 100, 10),
        trade("SELL", "20260601", 100, 8),
        trade("BUY", "20260610", 100, 9),
        trade("SELL", "20261001", 100, 12),
    )
    assert (
        sum(Decimal(r["realized_gain_base"]) for r in out["realized_dispositions"])
        == -1000 + 800 - 900 + 1200
    )


def test_replacement_inside_tfsa_is_denied_for_good():
    """Loss 200, 100 replacement shares bought in the TFSA: all denied, nothing added to the taxable ACB."""
    out = acb(
        trade("BUY", "20260105", 100, 10),
        trade("SELL", "20260601", 100, 8),
        trade("BUY", "20260615", 100, 8, account="tfsa"),
    )
    sale = out["realized_dispositions"][0]
    assert (sale["realized_gain_base"], sale["permanently_denied_base"], sale["added_to_acb_base"]) == (
        "0.00",
        "200.00",
        "0.00",
    )


@pytest.mark.parametrize(("rebuy", "denied"), [("20260701", True), ("20260702", False)])
def test_window_is_thirty_days_after_the_sale(rebuy, denied):
    """Sale on 1 June: day 30 is 1 July."""
    out = acb(trade("BUY", "20260105", 10, 10), trade("SELL", "20260601", 10, 8), trade("BUY", rebuy, 10, 8))
    assert ("superficial_loss_denied_base" in out["realized_dispositions"][0]) is denied


def test_bought_and_fully_sold_inside_the_window_is_a_real_loss():
    """Nothing is held at the end of the window (B=0), so the loss stands."""
    out = acb(trade("BUY", "20260601", 10, 10), trade("SELL", "20260610", 10, 8))
    assert out["realized_dispositions"][0]["realized_gain_base"] == "-20.00"
    assert "superficial_loss_denied_base" not in out["realized_dispositions"][0]


def test_gains_are_never_superficial():
    out = acb(
        trade("BUY", "20260601", 10, 10), trade("SELL", "20260610", 5, 12), trade("BUY", "20260611", 5, 12)
    )
    assert out["realized_dispositions"][0]["realized_gain_base"] == "10.00"


def test_open_window_is_marked_provisional():
    out = acb(trade("BUY", "20260105", 10, 10), trade("SELL", "20260601", 10, 8), as_of=date(2026, 6, 10))
    assert out["realized_dispositions"][0]["provisional_until"] == "2026-07-01"


def test_statement_position_covers_purchases_older_than_the_ledger():
    """The ledger starts after the first TFSA purchase; the statement still shows those shares.

    S=10, P=5 (bought in the window), B=25 from the statement: denied = 20 * 5/10 = 10.
    """
    out = acb(
        trade("BUY", "20260105", 10, 10),
        trade("BUY", "20260520", 5, 8, account="tfsa"),
        trade("SELL", "20260601", 10, 8),
        holdings={("XYZ", True): Decimal(25)},
    )
    assert out["realized_dispositions"][0]["superficial_loss_denied_base"] == "10.00"


def test_split_between_sale_and_rebuy_compares_like_units():
    """Sell 10 pre-split, 2-for-1, buy 10 post-split = 5 old shares. Denied = 20 * 5/10 = 10."""
    out = acb(
        trade("BUY", "20260105", 10, 10),
        trade("SELL", "20260601", 10, 8),
        split("20260605", "2 FOR 1"),
        trade("BUY", "20260610", 10, 4),
    )
    assert out["realized_dispositions"][0]["superficial_loss_denied_base"] == "10.00"


def test_split_reported_by_every_account_applies_once():
    out = acb(
        trade("BUY", "20240105", 10, 1000),
        split("20240610", "10 FOR 1"),
        split("20240610", "10 FOR 1", account="tfsa"),
        trade("SELL", "20240701", 50, 120),
    )
    assert out["acb_pools"][0] == {
        "tax_bucket": "taxable",
        "symbol": "XYZ",
        "shares_held": "50",
        "pooled_acb_base": "5000.00",
        "acb_per_unit_base": "100.0000",
    }
    assert out["realized_dispositions"][0]["realized_gain_base"] == "1000.00"


def test_same_share_on_two_exchanges_is_one_pool():
    """SHOP in Toronto and New York has one ISIN, so it has one average cost: (10*100 + 10*80*1.25)/20 = 100."""
    isin = "CA82509L1076"
    out = acb(
        trade("BUY", "20260105", 10, 100, symbol="SHOP.TO", isin=isin),
        trade("BUY", "20260106", 10, 80, symbol="SHOP", isin=isin, currency="USD", fxRateToBase="1.25"),
    )
    assert [p["acb_per_unit_base"] for p in out["acb_pools"]] == ["100.0000"]


def test_commission_raises_cost_and_rebate_lowers_it():
    """Flex: paid commission is negative, an exchange rebate positive. 100 + 1 - 0.25 = 100.75."""
    out = acb(
        trade("BUY", "20260105", 5, 10, ibCommission="-1"),
        trade("BUY", "20260106", 5, 10, ibCommission="0.25"),
    )
    assert out["acb_pools"][0]["pooled_acb_base"] == "100.75"


def test_written_option_is_a_short_position_not_missing_cost():
    """Write one covered call for 2.00, it expires: Flex books a BUY at 0. Gain = 2*100 - 1 = 199."""
    option = {"assetCategory": "OPT", "multiplier": "100"}
    out = acb(
        trade("SELL", "20260601", 1, 2, symbol="XYZ 260619C00110000", ibCommission="-1", **option),
        trade("BUY", "20260619", 1, 0, symbol="XYZ 260619C00110000", **option),
    )
    assert out["warnings"] == []
    assert out["realized_dispositions"][0]["realized_gain_base"] == "199.00"
    assert out["realized_dispositions"][0]["position"] == "short"


def test_intraday_order_follows_the_clock():
    """Bought at 09:31 and sold at 15:00; record ids sort the other way round."""
    buy = trade("BUY", "20260601", 10, 10, dateTime="20260601;093100")
    sell = trade("SELL", "20260601", 10, 11, dateTime="20260601;150000")
    buy["record_id"], sell["record_id"] = "900", "100"
    out = acb(sell, buy)
    assert out["status"] == "ok" and out["realized_dispositions"][0]["realized_gain_base"] == "10.00"


def test_selling_more_than_the_ledger_knows_is_flagged():
    out = acb(trade("BUY", "20260105", 5, 10), trade("SELL", "20260601", 10, 12))
    assert out["status"] == "partial_missing_cost_basis"
    assert out["realized_dispositions"][0]["sold_qty"] == "5"


def test_foreign_trade_without_a_rate_is_refused():
    with pytest.raises(tax.MissingRate, match="fxRateToBase"):
        acb(trade("BUY", "20260105", 5, 10, currency="USD"))


@pytest.mark.parametrize(
    ("label", "bucket"),
    [
        ("My TFSA", "tfsa"),
        ("RRIF", "rrsp"),
        ("roth-ira", "roth"),
        ("Traditional IRA", "ira"),
        ("Miranda", "unspecified"),
    ],
)
def test_account_labels(label, bucket):
    assert tax.tax_bucket(label) == bucket

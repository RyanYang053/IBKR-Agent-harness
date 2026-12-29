"""Option deltas estimated from the statement itself, for people who do not run TWS.

A Flex statement carries strike, expiry, right and the closing mark of every option. With the
underlying's closing price that is enough to solve the implied volatility and take the Black-Scholes
delta. A live delta from TWS replaces this estimate whenever a fresh capture exists.
"""

from datetime import date, timedelta
from decimal import Decimal

SOURCE = "model_delta"


def terms(node):
    """The option terms of a Flex OpenPosition element, or None when any is missing."""
    found = {k: node.get(k) for k in ("strike", "expiry", "putCall", "underlyingSymbol")}
    return found if node.get("assetCategory") in {"OPT", "FOP"} and all(found.values()) else None


def _last_close(symbol, as_of):
    from . import market

    since = (date.fromisoformat(as_of) - timedelta(days=7)).isoformat()
    closes = [b for b in market.bars(symbol, 400) if since <= b["date"] <= as_of]
    return Decimal(closes[-1]["close"]) if closes else None


def estimate(contract, mark, as_of, expiry, spot):
    """Delta of one contract, or None when the mark and the spot price do not fit together."""
    from . import quant

    s, k, days = (
        float(spot),
        float(contract["strike"]),
        (date.fromisoformat(expiry) - date.fromisoformat(as_of)).days,
    )
    call = str(contract["putCall"]).upper().startswith("C")
    if s <= 0 or k <= 0 or mark < 0:
        return None
    intrinsic = max(0.0, s - k if call else k - s)
    side = 1.0 if call else -1.0
    if days < 1:
        return side if intrinsic else 0.0
    out = quant.analyze_option_strategy(
        "long_call" if call else "long_put", s, k, days, premium=repr(float(mark))
    )
    if out["greeks"]:
        return out["greeks"]["delta"]
    # A deep in-the-money mark can sit a little under its theoretical floor; it moves with the stock.
    return side if intrinsic and 0.97 * intrinsic <= mark <= 1.03 * intrinsic else None


def fill(records, contracts, as_of, parse_day):
    """Return ``records`` with delta and underlying price added where they can be estimated."""
    from dataclasses import replace

    held = {
        p.conid: abs(p.market_value_base / p.quantity / p.fx_rate_to_base)
        for p in records
        if p.asset == "STK" and p.quantity and p.fx_rate_to_base
    }
    out = []
    for p in records:
        contract = contracts.get((p.account, p.conid))
        if not contract or p.delta is not None or not p.quantity or not p.fx_rate_to_base:
            out.append(p)
            continue
        spot = held.get(p.underlying_conid) or _last_close(contract["underlyingSymbol"], as_of)
        mark = abs(p.market_value_base / (p.quantity * p.multiplier * p.fx_rate_to_base))
        delta = None if spot is None else estimate(contract, mark, as_of, parse_day(contract["expiry"]), spot)
        if delta is None:
            out.append(p)
        else:
            out.append(
                replace(
                    p,
                    delta=Decimal(str(round(delta, 4))),
                    underlying_price=spot,
                    source=f"{p.source}+{SOURCE}",
                )
            )
    return out

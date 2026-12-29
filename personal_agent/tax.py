"""Canadian adjusted cost base (ACB) from recorded trades, including superficial losses.

Rules implemented, with the Income Tax Act reference:

* Identical shares held in every non-registered account share one average-cost pool (s. 47).
* A loss is *superficial* when identical shares are bought by you or an affiliated account (TFSA,
  RRSP, FHSA) within 30 days before or after the sale and are still held 30 days after it (s. 54).
  The denied part is ``loss * min(S, P, B) / S`` where S = sold, P = acquired in the 61-day window
  and B = held at the end of the window.
* The denied part is added to the ACB of the replacement shares (s. 53(1)(f)). The portion replaced
  inside a registered account is lost for good, because those accounts have no ACB.

Everything here is a pure function of its inputs: no database, network or clock.
"""

import re
from collections import defaultdict
from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal

ZERO = Decimal(0)
WINDOW = timedelta(days=30)
# Accounts whose gains are not taxed yearly and whose losses cannot be claimed.
SHELTERED = frozenset({"tfsa", "rrsp", "fhsa", "ira", "roth"})
_BUCKET_WORDS = (
    ("tfsa", "tfsa"),
    ("rrsp", "rrsp"),
    ("rrif", "rrsp"),
    ("lira", "rrsp"),
    ("fhsa", "fhsa"),
    ("roth", "roth"),
)
_TAXABLE_WORDS = ("taxable", "margin", "individual", "non_registered", "cash_account")
_SPLIT_TEXT = re.compile(r"\bSPLIT\s+(\d+(?:\.\d+)?)\s+FOR\s+(\d+(?:\.\d+)?)", re.I)


def tax_bucket(label, default="unspecified"):
    """Normalise an account alias or configured tax type to one bucket name."""
    text = str(label or "").strip().casefold()
    for word, bucket in _BUCKET_WORDS:
        if word in text:
            return bucket
    if "ira" in re.split(r"[^a-z0-9]+", text):
        return "ira"
    if any(word in text for word in _TAXABLE_WORDS):
        return "taxable"
    return default


def split_ratio(fields):
    """New shares per old share for a split, or None.

    Flex has no ratio attribute: the ratio is only stated in the description, for example
    ``NVDA(US67066G1040) SPLIT 10 FOR 1 (NVDA, NVIDIA CORP, US67066G1040)``.
    """
    explicit = fields.get("splitRatio") or fields.get("ratio")
    if explicit not in (None, ""):
        ratio = Decimal(str(explicit))
        return ratio if ratio > 0 else None
    for key in ("actionDescription", "description"):
        m = _SPLIT_TEXT.search(str(fields.get(key) or ""))
        if m and Decimal(m[2]) > 0 and Decimal(m[1]) > 0:
            return Decimal(m[1]) / Decimal(m[2])
    return None


class MissingRate(ValueError):
    """A foreign-currency trade carries no exchange rate, so its base-currency cost is unknown."""

    def __init__(self, symbol, currency, record_id, what):
        super().__init__(f"Missing {what} for {currency} trade {record_id}; ACB withheld.")
        self.symbol, self.currency, self.record_id = symbol, currency, record_id


@dataclass
class _Event:
    day: date
    order: tuple
    sheltered: bool
    ident: str
    symbol: str
    kind: str  # "split", "buy" or "sell"
    qty: Decimal = ZERO  # as traded
    units: Decimal = ZERO  # restated for later splits, so quantities on any two days compare
    value: Decimal = ZERO  # cost including commission, or proceeds net of commission
    ratio: Decimal = Decimal(1)
    can_short: bool = False
    settled: date | None = None


def _num(value, default="0"):
    return Decimal(str(default if value in (None, "") else value))


def _trade_value(f, base, symbol, rid, side, qty):
    cur = str(f.get("currency") or base).upper()
    rate = Decimal(1) if cur == base else _num(f.get("fxRateToBase"))
    if rate <= 0:
        raise MissingRate(symbol, cur, rid, "fxRateToBase")
    fee_cur = str(f.get("ibCommissionCurrency") or cur).upper()
    fee_rate = {base: Decimal(1), cur: rate}.get(fee_cur) or _num(f.get("commissionFxRateToBase"))
    # Flex reports a commission you paid as a negative number and an exchange rebate as a positive one.
    fee = -_num(f.get("ibCommission"))
    if fee and fee_rate <= 0:
        raise MissingRate(symbol, fee_cur, rid, "commission FX rate")
    gross = qty * _num(f["tradePrice"]) * _num(f.get("multiplier"), "1") * rate
    return gross + fee * fee_rate if side == "buy" else gross - fee * fee_rate


def _events(records, base, bucket_of, parse_day):
    isin_of = {}
    for r in records:
        f = r["fields"]
        if f.get("isin") and f.get("symbol") and str(f.get("assetCategory") or "STK").upper() == "STK":
            isin_of[str(f["symbol"]).strip().upper()] = f["isin"]
    out, seen_splits = [], set()
    for r in records:
        f = r["fields"]
        symbol = str(f.get("symbol") or "").strip().upper()
        asset = str(f.get("assetCategory") or "STK").upper()
        if not symbol or asset == "CASH":
            continue
        raw_day = f.get("tradeDate") or f.get("reportDate") or f.get("dateTime")
        when = date.fromisoformat(parse_day(raw_day)) if raw_day else date(1900, 1, 1)
        ident = isin_of.get(symbol, symbol)
        sheltered = bucket_of(r["account"]) in SHELTERED
        rid = str(r["record_id"])
        if r["category"] == "corporate_action":
            ratio = split_ratio(f)
            # Each account reports the same split; the pool and every balance need it once.
            if ratio and ratio != 1 and (when, ident, ratio) not in seen_splits:
                seen_splits.add((when, ident, ratio))
                out.append(_Event(when, (0,), False, ident, symbol, "split", ratio=ratio))
            continue
        side = {"BUY": "buy", "SELL": "sell"}.get(str(f.get("buySell") or "").split(" ")[0].strip().upper())
        qty = abs(_num(f.get("quantity")))
        if not side or qty == 0 or f.get("tradePrice") in (None, ""):
            continue
        clock = str(f.get("dateTime") or "")
        order = (1, clock, 0 if side == "buy" else 1, len(rid), rid)
        out.append(
            _Event(
                when,
                order,
                sheltered,
                ident,
                symbol,
                side,
                qty=qty,
                value=ZERO if sheltered else _trade_value(f, base, symbol, rid, side, qty),
                can_short=asset in {"OPT", "FOP", "FUT"}
                or (side == "sell" and str(f.get("openCloseIndicator") or "").upper() == "O"),
                settled=date.fromisoformat(parse_day(f["settleDateTarget"]))
                if f.get("settleDateTarget")
                else None,
            )
        )
    out.sort(key=lambda e: (e.day, e.order))
    later = defaultdict(lambda: Decimal(1))
    for e in reversed(out):
        if e.kind == "split":
            later[e.ident] *= e.ratio
        else:
            e.units = e.qty * later[e.ident]
    return out


def _held(events, ident, sheltered, on, current):
    """Restated units held in one class of accounts at the end of ``on``.

    Works backwards from the statement's own position when there is one, which stays right even if
    the ledger does not reach back to the first purchase.
    """
    signed = [
        (e.day, e.units if e.kind == "buy" else -e.units)
        for e in events
        if e.ident == ident and e.sheltered == sheltered and e.kind != "split"
    ]
    if current is None:
        return max(ZERO, sum((u for d, u in signed if d <= on), ZERO))
    return max(ZERO, current - sum((u for d, u in signed if d > on), ZERO))


def _deny(events, sale, loss, held_now):
    """Split a loss into (denied and added to ACB, denied for good)."""
    start, end = sale.day - WINDOW, sale.day + WINDOW
    bought = {False: ZERO, True: ZERO}
    for e in events:
        if e.ident == sale.ident and e.kind == "buy" and start <= e.day <= end:
            bought[e.sheltered] += e.units
    held = {
        side: _held(events, sale.ident, side, end, None if held_now is None else held_now(sale, side))
        for side in (False, True)
    }
    acquired, left = sum(bought.values()), sum(held.values())
    denied = loss * min(sale.units, acquired, left) / sale.units
    if not denied:
        return ZERO, ZERO
    replaced = {side: min(bought[side], held[side]) for side in (False, True)}
    weights = replaced if any(replaced.values()) else bought
    lost = denied * weights[True] / (weights[True] + weights[False])
    return denied - lost, lost


def compute_acb(records, *, base_currency, bucket_of, parse_day, as_of, holdings=None, symbol=None):
    """Replay ``records`` into ACB pools and realized dispositions.

    ``records`` are ledger rows (``account``, ``category``, ``record_id``, ``fields``). ``holdings`` maps
    ``(symbol, sheltered)`` to the quantity on the latest statement, or is None when it is unknown.
    """
    base = str(base_currency).upper()
    events = _events(records, base, bucket_of, parse_day)
    held_now = None
    if holdings is not None:

        def held_now(sale, sheltered):
            names = {e.symbol for e in events if e.ident == sale.ident}
            return sum((q for (s, side), q in holdings.items() if s in names and side == sheltered), ZERO)

    pools = defaultdict(lambda: {"symbol": "", "shares": ZERO, "acb": ZERO, "short": ZERO, "credit": ZERO})
    realized, warnings = [], []
    for e in events:
        pool = pools[e.ident]
        if e.kind == "split":
            pool["shares"] *= e.ratio
            continue
        if e.sheltered:
            continue
        pool["symbol"] = e.symbol
        if e.kind == "buy":
            closing = min(e.qty, pool["short"])
            if closing:
                credit = pool["credit"] * closing / pool["short"]
                cost = e.value * closing / e.qty
                pool["short"] -= closing
                pool["credit"] -= credit
                realized.append(_row(e, closing, credit, cost, credit - cost, position="short"))
            pool["shares"] += e.qty - closing
            pool["acb"] += e.value * (e.qty - closing) / e.qty
            continue
        sold = min(e.qty, pool["shares"])
        if sold < e.qty:
            if e.can_short:
                pool["short"] += e.qty - sold
                pool["credit"] += e.value * (e.qty - sold) / e.qty
            else:
                warnings.append(
                    {
                        "code": "incomplete_cost_basis_oversell",
                        "symbol": e.symbol,
                        "tax_bucket": "taxable",
                        "date": e.day.isoformat(),
                        "sold_qty": str(e.qty),
                        "tracked_shares": str(pool["shares"]),
                    }
                )
        if not sold:
            continue
        proceeds = e.value * sold / e.qty
        cost = pool["acb"] * sold / pool["shares"]
        gain = proceeds - cost
        pool["shares"] -= sold
        pool["acb"] -= cost
        row = _row(e, sold, proceeds, cost, gain)
        if gain < 0:
            back, lost = _deny(events, e, -gain, held_now)
            pool["acb"] += back
            if back or lost:
                row["realized_gain_base"] = _money(gain + back + lost)
                row["superficial_loss_denied_base"] = _money(back + lost)
                row["added_to_acb_base"] = _money(back)
                row["permanently_denied_base"] = _money(lost)
            if e.day + WINDOW > as_of:
                row["provisional_until"] = (e.day + WINDOW).isoformat()
        realized.append(row)

    wanted = None if not symbol else str(symbol).strip().upper()
    traded = {r["symbol"] for r in realized}
    summary = [
        {
            "tax_bucket": "taxable",
            "symbol": p["symbol"],
            "shares_held": _plain(p["shares"]),
            "pooled_acb_base": _money(p["acb"]),
            "acb_per_unit_base": str(round(p["acb"] / p["shares"], 4)) if p["shares"] else "0",
        }
        for p in pools.values()
        if p["symbol"] and (p["shares"] or p["symbol"] in traded) and wanted in (None, p["symbol"])
    ]
    summary.sort(key=lambda r: r["symbol"])
    realized = [r for r in realized if wanted in (None, r["symbol"])]
    warnings = [w for w in warnings if wanted in (None, w["symbol"])]
    years = defaultdict(lambda: {"gains": ZERO, "losses": ZERO, "denied": ZERO})
    for r in realized:
        gain = Decimal(r["realized_gain_base"])
        years[r["tax_year"]]["gains" if gain >= 0 else "losses"] += gain
        years[r["tax_year"]]["denied"] += Decimal(r.get("superficial_loss_denied_base", 0))
    return {
        "status": "partial_missing_cost_basis" if warnings else "ok",
        "base_currency": base,
        "acb_pools": summary,
        "realized_dispositions": realized,
        "by_tax_year": [
            {
                "tax_year": y,
                "capital_gains_base": _money(t["gains"]),
                "allowed_losses_base": _money(t["losses"]),
                "net_capital_gain_base": _money(t["gains"] + t["losses"]),
                "superficial_losses_denied_base": _money(t["denied"]),
            }
            for y, t in sorted(years.items())
        ],
        "warnings": warnings,
        "limitations": [
            "Estimate from the trades in this ledger. It covers average cost, commissions, splits and "
            "superficial losses across the accounts you configured. It does not see other brokers, a "
            "spouse's accounts, return of capital, reinvested fund distributions, mergers or spin-offs.",
            "The 30-day window uses trade dates. Written options are taxed here when closed, not when "
            "written. Check the result with a tax professional before filing.",
        ],
    }


def _money(value):
    return str(round(value, 2))


def _plain(value):
    """A quantity without exponent or trailing zeros ('30', not '3E+1' or '30.0')."""
    return format(value.normalize(), "f") if value else "0"


def _row(event, qty, proceeds, cost, gain, position="long"):
    row = {
        "date": event.day.isoformat(),
        "tax_year": (event.settled or event.day).year,
        "tax_bucket": "taxable",
        "symbol": event.symbol,
        "sold_qty": _plain(qty),
        "proceeds_base": _money(proceeds),
        "acb_relieved_base": _money(cost),
        "realized_gain_base": _money(gain),
    }
    if position == "short":
        row["position"] = "short"
    return row

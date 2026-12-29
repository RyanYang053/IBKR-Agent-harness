# How the numbers are computed

Every figure comes from code you can read, and the tests compare it with a value worked out independently: a textbook example, a spreadsheet function or a hand calculation written in the test. If you find a wrong number, that is the most useful issue you can open.

## Returns (`finance.py`)

- **Time-weighted return.** For each day, `(value at close − money added) / value at the previous close − 1`, chained. A flow counts on the day IBKR reports it in the net asset value. Flex has no intraday value, so a large deposit on a volatile day makes that one day approximate.
- **What counts as money added.** Deposits and withdrawals, cash transfers, and shares transferred in or out at the value IBKR gives them. Moves between two of your own accounts cancel out.
- **Cross-check.** The total is compared with *Change in NAV*, where IBKR states deposits and transfers itself. A gap is reported as `flow_check`.
- **XIRR.** The yearly rate that makes your deposits and today's value balance. It is withheld when more than one rate fits.

## Tax, Canada (`tax.py`)

- **Average cost.** One pool per security (by ISIN) across all non-registered accounts, in the base currency at the trade's exchange rate, commissions included.
- **Superficial loss.** Denied part = `loss × min(S, P, B) / S`, with S sold, P bought in the 61-day window in any of your accounts, and B still held at its end. The denied part raises the cost of the replacement shares, or is lost when they were bought in a registered account. While the window is open the row says until when it is provisional.
- **Splits** come from the text of the corporate action.
- **Not covered:** other brokers, a spouse's accounts, return of capital, reinvested fund distributions, mergers and spin-offs, options as a right to acquire, and the settlement date for the 30-day window. Treat the result as a draft.

## Risk (`decision.py`, `quant.py`)

- **Volatility, beta, share of risk.** Sample covariance of the last 90 daily returns of each holding; share of risk is `wᵢ(Σw)ᵢ / w′Σw`.
- **VaR and CVaR.** From your own daily returns, no distribution assumed. They need at least 20 days.
- **Stress test.** Each holding moves by its beta times the shock, foreign holdings also by the currency shock.
- **Leverage.** A 3x daily ETF counts three times. An option counts as delta times the value of its underlying.
- **Option deltas** come from TWS when there is a capture less than five minutes old. Otherwise they are estimated from the statement's closing mark with Black-Scholes. If the mark makes no sense, no delta is invented and the policy check stops.

## Valuation and options (`decision.py`, `quant.py`)

- **DCF.** Growth fades in a straight line to the terminal rate, with a Gordon terminal value. The reverse DCF solves for the growth that gives the market price.
- **Options.** European Black-Scholes-Merton without dividends. American early exercise is not modelled, which matters most for deep in-the-money puts and calls before a dividend.
- **Backtest.** A signal at one close trades at the next open. No tax. Prices are adjusted for splits and dividends when the source provides that.

## Live, delayed, historical

A price is `live` only if it came from Alpaca's IEX feed less than 90 seconds ago during a US session. Everything else is labelled `delayed` or `historical`, and an upside against it is withheld.

A statement is *stale* when a NYSE session has closed since. Stale data is still shown, but `advice_allowed` is false and trade checks refuse to clear.

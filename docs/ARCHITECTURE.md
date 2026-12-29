# Architecture

## The rule everything follows

The language model never does arithmetic and never holds a credential. Python computes; the model reads results through narrow tools; you approve.

```mermaid
flowchart LR
    F[IBKR Flex XML] --> L[(finance.sqlite3)]
    T[TWS, read-only] -.optional.-> L
    M[Prices, FX, SEC] --> K[(market.sqlite3)]
    L & K --> E[finance · tax · decision · quant]
    E --> C[CLI] & D[Dashboard] & H[Tearsheet] & S[MCP server]
    S --> A[Your AI client]
    E --> W[(ops.sqlite3<br/>proposals)] --> Y{You approve} --> J[(knowledge.sqlite3<br/>decision log)]
```

## Modules

| File | Responsibility |
| --- | --- |
| `core.py` | Paths, config, the four SQLite databases, backup |
| `finance.py` | Read Flex XML into the ledger; NAV, returns, cash flows |
| `tax.py` | Average cost and superficial losses. Pure functions, no I/O |
| `greeks.py` | Option deltas from the statement |
| `decision.py` | Exposure, risk, stress, attribution, the pre-trade check, DCF |
| `quant.py` | Your policy, allocation, options, backtest, theses |
| `market.py` | Prices, FX, rates, news, SEC filings, web search |
| `broker.py` | Read-only TWS adapter and reconciliation |
| `knowledge.py` | Notes search and memory |
| `ops.py` | Workflows, approvals, alerts, self-test |
| `cli.py`, `render.py` | Commands, and how a terminal shows them |
| `server.py`, `clients.py` | MCP tools, and installing them into a client |
| `dashboard.py`, `tearsheet.py` | The two visual outputs |

## Guarantees and where they are enforced

| Guarantee | How |
| --- | --- |
| No orders | No order method exists; `tests/acceptance/test_broker.py` fails if one appears |
| A cloud model cannot reach your ledger with `--public-only` | Private tools are not registered, and the process refuses to open the private databases |
| A model cannot approve | No approval tool exists; approval is a CLI command or a dashboard button |
| No half-written approval | An intent row, a lease and an idempotent journal write survive a crash at any point |
| Missing data stops the calculation | A missing exchange rate, date or delta returns a status, not a guess |
| Text from outside is data | Search, filings and pages are marked `untrusted`; page reads refuse private addresses |
| Nothing leaves by itself | The network is used only by commands you run and providers you set up |

## Add a tool

1. Write the calculation where it belongs and return a plain dictionary with `as_of` and, if it matters, `limitations`.
2. Pin it to a reference value in `tests/unit/`.
3. Expose it: `@tool(private=True)` in `server.py`, a `Command` in `cli.py`. The docstring is what the model reads, so say what it returns in one sentence.
4. Add a view in `render.py` if the generic one is not enough.
5. Run `python scripts/gen_docs.py`.

# Optional: read live data from TWS

Statements are enough for everything except intraday numbers. If you run Trader Workstation or IB Gateway, the harness can take a read-only snapshot of positions, buying power and option Greeks, and compare it with your statement.

> This path is tested against a simulated TWS, not yet against a live session on every version. Try it on a paper account first and [report what you see](https://github.com/RyanYang053/IBKR-Agent-harness/issues).

1. Install IBKR's own Python API from the [TWS API page](https://interactivebrokers.github.io/). The package named `ibapi` on PyPI is old.
2. In TWS: **File → Global Configuration → API → Settings**. Enable ActiveX and Socket Clients, keep **Read-Only API** ticked, and note the port.
3. Set the connection in your config if it differs from the default:

```json
{ "finance": { "broker": { "host": "127.0.0.1", "port": 7497, "client_id": 19 } } }
```

| | TWS | IB Gateway |
| --- | --- | --- |
| Paper | 7497 | 4002 |
| Live | 7496 | 4001 |

```bash
ibkr-agent broker-live-sync
ibkr-agent broker-reconcile
```

## Check it once by hand

| Compare | It should |
| --- | --- |
| Accounts | be exactly yours, under the names in your config |
| Quantities, currencies, multipliers | match the TWS positions window |
| Net liquidation | match at the same moment, in the same currency |
| Greeks | exist only where you have the market data subscription |
| After you close TWS | become `unavailable`, not stay at the last value |

A snapshot older than five minutes is not used in risk figures, and it never overwrites statement history.

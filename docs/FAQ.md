# FAQ

**Can it place an order?**
No. There is no order code, and a test fails if any appears. Approving a proposal writes it to your decision log; you place the trade in IBKR yourself.

**IBKR has its own Claude connector. Why this?**
The [official connector](https://claude.com/connectors/interactive-brokers) gives an AI client live balances, positions, quotes and trades, and can draft trade instructions for you to approve at IBKR. This project works from your statements and answers what those do not: your return without deposits, what you owe tax on, where your risk sits, whether you are inside your own limits. It also runs without any AI. Many people will want both.

**Is my data private?**
The databases and calculations stay on your machine. What an AI client receives is up to the tools you connect: with the normal server, a cloud model such as Claude sees the results it asks for, including amounts. With `--public-only` it cannot see your ledger at all. With a local model nothing leaves your computer.

**Do I need Python experience?**
You need a terminal. `uvx` runs it without installing anything permanently.

**Which accounts work?**
Any IBKR account that can create a Flex Query, in any base currency, several at once. The tax module follows Canadian rules. Everything else is country-neutral.

**I'm in the US. Is it useful?**
Yes: returns, risk, limits, options, valuation and the AI tools do not depend on the country. IBKR already reports US cost basis and wash sales per account on your 1099-B.

**Is it on PyPI?**
Not yet. Install from GitHub as the README shows.

**The return differs from the one IBKR shows.**
Check three things: PortfolioAnalyst may use another period; IBKR can show money-weighted instead of time-weighted; and `ibkr-agent doctor` may say that deposits are missing from your Flex Query. If they still differ, open an issue with the statuses, not the statement.

**How do I remove everything?**
Run `ibkr-agent doctor --json` to see `data_dir`, delete that folder and the config beside it, and remove the server from your AI client's settings.

<p align="center">
  <img src="docs/assets/banner.svg" alt="IBKR Agent Harness: deterministic finance, scoped MCP tools, human approval" width="100%">
</p>

<h1 align="center">IBKR Agent Harness</h1>

<p align="center">
  <b>Give your AI agent financial tools, not your brokerage login.</b><br>
  A local-first, read-only research harness for Interactive Brokers portfolios:<br>
  exact ledger math, valuation and risk tools, 60+ MCP tools for Claude and local LLMs, and a human approval step for anything that matters.
</p>

<p align="center">
  <a href="https://github.com/RyanYang053/IBKR-Agent-harness/actions/workflows/ci.yml"><img src="https://github.com/RyanYang053/IBKR-Agent-harness/actions/workflows/ci.yml/badge.svg" alt="CI"></a>
  <a href="https://github.com/RyanYang053/IBKR-Agent-harness/releases/latest"><img src="https://img.shields.io/github/v/release/RyanYang053/IBKR-Agent-harness?sort=semver" alt="Latest release"></a>
  <a href="https://ryanyang053.github.io/IBKR-Agent-harness/"><img src="https://img.shields.io/badge/live%20demo-open-0969da" alt="Live demo"></a>
  <img src="https://img.shields.io/badge/python-3.11%20%7C%203.12%20%7C%203.13-3776ab" alt="Python 3.11 | 3.12 | 3.13">
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-MIT-green" alt="MIT license"></a>
  <img src="https://img.shields.io/badge/orders%20placed-never-27845d" alt="Read-only: never places orders">
  <img src="https://img.shields.io/badge/MCP-ready-6f42c1" alt="MCP ready">
  <a href="https://github.com/RyanYang053/IBKR-Agent-harness/stargazers"><img src="https://img.shields.io/github/stars/RyanYang053/IBKR-Agent-harness?style=flat" alt="GitHub stars"></a>
</p>

<p align="center">
  <a href="https://ryanyang053.github.io/IBKR-Agent-harness/"><b>Live demo</b></a> ·
  <a href="#try-it-in-60-seconds">Try it</a> ·
  <a href="#what-you-get">Features</a> ·
  <a href="#connect-claude-or-any-mcp-client">MCP setup</a> ·
  <a href="#use-your-own-ibkr-data">Your own data</a> ·
  <a href="docs/CLI.md">CLI reference</a> ·
  <a href="docs/MCP_TOOLS.md">MCP tools</a> ·
  <a href="FAQ.md">FAQ</a> ·
  <a href="README.zh-CN.md">简体中文</a>
</p>

<p align="center"><sub><b><a href="https://ryanyang053.github.io/IBKR-Agent-harness/">Open the live demo</a></b>: a static page built from synthetic data by the real engine (<code>scripts/build_pages_site.py</code>). No account, no API keys, no server.</sub></p>

---

LLMs are great at reading filings and talking through a thesis. They are bad at adding up deposits, matching transfers, pricing an option or remembering the limits you set for yourself, and you should not hand them your brokerage password. This harness splits the job:

- **Deterministic code does the math.** Positions, NAV, time-weighted and money-weighted returns, Canadian adjusted cost base, VaR, factor risk, DCF and Black-Scholes all run in plain Python with `Decimal` where money is involved, and they are covered by tests against textbook reference values.
- **Your agent gets narrow tools.** Each domain runs as its own MCP server. A `--public-only` mode hides every private ledger tool, so a cloud model only sees public research.
- **You stay in charge.** There is no order code anywhere. Proposals go through checkpointed workflows that stop and wait for your `approve`.

## Try it in 60 seconds

No IBKR account, API key or network connection needed. The demo builds a synthetic two-account portfolio (taxable + TFSA, CAD base, five US tickers) and opens the dashboard.

```bash
git clone https://github.com/RyanYang053/IBKR-Agent-harness.git
cd IBKR-Agent-harness
python -m venv .venv && source .venv/bin/activate     # Windows: .venv\Scripts\Activate.ps1
pip install -e .
ibkr-agent demo --dashboard
```

Prefer the terminal? Run `ibkr-agent demo`, then try the commands it prints:

```console
$ ibkr-agent demo
{ "status": "ok", "nav": "160918.47", "currency": "CAD", "positions": 8, "try_next": [...] }

$ ibkr-agent options covered_call 100 105 30 --vol 0.30
{ "strategy": "covered_call", "option_premium_per_share": 1.662, "greeks": { "delta": 0.3135, ... }, ... }

$ ibkr-agent eval
{ "passed": 10, "total": 10, ... }
```

Every number in the demo comes from a fixed random seed. It is not real market data or a real account.

## What you get

| Area | What it does | Command / MCP tool |
| --- | --- | --- |
| **Ledger** | Imports IBKR Flex XML (or syncs it with your Flex token), reconciles NAV, positions, trades, cash and corporate actions into a local SQLite ledger | `import-flex`, `sync-flex`, `get_portfolio` |
| **Performance** | Daily time-weighted return with transfer matching, money-weighted XIRR, NAV history | `performance`, `get_performance` |
| **Risk** | Drawdown, historical VaR, covariance risk, marginal contribution (MCTR), beta, effective bets, correlated clusters, factor and FX stress | `factor-risk`, `get_risk`, `get_factor_stress` |
| **Policy** | Your investment policy (IPS) as code: concentration, leverage, cash reserve, drawdown budget; a pre-trade gate with superficial-loss checks | `policy`, `evaluate_pre_trade_gate` |
| **Valuation** | Gordon, multi-stage and reverse DCF; point-in-time SEC facts; 10-K/10-Q section diffs | `value_dcf`, `solve_reverse_dcf`, `pit-facts`, `filing-delta` |
| **Options** | Black-Scholes price, Greeks, implied volatility and payoff for covered calls, long calls, LEAPS calls and long puts | `options` |
| **Tax (Canada)** | Pooled adjusted cost base and realized gains per account, TFSA vs taxable location | `acb`, `get_tax_positions` |
| **Behaviour** | Trading-habit audit, mistake and lesson log, living investment theses, decision journal | `habits`, `review`, `journal` |
| **Workflows** | Checkpointed multi-step runs that pause for human approval and resume after a crash | `run-workflow`, `approve`, `reject` |
| **Dashboard** | Streamlit UI over the same data: portfolio, risk, policy, tax, research | `dashboard` |
| **Broker (read-only)** | Optional read-only snapshot from TWS / IB Gateway, reconciled against Flex | `broker-live-sync`, `broker-reconcile` |

See the full [CLI reference](docs/CLI.md) (45+ commands) and the [MCP tool catalog](docs/MCP_TOOLS.md).

## How it fits together

```mermaid
flowchart LR
    F[IBKR Flex statements] --> L[(Private local ledger<br/>SQLite)]
    T[TWS / IB Gateway<br/>read-only] -.optional.-> L
    L --> Q[Deterministic finance<br/>returns · risk · tax · DCF · options]
    Q --> P[Private MCP servers<br/>investment · cfo · knowledge]
    R[Public research<br/>SEC · market data · web] --> U[Public-only MCP server]
    P --> A[Local LLM / Claude Desktop]
    U --> C[Cloud model]
    Q --> W[Workflow checkpoint] --> H{You approve}
```

## Connect Claude or any MCP client

There are three servers: `investment`, `cfo` and `knowledge`. Point your client at the Python in your virtual environment.

```json
{
  "mcpServers": {
    "ibkr-investment": {
      "command": "/absolute/path/to/.venv/bin/python",
      "args": ["-m", "personal_agent.server", "investment"]
    },
    "ibkr-public-research": {
      "command": "/absolute/path/to/.venv/bin/python",
      "args": ["-m", "personal_agent.server", "investment", "--public-only"]
    }
  }
}
```

On Windows the interpreter is `.venv\Scripts\python.exe`. To use the demo data, add `"env": {"PERSONAL_AGENT_HOME": "...", "PERSONAL_AGENT_CONFIG": "..."}` with the paths that `ibkr-agent demo` prints.

| Server | Tools | Sees your ledger? |
| --- | --- | --- |
| `investment` / `cfo` | 55 | Yes, read-only |
| `investment --public-only` | 21 | No. The process refuses to open private databases |
| `knowledge` | 7 | Your indexed notes and approved memory (private only) |

Use `--public-only` for any cloud-hosted model. It narrows the tool surface; it cannot protect data you paste into the chat yourself.

## Use your own IBKR data

```bash
ibkr-agent init                       # writes a starter config and tells you where
ibkr-agent paths                      # shows which config and data folder are in use
```

1. In the config, map each IBKR account ID to an alias under `finance.accounts` and set `finance.base_currency`.
2. In IBKR Client Portal, create an **Activity Flex Query** in XML (positions, trades, cash transactions, NAV, change in NAV, corporate actions).
3. Import it: `ibkr-agent import-flex statement.xml`, or put `IBKR_FLEX_TOKEN` and `IBKR_FLEX_QUERY_ID` in your environment (see [.env.example](.env.example)) and run `ibkr-agent sync-flex`.
4. Look around: `ibkr-agent portfolio`, `performance`, `policy`, `factor-risk`, `acb`, or `ibkr-agent dashboard`.

Your statements, databases and config stay on your machine, in `~/.ibkr-agent` for a pip install or `./local` in a source checkout. Optional data providers (Alpaca, Finnhub, FRED, SEC EDGAR) are only called when you configure them. More detail: [engineering reference](ENGINEERING.md) and [implementation notes](IMPLEMENTATION.md).

## Safety model

- **No trading code.** The broker adapter only reads. A test fails the build if any order method (`placeOrder`, `cancelOrder`, and others) appears in it.
- **Separate processes per domain**, no general shell or SQL tool, and file-size and row limits on tool output.
- **Public-only mode** blocks the private finance, knowledge and ops databases at the process level.
- **Untrusted data stays data.** Web pages, filings and search results are labelled as untrusted and never treated as instructions.
- **Approval is a human step.** Workflows stop at `awaiting_approval` until you run `ibkr-agent approve`.
- **Secrets come from the environment** and are never written to the ledger or shown by `health`.

## How we check the numbers

```bash
pip install -e '.[dev]'
pytest                                    # 130+ tests: unit, acceptance, independent scenarios
ruff check .
python validation/release_gate.py --root .  # offline release gate with recorded evidence
```

The unit tests pin the finance code to published reference values: Hull's Black-Scholes example (call 4.7594), put-call parity, implied-volatility round trips, Microsoft's Excel `XIRR` example, hand-built multi-stage DCF schedules and a hand-computed ACB. CI runs lint and the full suite on Python 3.11 to 3.13, the release gate on Linux and Windows, and installs the built wheel into a clean environment before every merge.

What is **not** covered by automated tests: a live TWS / IB Gateway session, the Flex web service, and the external data providers. Those need your own credentials; try them on a paper account first.

## Project status

Version `1.0.0` ([release notes](docs/releases/v1.0.0.md)). The offline workflow is tested end to end; live integrations are best-effort. See the [roadmap](ROADMAP.md), [changelog](CHANGELOG.md) and [FAQ](FAQ.md). Questions and ideas are welcome in [issues](https://github.com/RyanYang053/IBKR-Agent-harness/issues).

## Related projects

- [IBKR Portfolio Analyzer](https://github.com/RyanYang053/ibkr-portfolio-analyzer): local-first desktop analytics for holdings, performance, risk and research.
- [Atlas Investment OS](https://github.com/RyanYang053/50agent-invest-system): multi-agent research, valuation, risk and governance.

These are separate projects, not one integrated deployment.

## Contributing

Bug reports with a synthetic reproduction, new reference-value tests and clearer docs are especially welcome. Start with [CONTRIBUTING.md](CONTRIBUTING.md); report security issues privately as described in [SECURITY.md](SECURITY.md). If the harness saves you time, a star helps other IBKR users find it.

## Disclaimer

For research and education only. This is not investment, tax or legal advice, and it is not affiliated with or endorsed by Interactive Brokers. Tax figures are estimates (for example, ACB does not apply superficial-loss adjustments automatically). Check every number before you act on it.

Released under the [MIT license](LICENSE).

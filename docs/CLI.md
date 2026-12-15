# CLI reference

`ibkr-agent` is installed with the package. Run `ibkr-agent <command> --help` for every option of a command. Most commands print JSON so they can be piped into `jq` or read by an agent.

Nothing here places, modifies or cancels an order. Broker commands only read.

## Get started

| Command | What it does |
| --- | --- |
| `init` | Create a starter config file (does not overwrite unless --force). |
| `demo` | Build a synthetic two-account demo workspace (no account, keys or network). |
| `dashboard` | Launch the Streamlit dashboard. |
| `paths` | Show which config file and data directory are in use. |
| `check-config` | Validate that the config file is readable and count configured accounts. |
| `health` | Report which local services and data providers are configured (no secrets shown). |

## Portfolio and performance

| Command | What it does |
| --- | --- |
| `import-flex` | Import an IBKR Flex activity statement (XML). |
| `sync-flex` | Download and import Flex statements using the token/query in your environment. |
| `import-bank` | Import a bank CSV export (date,amount,description,account,currency). |
| `portfolio` | Show the reconciled portfolio snapshot (NAV, positions, freshness). |
| `performance` | Daily-approximation TWR and money-weighted XIRR with transfer matching. |
| `acb` | Canadian pooled adjusted cost base and realized gains (estimate). |
| `brief` | Daily brief: portfolio, risk and alerts in one JSON document. |
| `report` | Write the daily report (JSON) into <data_dir>/reports. |

## Risk, policy and allocation

| Command | What it does |
| --- | --- |
| `policy` | Check the portfolio against your investment policy (IPS) limits. |
| `factor-risk` | Covariance, MCTR, beta, diversification ratio and correlation clusters. |
| `allocate` | Propose how to deploy new cash within policy limits (no orders). |
| `options` | Black-Scholes pricing, Greeks, implied vol and payoff for one option strategy. |
| `backtest` | Walk-forward replay of buy-and-hold, DCA and leveraged variants on cached bars. |
| `attribution` | Counterfactual attribution of recent trades. |

## Research

| Command | What it does |
| --- | --- |
| `discover` | Rank opportunities from cached quality features. |
| `filing-delta` | SEC 10-K/10-Q section diff and red-flag audit. |
| `pit-facts` | Point-in-time SEC financial facts as of a date. |
| `web-search` | Public web/news search (results are untrusted data). |
| `market-sync` | Refresh quotes, bars, macro, FX and filings from configured providers. |
| `market-stream` | Stream live quotes (requires Alpaca keys). |
| `upsert-thesis` | Create or version a living investment thesis. |
| `expectation` | Record pre/post earnings expectations (append-only). |

## Behaviour and memory

| Command | What it does |
| --- | --- |
| `habits` | Summarize trading habits from the trade ledger. |
| `review` | Improvement loop: habits, goals, mistakes and thesis drift. |
| `index` | Index the documents under knowledge_roots for local search. |
| `remember` | Save an operator-approved memory record. |
| `lesson` | Record a mistake, lesson or goal. |
| `resolve-memory` | Mark a memory record resolved. |
| `forget` | Delete every memory record from one source. |
| `journal` | Add a decision-journal entry. |

## Workflows and approval

| Command | What it does |
| --- | --- |
| `workflows` | List available stateful workflows. |
| `run-workflow` | Start a workflow run (checkpointed in SQLite). |
| `resume-workflow` | Resume an interrupted workflow run. |
| `approvals` | List workflow runs by status. |
| `approve` | Approve a run that is awaiting human approval. |
| `reject` | Reject a run that is awaiting human approval. |

## Broker (read-only)

| Command | What it does |
| --- | --- |
| `broker-status` | Show the latest read-only broker capture. |
| `broker-live-sync` | Capture a read-only snapshot from TWS / IB Gateway. |
| `broker-reconcile` | Reconcile the live broker capture against Flex. |

## Operations

| Command | What it does |
| --- | --- |
| `alerts` | List monitoring alerts. |
| `run-monitoring` | Run the daily monitoring job. |
| `shadow-check` | Readiness check for shadow-mode operation. |
| `backup` | Online, integrity-checked SQLite backup. |
| `telemetry` | Tool-call telemetry summary. |
| `eval` | Run the deterministic evaluation benchmark. |

## Configuration lookup

| Setting | Order of precedence |
| --- | --- |
| Config file | `PERSONAL_AGENT_CONFIG` → `config/personal.json` in a source checkout → `~/.ibkr-agent/personal.json` |
| Data directory | `PERSONAL_AGENT_HOME` → `local/` in a source checkout → `~/.ibkr-agent/local` |
| Investment policy | `PERSONAL_AGENT_POLICY` → `investment_policy.json` beside the config → `config/investment_policy.json` → built-in defaults |

`ibkr-agent paths` prints the resolved locations. `IBKR_AGENT_DIR` moves the whole `~/.ibkr-agent` folder.

# Changelog

## 1.0.0

The ledger was checked against the real Flex schema, not only hand-written samples. **Upgrading:** run `ibkr-agent rebuild` once. It reads your stored statements again and keeps the originals. Expect some numbers to change.

### Fixed: wrong numbers

- Deposits were counted as profit when the statement spells the type `Deposits & Withdrawals`, as current statements do.
- Shares transferred in from another broker were counted as profit.
- Stock splits were ignored, in cost base and in trade attribution. The ratio is now read from the text IBKR writes.
- A flow booked after hours moved the return of the wrong day.
- Portfolios with more than 50 positions had some of them left out of the tax, risk and attribution figures.
- `propose_trade` looked at one account when two held the same share.
- Attribution used the USD/CAD rate, or 1, for any currency without a rate. Such trades are now listed as unpriced.
- Implied volatility was wrong for options worth a few cents.
- The benchmark comparison could cover a shorter period than the portfolio.
- Commission rebates were added as a cost.
- `forget` deleted indexed documents but kept the memory records it promised to delete.

### Fixed: things that did not work

- Statements with lot detail, days before the first deposit, or `T` and `,` as time separators failed to import or to give a return.
- The first statement after a market holiday was called stale.
- Holding an option without TWS blocked every policy check. Deltas are now estimated from the statement.
- The TWS adapter failed on error messages from ibapi 10.33 and later.

### Added

- Superficial losses in the Canadian cost base, across taxable and registered accounts, with totals per tax year.
- `init --statement`, `doctor`, `rebuild`, `mcp install`, `tearsheet`, and `--demo` on every command.
- Readable tables on a terminal. Piped output is still JSON; `--json` forces it.
- A cross-check of your deposits against IBKR's own totals.
- A default set of 20 MCP tools (the other 35 with `--toolset full`), read-only hints, four prompts, and a Claude Code plugin.
- Support for version 2 of the MCP SDK, yfinance 1.x and pypdf 7.

### Changed

- The dashboard is six pages of charts and tables instead of nine tabs of raw data.
- `get_performance` returns months; pass `include_daily` for days.
- ACB dispositions show the gain after the superficial-loss rule, and non-registered accounts share one pool.
- Python code is formatted with ruff. `.git-blame-ignore-revs` lists the commit.

### Removed

- `import-bank`, which stored rows nothing read.
- The release gate and its evidence files. Its 52 acceptance tests and 32 scenarios still run in CI.

## 1.0.0b2 — release readiness

### Added
- `ibkr-agent demo` builds a synthetic two-account workspace (taxable + TFSA) with a year of price history, so every command and the dashboard work without an IBKR account, keys or network. `--dashboard` opens it in Streamlit.
- `ibkr-agent init` writes a starter config; `ibkr-agent paths` shows which config and data folder are in use; `ibkr-agent dashboard [--demo]` launches the UI; `ibkr-agent --version`.
- Help text for every CLI command and a generated [CLI reference](docs/CLI.md).
- `long_put` payoff summary (breakeven, max loss, max profit) in `ibkr-agent options`; `--rate` option.
- Unit tests that pin Black-Scholes, implied volatility, put-call parity, XIRR, Gordon / multi-stage / reverse DCF and ACB to independent reference values.
- CI: ruff, the full test suite on Python 3.11–3.13, and a job that builds the wheel and smoke-tests it in a clean environment.
- `.env.example`, issue template config and updated contributing guide.

### Fixed
- The test suite leaked `INVESTMENT_OS_PUBLIC_ONLY` between tests, so the fixture demo failed when the whole suite ran together.
- A pip-installed (non-editable) package tried to write its data inside site-packages and could not find its config, policy or evaluation fixtures. It now uses `~/.ibkr-agent` (or `IBKR_AGENT_DIR`) outside a source checkout and ships the evaluation fixture.
- A missing config file produced a raw `FileNotFoundError`; it now explains how to run `init` or `demo`.
- Declared `numpy` and `pandas`, which were imported but missing from the dependency list, and `tzdata` on Windows.

### Changed
- The Streamlit app moved into the package (`personal_agent/dashboard.py`); the root `dashboard.py` still works.
- Removed unused imports and variables across the codebase (ruff).
- SPDX license metadata for modern setuptools.

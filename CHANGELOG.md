# Changelog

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

## Unreleased — public launch preparation

- Reorganized the README around a first-use workflow; retained the previous reference in ENGINEERING.md.
- Added a synthetic HTML preview, automated regression coverage, and CI-generated preview artifacts.
- Added project identity artwork, documentation navigation, FAQ, roadmap, citation metadata and community templates.

This entry describes changes in the launch branch. It is not a tagged release. Historical technical changes are documented in [ENGINEERING.md](ENGINEERING.md).

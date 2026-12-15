# Contributing to IBKR Agent Harness

Bug reports, focused pull requests, documentation and reproducible examples are welcome.

## Set up

```bash
git clone https://github.com/<you>/IBKR-Agent-harness.git
cd IBKR-Agent-harness
python -m venv .venv && source .venv/bin/activate   # Windows: .venv\Scripts\Activate.ps1
pip install -e '.[dev]'
```

## Before you open a pull request

```bash
ruff check .                                # lint
pytest                                      # unit, acceptance and independent scenario tests
python scripts/verify.py                    # essential end-to-end checks
python validation/release_gate.py --root .  # full offline gate (rewrites validation/report.* and evidence)
```

Include the commands you ran and their actual results in the pull request. If you touch a financial calculation, add a test that pins it to an independent reference value (a textbook example, a spreadsheet result or a hand calculation written out in the test).

## Ground rules

- Use synthetic data only. Never commit real statements, account identifiers, credentials or private databases. `ibkr-agent demo` and `tests/fixtures/` are there for that.
- Keep the harness read-only. Pull requests that add order placement, modification or cancellation will not be accepted.
- Preserve the policy, public-only and approval controls.
- Discuss new runtime dependencies and data-provider terms in an issue first.

## Good first contributions

Test the install on a clean machine or OS, add an edge-case regression, extend a synthetic fixture, add a reference-value test, or improve a confusing message or doc page.

See [SECURITY.md](SECURITY.md) for private vulnerability reports.

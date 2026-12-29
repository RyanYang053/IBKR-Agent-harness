# Contributing

Thanks for looking. The most valuable contributions, in order:

1. **A real statement shape that breaks.** Reduce it to a few made-up lines of XML and open an issue. IBKR has many account types and none of us has them all.
2. **A reference value.** A published example that one of the calculations should reproduce, or does not.
3. **Your country's tax rules.** `tax.py` is Canadian, small and free of I/O, so it is a good model for another module.

## Set up

```bash
git clone https://github.com/<you>/IBKR-Agent-harness.git
cd IBKR-Agent-harness
python -m venv .venv && source .venv/bin/activate   # Windows: .venv\Scripts\Activate.ps1
pip install -e ".[dev]"
pytest -n auto
```

The suite takes a few seconds and never touches the network or your real data.

## Before you open a pull request

```bash
ruff check . && ruff format .
pytest -n auto
python scripts/gen_docs.py      # if you changed a command or a tool
```

To keep the formatting commit out of `git blame`: `git config blame.ignoreRevsFile .git-blame-ignore-revs`.

## Ground rules

- **Synthetic data only.** Never post a real statement, account number, token or database.
- **Read-only.** Changes that place, modify or cancel orders are not accepted.
- **A changed calculation needs a test with an expected value from somewhere other than the code**, with the working shown.
- **Fail rather than guess.** If a rate, date or price is missing, return a status that says so.
- **Ask first** about new runtime dependencies.

[docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) explains where things live and how to add a tool. [tests/acceptance/README.md](tests/acceptance/README.md) lists the behaviours that must not regress.

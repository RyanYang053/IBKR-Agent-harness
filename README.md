<h1 align="center">IBKR Agent Harness</h1>

<p align="center">
  <b>Give your AI agent financial tools, not your brokerage login.</b><br>
  Returns, risk, tax and trade checks for your Interactive Brokers portfolio, computed on your own computer.
</p>

<p align="center">
  <a href="https://github.com/RyanYang053/IBKR-Agent-harness/actions/workflows/ci.yml"><img src="https://github.com/RyanYang053/IBKR-Agent-harness/actions/workflows/ci.yml/badge.svg" alt="CI"></a>
  <img src="https://img.shields.io/badge/python-3.11%2B-3776ab" alt="Python 3.11 or newer">
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-MIT-green" alt="MIT license"></a>
  <img src="https://img.shields.io/badge/places%20orders-never-27845d" alt="Never places orders">
</p>

<p align="center">
  <a href="#try-it">Try it</a> ·
  <a href="#connect-claude-or-another-ai-client">Connect Claude</a> ·
  <a href="#use-your-own-portfolio">Your portfolio</a> ·
  <a href="docs/METHODS.md">How it computes</a> ·
  <a href="docs/FAQ.md">FAQ</a> ·
  <a href="README.zh-CN.md">简体中文</a>
</p>

<img src="docs/assets/dashboard.webp" alt="Dashboard on the synthetic demo portfolio: value, return against QQQ, broken limits and holdings">

Ask a chatbot how your portfolio did and it may count your deposits as profit, forget your TFSA, and still sound sure of itself. This project splits the job. Tested Python does the math from your IBKR statement. Your AI client gets narrow, read-only tools to look at the results. Decisions wait for you.

## Try it

A made-up portfolio with two accounts and a year of history. No IBKR account, no keys. With [uv](https://docs.astral.sh/uv/):

```bash
uvx --from git+https://github.com/RyanYang053/IBKR-Agent-harness ibkr-agent demo --dashboard
```

Or with pip:

```bash
pip install git+https://github.com/RyanYang053/IBKR-Agent-harness
ibkr-agent demo --dashboard
```

Prefer the terminal? Every command takes `--demo`:

<img src="docs/assets/terminal.webp" width="760" alt="Terminal output of ibkr-agent policy and ibkr-agent acb on the demo portfolio">

## What it answers

| Your question | Command |
| --- | --- |
| How did I really do, without counting deposits? | `ibkr-agent performance` |
| Which holding is carrying the risk? | `ibkr-agent factor-risk` |
| Am I inside the limits I set for myself? | `ibkr-agent policy` |
| What do I owe tax on, and which losses don't count? 🇨🇦 | `ibkr-agent acb` |
| Did my trading help, or should I have done nothing? | `ibkr-agent attribution` |
| What growth does this price already assume? | dashboard, or ask your agent |
| Is this covered call worth it? | `ibkr-agent options covered_call 100 105 30` |
| What changed in the risk factors of the new 10-K? | `ibkr-agent filing-delta MSFT --sync` |

All [commands](docs/CLI.md). Piped output is JSON, so it works in scripts too.

## Connect Claude or another AI client

```bash
ibkr-agent mcp install claude-desktop     # or claude-code, cursor, windsurf
```

This adds the server to the client's settings and keeps everything else in them. Add `--demo` to try it on the made-up portfolio. Then ask things like:

- *Give me my daily brief.*
- *I want to put 5,000 into MSFT. Argue against it first.*
- *Which of my losses this year are superficial, and why?*
- *What did my last ten trades cost me compared with doing nothing?*

In Claude Code you can also install it as a plugin:

```text
/plugin install ibkr-agent-harness --marketplace RyanYang053/IBKR-Agent-harness
```

By default the client sees [20 tools](docs/MCP_TOOLS.md), about 2,800 tokens. `--toolset full` adds 35 more. `--public-only` leaves only market research tools, for a cloud model that should not see your accounts.

When an agent wants to propose a trade, it can only file it. You get the reasons against it, and you decide:

<img src="docs/assets/approval.webp" width="760" alt="A proposed trade waiting for approval, with the limits it would break">

## Use your own portfolio

1. In IBKR Client Portal, create an Activity Flex Query and download the XML. [Which boxes to tick](docs/FLEX_SETUP.md), about five minutes.
2. Import it. Accounts, currency and tax types are filled in for you:

```bash
ibkr-agent init --statement flex.xml
ibkr-agent market-sync       # price history, for the risk tools
ibkr-agent dashboard
```

3. Your limits live in `investment_policy.json` next to the config. Change them to your own.
4. If something looks off, `ibkr-agent doctor` says what is missing and how to fix it.

## Share it without the money

`ibkr-agent tearsheet --hide-amounts` writes one HTML file with percentages only. It has no trackers and loads nothing from the internet.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/assets/tearsheet-dark.webp">
  <img src="docs/assets/tearsheet-light.webp" width="640" alt="Tearsheet: growth against QQQ, drawdown and monthly returns">
</picture>

## How it compares

| | This project | [IBKR's Claude connector](https://claude.com/connectors/interactive-brokers) |
| --- | --- | --- |
| Data | Your statements, over years | Live account and quotes |
| Return without deposits, risk by holding | ✓ | not listed |
| Canadian ACB with superficial losses | ✓ | not listed |
| Checks an idea against your own limits | ✓ | not listed |
| Can send something to your broker | never | drafts you approve at IBKR |
| Works offline and without any AI | ✓ | no |

IBKR's connector is the better choice for live prices and order tickets. The two work well side by side.

## Privacy and safety

- **No order code.** A test fails the build if an order method appears.
- **Your data stays in SQLite files on your machine.** The network is used only by commands you run and data providers you set up.
- **You choose what a model sees.** A cloud model reads the results of the tools you connect, amounts included. Use `--public-only` or a local model if you don't want that.
- **A model cannot approve anything.** There is no tool for it.
- **Text from filings and web pages is marked as untrusted** and can't trigger a write.
- **Missing data stops a calculation.** You get "no USD/CAD rate for this trade", not a guess.

## Can you trust the numbers?

Check them. [METHODS.md](docs/METHODS.md) explains every figure and what it leaves out. More than 240 tests compare the code with textbook values, Excel's XIRR, published NYSE calendars, recorded SEC filings and hand calculations written out in the tests. They run on Linux, macOS and Windows, with the oldest and newest supported dependencies.

Not tested automatically: a live TWS session, IBKR's Flex download service and the market data providers, since those need real credentials. Tax figures are a draft to check, not a return to file.

## Where it's going

- PyPI package
- Tax modules for more countries ([the Canadian one](personal_agent/tax.py) is small and a good template)
- More real statement shapes: bonds, futures, multi-currency cash

A made-up snippet of a statement that breaks the import is the most helpful thing you can send. See [CONTRIBUTING.md](CONTRIBUTING.md). If this saved you an evening with a spreadsheet, a star helps other IBKR users find it.

---

For information and education only. Not investment, tax or legal advice. Not affiliated with or endorsed by Interactive Brokers. [MIT license](LICENSE).

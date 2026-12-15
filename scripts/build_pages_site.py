"""Build the static demo site published to GitHub Pages.

Every number on the page comes from running this checkout's real CLI against
the synthetic `ibkr-agent demo` workspace (fixed seed). No IBKR account, API
key, model or market-data request is used, and the output contains no
JavaScript and no external resources.

    python scripts/build_pages_site.py --output _site
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(Path(__file__).resolve().parent))
from pages_kit import (  # noqa: E402
    bar, build_info, cards, esc, line_chart, money, num, page, pct, pill, table, write,
)

REPO = "https://github.com/RyanYang053/IBKR-Agent-harness"


def cli(env, *args):
    result = subprocess.run(
        [sys.executable, "-m", "personal_agent.cli", *args],
        cwd=ROOT, env=env, capture_output=True, text=True, timeout=300,
    )
    if result.returncode != 0:
        raise SystemExit(f"ibkr-agent {' '.join(args)} failed:\n{result.stdout}\n{result.stderr}")
    return json.loads(result.stdout)


def demo_env(home: Path):
    env = dict(os.environ)
    env.pop("INVESTMENT_OS_PUBLIC_ONLY", None)
    env["IBKR_AGENT_DIR"] = str(home)
    created = subprocess.run(
        [sys.executable, "-m", "personal_agent.cli", "demo", "--home", str(home / "demo")],
        cwd=ROOT, env=env, capture_output=True, text=True, timeout=300,
    )
    if created.returncode != 0:
        raise SystemExit("ibkr-agent demo failed:\n" + created.stdout + created.stderr)
    info = json.loads(created.stdout)
    env["PERSONAL_AGENT_HOME"] = info["home"]
    env["PERSONAL_AGENT_CONFIG"] = info["config"]
    return env, info


def growth_points(perf):
    level = 100.0
    points = []
    for interval in perf.get("intervals", []):
        if not points:
            points.append((interval["from"], level))
        level *= 1 + float(interval["interval_return"])
        points.append((interval["to"], level))
    return points


def build(out: Path) -> None:
    sha, when = build_info(ROOT)
    with tempfile.TemporaryDirectory(prefix="harness-pages-") as tmp:
        env, info = demo_env(Path(tmp))
        snap = cli(env, "portfolio")
        perf = cli(env, "performance")
        brief = cli(env, "brief")
        policy = cli(env, "policy")
        risk = cli(env, "factor-risk")
        option = cli(env, "options", "covered_call", "100", "110", "45", "--vol", "0.30", "--cost-basis", "92")
        backtest = cli(env, "backtest", "--symbol", "QQQ", "--capital", "10000")

        report = subprocess.run(
            [sys.executable, str(ROOT / "scripts" / "demo.py"), "--output", str(Path(tmp) / "verification.html")],
            cwd=ROOT, env=env, capture_output=True, text=True, timeout=300,
        )
        if report.returncode != 0:
            raise SystemExit("scripts/demo.py failed:\n" + report.stdout + report.stderr)
        verification = (Path(tmp) / "verification.html").read_text(encoding="utf-8")

    ccy = snap["currency"]
    rs = brief["risk_summary"]
    body = ""

    body += '<h2 id="overview">Portfolio at a glance</h2>'
    body += f'<p>A synthetic two-account household (taxable + TFSA, {esc(ccy)} base) reconciled from a generated IBKR Flex statement, as of {esc(snap["as_of"])}.</p>'
    body += cards([
        ("Combined NAV", money(snap["nav"], ccy, 0), f'{len(snap["accounts"])} accounts'),
        ("Time-weighted return", pct(perf["twr"], 1, True), "daily approximation"),
        ("Money-weighted (XIRR)", pct(perf["xirr"], 1, True), "annualized"),
        ("Max drawdown", pct(rs["max_drawdown"], 1), "since first statement"),
        ("1-day VaR 95%", pct(rs["var_95"], 2), "historical"),
        ("Policy check", policy["status"].replace("_", " "), f'{len(policy["breaches"])} breaches'),
    ])
    body += "<h3>Growth of 100 (time-weighted)</h3>"
    body += line_chart(growth_points(perf), label="Time-weighted growth of 100")
    body += table(
        ["Account", "NAV", "Cash", "Cash share"],
        [(a["account"], money(a["nav"], ccy), money(a["cash"], ccy), pct(float(a["cash"]) / float(a["nav"]))) for a in snap["accounts"]],
        numeric=(1, 2, 3),
    )

    body += '<h2 id="holdings">Top holdings</h2><p>From <code>ibkr-agent brief</code>, the same digest an agent gets from the <code>get_daily_brief</code> MCP tool.</p>'
    body += table(
        ["Symbol", "Value", "Unrealized P/L", "Weight of NAV", ""],
        [(h["symbol"], money(h["value_base"], ccy), money(h["unrealized_pl_base"], ccy), pct(h["weight_of_nav"]), bar(float(h["weight_of_nav"]) / 0.4))
         for h in brief["top_holdings"]],
        numeric=(1, 2, 3),
    )

    body += '<h2 id="policy">Investment policy as code</h2><p>Your limits live in a JSON policy file. <code>ibkr-agent policy</code> checks the reconciled portfolio against each one.</p>'
    targets, exposure = policy["policy_targets"], policy["exposure_summary"]
    observed = {
        # The single-stock limit applies to individual companies (the tactical bucket), not index ETFs.
        "max_single_stock_weight": max((p["economic_weight"] for p in policy["position_economic_exposures"] if p.get("bucket") == "tactical"), default=0),
        "min_cash_reserve": exposure["cash_weight"],
        "core_min_weight": exposure["core_weight"],
        "tactical_max_weight": exposure["tactical_weight"],
        "max_economic_leverage": exposure["economic_equity_exposure"],
        "max_drawdown_budget": policy["risk_budget"]["max_drawdown_realized"],
    }
    rows = []
    for key, value in observed.items():
        limit = float(targets[key])
        if key.startswith("min") or key == "core_min_weight":
            ok = float(value) >= limit
        elif key == "max_drawdown_budget":
            ok = float(value) >= limit
        else:
            ok = float(value) <= limit
        fmt = (lambda v: f"{float(v):.2f}x") if "leverage" in key else pct
        rows.append((key.replace("_", " "), fmt(limit), fmt(value), ("html", pill("within limit") if ok else pill("breach", "bad"))))
    if not policy["breaches"] and any(r[3][1] != pill("within limit") for r in rows):
        raise SystemExit("Page summary disagrees with `ibkr-agent policy`; fix the summary before publishing.")
    body += table(["Limit", "Policy", "Observed", "Result"], rows, numeric=(1, 2))

    body += '<h2 id="risk">Factor risk</h2><p>Covariance risk decomposition from <code>ibkr-agent factor-risk</code>, over '
    body += f'{esc(risk["overlapping_trading_days"])} overlapping trading days, benchmark proxy {esc(risk["benchmark_proxy"])}.</p>'
    pm = risk["portfolio_metrics"]
    body += cards([
        ("NAV volatility", pct(pm["annualized_nav_volatility"]), "annualized"),
        ("Beta vs QQQ", num(pm["portfolio_empirical_beta_nav_scaled"]), "NAV-scaled"),
        ("Effective bets", num(pm["effective_number_of_bets_hhi"], 1), "1 / HHI"),
        ("Diversification ratio", num(pm["diversification_ratio"]), ""),
    ])
    body += table(
        ["Symbol", "Weight", "Volatility", "Beta", "Marginal risk", "Share of variance", ""],
        [(r["symbol"], pct(r["weight_of_nav"]), pct(r["annualized_vol"]), num(r["empirical_beta_vs_qqq"]), pct(r["mctr_annualized"]), pct(r["variance_share"]), bar(r["variance_share"]))
         for r in risk["risk_attribution"]],
        numeric=(1, 2, 3, 4, 5),
    )
    if risk.get("high_correlation_clusters"):
        body += "<h3>Highly correlated pairs</h3>"
        body += table(["Pair", "Correlation", "Combined weight"],
                      [(c["pair"], num(c["correlation"]), pct(c["combined_weight_of_nav"])) for c in risk["high_correlation_clusters"][:5]],
                      numeric=(1, 2))

    body += '<h2 id="options">Options: a covered call</h2>'
    body += '<p><code>ibkr-agent options covered_call 100 110 45 --vol 0.30 --cost-basis 92</code>: Black-Scholes price, Greeks and payoff.</p>'
    g, pay = option["greeks"], option["covered_call_payoff"]
    body += cards([
        ("Premium / share", num(option["option_premium_per_share"], 4), f'{num(option["contract_cash_100sh"])} per contract'),
        ("Delta", num(g["delta"], 4), "per share"),
        ("Theta / day", num(g["theta_per_day"], 4), ""),
        ("Breakeven", num(pay["breakeven_stock_price"]), "stock price"),
        ("Max profit if called", num(pay["max_profit_100sh_if_called"]), "per 100 shares"),
        ("Static yield", pct(pay["annualized_static_yield"]), "annualized"),
    ])

    body += '<h2 id="backtest">Walk-forward backtest</h2>'
    window = backtest["window"]
    body += f'<p><code>ibkr-agent backtest --symbol QQQ --capital 10000</code>: {esc(window["trading_days"])} trading days from {esc(window["from"])}, next-bar-open fills, {esc(window["cost_bps"])} bp costs.</p>'
    body += table(
        ["Strategy", "Ending wealth", "Total return", "Max drawdown", "Sharpe"],
        [(name.split("_", 1)[1].replace("_", " "), num(s["terminal_wealth"]), pct(s["total_return"]), pct(s["max_drawdown"]), num(s.get("sharpe_4pct_rf", 0)))
         for name, s in backtest["strategies"].items() if "terminal_wealth" in s],
        numeric=(1, 2, 3, 4),
    )

    body += '<h2 id="verified">Verified math</h2><p>The same synthetic ledger also runs through the fixture checks below on every CI build. '
    body += 'The unit tests pin Black-Scholes, implied volatility, XIRR, DCF and Canadian ACB to independent reference values.</p>'
    checks = verification.split("<h2>Deterministic checks</h2>", 1)[-1].split("<p>Fixture data only", 1)[0]
    body += checks.replace("<section>", '<section class="panel">')

    body += '<h2 id="mcp">Give it to your agent</h2><p>Three MCP servers expose these tools to Claude or a local model. '
    body += '<code>--public-only</code> hides every private ledger tool for cloud models. '
    body += f'Full list: <a href="{REPO}/blob/main/docs/MCP_TOOLS.md">MCP tool catalog</a>.</p>'
    body += table(["Server", "Tools", "Sees your ledger?"], [
        ("investment / cfo", "55", "Yes, read-only"),
        ("investment --public-only", "21", "No"),
        ("knowledge", "7", "Your indexed notes and approved memory"),
    ], numeric=(1,))

    body += '<h2 id="try">Run it yourself</h2><p>Same numbers on your machine in about a minute. No account, key or network needed.</p>'
    body += "<pre><code>" + esc(
        f"git clone {REPO}.git\ncd IBKR-Agent-harness\npython -m venv .venv && source .venv/bin/activate\n"
        "pip install -e .\nibkr-agent demo --dashboard"
    ) + "</code></pre>"

    hero = (
        "<h1>IBKR Agent Harness</h1>"
        '<p class="lead">Give your AI agent financial tools, not your brokerage login. A local-first, read-only research harness for '
        "Interactive Brokers portfolios: exact ledger math, valuation and risk tools, and scoped MCP tools for Claude and local LLMs.</p>"
        '<div class="actions">'
        f'<a class="btn primary" href="{REPO}">View on GitHub</a>'
        f'<a class="btn" href="{REPO}/releases/latest">Latest release</a>'
        '<a class="btn" href="#try">Run it yourself</a>'
        '<a class="btn" href="verification.html">Fixture report</a></div>'
        '<div class="chips"><span class="chip">Synthetic data, fixed seed</span><span class="chip">Never places orders</span>'
        f'<span class="chip">Built from commit {esc(sha)} on {esc(when)}</span></div>'
    )
    toc = [("overview", "Overview"), ("holdings", "Holdings"), ("policy", "Policy"), ("risk", "Risk"), ("options", "Options"),
           ("backtest", "Backtest"), ("verified", "Verified math"), ("mcp", "MCP"), ("try", "Run it")]
    footer = (
        f'<p>Every figure on this page was produced by running <a href="{REPO}">this repository</a>\'s CLI on a synthetic portfolio during the build. '
        "It is not real market data or a real account, and nothing here is investment advice.</p>"
        f'<p>MIT License · <a href="{REPO}/issues">Report an issue</a></p>'
    )
    out.mkdir(parents=True, exist_ok=True)
    write(out / "index.html", page(
        title="IBKR Agent Harness: live demo", description="Read-only IBKR research harness with MCP tools. Demo on synthetic data.",
        kicker="LIVE DEMO · SYNTHETIC DATA", hero=hero, toc=toc, body=body, footer=footer,
    ))
    write(out / "verification.html", verification)
    (out / ".nojekyll").write_text("", encoding="utf-8")
    print(f"Site: {(out / 'index.html').resolve()}")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--output", type=Path, default=Path("_site"), help="directory to write (default: _site)")
    build(parser.parse_args().output)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

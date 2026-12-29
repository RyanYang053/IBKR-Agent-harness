"""The ``ibkr-agent`` command line.

Every command returns plain data. On a terminal it is drawn as tables (``render.py``); piped, or with
``--json``, it is printed as JSON, so scripts and agents get the same numbers a person sees.
"""

import argparse
import json
import os
import subprocess
import sys
from collections.abc import Callable
from dataclasses import dataclass
from importlib import import_module
from pathlib import Path

from . import core

GROUPS = (
    "Get started",
    "Ledger",
    "Analysis",
    "Research",
    "Notes and decisions",
    "Workflows",
    "Data",
    "Upkeep",
)

DESCRIPTION = """Local-first research harness for Interactive Brokers portfolios. It reads statements, does the
math in plain Python and serves the results to you and your AI agent. It never places orders.

  Look around first     ibkr-agent demo --dashboard        (synthetic portfolio, no account)
  Your own statement    ibkr-agent init --statement flex.xml
  Connect an AI client  ibkr-agent mcp install claude-desktop"""

# Results that should make a script stop.
FAILED = {
    "blocked",
    "unavailable",
    "error",
    "date_mismatch",
    "unmatched_transfers",
    "missing_fx_rate",
    "blocked_policy_violation",
    "blocked_stale_ledger",
}


def _m(name):
    """Import a sibling module on first use, so ``--help`` stays instant."""
    return import_module(f"personal_agent.{name}")


@dataclass(frozen=True)
class Command:
    group: str
    help: str
    run: Callable
    args: tuple = ()
    strict: bool = False  # exit 2 when the result status is in FAILED
    hidden: bool = False


def arg(*names, **kw):
    return names, kw


def _csv(text):
    return [x.strip() for x in text.split(",") if x.strip()] or None


# --- Commands with more than one step --------------------------------------------------------------


def _init(a):
    path = Path(a.path).expanduser().resolve() if a.path else core.config_path()
    cfg = json.loads(json.dumps(core.DEFAULT_CONFIG))
    found = None
    if a.statement:
        found = _m("finance").describe_statement(a.statement)
        cfg["finance"].update(found)
    core.write_default_config(path, force=a.force, content=cfg)
    policy = path.with_name("investment_policy.json")
    if not policy.exists():
        policy.write_text(json.dumps(_m("quant").DEFAULT_POLICY, indent=2) + "\n", encoding="utf-8")
    result = {
        "status": "created",
        "config": str(path),
        "your_limits": str(policy),
        "data_dir": str(core.home()),
    }
    if core.config_path() != path:
        result["note"] = f"Set PERSONAL_AGENT_CONFIG={path} so ibkr-agent uses this file."
    elif found:
        result.update(found)
        result["import"] = _m("finance").import_xml(a.statement)["status"]
    result["next_steps"] = (
        [
            "Check the account names and tax types above; edit the config if one is wrong.",
            "Set your own limits in investment_policy.json.",
            "ibkr-agent portfolio",
            "ibkr-agent dashboard",
        ]
        if found
        else [
            "Create the Flex Query described in docs/FLEX_SETUP.md and download the XML.",
            "ibkr-agent init --force --statement flex.xml   (fills in your accounts and imports it)",
        ]
    )
    return result


def _demo(a):
    demo = _m("demo")
    result = demo.seed_demo_home(a.home or str(core.user_data_dir() / "demo"))
    env = {"PERSONAL_AGENT_HOME": result["home"], "PERSONAL_AGENT_CONFIG": result["config"]}
    result["env"] = env
    result["try_next"] = [
        "ibkr-agent portfolio --demo",
        "ibkr-agent acb --demo",
        "ibkr-agent policy --demo",
        "ibkr-agent dashboard --demo",
        "ibkr-agent mcp install claude-desktop --demo",
    ]
    if a.dashboard:
        _emit("demo", result, a)
        raise SystemExit(_launch_dashboard(a.port, env=env))
    return result


def _demo_env():
    """The demo workspace, created on first use."""
    root = core.user_data_dir() / "demo"
    if not (root / "config.json").exists() or not (root / "finance.sqlite3").exists():
        _m("demo").seed_demo_home(root)
    return {"PERSONAL_AGENT_HOME": str(root), "PERSONAL_AGENT_CONFIG": str(root / "config.json")}


def _launch_dashboard(port="8501", env=None):
    app = Path(__file__).resolve().parent / "dashboard.py"
    options = {
        "--server.address": "127.0.0.1",
        "--server.port": str(port),
        "--browser.gatherUsageStats": "false",
        "--client.toolbarMode": "minimal",
        "--theme.base": "light",
        "--theme.primaryColor": "#2a78d6",
    }
    cmdline = [sys.executable, "-m", "streamlit", "run", str(app)]
    for pair in options.items():
        cmdline.extend(pair)
    print(f"Dashboard: http://127.0.0.1:{port}  (Ctrl+C to stop)", file=sys.stderr)
    return subprocess.call(cmdline, env=dict(os.environ, **(env or {})))


def _dashboard(a):
    raise SystemExit(_launch_dashboard(a.port, env=_demo_env() if a.demo else None))


def _paths(a):
    return {
        "config": str(core.config_path()),
        "config_exists": core.config_path().exists(),
        "data_dir": str(core.home()),
        "source_checkout": core.is_source_checkout(),
        "overrides": ["PERSONAL_AGENT_CONFIG", "PERSONAL_AGENT_HOME", "IBKR_AGENT_DIR"],
    }


def _check_config(a):
    cfg = core.config()
    return {
        "status": "readable",
        "config": str(core.config_path()),
        "data_dir": str(core.home()),
        "configured_accounts": len((cfg.get("finance") or {}).get("accounts") or {}),
        "knowledge_roots": len(cfg.get("knowledge_roots") or []),
        "memory": "explicit_cli",
    }


def _filing_delta(a):
    if a.sync:
        _m("market").sync_filings(a.symbol)
        _m("market").sync_filing_sections(a.symbol)
    return _m("decision").filing_red_flag_audit(a.symbol, include_private=True)


def _market_sync(a):
    raw = _m("market").sync_all()
    return {
        "quotes": raw["quotes"],
        "symbols": len(raw["bars"]),
        "macro": raw["macro"].get("status"),
        "fx": raw["fx"].get("status"),
        "filings": len(raw["filings"]),
        "orders": "disabled",
    }


def _mcp(a):
    clients = _m("clients")
    if a.action == "serve":
        _m("server").serve(a.domain, a.public_only, a.toolset)
        raise SystemExit(0)
    env = _demo_env() if a.demo else None
    entry = clients.server_entry(a.domain, public_only=a.public_only, toolset=a.toolset, env=env)
    name = a.name or clients.default_name(a.domain, a.public_only, bool(env))
    if a.action == "config" or not a.client:
        return {"mcpServers": {name: entry}, "clients": sorted(clients.CLIENTS)}
    return clients.install(a.client, name, entry, dry_run=a.dry_run)


def _tearsheet(a):
    return _m("tearsheet").write(a.output or None, hide_amounts=a.hide_amounts, title=a.title)


COMMANDS = {
    # Get started
    "demo": Command(
        "Get started",
        "Build a synthetic two-account portfolio. No account, keys or network.",
        _demo,
        (
            arg("--home", default="", help="demo folder (default: ~/.ibkr-agent/demo)"),
            arg("--dashboard", action="store_true", help="open the dashboard on it"),
            arg("--port", default="8501"),
        ),
    ),
    "init": Command(
        "Get started",
        "Create your config; with --statement, fill in the accounts and import the file.",
        _init,
        (
            arg("--statement", default="", metavar="XML", help="an IBKR Activity Flex statement"),
            arg("--path", default="", help="where to write it (default: the config path in use)"),
            arg("--force", action="store_true", help="overwrite an existing file"),
        ),
    ),
    "doctor": Command(
        "Get started",
        "Check the setup and say how to fix what is missing.",
        lambda a: _m("doctor").run(),
    ),
    "dashboard": Command(
        "Get started",
        "Open the dashboard in your browser (local only).",
        _dashboard,
        (arg("--port", default="8501"),),
    ),
    "mcp": Command(
        "Get started",
        "Connect Claude, Cursor or another MCP client, or run the server.",
        _mcp,
        (
            arg("action", choices=["install", "config", "serve"]),
            arg("client", nargs="?", default="", help="claude-desktop, claude-code, cursor or windsurf"),
            arg("--domain", default="investment", choices=["investment", "knowledge"]),
            arg("--public-only", action="store_true", help="hide every tool that can read your ledger"),
            arg("--toolset", default="core", choices=["core", "full"], help="core: 20 tools; full: all"),
            arg("--name", default="", help="server name shown in the client"),
            arg("--dry-run", action="store_true", help="show the change without writing it"),
        ),
    ),
    # Ledger
    "import-flex": Command(
        "Ledger",
        "Import an IBKR Activity Flex statement (XML).",
        lambda a: _m("finance").import_xml(a.path),
        (arg("path"),),
    ),
    "sync-flex": Command(
        "Ledger",
        "Download and import statements with your Flex token.",
        lambda a: _m("finance").sync(a.start, a.end),
        (arg("--start"), arg("--end")),
    ),
    "rebuild": Command(
        "Ledger",
        "Read your stored statements again, after an update that understands more of them.",
        lambda a: _m("finance").rebuild(),
    ),
    "portfolio": Command(
        "Ledger", "Net asset value, cash and positions.", lambda a: _m("finance").portfolio()
    ),
    "performance": Command(
        "Ledger",
        "Time-weighted and money-weighted return, without deposits.",
        lambda a: _m("finance").performance(),
    ),
    "acb": Command(
        "Ledger",
        "Canadian adjusted cost base, realized gains and superficial losses.",
        lambda a: _m("decision").compute_canadian_acb(a.symbol or None, a.account or None),
        (arg("--symbol", default=""), arg("--account", default="")),
    ),
    # Analysis
    "tearsheet": Command(
        "Analysis",
        "Write a one-page HTML report you can share; --hide-amounts leaves out the money.",
        _tearsheet,
        (
            arg("--output", default="", help="file to write (default: <data_dir>/reports)"),
            arg("--hide-amounts", action="store_true", help="show percentages only"),
            arg("--title", default="Portfolio tearsheet"),
        ),
    ),
    "brief": Command(
        "Analysis",
        "One-screen daily brief: value, risk, tax alerts, focus.",
        lambda a: _m("report").daily_brief(),
    ),
    "policy": Command(
        "Analysis", "Check the portfolio against your own limits.", lambda a: _m("quant").policy_compliance()
    ),
    "factor-risk": Command(
        "Analysis",
        "Volatility, beta and how much risk each holding adds.",
        lambda a: _m("decision").portfolio_factor_risk(),
    ),
    "allocate": Command(
        "Analysis",
        "Compare ways to invest new cash within your limits (no orders).",
        lambda a: _m("quant").allocate_incremental_capital(a.amount_base, _csv(a.candidates)),
        (arg("amount_base"), arg("--candidates", default="", help="comma-separated symbols")),
    ),
    "options": Command(
        "Analysis",
        "Price one option strategy: Greeks, implied volatility, payoff.",
        lambda a: _m("quant").analyze_option_strategy(
            a.strategy, a.spot, a.strike, a.days, a.premium, a.vol, a.rate, a.cost_basis
        ),
        (
            arg("strategy", choices=["covered_call", "leaps_call", "long_call", "long_put"]),
            arg("spot"),
            arg("strike"),
            arg("days", type=int),
            arg("--premium", default="", help="market premium per share; solves implied volatility"),
            arg("--vol", default="0.35", help="annual volatility when no premium is given"),
            arg("--rate", default="0.04", help="continuously compounded risk-free rate"),
            arg("--cost-basis", default=""),
        ),
    ),
    "backtest": Command(
        "Analysis",
        "Replay buy-and-hold, dip buying, DCA and a 3x sleeve on cached bars.",
        lambda a: _m("quant").backtest_strategies(a.symbol, a.capital),
        (arg("--symbol", default="QQQ"), arg("--capital", default="10000")),
    ),
    "attribution": Command(
        "Analysis",
        "What your recent trades added or cost versus doing nothing.",
        lambda a: _m("decision").counterfactual_attribution(a.days, a.account or None),
        (arg("--days", type=int, default=90), arg("--account", default="")),
    ),
    "habits": Command(
        "Analysis",
        "Trading habits: turnover, sizing, losers held.",
        lambda a: _m("decision").trading_habits(),
    ),
    "discover": Command(
        "Analysis",
        "Screen the watchlist on cached fundamentals.",
        lambda a: _m("decision").discover_opportunities(),
    ),
    # Research
    "filing-delta": Command(
        "Research",
        "What changed in the latest 10-K, with accounting red flags.",
        _filing_delta,
        (arg("symbol"), arg("--sync", action="store_true", help="fetch the filings from SEC EDGAR first")),
    ),
    "pit-facts": Command(
        "Research",
        "Reported financials as they were known on a date.",
        lambda a: _m("market").get_facts_pit(a.symbol, as_of=a.as_of),
        (arg("symbol"), arg("--as-of", default="")),
    ),
    "upsert-thesis": Command(
        "Research",
        "Record a new version of an investment thesis.",
        lambda a: _m("quant").upsert_living_thesis(a.symbol, a.pillars, a.kpis, a.catalysts, a.breakers),
        (
            arg("symbol"),
            arg("--pillars", required=True, help="semicolon-separated"),
            arg("--kpis", default=""),
            arg("--catalysts", default=""),
            arg("--breakers", required=True, help="what would prove it wrong; semicolon-separated"),
        ),
    ),
    "expectation": Command(
        "Research",
        "Record what you expected before earnings, then the result.",
        lambda a: _m("quant").record_earnings_expectation(
            a.symbol,
            a.period,
            a.basis,
            a.exp_rev or None,
            a.exp_eps or None,
            act_revenue=a.act_rev or None,
            act_eps=a.act_eps or None,
        ),
        (
            arg("symbol"),
            arg("period"),
            arg(
                "--basis",
                default="management_guidance",
                choices=["management_guidance", "internal_model", "licensed_consensus"],
            ),
            arg("--exp-rev", default=""),
            arg("--exp-eps", default=""),
            arg("--act-rev", default=""),
            arg("--act-eps", default=""),
        ),
    ),
    "web-search": Command(
        "Research",
        "Public web and news search (results are untrusted).",
        lambda a: _m("market").search_public_web(a.query, a.mode),
        (arg("query"), arg("--mode", default="auto", choices=["auto", "web", "news"])),
    ),
    # Notes and decisions
    "journal": Command(
        "Notes and decisions",
        "Log a decision, its falsifier and your confidence.",
        lambda a: {
            "id": _m("knowledge").save_journal(
                a.instrument,
                a.thesis,
                a.source,
                a.alternatives,
                a.risk,
                a.outcome,
                a.confidence,
                a.outcome_hit,
            )
        },
        (
            arg("instrument"),
            arg("thesis"),
            arg("--source", default="operator"),
            arg("--alternatives", default=""),
            arg("--risk", default="", help="what would prove it wrong"),
            arg("--outcome", default=""),
            arg("--confidence", default="", help="0 to 1"),
            arg("--outcome-hit", default="", help="1 if it came true, 0 if not"),
        ),
    ),
    "lesson": Command(
        "Notes and decisions",
        "Record a mistake, lesson or goal; the pre-trade check reminds you.",
        lambda a: {
            "id": _m("knowledge").save_lesson(
                a.kind, a.title, a.detail, a.source, a.symbol, a.tags, a.rule, a.supersedes
            )
        },
        (
            arg("kind", choices=["mistake", "lesson", "goal"]),
            arg("title"),
            arg("detail"),
            arg("--source", default="operator"),
            arg("--symbol", default=""),
            arg("--tags", default=""),
            arg("--rule", default=""),
            arg("--supersedes", type=int),
        ),
    ),
    "review": Command(
        "Notes and decisions",
        "Goals, past mistakes and how your forecasts turned out.",
        lambda a: _m("decision").improvement_loop(a.symbol or None),
        (arg("--symbol", default=""),),
    ),
    "remember": Command(
        "Notes and decisions",
        "Save a memory record your agent may read.",
        lambda a: {"id": _m("knowledge").save(a.kind, a.content, a.source, a.supersedes, a.symbol, a.tags)},
        (
            arg(
                "kind",
                choices=["decision", "fact", "goal", "lesson", "mistake", "preference", "procedure"],
            ),
            arg("content"),
            arg("--source", default="operator"),
            arg("--symbol", default=""),
            arg("--tags", default=""),
            arg("--supersedes", type=int),
        ),
    ),
    "resolve-memory": Command(
        "Notes and decisions",
        "Mark a goal or mistake as resolved.",
        lambda a: _m("knowledge").resolve_memory(a.id, a.note, a.source),
        (arg("id", type=int), arg("--note", default=""), arg("--source", default="operator")),
    ),
    "forget": Command(
        "Notes and decisions",
        "Delete every memory record and indexed document from one source.",
        lambda a: _m("knowledge").forget_source(a.source),
        (arg("source"),),
    ),
    "index": Command(
        "Notes and decisions",
        "Index the folders in knowledge_roots for local search.",
        lambda a: _m("knowledge").index(),
    ),
    # Workflows
    "workflows": Command("Workflows", "List the workflows.", lambda a: _m("ops").list_workflows()),
    "run-workflow": Command(
        "Workflows",
        "Run a workflow; it stops where it needs your approval.",
        lambda a: _m("ops").run_workflow(a.workflow_id, a.params),
        (arg("workflow_id"), arg("--params", default="{}", help="JSON object")),
    ),
    "resume-workflow": Command(
        "Workflows",
        "Continue an interrupted run.",
        lambda a: _m("ops").resume_workflow(a.run_id),
        (arg("run_id"),),
    ),
    "approvals": Command(
        "Workflows",
        "List proposals waiting for you.",
        lambda a: _m("ops").list_workflow_runs(a.status or None),
        (arg("--status", default="awaiting_approval"),),
    ),
    "approve": Command(
        "Workflows",
        "Approve a proposal and log the decision (no order is sent).",
        lambda a: _m("ops").approve_workflow(a.run_id, a.note),
        (arg("run_id"), arg("--note", default="")),
    ),
    "reject": Command(
        "Workflows",
        "Reject a proposal.",
        lambda a: _m("ops").reject_workflow(a.run_id, a.reason),
        (arg("run_id"), arg("--reason", default="rejected_by_operator")),
    ),
    # Data
    "market-sync": Command("Data", "Refresh prices, FX, rates, news and filings.", _market_sync),
    "market-stream": Command(
        "Data", "Stream live quotes (needs Alpaca keys).", lambda a: _m("market").stream()
    ),
    "broker-live-sync": Command(
        "Data",
        "Read positions and Greeks from TWS or IB Gateway.",
        lambda a: _m("broker").sync_broker_live(),
        strict=True,
    ),
    "broker-status": Command(
        "Data", "Show the last TWS capture.", lambda a: _m("broker").latest_broker_snapshot()
    ),
    "broker-reconcile": Command(
        "Data",
        "Compare the last TWS capture with the statement.",
        lambda a: _m("broker").reconcile_live_to_flex(),
        strict=True,
    ),
    # Upkeep
    "report": Command(
        "Upkeep", "Write the daily report (JSON) to the data folder.", lambda a: _m("report").write_report()
    ),
    "run-monitoring": Command(
        "Upkeep",
        "Run the daily checks and raise alerts.",
        lambda a: _m("ops").run_daily_monitoring(),
        strict=True,
    ),
    "alerts": Command("Upkeep", "List open alerts.", lambda a: _m("ops").list_alerts()),
    "backup": Command(
        "Upkeep",
        "Back up the databases and verify the copy.",
        lambda a: core.backup_databases(a.dest or None),
        (arg("--dest", default=""),),
    ),
    "eval": Command(
        "Upkeep", "Self-test the engine against known answers.", lambda a: _m("ops").run_eval_benchmark()
    ),
    # Kept for scripts; `doctor` covers them for people.
    "paths": Command("Upkeep", "Show which config and data folder are in use.", _paths, hidden=True),
    "check-config": Command("Upkeep", "Check that the config is readable.", _check_config, hidden=True),
    "health": Command(
        "Upkeep", "Show which data providers are set up.", lambda a: _m("market").system_health(), hidden=True
    ),
    "shadow-check": Command(
        "Upkeep",
        "Readiness across statement, broker, policy and self-test.",
        lambda a: _m("ops").shadow_mode_check(),
        strict=True,
        hidden=True,
    ),
    "telemetry": Command(
        "Upkeep",
        "MCP tool calls: count, latency, errors.",
        lambda a: _m("ops").telemetry_summary(),
        hidden=True,
    ),
}


def _version():
    from importlib.metadata import PackageNotFoundError, version

    try:
        return version("ibkr-agent-harness")
    except PackageNotFoundError:
        return "unknown"


class _Parser(argparse.ArgumentParser):
    """Top-level help lists commands by task instead of one 50-line block."""

    def format_help(self):
        lines = ["usage: ibkr-agent COMMAND [options]", "", self.description, ""]
        for group in GROUPS:
            lines.append(f"{group}:")
            lines.extend(
                f"  {name:<18}{c.help}" for name, c in COMMANDS.items() if c.group == group and not c.hidden
            )
            lines.append("")
        lines += [
            "Options, for every command:",
            "  --demo            use the synthetic portfolio",
            "  --json            print JSON (the default when the output is piped)",
            "  -h                explain the command",
            "",
        ]
        return "\n".join(lines)


def build_parser():
    p = _Parser(prog="ibkr-agent", description=DESCRIPTION)
    p.add_argument("--version", action="version", version="%(prog)s " + _version())
    p.add_argument("--demo", action="store_true", help=argparse.SUPPRESS)
    p.add_argument("--json", action="store_true", help=argparse.SUPPRESS)
    sub = p.add_subparsers(
        dest="command", required=True, metavar="COMMAND", parser_class=argparse.ArgumentParser
    )
    for name, c in COMMANDS.items():
        s = sub.add_parser(name, help=c.help, description=c.help)
        s.add_argument(
            "--json", action="store_true", default=argparse.SUPPRESS, help="print JSON instead of tables"
        )
        if name != "demo":
            s.add_argument(
                "--demo", action="store_true", default=argparse.SUPPRESS, help="use the synthetic portfolio"
            )
        for names, kw in c.args:
            s.add_argument(*names, **kw)
    return p


def _emit(command, result, a):
    if a.json or not sys.stdout.isatty():
        print(json.dumps(result, ensure_ascii=False, indent=2))
    else:
        _m("render").show(command, result)


def main(argv=None):
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(
                encoding="utf-8", errors="replace"
            )  # Windows pipes default to a legacy code page
    a = build_parser().parse_args(argv)
    command = COMMANDS[a.command]
    if a.demo and a.command not in {"demo", "dashboard", "mcp"}:
        os.environ.update(_demo_env())
    try:
        result = command.run(a)
        _emit(a.command, result, a)
    except core.ConfigNotFoundError as e:
        print(f"No config yet: {e}", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        return 130
    except Exception as e:
        print(f"{type(e).__name__}: {e}", file=sys.stderr)
        return 1
    if command.strict and isinstance(result, dict) and result.get("status") in FAILED:
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

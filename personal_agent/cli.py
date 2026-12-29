import argparse
import json
import sys

from . import broker, core, decision, finance, knowledge, market, ops, quant, report
from .core import config


def _version():
    try:
        from importlib.metadata import version

        return version("ibkr-agent-harness")
    except Exception:
        return "unknown"


DESCRIPTION = """Local-first Interactive Brokers research harness: reconcile IBKR Flex statements,
run deterministic finance tools, keep stateful workflows with human approval, and
serve scoped MCP tools to AI agents. Read-only: this tool never places orders.

New here?  ibkr-agent demo --dashboard     (synthetic portfolio, no account needed)
Your data: ibkr-agent init  ->  edit config  ->  ibkr-agent import-flex statement.xml"""


def build_parser():
    p = argparse.ArgumentParser(
        prog="ibkr-agent", description=DESCRIPTION, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    p.add_argument("--version", action="version", version="%(prog)s " + _version())
    s = p.add_subparsers(dest="command", required=True, metavar="COMMAND")

    def cmd(name, text):
        return s.add_parser(name, help=text, description=text)

    # Getting started
    ini = cmd("init", "Create a starter config file (does not overwrite unless --force).")
    ini.add_argument("--path", default="", help="where to write it (default: the resolved config path)")
    ini.add_argument("--force", action="store_true", help="overwrite an existing file")
    dm = cmd("demo", "Build a synthetic two-account demo workspace (no account, keys or network).")
    dm.add_argument("--home", default="", help="demo workspace directory (default: ~/.ibkr-agent/demo)")
    dm.add_argument("--dashboard", action="store_true", help="open the Streamlit dashboard on the demo data")
    dsh = cmd("dashboard", "Launch the Streamlit dashboard.")
    dsh.add_argument("--demo", action="store_true", help="use (and refresh) the synthetic demo workspace")
    dsh.add_argument("--port", default="8501")
    cmd("paths", "Show which config file and data directory are in use.")
    cmd("check-config", "Validate that the config file is readable and count configured accounts.")
    # Ledger
    i = cmd("import-flex", "Import an IBKR Flex activity statement (XML).")
    i.add_argument("path")
    f = cmd("sync-flex", "Download and import Flex statements using the token/query in your environment.")
    f.add_argument("--start")
    f.add_argument("--end")
    cmd("portfolio", "Show the reconciled portfolio snapshot (NAV, positions, freshness).")
    cmd("performance", "Daily-approximation TWR and money-weighted XIRR with transfer matching.")
    acb_p = cmd("acb", "Canadian pooled adjusted cost base and realized gains (estimate).")
    acb_p.add_argument("--symbol", default="")
    acb_p.add_argument("--account", default="")
    cmd("import-bank", "Import a bank CSV export (date,amount,description,account,currency).").add_argument(
        "path"
    )
    # Analysis
    cmd("brief", "Daily brief: portfolio, risk and alerts in one JSON document.")
    cmd("report", "Write the daily report (JSON) into <data_dir>/reports.")
    cmd("policy", "Check the portfolio against your investment policy (IPS) limits.")
    cmd("factor-risk", "Covariance, MCTR, beta, diversification ratio and correlation clusters.")
    alc = cmd("allocate", "Propose how to deploy new cash within policy limits (no orders).")
    alc.add_argument("amount_base")
    alc.add_argument("--candidates", default="", help="comma-separated symbols")
    opt = cmd("options", "Black-Scholes pricing, Greeks, implied vol and payoff for one option strategy.")
    opt.add_argument("strategy", choices=["covered_call", "leaps_call", "long_call", "long_put"])
    opt.add_argument("spot")
    opt.add_argument("strike")
    opt.add_argument("days", type=int)
    opt.add_argument("--premium", default="", help="market premium per share; solves implied vol")
    opt.add_argument("--vol", default="0.35", help="annualized volatility when no premium is given")
    opt.add_argument("--rate", default="0.04", help="continuously compounded risk-free rate")
    opt.add_argument("--cost-basis", default="")
    bt = cmd("backtest", "Walk-forward replay of buy-and-hold, DCA and leveraged variants on cached bars.")
    bt.add_argument("--symbol", default="QQQ")
    bt.add_argument("--capital", default="10000")
    at = cmd("attribution", "Counterfactual attribution of recent trades.")
    at.add_argument("--days", type=int, default=90)
    at.add_argument("--account", default="")
    cmd("discover", "Rank opportunities from cached quality features.")
    cmd("habits", "Summarize trading habits from the trade ledger.")
    rv = cmd("review", "Improvement loop: habits, goals, mistakes and thesis drift.")
    rv.add_argument("--symbol", default="")
    # Research
    th = cmd("upsert-thesis", "Create or version a living investment thesis.")
    th.add_argument("symbol")
    th.add_argument("--pillars", required=True)
    th.add_argument("--kpis", default="")
    th.add_argument("--catalysts", default="")
    th.add_argument("--breakers", required=True)
    ex = cmd("expectation", "Record pre/post earnings expectations (append-only).")
    ex.add_argument("symbol")
    ex.add_argument("period")
    ex.add_argument(
        "--basis",
        default="management_guidance",
        choices=["management_guidance", "internal_model", "licensed_consensus"],
    )
    ex.add_argument("--exp-rev", default="")
    ex.add_argument("--exp-eps", default="")
    ex.add_argument("--act-rev", default="")
    ex.add_argument("--act-eps", default="")
    fd = cmd("filing-delta", "SEC 10-K/10-Q section diff and red-flag audit.")
    fd.add_argument("symbol")
    fd.add_argument("--sync", action="store_true", help="fetch filings from SEC EDGAR first")
    pit_p = cmd("pit-facts", "Point-in-time SEC financial facts as of a date.")
    pit_p.add_argument("symbol")
    pit_p.add_argument("--as-of", default="")
    ws = cmd("web-search", "Public web/news search (results are untrusted data).")
    ws.add_argument("query")
    ws.add_argument("--mode", default="auto", choices=["auto", "web", "news"])
    cmd("index", "Index the documents under knowledge_roots for local search.")
    # Memory & journal
    m = cmd("remember", "Save an operator-approved memory record.")
    m.add_argument("kind", choices=sorted(knowledge.MEMORY_KINDS))
    m.add_argument("content")
    m.add_argument("--source", required=True)
    m.add_argument("--symbol", default="")
    m.add_argument("--tags", default="")
    m.add_argument("--supersedes", type=int)
    l = cmd("lesson", "Record a mistake, lesson or goal.")
    l.add_argument("kind", choices=["mistake", "lesson", "goal"])
    l.add_argument("title")
    l.add_argument("detail")
    l.add_argument("--source", default="operator")
    l.add_argument("--symbol", default="")
    l.add_argument("--tags", default="")
    l.add_argument("--rule", default="")
    l.add_argument("--supersedes", type=int)
    rm = cmd("resolve-memory", "Mark a memory record resolved.")
    rm.add_argument("id", type=int)
    rm.add_argument("--note", default="")
    rm.add_argument("--source", default="operator")
    cmd("forget", "Delete every memory record from one source.").add_argument("source")
    j = cmd("journal", "Add a decision-journal entry.")
    j.add_argument("instrument")
    j.add_argument("thesis")
    j.add_argument("--source", required=True)
    j.add_argument("--alternatives", default="")
    j.add_argument("--risk", default="")
    j.add_argument("--outcome", default="")
    j.add_argument("--confidence", default="")
    j.add_argument("--outcome-hit", default="")
    # Workflows & approvals
    cmd("workflows", "List available stateful workflows.")
    rw = cmd("run-workflow", "Start a workflow run (checkpointed in SQLite).")
    rw.add_argument("workflow_id", choices=sorted(ops.WORKFLOW_SPECS))
    rw.add_argument("--params", default="{}", help="JSON object of workflow parameters")
    cmd("resume-workflow", "Resume an interrupted workflow run.").add_argument("run_id")
    ap = cmd("approvals", "List workflow runs by status.")
    ap.add_argument("--status", default="awaiting_approval")
    aw = cmd("approve", "Approve a run that is awaiting human approval.")
    aw.add_argument("run_id")
    aw.add_argument("--note", default="")
    rjw = cmd("reject", "Reject a run that is awaiting human approval.")
    rjw.add_argument("run_id")
    rjw.add_argument("--reason", default="rejected_by_operator")
    # Market data & broker (read-only)
    cmd("market-sync", "Refresh quotes, bars, macro, FX and filings from configured providers.")
    cmd("market-stream", "Stream live quotes (requires Alpaca keys).")
    cmd("broker-status", "Show the latest read-only broker capture.")
    cmd("broker-live-sync", "Capture a read-only snapshot from TWS / IB Gateway.")
    cmd("broker-reconcile", "Reconcile the live broker capture against Flex.")
    # Operations
    cmd("health", "Report which local services and data providers are configured (no secrets shown).")
    cmd("alerts", "List monitoring alerts.")
    cmd("run-monitoring", "Run the daily monitoring job.")
    cmd("shadow-check", "Readiness check for shadow-mode operation.")
    bk = cmd("backup", "Online, integrity-checked SQLite backup.")
    bk.add_argument("--dest", default="")
    cmd("telemetry", "Tool-call telemetry summary.")
    cmd("eval", "Run the deterministic evaluation benchmark.")
    return p


def _launch_dashboard(port="8501", env=None):
    import os
    import subprocess
    from pathlib import Path

    app = Path(__file__).resolve().parent / "dashboard.py"
    cmdline = [
        sys.executable,
        "-m",
        "streamlit",
        "run",
        str(app),
        "--server.address",
        "127.0.0.1",
        "--server.port",
        str(port),
        "--browser.gatherUsageStats",
        "false",
    ]
    print("Starting dashboard: " + " ".join(cmdline), file=sys.stderr)
    return subprocess.call(cmdline, env=dict(os.environ, **(env or {})))


def _seed_demo(home=""):
    from . import demo

    target = home or str(core.user_data_dir() / "demo")
    return demo.seed_demo_home(target)


def main(argv=None):
    p = build_parser()
    a = p.parse_args(argv)
    try:
        if a.command == "init":
            path = core.write_default_config(a.path or None, force=a.force)
            result = {
                "status": "created",
                "config": str(path),
                "data_dir": str(core.home()),
                "next_steps": [
                    'Map each IBKR account ID to an alias under finance.accounts (e.g. {"U1234567": "taxable"}).',
                    "Set finance.base_currency to your IBKR reporting currency.",
                    "Import a statement: ibkr-agent import-flex /path/to/flex.xml  (or set IBKR_FLEX_TOKEN and IBKR_FLEX_QUERY_ID and run ibkr-agent sync-flex).",
                ],
            }
            if a.path and core.config_path() != path:
                result["note"] = "Set PERSONAL_AGENT_CONFIG=" + str(path) + " so ibkr-agent uses this file."
        elif a.command == "demo":
            result = _seed_demo(a.home)
            result["try_next"] = [
                'PERSONAL_AGENT_HOME="'
                + result["home"]
                + '" PERSONAL_AGENT_CONFIG="'
                + result["config"]
                + '" ibkr-agent performance',
                "ibkr-agent dashboard --demo",
            ]
            if a.dashboard:
                print(json.dumps(result, ensure_ascii=False, indent=2))
                return _launch_dashboard(
                    env={"PERSONAL_AGENT_HOME": result["home"], "PERSONAL_AGENT_CONFIG": result["config"]}
                )
        elif a.command == "dashboard":
            if a.demo:
                seeded = _seed_demo()
                return _launch_dashboard(
                    a.port,
                    env={"PERSONAL_AGENT_HOME": seeded["home"], "PERSONAL_AGENT_CONFIG": seeded["config"]},
                )
            return _launch_dashboard(a.port)
        elif a.command == "paths":
            result = {
                "config": str(core.config_path()),
                "config_exists": core.config_path().exists(),
                "data_dir": str(core.home()),
                "source_checkout": core.is_source_checkout(),
                "overrides": ["PERSONAL_AGENT_CONFIG", "PERSONAL_AGENT_HOME", "IBKR_AGENT_DIR"],
            }
        elif a.command == "index":
            result = knowledge.index()
        elif a.command == "portfolio":
            result = finance.portfolio()
        elif a.command == "import-flex":
            result = finance.import_xml(a.path)
        elif a.command == "sync-flex":
            result = finance.sync(a.start, a.end)
        elif a.command == "remember":
            result = {"id": knowledge.save(a.kind, a.content, a.source, a.supersedes, a.symbol, a.tags)}
        elif a.command == "lesson":
            result = {
                "id": knowledge.save_lesson(
                    a.kind, a.title, a.detail, a.source, a.symbol, a.tags, a.rule, a.supersedes
                )
            }
        elif a.command == "resolve-memory":
            result = knowledge.resolve_memory(a.id, a.note, a.source)
        elif a.command == "forget":
            result = knowledge.forget_source(a.source)
        elif a.command == "performance":
            result = finance.performance()
        elif a.command == "brief":
            result = report.daily_brief()
        elif a.command == "habits":
            result = decision.trading_habits()
        elif a.command == "factor-risk":
            result = decision.portfolio_factor_risk()
        elif a.command == "policy":
            result = quant.policy_compliance()
        elif a.command == "allocate":
            cands = (
                [x.strip() for x in a.candidates.split(",") if x.strip()] if a.candidates.strip() else None
            )
            result = quant.allocate_incremental_capital(a.amount_base, cands)
        elif a.command == "options":
            result = quant.analyze_option_strategy(
                a.strategy, a.spot, a.strike, a.days, a.premium, a.vol, a.rate, a.cost_basis
            )
        elif a.command == "backtest":
            result = quant.backtest_strategies(a.symbol, a.capital)
        elif a.command == "upsert-thesis":
            result = quant.upsert_living_thesis(a.symbol, a.pillars, a.kpis, a.catalysts, a.breakers)
        elif a.command == "expectation":
            result = quant.record_earnings_expectation(
                a.symbol,
                a.period,
                a.basis,
                a.exp_rev or None,
                a.exp_eps or None,
                act_revenue=a.act_rev or None,
                act_eps=a.act_eps or None,
            )
        elif a.command == "attribution":
            result = decision.counterfactual_attribution(a.days, a.account or None)
        elif a.command == "filing-delta":
            if a.sync:
                market.sync_filings(a.symbol)
                market.sync_filing_sections(a.symbol)
            result = decision.filing_red_flag_audit(a.symbol, include_private=True)
        elif a.command == "health":
            result = market.system_health()
        elif a.command == "broker-status":
            result = broker.latest_broker_snapshot()
        elif a.command == "broker-live-sync":
            result = broker.sync_broker_live()
        elif a.command == "broker-reconcile":
            result = broker.reconcile_live_to_flex()
        elif a.command == "discover":
            result = decision.discover_opportunities()
        elif a.command == "acb":
            result = decision.compute_canadian_acb(a.symbol or None, a.account or None)
        elif a.command == "pit-facts":
            result = market.get_facts_pit(a.symbol, as_of=a.as_of)
        elif a.command == "alerts":
            result = ops.list_alerts()
        elif a.command == "run-monitoring":
            result = ops.run_daily_monitoring()
        elif a.command == "shadow-check":
            result = ops.shadow_mode_check()
        elif a.command == "backup":
            result = core.backup_databases(a.dest or None)
        elif a.command == "telemetry":
            result = ops.telemetry_summary()
        elif a.command == "eval":
            result = ops.run_eval_benchmark()
        elif a.command == "workflows":
            result = ops.list_workflows()
        elif a.command == "run-workflow":
            result = ops.run_workflow(a.workflow_id, a.params)
        elif a.command == "resume-workflow":
            result = ops.resume_workflow(a.run_id)
        elif a.command == "approvals":
            result = ops.list_workflow_runs(a.status or None)
        elif a.command == "approve":
            result = ops.approve_workflow(a.run_id, a.note)
        elif a.command == "reject":
            result = ops.reject_workflow(a.run_id, a.reason)
        elif a.command == "web-search":
            result = market.search_public_web(a.query, a.mode)
        elif a.command == "review":
            result = decision.improvement_loop(a.symbol or None)
        elif a.command == "report":
            result = report.write_report()
        elif a.command == "market-sync":
            raw = market.sync_all()
            result = {
                "quotes": raw["quotes"],
                "symbols": len(raw["bars"]),
                "macro": raw["macro"].get("status"),
                "fx": raw["fx"].get("status"),
                "filings": len(raw["filings"]),
                "orders": "disabled",
            }
        elif a.command == "market-stream":
            result = market.stream()
        elif a.command == "journal":
            result = {
                "id": knowledge.save_journal(
                    a.instrument,
                    a.thesis,
                    a.source,
                    a.alternatives,
                    a.risk,
                    a.outcome,
                    a.confidence,
                    a.outcome_hit,
                )
            }
        elif a.command == "import-bank":
            result = finance.import_bank(a.path)
        elif a.command == "check-config":
            cfg = config()
            result = {
                "status": "readable",
                "config": str(core.config_path()),
                "data_dir": str(core.home()),
                "configured_accounts": len(cfg["finance"]["accounts"]),
                "knowledge_roots": len(cfg["knowledge_roots"]),
                "memory": "explicit_cli",
            }
        print(json.dumps(result, ensure_ascii=False, indent=2))
        if (
            a.command in {"shadow-check", "broker-live-sync", "broker-reconcile", "run-monitoring"}
            and isinstance(result, dict)
            and result.get("status")
            in {
                "blocked",
                "unavailable",
                "error",
                "date_mismatch",
                "unmatched_transfers",
                "missing_fx_rate",
                "blocked_policy_violation",
                "blocked_stale_ledger",
            }
        ):
            return 2
    except core.ConfigNotFoundError as e:
        print(f"Config not found: {e}", file=sys.stderr)
        return 1
    except Exception as e:
        print(f"{type(e).__name__}: {e}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

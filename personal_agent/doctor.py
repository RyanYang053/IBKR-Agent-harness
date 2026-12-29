"""``ibkr-agent doctor``: is this set up, and if not, what is the next step?"""

import json
import platform
import sys

from . import clients, core, finance, market, quant


def _check(name, status, detail, fix=""):
    return {"check": name, "status": status, "detail": detail, **({"fix": fix} if fix else {})}


def _ledger():
    snap = finance.portfolio()
    status = snap.get("status")
    if status in {"not_configured", "missing_accounts"}:
        missing = ", ".join(snap.get("missing", [])) or "no accounts in the config"
        yield _check("Statement", "error", missing, "ibkr-agent import-flex flex.xml")
        return
    if status == "date_mismatch":
        dates = ", ".join(f"{a}: {d}" for a, d in sorted(snap["dates"].items()))
        yield _check(
            "Statement",
            "error",
            f"accounts end on different days ({dates})",
            "Import the same period for every account.",
        )
        return
    held = f"{snap['position_count']} positions, {snap['currency']}, as of {snap['as_of']}"
    if not snap["positions_complete"]:
        yield _check(
            "Statement",
            "error",
            "no Open Positions section",
            "Add it to the Flex Query (docs/FLEX_SETUP.md).",
        )
    elif snap["stale"]:
        yield _check(
            "Statement", "warn", held + " (stale)", "Import a newer statement or run ibkr-agent sync-flex."
        )
    else:
        yield _check("Statement", "ok", held)
    if old := finance.outdated_imports():
        yield _check("Stored statements", "warn", f"{old} read by an older version", "ibkr-agent rebuild")
    perf = finance.performance()
    if perf.get("twr") is None:
        yield _check("Returns", "warn", (perf.get("limitations") or ["unavailable"])[-1])
    elif perf["flow_check"] != "ok":
        yield _check(
            "Returns",
            "warn",
            "deposits in the records do not match IBKR's own totals",
            "Add Cash Transactions and Transfers to the Flex Query.",
        )
    else:
        yield _check("Returns", "ok", f"{len(perf['intervals'])} days, deposits reconciled")


def _providers():
    ready = market.system_health()["data_providers"]
    yield (
        _check("Flex download", "ok", "token and query ID are set")
        if ready["ibkr_flex_ledger"]
        else _check(
            "Flex download", "off", "manual import only", "Set IBKR_FLEX_TOKEN and IBKR_FLEX_QUERY_ID."
        )
    )
    with core.db("market") as c:
        market.schema(c)
        symbols, last = c.execute("SELECT count(DISTINCT symbol), max(ts) FROM bars").fetchone()
    yield (
        _check("Price history", "ok", f"{symbols} symbols up to {last}")
        if symbols
        else _check(
            "Price history", "warn", "none cached, so risk tools have no data", "ibkr-agent market-sync"
        )
    )
    for key, label, fix in (
        ("alpaca_live_iex", "Live quotes (Alpaca)", "ALPACA_API_KEY and ALPACA_API_SECRET"),
        ("finnhub_news_earnings", "News and earnings (Finnhub)", "FINNHUB_API_KEY"),
        ("fred_macro_rates", "Interest rates (FRED)", "FRED_API_KEY"),
        (
            "sec_edgar_xbrl",
            "SEC filings",
            'market.edgar_contact in the config, for example "Jane jane@mail.com"',
        ),
    ):
        yield _check(label, "ok", "ready") if ready[key] else _check(label, "off", "optional", f"Set {fix}.")


def _mcp_clients():
    connected = []
    for name, locate in clients.CONFIG_FILES.items():
        try:
            servers = json.loads(locate().read_text(encoding="utf-8")).get("mcpServers", {})
        except (OSError, ValueError, AttributeError):
            continue
        if any("personal_agent" in str(s) or "ibkr-agent" in str(s) for s in servers.values()):
            connected.append(name)
    return (
        _check("AI client", "ok", ", ".join(connected))
        if connected
        else _check("AI client", "off", "not connected", "ibkr-agent mcp install claude-desktop")
    )


def run():
    checks = [
        _check(
            "Python",
            "ok" if sys.version_info >= (3, 11) else "error",
            f"{platform.python_version()} on {platform.system()}",
        )
    ]
    path = core.config_path()
    try:
        cfg = core.config()
    except core.ConfigNotFoundError:
        checks.append(_check("Config", "error", f"none at {path}", "ibkr-agent init --statement flex.xml"))
    except ValueError as exc:
        checks.append(_check("Config", "error", f"{path} is not valid JSON: {exc}", "Fix the file."))
    else:
        accounts = (cfg.get("finance") or {}).get("accounts") or {}
        checks.append(
            _check("Config", "ok", f"{path}, {len(accounts)} accounts")
            if accounts
            else _check(
                "Config", "error", f"{path} maps no accounts", "ibkr-agent init --force --statement flex.xml"
            )
        )
        if accounts:
            checks += _ledger()
        own = next((p for p in quant._policy_candidates() if p.exists() and "example" not in p.name), None)
        checks.append(
            _check("Policy", "ok", str(own))
            if own
            else _check(
                "Policy",
                "off",
                "using the example limits",
                "ibkr-agent init --force --statement flex.xml writes one you can edit.",
            )
        )
        checks += _providers()
    checks.append(_mcp_clients())
    worst = "error" if any(c["status"] == "error" for c in checks) else "ok"
    fixes = [c["fix"] for c in checks if c["status"] in {"error", "warn"} and c.get("fix")]
    return {
        "status": "needs_setup" if worst == "error" else "ok",
        "data_dir": str(core.home()),
        "checks": checks,
        "next_steps": fixes[:3],
    }

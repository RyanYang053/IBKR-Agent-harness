"""What a new user meets: setup from a statement, doctor, client install, readable output, small toolset."""

import asyncio
import importlib.util
import io
import json
from pathlib import Path

import pytest
from rich.console import Console

from personal_agent import cli, clients, core, demo, render, server

ROOT = Path(__file__).resolve().parents[2]


@pytest.fixture(scope="module")
def demo_env(tmp_path_factory):
    import os

    before = dict(os.environ)
    out = demo.seed_demo_home(tmp_path_factory.mktemp("demo") / "home")
    os.environ.clear()
    os.environ.update(before)
    return {"PERSONAL_AGENT_HOME": out["home"], "PERSONAL_AGENT_CONFIG": out["config"]}


@pytest.fixture
def on_demo(demo_env, monkeypatch):
    for k, v in demo_env.items():
        monkeypatch.setenv(k, v)


def call(*argv):
    a = cli.build_parser().parse_args(argv)
    return a.command, cli.COMMANDS[a.command].run(a)


def drawn(command, result):
    console = Console(file=io.StringIO(), width=130, highlight=False)
    render.show(command, result, console)
    return console.file.getvalue()


# --- init ----------------------------------------------------------------------------------------


def write_statement(path, *accounts):
    body = "".join(
        f'<FlexStatement accountId="{acct}" fromDate="20260105" toDate="20260105">'
        f'<AccountInformation accountId="{acct}" accountType="{kind}" name="Jane Doe"/>'
        f'<EquitySummaryByReportDateInBase currency="{cur}" reportDate="20260105" total="100" cash="100"/>'
        "<OpenPositions/></FlexStatement>"
        for acct, kind, cur in accounts
    )
    path.write_text(f"<FlexQueryResponse><FlexStatements>{body}</FlexStatements></FlexQueryResponse>")
    return str(path)


def test_init_reads_accounts_from_the_statement_and_imports_it(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("PERSONAL_AGENT_CONFIG", str(tmp_path / "new" / "personal.json"))
    xml = write_statement(
        tmp_path / "s.xml", ("U1", "Individual", "CAD"), ("U2", "TFSA", "CAD"), ("U3", "Individual", "CAD")
    )
    assert cli.main(["init", "--statement", xml]) == 0
    cfg = core.config()["finance"]
    assert cfg["accounts"] == {"U1": "taxable", "U2": "tfsa", "U3": "taxable2"}
    assert cfg["base_currency"] == "CAD"
    assert "Jane" not in core.config_path().read_text()
    capsys.readouterr()
    assert cli.main(["portfolio"]) == 0
    assert json.loads(capsys.readouterr().out)["nav"] == "300"


def test_init_refuses_accounts_in_different_base_currencies(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("PERSONAL_AGENT_CONFIG", str(tmp_path / "new.json"))
    xml = write_statement(tmp_path / "s.xml", ("U1", "", "CAD"), ("U2", "", "USD"))
    assert cli.main(["init", "--statement", xml]) == 1
    assert "base currency" in capsys.readouterr().err and not (tmp_path / "new.json").exists()


# --- doctor --------------------------------------------------------------------------------------


def test_doctor_without_config_names_the_next_step(tmp_path, monkeypatch):
    monkeypatch.setenv("PERSONAL_AGENT_CONFIG", str(tmp_path / "missing.json"))
    _, out = call("doctor")
    assert out["status"] == "needs_setup" and "ibkr-agent init" in out["next_steps"][0]


def test_doctor_on_a_working_setup(on_demo):
    _, out = call("doctor")
    found = {c["check"]: c["status"] for c in out["checks"]}
    assert out["status"] == "ok"
    assert (found["Statement"], found["Returns"], found["Price history"]) == ("ok", "ok", "ok")


# --- mcp install ---------------------------------------------------------------------------------


@pytest.fixture
def desktop_config(tmp_path, monkeypatch):
    path = tmp_path / "Claude" / "claude_desktop_config.json"
    monkeypatch.setitem(clients.CONFIG_FILES, "claude-desktop", lambda: path)
    return path


def test_install_keeps_other_servers_and_backs_up(desktop_config):
    desktop_config.parent.mkdir()
    original = {"theme": "dark", "mcpServers": {"files": {"command": "x"}}}
    desktop_config.write_text(json.dumps(original))
    _, out = call("mcp", "install", "claude-desktop")
    now = json.loads(desktop_config.read_text())
    assert now["theme"] == "dark" and now["mcpServers"]["files"] == {"command": "x"}
    entry = now["mcpServers"]["ibkr"]
    assert Path(entry["command"]).is_absolute() and entry["args"][-4:] == [
        "mcp",
        "serve",
        "--domain",
        "investment",
    ]
    assert json.loads(Path(out["backup"]).read_text()) == original


def test_install_into_a_new_file_and_dry_run(desktop_config):
    call("mcp", "install", "claude-desktop", "--dry-run", "--public-only")
    assert not desktop_config.exists()
    call("mcp", "install", "claude-desktop", "--public-only")
    assert "--public-only" in json.loads(desktop_config.read_text())["mcpServers"]["ibkr-public"]["args"]


@pytest.mark.parametrize("broken", ["{not json", '{"mcpServers": []}', "[]"])
def test_install_never_touches_a_config_it_cannot_read(desktop_config, broken):
    desktop_config.parent.mkdir()
    desktop_config.write_text(broken)
    with pytest.raises(ValueError, match="nothing was changed"):
        call("mcp", "install", "claude-desktop")
    assert desktop_config.read_text() == broken


def test_claude_code_command(monkeypatch):
    _, out = call("mcp", "install", "claude-code", "--dry-run")
    assert out["command"][:4] == ["claude", "mcp", "add", "ibkr"] and "--" in out["command"]


# --- server --------------------------------------------------------------------------------------


def names(**kw):
    return {t.name: t for t in asyncio.run(server.make_server("investment", **kw).list_tools())}


def test_core_toolset_is_small_and_every_tool_is_annotated():
    small, full = names(toolset="core"), names()
    assert len(small) == 20 and set(small) < set(full)
    hints = {n: t.annotations.model_dump(by_alias=True)["readOnlyHint"] for n, t in full.items()}
    assert [n for n, read_only in hints.items() if not read_only] == ["run_investment_workflow"]


def test_public_server_has_no_private_tool_or_prompt():
    public = server.make_server("investment", public_only=True)
    private = {t.fn.__name__ for t in server._TOOLS if t.private}
    assert not private & {t.name for t in asyncio.run(public.list_tools())}
    assert asyncio.run(public.list_prompts()) == []


def test_performance_tool_does_not_flood_the_context(on_demo):
    out = server.get_performance()
    assert len(json.dumps(out)) < 3000 and out["days"] == 249
    chained = 1.0
    for m in out["monthly_returns"]:
        chained *= 1 + float(m["return"])
    assert chained - 1 == pytest.approx(float(out["twr"]), abs=1e-4)


# --- output --------------------------------------------------------------------------------------

READABLE = [
    ("portfolio", "NVDA"),
    ("performance", "Time-weighted return"),
    ("acb", "Tax year"),
    ("policy", "over the limit"),
    ("factor-risk", "Share of risk"),
    ("options covered_call 100 105 30", "Delta"),
    ("backtest", "Buy and hold"),
    ("attribution", "versus not trading"),
    ("brief", "Top holdings"),
    ("doctor", "Statement"),
    ("approvals", "BUY MSFT"),
    ("workflows", "morning_portfolio_review"),
    ("mcp config", "mcpServers"),
    ("habits", "Sizing and concentration"),
    ("review", "Past mistakes"),
    ("discover", "Status"),
    ("alerts", "Nothing to show"),
    ("allocate 5000", "Candidates"),
    ("health", "Data providers"),
]


@pytest.mark.parametrize(("line", "expected"), READABLE, ids=[x[0].split()[0] for x in READABLE])
def test_terminal_output(on_demo, line, expected):
    text = drawn(*call(*line.split()))
    assert expected in text
    assert "{'" not in text, "a raw dictionary reached the screen"


def test_views_cope_with_an_empty_ledger():
    for name in ("portfolio", "performance", "acb", "policy", "factor-risk", "attribution", "brief"):
        assert drawn(*call(name)).strip()


def test_json_flag_works_before_and_after_the_command(on_demo, monkeypatch, capsys):
    monkeypatch.setattr("sys.stdout.isatty", lambda: True, raising=False)
    for argv in (["--json", "policy"], ["policy", "--json"]):
        assert cli.main(argv) == 0
        assert json.loads(capsys.readouterr().out)["status"]


def test_generated_docs_are_current():
    spec = importlib.util.spec_from_file_location("gen_docs", ROOT / "scripts" / "gen_docs.py")
    gen = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(gen)
    for name, build in gen.PAGES.items():
        assert (ROOT / "docs" / name).read_text(encoding="utf-8") == build(), (
            f"run: python scripts/gen_docs.py ({name})"
        )

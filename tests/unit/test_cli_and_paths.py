"""First-run experience: config resolution, `init`, `paths`, helpful errors."""

import json
from pathlib import Path

import pytest

from personal_agent import cli, core


def run(capsys, *argv):
    code = cli.main(list(argv))
    out = capsys.readouterr()
    return code, out.out, out.err


def test_example_config_matches_init_template():
    example = json.loads((core.ROOT / "config" / "personal.example.json").read_text(encoding="utf-8"))
    assert example == core.DEFAULT_CONFIG


def test_example_policy_matches_the_built_in_one():
    from personal_agent import quant

    example = core.ROOT / "config" / "investment_policy.example.json"
    assert json.loads(example.read_text(encoding="utf-8")) == quant.DEFAULT_POLICY


def test_init_writes_an_editable_policy_and_keeps_an_existing_one(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("PERSONAL_AGENT_CONFIG", str(tmp_path / "personal.json"))
    policy = tmp_path / "investment_policy.json"
    assert run(capsys, "init")[0] == 0
    assert json.loads(policy.read_text(encoding="utf-8"))["max_single_stock_weight"] == 0.15
    policy.write_text('{"max_single_stock_weight": 0.05}', encoding="utf-8")
    assert run(capsys, "init", "--force")[0] == 0
    assert "0.05" in policy.read_text(encoding="utf-8")


def test_missing_config_gives_actionable_error(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("PERSONAL_AGENT_CONFIG", str(tmp_path / "nope.json"))
    with pytest.raises(core.ConfigNotFoundError, match="ibkr-agent init"):
        core.config()
    code, _, err = run(capsys, "portfolio")
    assert code == 1
    assert "ibkr-agent init" in err and "Traceback" not in err


def test_init_creates_config_and_refuses_overwrite(tmp_path, monkeypatch, capsys):
    target = tmp_path / "fresh" / "personal.json"
    monkeypatch.setenv("PERSONAL_AGENT_CONFIG", str(target))
    code, out, _ = run(capsys, "init")
    assert code == 0 and json.loads(out)["config"] == str(target.resolve())
    assert json.loads(target.read_text(encoding="utf-8")) == core.DEFAULT_CONFIG
    code, _, err = run(capsys, "init")
    assert code == 1 and "--force" in err
    assert run(capsys, "init", "--force")[0] == 0
    code, out, _ = run(capsys, "check-config")
    assert code == 0 and json.loads(out)["configured_accounts"] == 0


def test_paths_reports_overrides(capsys):
    code, out, _ = run(capsys, "paths")
    data = json.loads(out)
    assert code == 0 and data["config_exists"] is True
    assert "PERSONAL_AGENT_HOME" in data["overrides"]


def test_installed_wheel_defaults_to_user_dir(tmp_path, monkeypatch):
    monkeypatch.delenv("PERSONAL_AGENT_HOME")
    monkeypatch.delenv("PERSONAL_AGENT_CONFIG")
    monkeypatch.setenv("IBKR_AGENT_DIR", str(tmp_path / "userdir"))
    monkeypatch.setattr(core, "is_source_checkout", lambda: False)
    assert core.home() == (tmp_path / "userdir" / "local").resolve()
    assert core.config_path() == (tmp_path / "userdir" / "personal.json").resolve()


def test_source_checkout_defaults_are_unchanged(monkeypatch):
    monkeypatch.delenv("PERSONAL_AGENT_HOME")
    monkeypatch.delenv("PERSONAL_AGENT_CONFIG")
    monkeypatch.setattr(core, "is_source_checkout", lambda: True)
    assert core.home() == (core.ROOT / "local").resolve()
    assert core.config_path() == (core.ROOT / "config" / "personal.json").resolve()


def test_policy_beside_config_takes_precedence(tmp_path, monkeypatch):
    from personal_agent import quant

    cfg_dir = Path(core.config_path()).parent
    (cfg_dir / "investment_policy.json").write_text(
        json.dumps({"max_single_stock_weight": 0.07}), encoding="utf-8"
    )
    assert quant.load_policy()["max_single_stock_weight"] == 0.07
    explicit = tmp_path / "explicit_policy.json"
    explicit.write_text(json.dumps({"max_single_stock_weight": 0.09}), encoding="utf-8")
    monkeypatch.setenv("PERSONAL_AGENT_POLICY", str(explicit))
    assert quant.load_policy()["max_single_stock_weight"] == 0.09


def test_version_and_help(capsys):
    with pytest.raises(SystemExit) as exc:
        cli.main(["--version"])
    assert exc.value.code == 0 and capsys.readouterr().out.startswith("ibkr-agent ")
    with pytest.raises(SystemExit):
        cli.main(["--help"])
    help_text = capsys.readouterr().out
    assert "never places orders" in help_text and "demo" in help_text


def test_options_command_accepts_rate(capsys):
    code, out, _ = run(capsys, "options", "long_call", "42", "40", "183", "--vol", "0.2", "--rate", "0.1")
    assert code == 0
    assert json.loads(out)["greeks"]["theoretical_price"] == pytest.approx(4.76, abs=0.01)


def test_packaged_sample_matches_test_fixture():
    packaged = Path(core.__file__).with_name("samples") / "two_accounts.xml"
    assert packaged.read_bytes() == (core.ROOT / "tests" / "fixtures" / "two_accounts.xml").read_bytes()


def test_cli_reference_lists_every_command():
    import argparse
    from pathlib import Path

    from personal_agent.cli import build_parser

    sub = next(a for a in build_parser()._actions if isinstance(a, argparse._SubParsersAction))
    doc = (Path(__file__).resolve().parents[2] / "docs" / "CLI.md").read_text(encoding="utf-8")
    missing = [name for name in sub.choices if f"`{name}`" not in doc]
    assert not missing, f"docs/CLI.md is missing: {missing}"


def test_dashboard_launch_binds_localhost_only(monkeypatch):
    import subprocess

    from personal_agent import cli

    seen = {}
    monkeypatch.setattr(subprocess, "call", lambda cmd, env=None: seen.setdefault("cmd", cmd) and 0)
    cli._launch_dashboard(port="8600")
    cmd = seen["cmd"]
    assert cmd[cmd.index("--server.address") + 1] == "127.0.0.1"
    assert cmd[cmd.index("--server.port") + 1] == "8600"

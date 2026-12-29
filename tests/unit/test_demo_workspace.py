"""The synthetic demo must be internally consistent and safe to run anywhere."""

import json
from datetime import date
from decimal import Decimal
from pathlib import Path
from xml.etree import ElementTree as ET

import pytest

from personal_agent import demo

END = date(2025, 6, 30)


@pytest.fixture
def seeded(tmp_path):
    return demo.seed_demo_home(tmp_path / "demo", end=END)


def test_demo_is_deterministic():
    assert demo.build_statement(demo.synthetic_prices(end=END)) == demo.build_statement(
        demo.synthetic_prices(end=END)
    )


def test_statement_nav_equals_cash_plus_positions(seeded):
    root = ET.parse(seeded["statement"]).getroot()
    for stmt in root.iter("FlexStatement"):
        last = stmt.get("toDate")
        nav = next(n for n in stmt.iter("EquitySummaryByReportDateInBase") if n.get("reportDate") == last)
        positions = sum(
            Decimal(p.get("positionValue")) * Decimal(p.get("fxRateToBase") or "1")
            for p in stmt.iter("OpenPosition")
        )
        assert abs(Decimal(nav.get("total")) - positions) <= Decimal("0.05")
        assert Decimal(nav.get("cash")) >= 0


def test_demo_portfolio_and_analytics(seeded):
    from personal_agent import decision, finance, quant

    assert seeded["import_status"] == "imported" and seeded["as_of"] == "2025-06-30"
    snap = finance.portfolio()
    assert snap["positions_complete"] and Decimal(snap["nav"]) > 0
    perf = finance.performance()
    assert (
        perf["status"] in {"ok", "partial_or_stale"} and perf["twr"] is not None and perf["xirr"] is not None
    )
    assert Decimal(perf["contributions"]) == Decimal("247000")  # two opening deposits + one TFSA contribution
    assert decision.risk()["sharpe"] is not None
    assert decision.portfolio_factor_risk()["status"] == "ok"
    assert quant.policy_compliance()["status"]


def test_demo_acb_realized_gain_matches_hand_calculation(seeded):
    from personal_agent import decision

    root = ET.parse(seeded["statement"]).getroot()
    trades = [t for t in root.iter("Trade") if t.get("symbol") == "NVDA"]
    buy, sell = trades[0], trades[1]
    fx, fee = Decimal("1.35"), Decimal("1.00") * Decimal("1.35")
    acb_total = Decimal(buy.get("quantity")) * Decimal(buy.get("tradePrice")) * fx + fee
    sold = abs(Decimal(sell.get("quantity")))
    proceeds = sold * Decimal(sell.get("tradePrice")) * fx - fee
    expected = proceeds - acb_total * sold / Decimal(buy.get("quantity"))
    realized = decision.compute_canadian_acb("NVDA")["realized_dispositions"][0]
    assert Decimal(realized["realized_gain_base"]) == expected.quantize(Decimal("0.01"))


def test_reseed_and_refuse_foreign_directory(tmp_path, seeded):
    again = demo.seed_demo_home(seeded["home"], end=END)
    assert again["import_status"] == "imported"
    foreign = tmp_path / "foreign"
    foreign.mkdir()
    (foreign / "notes.txt").write_text("mine", encoding="utf-8")
    with pytest.raises(FileExistsError):
        demo.seed_demo_home(foreign)
    real = tmp_path / "real"
    real.mkdir()
    (real / "config.json").write_text(json.dumps({"finance": {}}), encoding="utf-8")
    with pytest.raises(FileExistsError):
        demo.seed_demo_home(real)
    assert (foreign / "notes.txt").read_text(encoding="utf-8") == "mine"


def test_demo_cli(tmp_path, capsys):
    from personal_agent import cli

    assert cli.main(["demo", "--home", str(tmp_path / "cli-demo")]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["status"] == "ok" and Path(out["config"]).is_file()


PAGES = ("Overview", "Risk", "Tax", "Trades", "Research", "Decisions")


@pytest.mark.parametrize("page", PAGES)
@pytest.mark.parametrize("account", ["All accounts", "tfsa"])
def test_every_dashboard_page_renders(seeded, page, account):
    pytest.importorskip("streamlit")
    from streamlit.testing.v1 import AppTest

    app = Path(demo.__file__).with_name("dashboard.py")
    at = AppTest.from_file(str(app), default_timeout=60).run()
    at.sidebar.selectbox[0].set_value(account)
    at.sidebar.radio[0].set_value(page).run()
    assert not at.exception, [e.value for e in at.exception]
    assert not at.error, [e.value for e in at.error]
    assert at.title[0].value == page
    assert any("Demo mode" in i.value for i in at.info)
    assert not at.json, "raw JSON on screen"


def test_dashboard_approval_logs_the_decision(seeded):
    pytest.importorskip("streamlit")
    from streamlit.testing.v1 import AppTest

    from personal_agent import knowledge

    app = Path(demo.__file__).with_name("dashboard.py")
    at = AppTest.from_file(str(app), default_timeout=60).run()
    at.sidebar.radio[0].set_value("Decisions").run()
    before = len(knowledge.list_memory("decision"))
    next(b for b in at.button if b.label == "Reject").click().run()
    assert not at.exception and "Nothing to approve." in [i.value for i in at.info]
    assert len(knowledge.list_memory("decision")) == before


def test_dashboard_without_config_shows_guidance(tmp_path, monkeypatch):
    pytest.importorskip("streamlit")
    from streamlit.testing.v1 import AppTest

    monkeypatch.setenv("PERSONAL_AGENT_CONFIG", str(tmp_path / "missing.json"))
    app = Path(demo.__file__).with_name("dashboard.py")
    at = AppTest.from_file(str(app), default_timeout=120).run()
    assert not at.exception
    assert any("ibkr-agent init" in i.value for i in at.info)

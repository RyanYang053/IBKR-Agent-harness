"""The tearsheet is meant to be shared, so what it leaves out matters as much as what it shows."""

import base64
import hashlib
import re

import pytest

from personal_agent import cli, demo, finance, tearsheet


@pytest.fixture
def data(tmp_path):
    demo.seed_demo_home(tmp_path / "demo")
    return tearsheet.collect()


def test_hidden_amounts_are_not_in_the_file(data):
    page = tearsheet.render(data, hide_amounts=True)
    shown = tearsheet.render(data)
    money = [data["nav"], data["cash"], data["contributions"]]
    money += [h["value"] for h in data["holdings"]] + [h["gain"] for h in data["holdings"]]
    money = [abs(v) for v in money if abs(v) >= 1000]
    assert f"{data['nav']:,.0f}" in shown
    for v in money:
        assert f"{v:,.0f}" not in page
        assert not re.search(rf"(?<![\d.,]){int(v)}", page), "an unformatted amount is in the chart data"
    for account in [*demo.DEMO_ACCOUNTS, *demo.DEMO_ACCOUNTS.values()]:
        assert account not in page


def test_page_loads_nothing_and_runs_only_its_own_script(data):
    page = tearsheet.render(data)
    assert not re.search(r'(?:src|href)="(?!https://github\.com/RyanYang053/IBKR-Agent-harness")', page)
    assert "url(" not in page and "@import" not in page
    script = re.search(r"<script>(.*?)</script>", page, re.S)[1]
    digest = base64.b64encode(hashlib.sha256(script.encode()).digest()).decode()
    assert f"script-src 'sha256-{digest}'" in page and "default-src 'none'" in page


def test_text_from_the_statement_cannot_become_markup(data):
    data["holdings"][0]["symbol"] = "<img src=x onerror=alert(1)>"
    data["benchmark_symbol"] = "</script><script>alert(1)</script>"
    page = tearsheet.render(data, title="<b>mine</b>")
    assert "<img" not in page and "<b>mine" not in page and "<script>alert" not in page


def test_the_headline_matches_the_ledger(data):
    perf = finance.performance()
    assert data["curve"][-1] / 100 - 1 == pytest.approx(float(perf["twr"]), abs=1e-9)
    assert tearsheet.pct(float(perf["twr"])) in tearsheet.render(data)
    assert "synthetic" in tearsheet.render(data)


def test_no_tearsheet_without_a_return(capsys):
    assert cli.main(["tearsheet"]) == 1
    assert "no tearsheet without a return" in capsys.readouterr().err


@pytest.mark.parametrize(("low", "high"), [(99.2, 131.0), (-0.123, 0.0), (0.0, 1.0), (5, 5)])
def test_axis_ticks_stay_inside_the_range(low, high):
    ticks = tearsheet._ticks(low, high)
    assert 1 <= len(ticks) <= 7 and all(low - 1e-9 <= t <= high + 1e-9 for t in ticks)

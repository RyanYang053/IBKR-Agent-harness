import json

import pytest


@pytest.fixture(autouse=True)
def isolated_workspace(tmp_path, monkeypatch):
    """Every unit test gets its own config + data directory and no inherited secrets."""
    cfg = tmp_path / "config.json"
    cfg.write_text(
        json.dumps(
            {
                "knowledge_roots": [],
                "finance": {"accounts": {"U1": "taxable"}, "base_currency": "USD", "flex_queries": []},
                "policy": {"max_file_bytes": 10000000, "max_tool_rows": 50},
            }
        ),
        encoding="utf-8",
    )
    monkeypatch.setenv("PERSONAL_AGENT_HOME", str(tmp_path / "data"))
    monkeypatch.setenv("PERSONAL_AGENT_CONFIG", str(cfg))
    monkeypatch.setenv("INVESTMENT_OS_PUBLIC_ONLY", "0")
    monkeypatch.delenv("INVESTMENT_OS_PUBLIC_ONLY")
    for key in (
        "IBKR_FLEX_TOKEN",
        "IBKR_FLEX_QUERY_ID",
        "ALPACA_API_KEY",
        "ALPACA_API_SECRET",
        "FINNHUB_API_KEY",
        "FRED_API_KEY",
        "PERSONAL_AGENT_POLICY",
        "IBKR_AGENT_DIR",
    ):
        monkeypatch.delenv(key, raising=False)
    return tmp_path

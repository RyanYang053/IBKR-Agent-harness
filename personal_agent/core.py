"""Private local store; no model or network dependency."""

import hashlib
import json
import os
import sqlite3
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def is_source_checkout():
    """True when running from a git/source checkout (``pip install -e .``), not an installed wheel."""
    return (ROOT / "pyproject.toml").is_file() and (ROOT / "personal_agent").is_dir()


def user_data_dir():
    """Per-user workspace for installed (non-editable) packages: ``$IBKR_AGENT_DIR`` or ``~/.ibkr-agent``."""
    return Path(os.environ.get("IBKR_AGENT_DIR") or (Path.home() / ".ibkr-agent")).expanduser()


def _home_path():
    """Private SQLite/raw-statement directory.

    Resolution order: ``PERSONAL_AGENT_HOME``; ``<checkout>/local`` in a source checkout
    (backwards compatible); otherwise ``~/.ibkr-agent/local`` so an installed wheel never
    writes into ``site-packages``.
    """
    env = os.environ.get("PERSONAL_AGENT_HOME")
    default = ROOT / "local" if is_source_checkout() else user_data_dir() / "local"
    return Path(env or default).expanduser().resolve()


def _config_path():
    """Operator config: ``PERSONAL_AGENT_CONFIG``; ``<checkout>/config/personal.json``; else ``~/.ibkr-agent/personal.json``."""
    env = os.environ.get("PERSONAL_AGENT_CONFIG")
    default = ROOT / "config" / "personal.json" if is_source_checkout() else user_data_dir() / "personal.json"
    return Path(env or default).expanduser().resolve()


def home():
    """Live PERSONAL_AGENT_HOME path (honors env changes after import)."""
    return _home_path()


def config_path():
    """Live PERSONAL_AGENT_CONFIG path (honors env changes after import)."""
    return _config_path()


def __getattr__(name):
    # Keep `from personal_agent.core import HOME, CONFIG` working with live env resolution.
    if name == "HOME":
        return _home_path()
    if name == "CONFIG":
        return _config_path()
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")


DEFAULT_CONFIG = {
    "timezone": "America/New_York",
    "knowledge_roots": [],
    "finance": {
        "accounts": {},
        "account_tax_types": {},
        "base_currency": "CAD",
        "flex_queries": [{"token_env": "IBKR_FLEX_TOKEN", "query_env": "IBKR_FLEX_QUERY_ID"}],
        "max_snapshot_age_days": 4,
    },
    "market": {
        "watchlist": ["QQQ", "SPY"],
        "alpaca_key_env": "ALPACA_API_KEY",
        "alpaca_secret_env": "ALPACA_API_SECRET",
        "finnhub_key_env": "FINNHUB_API_KEY",
        "fred_key_env": "FRED_API_KEY",
        "edgar_contact": "",
    },
    "policy": {"max_file_bytes": 10000000, "max_tool_rows": 50},
}


class ConfigNotFoundError(FileNotFoundError):
    """Raised when no operator config exists yet; the message tells the user how to create one."""


def config():
    path = _config_path()
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        raise ConfigNotFoundError(
            f"no config found at {path}. Run `ibkr-agent init` to create one, "
            "or `ibkr-agent demo` to explore with synthetic data. "
            "Set PERSONAL_AGENT_CONFIG to use another file."
        ) from None


def write_default_config(path=None, force=False, content=None):
    """Write a config (DEFAULT_CONFIG unless ``content``) to ``path``. Refuses to overwrite unless ``force``."""
    target = Path(path).expanduser().resolve() if path else _config_path()
    if target.exists() and not force:
        raise FileExistsError(f"{target} already exists; pass --force to overwrite")
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(content or DEFAULT_CONFIG, indent=2) + "\n", encoding="utf-8")
    return target


def operator_env(name):
    if not name:
        return ""
    val = os.environ.get(name, "").strip()
    if val or os.name != "nt" or "PERSONAL_AGENT_CONFIG" in os.environ:
        return val
    try:
        import winreg

        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, "Environment") as rk:
            raw, _ = winreg.QueryValueEx(rk, name)
            return str(raw).strip()
    except OSError:
        return ""


def now():
    return datetime.now(UTC).isoformat()


def digest(data):
    return hashlib.sha256(data).hexdigest()


def private_dir(path):
    path.mkdir(parents=True, exist_ok=True, mode=0o700)
    return path


@contextmanager
def db(domain):
    if domain not in {"knowledge", "finance", "market", "ops"}:
        raise ValueError("invalid domain")
    if os.environ.get("INVESTMENT_OS_PUBLIC_ONLY") == "1" and domain in {"finance", "knowledge", "ops"}:
        raise PermissionError(f"public-only process is forbidden from opening {domain}.sqlite3")
    p = private_dir(_home_path()) / f"{domain}.sqlite3"
    c = sqlite3.connect(p, timeout=15)
    c.row_factory = sqlite3.Row
    try:
        c.execute("PRAGMA journal_mode=WAL")
        c.execute("PRAGMA foreign_keys=ON")
        yield c
        c.commit()
    except Exception:
        c.rollback()
        raise
    finally:
        c.close()


def bounded(n):
    return max(1, min(int(n), int(config().get("policy", {}).get("max_tool_rows", 50)), 100))


def read_text(path):
    p = Path(path)
    if p.stat().st_size > config().get("policy", {}).get("max_file_bytes", 10000000):
        raise ValueError("file too large")
    if p.suffix.lower() == ".pdf":
        from pypdf import PdfReader

        return "\n".join(
            f"[page {i + 1}]\n" + (page.extract_text() or "") for i, page in enumerate(PdfReader(p).pages)
        )
    if p.suffix.lower() not in {".txt", ".md", ".json", ".csv"}:
        raise ValueError("unsupported text type")
    return p.read_text(encoding="utf-8-sig")


def backup_databases(dest_dir=None):
    """Online WAL-safe SQLite snapshot backup via sqlite3.Connection.backup() with PRAGMA integrity_check verification."""
    stamp = datetime.now(UTC).strftime("%Y%m%d-%H%M%S")
    home = _home_path()
    target_root = private_dir(Path(dest_dir) if dest_dir else (private_dir(home) / "backups" / stamp))
    backed_up = []
    for domain in ("finance", "market", "knowledge", "ops"):
        src_path = home / f"{domain}.sqlite3"
        if not src_path.exists():
            continue
        dst_path = target_root / f"{domain}.sqlite3"
        src = sqlite3.connect(src_path, timeout=15)
        dst = sqlite3.connect(dst_path, timeout=15)
        try:
            src.backup(dst)
            integrity = dst.execute("PRAGMA integrity_check").fetchone()[0]
            if integrity != "ok":
                raise RuntimeError(f"backup integrity check failed for {domain}: {integrity}")
            backed_up.append({"domain": domain, "bytes": dst_path.stat().st_size, "integrity": integrity})
        finally:
            dst.close()
            src.close()
    return {"status": "ok", "backup_dir": str(target_root), "databases": backed_up, "verified_at": now()}


def restore_databases(backup_dir, dest_dir):
    """Restore SQLite backup snapshot into dest_dir with PRAGMA integrity_check verification."""
    b_root = Path(backup_dir)
    d_root = private_dir(Path(dest_dir))
    restored = []
    for domain in ("finance", "market", "knowledge", "ops"):
        src_path = b_root / f"{domain}.sqlite3"
        if not src_path.exists():
            continue
        dst_path = d_root / f"{domain}.sqlite3"
        src = sqlite3.connect(src_path, timeout=15)
        dst = sqlite3.connect(dst_path, timeout=15)
        try:
            src.backup(dst)
            integrity = dst.execute("PRAGMA integrity_check").fetchone()[0]
            if integrity != "ok":
                raise RuntimeError(f"restore integrity check failed for {domain}: {integrity}")
            restored.append({"domain": domain, "bytes": dst_path.stat().st_size, "integrity": integrity})
        finally:
            dst.close()
            src.close()
    if not restored:
        raise ValueError(f"no SQLite backups found in {b_root}")
    return {"status": "ok", "restored_dir": str(d_root), "databases": restored, "verified_at": now()}

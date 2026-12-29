"""Register the MCP server with desktop AI clients."""

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

from . import core

REPO = "git+https://github.com/RyanYang053/IBKR-Agent-harness"


def _claude_desktop():
    if sys.platform == "darwin":
        return Path.home() / "Library" / "Application Support" / "Claude" / "claude_desktop_config.json"
    if os.name == "nt":
        root = Path(os.environ.get("APPDATA") or Path.home() / "AppData" / "Roaming")
        return root / "Claude" / "claude_desktop_config.json"
    return Path.home() / ".config" / "Claude" / "claude_desktop_config.json"


# Clients that read a JSON file with an ``mcpServers`` object.
CONFIG_FILES = {
    "claude-desktop": _claude_desktop,
    "cursor": lambda: Path.home() / ".cursor" / "mcp.json",
    "windsurf": lambda: Path.home() / ".codeium" / "windsurf" / "mcp_config.json",
}
CLIENTS = {*CONFIG_FILES, "claude-code"}


def default_name(domain, public_only, demo):
    name = {"investment": "ibkr", "knowledge": "ibkr-notes"}[domain]
    return name + ("-public" if public_only else "") + ("-demo" if demo else "")


def _launcher():
    """How the client should start us. A ``uvx`` environment is temporary, so point at uvx itself."""
    if "uv" in Path(sys.prefix).parts and any(
        p.startswith(("archive", "environments")) for p in Path(sys.prefix).parts
    ):
        return "uvx", ["--from", REPO, "ibkr-agent"]
    return sys.executable, ["-m", "personal_agent.cli"]


def server_entry(domain="investment", *, public_only=False, toolset="core", env=None):
    command, args = _launcher()
    args = [*args, "mcp", "serve", "--domain", domain]
    if public_only:
        args.append("--public-only")
    if toolset != "core":
        args += ["--toolset", toolset]
    return {
        "command": command,
        "args": args,
        # Absolute paths: clients start servers from an arbitrary folder.
        "env": env
        or {"PERSONAL_AGENT_HOME": str(core.home()), "PERSONAL_AGENT_CONFIG": str(core.config_path())},
    }


def install(client, name, entry, *, dry_run=False):
    if client not in CLIENTS:
        raise ValueError(f"unknown client {client!r}; choose from {', '.join(sorted(CLIENTS))}")
    if client == "claude-code":
        return _install_claude_code(name, entry, dry_run)
    path = CONFIG_FILES[client]()
    config = {}
    if path.exists() and path.read_text(encoding="utf-8").strip():
        try:
            config = json.loads(path.read_text(encoding="utf-8"))
            servers = config.setdefault("mcpServers", {})
            if not isinstance(servers, dict):
                raise TypeError
        except (ValueError, TypeError, AttributeError):
            raise ValueError(
                f"{path} is not a valid client config; fix it first, nothing was changed"
            ) from None
    replaced = name in config.get("mcpServers", {})
    config.setdefault("mcpServers", {})[name] = entry
    result = {
        "status": "dry_run" if dry_run else "installed",
        "client": client,
        "server": name,
        "config_file": str(path),
        "replaced_existing": replaced,
        "entry": entry,
        "next_steps": [f"Restart {client}, then ask: “Give me my daily brief.”"],
    }
    if dry_run:
        return result
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        backup = path.with_suffix(path.suffix + ".bak")
        shutil.copy2(path, backup)
        result["backup"] = str(backup)
    partial = path.with_suffix(path.suffix + ".tmp")
    partial.write_text(json.dumps(config, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    partial.replace(path)
    return result


def _install_claude_code(name, entry, dry_run):
    env = [x for k, v in entry["env"].items() for x in ("--env", f"{k}={v}")]
    command = ["claude", "mcp", "add", name, "--scope", "user", *env, "--", entry["command"], *entry["args"]]
    result = {"client": "claude-code", "server": name, "command": command}
    if dry_run:
        return {"status": "dry_run", **result}
    if not shutil.which("claude"):
        return {
            "status": "unavailable",
            **result,
            "reason": "The `claude` command is not on PATH; run the command above where it is.",
        }
    done = subprocess.run(command, capture_output=True, text=True, timeout=60)
    if done.returncode:
        raise RuntimeError(f"claude mcp add failed: {(done.stderr or done.stdout).strip()[:400]}")
    return {
        "status": "installed",
        **result,
        "next_steps": ["Start `claude` and ask: “Give me my daily brief.”"],
    }

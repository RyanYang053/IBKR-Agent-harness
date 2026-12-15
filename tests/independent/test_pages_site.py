"""The GitHub Pages demo site builds offline and stays a static, script-free page."""
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def test_pages_site_builds_offline(tmp_path):
    out = tmp_path / "site"
    result = subprocess.run([sys.executable, str(ROOT / "scripts" / "build_pages_site.py"), "--output", str(out)],
                            cwd=ROOT, capture_output=True, text=True, timeout=600)
    assert result.returncode == 0, result.stdout + result.stderr
    page = (out / "index.html").read_text(encoding="utf-8")
    assert (out / "verification.html").is_file()
    assert (out / ".nojekyll").is_file()
    assert "Content-Security-Policy" in page
    assert "<script" not in page.lower()
    # No external resources: every src/href to another host is a plain link, never an embed.
    assert not re.search(r'\bsrc="https?://', page)
    for needle in ["Portfolio at a glance", "Investment policy as code", "Factor risk", "6 / 6 passed.", "Never places orders"]:
        assert needle in page, needle

"""Small, dependency-free helpers for the static GitHub Pages demo site.

The site is plain HTML with inline CSS and SVG: no JavaScript, no external
requests, and a strict Content-Security-Policy, so it can be opened from disk
or served from GitHub Pages without any account, key or server.
"""
from __future__ import annotations

import datetime as _dt
import html
import os
import subprocess
from pathlib import Path

CSP = "default-src 'none'; style-src 'unsafe-inline'; img-src 'self' data:; base-uri 'none'; form-action 'none'"

STYLE = """
:root{--bg:#0d1420;--panel:#152033;--panel2:#1b2940;--line:#2b3d58;--text:#e8eef8;--muted:#9fb0c8;--accent:#6cb6ff;--good:#3fb98a;--warn:#e3b341;--bad:#f0716b}
*{box-sizing:border-box}
body{background:var(--bg);color:var(--text);font:16px/1.6 system-ui,-apple-system,"Segoe UI",Roboto,sans-serif;margin:0}
a{color:var(--accent)}
main{max-width:1080px;margin:auto;padding:0 22px 64px}
header.hero{padding:56px 0 28px;border-bottom:1px solid var(--line);margin-bottom:12px}
.kicker{display:inline-block;color:#0d1420;background:var(--good);font-weight:700;font-size:12px;letter-spacing:.08em;padding:3px 10px;border-radius:99px}
h1{font-size:clamp(30px,4.6vw,48px);line-height:1.15;margin:14px 0 10px}
h2{font-size:24px;margin:44px 0 6px}
h3{font-size:18px;margin:24px 0 8px}
p{color:var(--muted);margin:6px 0 12px}
.lead{font-size:19px;color:var(--text);max-width:820px}
.actions{display:flex;flex-wrap:wrap;gap:10px;margin:22px 0 8px}
.btn{display:inline-block;padding:9px 16px;border-radius:8px;border:1px solid var(--line);background:var(--panel2);color:var(--text);text-decoration:none;font-weight:600}
.btn.primary{background:var(--accent);border-color:var(--accent);color:#0d1420}
.chips{display:flex;flex-wrap:wrap;gap:8px;margin-top:14px}
.chip{font-size:13px;color:var(--muted);border:1px solid var(--line);border-radius:99px;padding:2px 10px}
.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(170px,1fr));gap:12px;margin:14px 0}
.card{background:var(--panel);border:1px solid var(--line);border-radius:12px;padding:14px 16px}
.card .label{font-size:13px;color:var(--muted)}
.card .value{font-size:24px;font-weight:700;margin-top:2px;font-variant-numeric:tabular-nums}
.card .note{font-size:12px;color:var(--muted)}
section.panel{background:var(--panel);border:1px solid var(--line);border-radius:12px;padding:16px 18px;overflow-x:auto;margin:12px 0}
table{width:100%;border-collapse:collapse;text-align:left;font-variant-numeric:tabular-nums}
th,td{padding:8px 10px;border-bottom:1px solid var(--line);white-space:nowrap}
th{color:#a9c7ee;font-weight:600;font-size:14px}
td.num,th.num{text-align:right}
tr:last-child td{border-bottom:0}
pre{background:#0a111b;border:1px solid var(--line);border-radius:10px;padding:14px 16px;overflow:auto;color:#d6e2f2;font:14px/1.5 ui-monospace,SFMono-Regular,Menlo,Consolas,monospace}
code{font-family:ui-monospace,SFMono-Regular,Menlo,Consolas,monospace}
.pill{display:inline-block;font-size:12px;font-weight:700;padding:1px 9px;border-radius:99px}
.pill.good{background:rgba(63,185,138,.18);color:var(--good)}
.pill.warn{background:rgba(227,179,65,.18);color:var(--warn)}
.pill.bad{background:rgba(240,113,107,.18);color:var(--bad)}
.bar{height:10px;background:var(--panel2);border-radius:99px;overflow:hidden;min-width:120px}
.bar>span{display:block;height:100%;background:var(--accent)}
nav.toc{display:flex;flex-wrap:wrap;gap:6px 16px;font-size:14px;margin:10px 0 0}
nav.toc a{color:var(--muted);text-decoration:none}
footer{margin-top:56px;padding-top:18px;border-top:1px solid var(--line);font-size:13px;color:var(--muted)}
footer p{font-size:13px}
svg text{fill:var(--muted);font:12px system-ui,sans-serif}
"""


def esc(value) -> str:
    return html.escape(str(value), quote=True)


def pct(value, digits: int = 1, signed: bool = False) -> str:
    number = float(value) * 100
    return f"{number:+.{digits}f}%" if signed else f"{number:.{digits}f}%"


def money(value, currency: str = "", digits: int = 2) -> str:
    text = f"{float(value):,.{digits}f}"
    return f"{text} {currency}".strip()


def num(value, digits: int = 2) -> str:
    return f"{float(value):,.{digits}f}"


def pill(text: str, tone: str = "good") -> str:
    return f'<span class="pill {esc(tone)}">{esc(text)}</span>'


def cards(items) -> str:
    """items: iterable of (label, value, note)."""
    out = '<div class="grid">'
    for label, value, note in items:
        out += f'<div class="card"><div class="label">{esc(label)}</div><div class="value">{esc(value)}</div>'
        if note:
            out += f'<div class="note">{esc(note)}</div>'
        out += "</div>"
    return out + "</div>"


def table(headers, rows, numeric=()) -> str:
    """Escaped table. ``numeric`` holds column indexes to right-align.

    A cell given as ``("html", markup)`` is inserted verbatim; use it only for
    markup this module produced (pills and bars).
    """
    def cell(tag, value, index):
        cls = ' class="num"' if index in numeric else ""
        if isinstance(value, tuple) and len(value) == 2 and value[0] == "html":
            return f"<{tag}{cls}>{value[1]}</{tag}>"
        return f"<{tag}{cls}>{esc(value)}</{tag}>"

    head = "".join(cell("th", h, i) for i, h in enumerate(headers))
    body = "".join("<tr>" + "".join(cell("td", v, i) for i, v in enumerate(row)) + "</tr>" for row in rows)
    return f'<section class="panel"><table><thead><tr>{head}</tr></thead><tbody>{body}</tbody></table></section>'


def bar(fraction: float) -> tuple:
    width = max(0.0, min(1.0, float(fraction))) * 100
    return ("html", f'<div class="bar"><span style="width:{width:.1f}%"></span></div>')


def line_chart(points, width: int = 1000, height: int = 240, label: str = "", compare=None, names=("Portfolio", "Benchmark")) -> str:
    """Inline SVG line chart. points: list of (x_label, y_value). ``compare`` adds a dashed second series."""
    if len(points) < 2:
        return ""
    series = [[float(v) for _, v in points]]
    if compare:
        series.append([float(v) for _, v in compare])
    flat = [v for s in series for v in s]
    low, high = min(flat), max(flat)
    span = (high - low) or 1.0
    pad_l, pad_r, pad_t, pad_b = 56, 12, 28, 34
    inner_w, inner_h = width - pad_l - pad_r, height - pad_t - pad_b

    def path_for(values):
        coords = []
        for i, v in enumerate(values):
            x = pad_l + inner_w * i / (len(values) - 1)
            y = pad_t + inner_h * (1 - (v - low) / span)
            coords.append(("M" if i == 0 else "L") + f"{x:.1f},{y:.1f}")
        return " ".join(coords)

    main_path = path_for(series[0])
    area = main_path + f" L{pad_l + inner_w:.1f},{pad_t + inner_h:.1f} L{pad_l:.1f},{pad_t + inner_h:.1f} Z"
    ticks = ""
    for frac in (0, 0.5, 1):
        v = low + span * frac
        y = pad_t + inner_h * (1 - frac)
        ticks += f'<line x1="{pad_l}" x2="{width - pad_r}" y1="{y:.1f}" y2="{y:.1f}" stroke="#2b3d58" stroke-width="1"/>'
        ticks += f'<text x="{pad_l - 8}" y="{y + 4:.1f}" text-anchor="end">{esc(f"{v:,.0f}")}</text>'
    ticks += f'<text x="{pad_l}" y="{height - 6}">{esc(points[0][0])}</text>'
    ticks += f'<text x="{width - pad_r}" y="{height - 6}" text-anchor="end">{esc(points[-1][0])}</text>'
    lines = f'<path d="{area}" fill="rgba(108,182,255,.12)"/>'
    lines += f'<path d="{main_path}" fill="none" stroke="#6cb6ff" stroke-width="2.2" stroke-linejoin="round"/>'
    legend = ""
    if compare:
        lines += f'<path d="{path_for(series[1])}" fill="none" stroke="#e3b341" stroke-width="1.8" stroke-dasharray="6 4"/>'
        legend = (f'<line x1="{pad_l + 8}" x2="{pad_l + 30}" y1="10" y2="10" stroke="#6cb6ff" stroke-width="3"/>'
                  f'<text x="{pad_l + 36}" y="14">{esc(names[0])}</text>'
                  f'<line x1="{pad_l + 140}" x2="{pad_l + 162}" y1="10" y2="10" stroke="#e3b341" stroke-width="3" stroke-dasharray="6 4"/>'
                  f'<text x="{pad_l + 168}" y="14">{esc(names[1])}</text>')
    return (
        f'<section class="panel"><svg viewBox="0 0 {width} {height}" width="100%" role="img" aria-label="{esc(label)}">'
        f"{ticks}{lines}{legend}</svg></section>"
    )


def build_info(root: Path) -> tuple[str, str]:
    sha = os.environ.get("GITHUB_SHA", "")
    if not sha:
        try:
            sha = subprocess.run(["git", "rev-parse", "HEAD"], cwd=root, capture_output=True, text=True, timeout=10).stdout.strip()
        except (OSError, subprocess.SubprocessError):
            sha = ""
    when = _dt.datetime.now(_dt.timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    return sha[:7] or "local", when


def page(*, title: str, description: str, kicker: str, hero: str, toc, body: str, footer: str) -> str:
    links = "".join(f'<a href="#{esc(anchor)}">{esc(text)}</a>' for anchor, text in toc)
    return (
        '<!doctype html><html lang="en"><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width,initial-scale=1">'
        f'<meta http-equiv="Content-Security-Policy" content="{esc(CSP)}">'
        f'<meta name="description" content="{esc(description)}">'
        f'<title>{esc(title)}</title><style>{STYLE}</style></head><body><main>'
        f'<header class="hero"><span class="kicker">{esc(kicker)}</span>{hero}'
        f'<nav class="toc">{links}</nav></header>{body}<footer>{footer}</footer></main></body></html>'
    )


def write(path: Path, document: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(document, encoding="utf-8")

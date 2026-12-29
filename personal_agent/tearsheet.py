"""A one-page HTML report: one file, no external requests, safe to share with ``hide_amounts``.

``collect`` gathers the numbers (the dashboard uses it too); ``render`` turns them into HTML.
"""

import base64
import hashlib
import html
import json
import math
from datetime import date
from decimal import Decimal
from pathlib import Path

from . import core, decision, finance, market, quant

REPO_URL = "https://github.com/RyanYang053/IBKR-Agent-harness"
MONTHS = "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split()


# --- numbers --------------------------------------------------------------------------------------


def _benchmark(symbol, dates):
    """Benchmark level on each date (100 at the first), carrying the last close over missing days."""
    closes = {b["date"]: float(b["close"]) for b in market.bars(symbol, 10000)}
    known = sorted(closes)
    if not known or known[0] > dates[0]:
        return None
    out, last, i = [], None, 0
    for d in dates:
        while i < len(known) and known[i] <= d:
            last, i = closes[known[i]], i + 1
        out.append(last)
    return [100 * v / out[0] for v in out]


def collect(account=None):
    """Everything the report shows, as plain numbers. ``status`` is not ``ok`` when returns are withheld."""
    snap = finance.portfolio()
    perf = finance.performance()
    if perf.get("twr") is None:
        return {"status": perf.get("status", "unavailable"), "reasons": perf.get("limitations") or []}
    days = perf["intervals"]
    daily = [float(i["interval_return"]) for i in days]
    dates = [days[0]["from"], *(i["to"] for i in days)] if days else [snap["as_of"]]
    curve, peak, drawdown = [100.0], 100.0, [0.0]
    for r in daily:
        curve.append(curve[-1] * (1 + r))
        peak = max(peak, curve[-1])
        drawdown.append(curve[-1] / peak - 1)
    mean = sum(daily) / len(daily) if daily else 0
    spread = math.sqrt(sum((r - mean) ** 2 for r in daily) / (len(daily) - 1)) if len(daily) > 1 else 0

    policy = quant.policy_compliance(account)
    bench_symbol = str((policy.get("policy_targets") or {}).get("core_benchmark") or "QQQ")
    bench = _benchmark(bench_symbol, dates)
    factor = decision.portfolio_factor_risk(bench_symbol, 90, account)
    risk_share = {r["symbol"]: r["variance_share"] for r in factor.get("risk_attribution") or []}
    tax = decision.tax_positions(account)
    holdings = [
        {
            "symbol": p["symbol"],
            "weight": float(p["weight_of_nav"] or 0),
            "risk_share": risk_share.get(p["symbol"]),
            "value": float(p["total_value_base"]),
            "gain": float(p["unrealized_pl_base_statement_fx"])
            if p["unrealized_pl_base_statement_fx"] is not None
            else None,
        }
        for p in tax.get("positions") or []
    ]
    cash = sum((Decimal(a["cash"]) for a in snap["accounts"] if a["cash"]), Decimal(0))
    nav = Decimal(snap["nav"])
    return {
        "status": "ok",
        "demo": bool(core.config().get("demo")),
        "as_of": snap["as_of"],
        "stale": snap["stale"],
        "currency": snap["currency"],
        "nav": float(nav),
        "cash": float(cash),
        "cash_weight": float(cash / nav) if nav else 0,
        "contributions": float(perf["contributions"]),
        "withdrawals": float(perf["withdrawals"]),
        "flow_check": perf["flow_check"],
        "dates": dates,
        "curve": curve,
        "drawdown": drawdown,
        "benchmark_symbol": bench_symbol,
        "benchmark": bench,
        "twr": float(perf["twr"]),
        "xirr": float(perf["xirr"]) if perf["xirr"] else None,
        "volatility": spread * math.sqrt(252) if daily else None,
        "sharpe": float(s) if (s := decision.risk().get("sharpe")) else None,
        "beta": (factor.get("portfolio_metrics") or {}).get("portfolio_empirical_beta_nav_scaled"),
        "months": [(m["month"], float(m["return"])) for m in finance.monthly_returns(days)],
        "holdings": holdings,
        "policy": policy,
    }


# --- drawing --------------------------------------------------------------------------------------

LEFT, RIGHT = 46, 74
WIDTHS = (("wide", 920), ("narrow", 420))  # one drawing per screen size, so labels stay readable


def esc(value):
    return html.escape(str(value), quote=True)


def pct(value, places=1, signed=True):
    if value is None:
        return "–"
    text = f"{value * 100:{'+' if signed else ''}.{places}f}%"
    return text.replace("-", "−")


def _ticks(low, high, count=4):
    raw = (high - low) / count or 1
    scale = 10 ** math.floor(math.log10(raw))
    step = next(m * scale for m in (1, 2, 2.5, 5, 10) if m * scale >= raw)
    first = math.ceil(low / step - 1e-9) * step
    return [first + i * step for i in range(int((high - first) / step + 1e-9) + 1)]


def _month_marks(dates, most):
    """(index, label) for month starts, at most ``most``, the year shown when it changes."""
    marks = [(i, d) for i, d in enumerate(dates) if i and d[:7] != dates[i - 1][:7]]
    marks = marks[:: max(1, math.ceil(len(marks) / most))]
    out, year = [], None
    for i, d in marks:
        name = MONTHS[int(d[5:7]) - 1]
        out.append((i, f"{name} {d[:4]}" if d[:4] != year else name))
        year = d[:4]
    return out


def line_chart(ident, dates, series, **kw):
    """One chart, drawn once per entry in WIDTHS. ``series``: [(name, css class, values)]. The first one is the story; the others are context."""
    return "".join(
        _line_chart(f"{ident}-{size}", dates, series, size=size, width=w, **kw) for size, w in WIDTHS
    )


def _line_chart(ident, dates, series, *, size, width, height, fmt, base=None, area=False):
    right = 14 if area else RIGHT
    values = [v for _, _, vs in series for v in vs]
    low, high = min(values), max(values)
    pad = (high - low) * 0.06 or 1
    low, high = low - pad, (0.0 if area else high + pad)
    bottom = height - 26
    n = max(1, len(dates) - 1)

    def x(i):
        return LEFT + (width - LEFT - right) * i / n

    def y(v):
        return 10 + (bottom - 10) * (high - v) / ((high - low) or 1)

    out = [f'<svg viewBox="0 0 {width} {height}" role="img" aria-labelledby="{ident}-t" class="plot">']
    out.append(f'<title id="{ident}-t">{esc(series[0][0])}: {fmt(series[0][2][-1])} on {dates[-1]}</title>')
    for t in _ticks(low, high):
        out.append(f'<line class="grid" x1="{LEFT}" x2="{width - right}" y1="{y(t):.1f}" y2="{y(t):.1f}"/>')
        out.append(f'<text class="tick" x="{LEFT - 8}" y="{y(t) + 4:.1f}" text-anchor="end">{fmt(t)}</text>')
    for i, name in _month_marks(dates, 8 if size == "wide" else 4):
        out.append(f'<text class="tick" x="{x(i):.1f}" y="{height - 6}" text-anchor="middle">{name}</text>')
    if base is not None:
        out.append(
            f'<line class="base" x1="{LEFT}" x2="{width - right}" y1="{y(base):.1f}" y2="{y(base):.1f}"/>'
        )
    ends = []
    for name, css, vs in reversed(series):
        points = " ".join(f"{x(i):.1f},{y(v):.1f}" for i, v in enumerate(vs))
        if area:
            out.append(
                f'<polygon class="wash {css}" points="{LEFT},{y(0):.1f} {points} {x(n):.1f},{y(0):.1f}"/>'
            )
        out.append(f'<polyline class="line {css}" points="{points}"/>')
        ends.append((y(vs[-1]), name, css, vs[-1]))
    if not area:
        ends.sort()
        gap = 30 - (ends[-1][0] - ends[0][0]) if len(ends) > 1 else 0
        for k, (at, name, css, v) in enumerate(ends):
            shift = (gap / 2 * (1 if k else -1)) if gap > 0 and len(ends) > 1 else 0
            out.append(f'<circle class="dot {css}" cx="{x(n):.1f}" cy="{at:.1f}" r="4"/>')
            out.append(
                f'<text class="end" x="{x(n) + 9:.1f}" y="{at + shift - 1:.1f}">{esc(name)}</text>'
                f'<text class="endv" x="{x(n) + 9:.1f}" y="{at + shift + 12:.1f}">{fmt(v)}</text>'
            )
    out.append(f'<line class="cross" y1="8" y2="{bottom}" x1="0" x2="0"/></svg>')
    data = {
        "x0": LEFT / width,
        "x1": (width - right) / width,
        "dates": dates,
        "series": [{"name": s, "css": c, "text": [fmt(v) for v in vs]} for s, c, vs in series],
    }
    # Inside a script element only "<" can end the element early.
    payload = json.dumps(data, separators=(",", ":")).replace("<", "\\u003c")
    return (
        f'<div class="chart {size}" tabindex="0" aria-label="Chart. Use the arrow keys to read values.">{"".join(out)}'
        f'<div class="tip" hidden></div><script type="application/json">{payload}</script></div>'
    )


def _months_table(months):
    limit = max((abs(r) for _, r in months), default=0) or 1
    rows = []
    for year in sorted({m[:4] for m, _ in months}):
        have = {int(m[5:7]): r for m, r in months if m[:4] == year}
        cells = []
        for k in range(1, 13):
            if k in have:
                r = have[k]
                tone = "up" if r >= 0 else "down"
                strength = round(12 + 58 * min(1, abs(r) / limit))
                cells.append(f'<td class="{tone}" style="--s:{strength}%">{pct(r)}</td>')
            else:
                cells.append("<td></td>")
        total = math.prod(1 + r for r in have.values()) - 1
        rows.append(
            f'<tr><th scope="row">{year}</th>{"".join(cells)}<td class="total">{pct(total)}</td></tr>'
        )
    head = "".join(f'<th scope="col">{m}</th>' for m in MONTHS)
    return (
        f'<div class="scroll"><table class="months"><thead><tr><th></th>{head}<th scope="col">Year</th></tr></thead>'
        f"<tbody>{''.join(rows)}</tbody></table></div>"
    )


def _holdings(rows, amounts, currency):
    top = max([r["weight"] for r in rows] + [r["risk_share"] or 0 for r in rows], default=0) or 1
    out = []
    for r in rows[:14]:
        risk = r["risk_share"]
        gain = (
            f'<td class="num">{r["value"]:,.0f}</td><td class="num">{_signed(r["gain"])}</td>'
            if amounts
            else ""
        )
        out.append(
            f'<tr><th scope="row">{esc(r["symbol"])}</th><td class="bars">'
            f'<span class="pair"><i class="b s1" style="width:{r["weight"] / top * 100:.1f}%"></i><em>{pct(r["weight"], 1, False)}</em></span>'
            + (
                f'<span class="pair"><i class="b s2" style="width:{risk / top * 100:.1f}%"></i><em>{pct(risk, 1, False)}</em></span>'
                if risk is not None
                else '<span class="pair"><em>no price history</em></span>'
            )
            + f"</td>{gain}</tr>"
        )
    extra = (
        f'<th scope="col" class="num">Value, {esc(currency)}</th><th scope="col" class="num">Unrealized</th>'
        if amounts
        else ""
    )
    note = f"<p class=note>{len(rows) - 14} smaller holdings not shown.</p>" if len(rows) > 14 else ""
    return (
        '<p class="legend"><span><i class="k s1"></i>Share of the portfolio</span>'
        '<span><i class="k s2"></i>Share of the risk</span></p>'
        f'<div class="scroll"><table class="holdings"><thead><tr><th scope="col">Holding</th><th></th>{extra}</tr></thead>'
        f"<tbody>{''.join(out)}</tbody></table></div>{note}"
    )


def _day(d):
    return f"{d.day} {MONTHS[d.month - 1]} {d.year}"  # strftime has no portable form without a leading zero


def _signed(value):
    return "–" if value is None else f"{value:+,.0f}".replace("-", "−")


def _policy(policy):
    limits, now = policy.get("policy_targets") or {}, policy.get("exposure_summary") or {}
    if not now:
        return ""
    broken = {b["rule"] for b in policy["breaches"]}
    singles = [b for b in policy["breaches"] if b["rule"] == "max_single_stock_weight"]
    cap = limits["max_single_stock_weight"]
    rows = [(f"{b['symbol']} weight", b["actual"], f"at most {cap:.0%}", False) for b in singles] or [
        ("Largest single stock", None, f"at most {cap:.0%}", True)
    ]
    rows += [
        (
            "Cash",
            now["cash_weight"],
            f"at least {limits['min_cash_reserve']:.0%}",
            "min_cash_reserve" not in broken,
        ),
        (
            "Core index holdings",
            now["core_weight"],
            f"at least {limits['core_min_weight']:.0%}",
            "core_allocation_below_target" not in broken,
        ),
        (
            "Net exposure with leverage",
            now["economic_equity_exposure"],
            f"at most {limits['max_economic_leverage']:.0%}",
            "max_economic_leverage" not in broken,
        ),
        (
            "Worst drawdown",
            policy["risk_budget"]["max_drawdown_realized"],
            f"no worse than {pct(limits['max_drawdown_budget'], 0)}",
            "max_drawdown_budget_exceeded" not in broken,
        ),
    ]
    body = "".join(
        f'<tr><th scope="row">{esc(name)}</th><td class="num">{"within" if v is None else pct(v, 1, False)}</td>'
        f'<td>{esc(limit)}</td><td class="{"good" if ok else "bad"}">{"✓ kept" if ok else "✗ broken"}</td></tr>'
        for name, v, limit, ok in rows
    )
    return (
        '<div class="scroll"><table class="rules"><thead><tr><th scope="col">Rule</th><th scope="col" class="num">Now</th>'
        f'<th scope="col">Limit</th><th scope="col">Status</th></tr></thead><tbody>{body}</tbody></table></div>'
    )


CSS = """
:root{color-scheme:light dark;--page:#f7f7f5;--card:#fff;--ink:#191919;--soft:#666;--rule:#e4e4e1;--grid:#ececea;
--s1:#257de0;--s2:#f47230;--ctx:#9a9a96;--up:37,125,224;--down:236,70,71;--good:#006c10;--bad:#b3262a}
@media(prefers-color-scheme:dark){:root{--page:#111;--card:#191919;--ink:#efefef;--soft:#a3a3a3;--rule:#2e2e2e;
--grid:#282828;--s1:#338ced;--s2:#e76624;--ctx:#7d7d7d;--up:51,140,237;--down:235,98,99;--good:#3fc153;--bad:#f07a7a}}
*{box-sizing:border-box}body{margin:0;background:var(--page);color:var(--ink);font:15px/1.5 system-ui,-apple-system,"Segoe UI",sans-serif}
main{max-width:980px;margin:0 auto;padding:36px 20px 56px}h1{font-size:26px;line-height:1.2;margin:0}
h2{font-size:17px;margin:0 0 4px}p{margin:0}.sub{color:var(--soft);margin:4px 0 0}
.demo{background:var(--card);border:1px solid var(--rule);border-radius:8px;padding:10px 14px;margin-top:18px;color:var(--soft)}
.lead{display:flex;flex-wrap:wrap;gap:16px 44px;align-items:flex-end;margin:28px 0 24px}
.hero b{display:block;font-size:56px;line-height:1;font-weight:650;letter-spacing:-.02em}
.hero span,.stat span{color:var(--soft);font-size:13px}.hero span{display:block;margin-top:8px}
.stats{display:grid;grid-template-columns:repeat(auto-fit,minmax(118px,1fr));gap:14px 28px;flex:1;min-width:280px}
.stat b{display:block;font-size:20px;font-weight:600}
section{background:var(--card);border:1px solid var(--rule);border-radius:10px;padding:20px 22px;margin-top:16px}
section>.sub{margin-bottom:12px;font-size:14px}
.chart{position:relative;outline-offset:4px}.plot{display:block;width:100%;height:auto;overflow:visible}
.grid{stroke:var(--grid)}.base{stroke:var(--soft);stroke-width:1;opacity:.55}.tick{fill:var(--soft);font-size:12px;font-variant-numeric:tabular-nums}
.line{fill:none;stroke-width:2;stroke-linejoin:round;stroke-linecap:round}.line.s1{stroke:var(--s1)}.line.ctx{stroke:var(--ctx)}
.wash{opacity:.12}.wash.s1{fill:var(--s1)}.dot{stroke:var(--card);stroke-width:2}.dot.s1{fill:var(--s1)}.dot.ctx{fill:var(--ctx)}
.end{fill:var(--soft);font-size:12px}.endv{fill:var(--ink);font-size:13px;font-weight:600}
.cross{stroke:var(--soft);stroke-width:1;visibility:hidden}
.tip{position:absolute;top:0;pointer-events:none;background:var(--card);border:1px solid var(--rule);border-radius:6px;
padding:7px 10px;font-size:13px;white-space:nowrap;box-shadow:0 3px 12px rgba(0,0,0,.12)}
.tip div{display:flex;gap:8px;align-items:center}.tip b{font-variant-numeric:tabular-nums}.tip span,.tip time{color:var(--soft)}
.key{width:12px;height:2px;border-radius:1px}.key.s1{background:var(--s1)}.key.ctx{background:var(--ctx)}
.scroll{overflow-x:auto}table{border-collapse:collapse;width:100%;font-variant-numeric:tabular-nums}
th{font-weight:500;text-align:left;color:var(--soft);font-size:13px}td,th{padding:7px 8px;white-space:nowrap}
tbody th{color:var(--ink);font-size:14px}.holdings tbody tr+tr>*,.rules tbody tr+tr>*{border-top:1px solid var(--rule)}
.num{text-align:right}.holdings tbody th{width:84px}.rules td,.rules th{white-space:normal}.rules td:last-child{white-space:nowrap}.months{font-size:13px}.months td{text-align:center;border:2px solid var(--card);border-radius:5px;padding:7px 5px}
.months th[scope=col]{text-align:center}.months .up{background:rgba(var(--up),var(--s))}.months .down{background:rgba(var(--down),var(--s))}
.months .total{font-weight:600}.bars{width:62%;min-width:220px}.pair{display:flex;align-items:center;gap:8px;height:15px}
.pair em{font-style:normal;font-size:12.5px;color:var(--soft)}.b{height:9px;border-radius:0 4px 4px 0;min-width:1px;max-width:calc(100% - 52px)}
.s1.b,.s1.k{background:var(--s1)}.s2.b,.s2.k{background:var(--s2)}.k{display:inline-block;width:10px;height:10px;border-radius:2px;margin-right:6px}
.legend{display:flex;flex-wrap:wrap;gap:4px 20px;color:var(--soft);font-size:13px;margin:8px 0}
.good{color:var(--good)}.bad{color:var(--bad);font-weight:600}.note{color:var(--soft);font-size:13px;margin-top:10px}
footer{color:var(--soft);font-size:13px;margin-top:24px}footer p+p{margin-top:6px}a{color:inherit}
.narrow{display:none}@media(max-width:620px){.wide{display:none}.narrow{display:block}section{padding:18px 14px}}
@media print{body{background:#fff}section{break-inside:avoid}}
"""

SCRIPT = """
for(const c of document.querySelectorAll('.chart')){
const d=JSON.parse(c.querySelector('script').textContent),tip=c.querySelector('.tip'),
cross=c.querySelector('.cross'),svg=c.querySelector('svg'),n=d.dates.length-1;let at=n;
const el=(t,cls,text)=>{const e=document.createElement(t);if(cls)e.className=cls;if(text!==undefined)e.textContent=text;return e};
function show(i){at=Math.max(0,Math.min(n,i));const w=svg.getBoundingClientRect().width,f=d.x0+(d.x1-d.x0)*at/(n||1),x=f*w,v=f*svg.viewBox.baseVal.width;
cross.setAttribute('x1',v);cross.setAttribute('x2',v);cross.style.visibility='visible';
tip.replaceChildren(el('time','',d.dates[at]),...d.series.map(s=>{const r=el('div');r.append(el('i','key '+s.css),el('b','',s.text[at]),el('span','',s.name));return r}));
tip.hidden=false;const t=tip.offsetWidth;tip.style.left=Math.max(0,x+12+t>w?x-t-12:x+12)+'px'}
function hide(){tip.hidden=true;cross.style.visibility='hidden'}
c.addEventListener('pointermove',e=>{const r=svg.getBoundingClientRect();show(Math.round(((e.clientX-r.left)/r.width-d.x0)/(d.x1-d.x0)*n))});
c.addEventListener('pointerleave',hide);c.addEventListener('blur',hide);c.addEventListener('focus',()=>show(at));
c.addEventListener('keydown',e=>{const k={ArrowLeft:-1,ArrowRight:1,Home:-1e6,End:1e6}[e.key];if(k){e.preventDefault();show(at+k)}})}
"""


def _stat(name, value):
    return f'<div class="stat"><b>{esc(value)}</b><span>{esc(name)}</span></div>'


def render(d, *, hide_amounts=False, title="Portfolio tearsheet"):
    digest = base64.b64encode(hashlib.sha256(SCRIPT.encode()).digest()).decode()
    csp = f"default-src 'none'; style-src 'unsafe-inline'; script-src 'sha256-{digest}'; base-uri 'none'; form-action 'none'"
    bench, name = d["benchmark"], d["benchmark_symbol"]
    first, last = date.fromisoformat(d["dates"][0]), date.fromisoformat(d["as_of"])
    index = lambda v: f"{v:,.0f}"
    series = [("Portfolio", "s1", d["curve"])] + ([(name, "ctx", bench)] if bench else [])
    versus = d["twr"] - (bench[-1] / 100 - 1) if bench else None
    stats = [
        _stat(f"versus {name}", f"{pct(versus)[:-1]} pts") if versus is not None else "",
        _stat("Per year on your money (XIRR)", pct(d["xirr"])) if d["xirr"] is not None else "",
        _stat("Worst drawdown", pct(min(d["drawdown"]), 1, False)),
        _stat("Volatility, yearly", pct(d["volatility"], 1, False)),
        _stat("Sharpe ratio", f"{d['sharpe']:.2f}" if d["sharpe"] is not None else "–"),
        _stat(f"Beta to {name}", f"{d['beta']:.2f}" if d["beta"] is not None else "–"),
    ]
    if not hide_amounts:
        stats.insert(0, _stat(f"Net asset value, {d['currency']}", f"{d['nav']:,.0f}"))
    warnings = []
    if d["demo"]:
        warnings.append(
            "Demo: a synthetic portfolio and synthetic prices with a fixed seed. Not real results."
        )
    if d["flow_check"] != "ok":
        warnings.append(
            "Deposits in the records do not match IBKR's own totals, so the return may include them."
        )
    amounts_note = "Amounts are hidden." if hide_amounts else f"Amounts in {esc(d['currency'])}."
    currencies = (
        f"{name} is its price return in US dollars; the portfolio is in {d['currency']}."
        if d["currency"] != "USD"
        else f"{name} is its price return, without dividends when the price source leaves them out."
    )
    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="{csp}"><meta name="referrer" content="no-referrer">
<title>{esc(title)}</title><style>{CSS}</style></head><body><main>
<header><h1>{esc(title)}</h1><p class="sub">{_day(first)} to {_day(last)}. Deposits and withdrawals are removed from every return. {amounts_note}</p>
{"".join(f'<p class="demo">{esc(w)}</p>' for w in warnings)}</header>
<div class="lead"><div class="hero"><b>{pct(d["twr"])}</b><span>Time-weighted return</span></div><div class="stats">{"".join(stats)}</div></div>
<section><h2>Growth of 100</h2><p class="sub">{esc(currencies)}</p>
{line_chart("growth", d["dates"], series, height=300, fmt=index, base=100)}</section>
<section><h2>Below the previous high</h2><p class="sub">How far the portfolio was under its best level on each day.</p>
{line_chart("drawdown", d["dates"], [("Below peak", "s1", d["drawdown"])], height=170, fmt=lambda v: pct(v, 0 if v * 100 == round(v * 100) else 1, False), area=True)}</section>
<section><h2>Return by month</h2><p class="sub">Time-weighted.</p>{_months_table(d["months"])}</section>
<section><h2>Where the risk comes from</h2><p class="sub">A holding whose orange bar is longer than its blue one adds more risk than its size suggests.</p>
{_holdings(d["holdings"], not hide_amounts, d["currency"])}</section>
<section><h2>Your own rules</h2><p class="sub">Limits from your investment policy.</p>{_policy(d["policy"])}</section>
<footer><p>Returns use daily values and end-of-day flows. Risk uses the last 90 days of closing prices, in each stock's own currency. For information only; not investment advice.</p>
<p>Made with <a href="{REPO_URL}">IBKR Agent Harness</a>, on the owner's computer, from an IBKR statement.</p></footer>
</main><script>{SCRIPT}</script></body></html>
"""


def write(output=None, *, hide_amounts=False, title="Portfolio tearsheet"):
    data = collect()
    if data["status"] != "ok":
        raise ValueError(
            f"no tearsheet without a return ({data['status']}): " + " ".join(data["reasons"][-1:])
        )
    folder = core.private_dir(core.home() / "reports")
    path = Path(output).expanduser() if output else folder / f"tearsheet-{data['as_of']}.html"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(render(data, hide_amounts=hide_amounts, title=title), encoding="utf-8")
    return {
        "status": "ok",
        "path": str(path.resolve()),
        "as_of": data["as_of"],
        "amounts": "hidden" if hide_amounts else "shown",
        "next_steps": [
            "Open the file in a browser. It loads nothing from the internet.",
            *([] if hide_amounts else ["Sharing it? Run again with --hide-amounts first."]),
        ],
    }

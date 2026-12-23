"""Rough report: one self-contained HTML file. Article titles are untrusted text and are always escaped."""
from html import escape

from src import market_calendar


def _chart(closes, width=600, height=120):
    lo, hi = min(closes), max(closes)
    points = " ".join(
        f"{i * width / max(len(closes) - 1, 1):.1f},{height - (c - lo) * height / ((hi - lo) or 1):.1f}"
        for i, c in enumerate(closes))
    return (f'<svg viewBox="0 0 {width} {height}" role="img" aria-label="closing price, {lo:g} to {hi:g}">'
            f'<polyline fill="none" stroke="currentColor" points="{points}"/></svg>')


def _link(item):
    title = escape(item.get("title") or "(no title)")
    url = item.get("url") or ""
    if url.startswith(("https://", "http://")):
        title = f'<a href="{escape(url)}" rel="noreferrer noopener">{title}</a>'
    return f"<li>{escape((item.get('available_utc') or 'undated')[:16])} {title}</li>"


def stock_section(ticker, name, currency, prices, items):
    rows = prices[prices.ticker == ticker].sort_values("date")
    have = rows[~rows.missing]
    last = have.iloc[-1]
    base = rows.date.iloc[-1]
    target = market_calendar.next_session(ticker, base)
    gaps = [str(d) for d in rows.date[rows.missing & (rows.date > last.date)]]
    mine = sorted((p for p in items if p["ticker"] == ticker),
                  key=lambda p: p.get("available_utc") or "", reverse=True)
    in_window = sum(p.get("window_session") == base.isoformat() for p in mine)
    warning = (f"<p><strong>No close yet from the price source for {', '.join(gaps)}.</strong></p>" if gaps else "")
    return (f"<section><h2>{escape(name)} ({escape(ticker)})</h2>"
            f"<p>Last close: {last.close:,.2f} {escape(currency)} on {last.date}.</p>{warning}"
            f"{_chart(list(have.close.tail(60)))}"
            f"<p>Forecast for {target} (baseline M0, last known close; no model yet): "
            f"<strong>{last.close:,.2f} {escape(currency)}</strong></p>"
            f"<p>{len(mine)} news items kept, {in_window} of them in the window up to the {base} close, used for {target}. "
            f"Social posts: unavailable (no source passed the terms check).</p>"
            f"<ul>{''.join(_link(p) for p in mine[:15])}</ul></section>")


def page(sections, generated):
    return ('<!doctype html><html lang="en"><meta charset="utf-8">'
            '<meta name="viewport" content="width=device-width,initial-scale=1">'
            "<title>SignalLens rough report</title>"
            "<style>body{font:16px/1.5 system-ui;max-width:46rem;margin:2rem auto;padding:0 1rem}"
            "svg{width:100%;height:auto}</style>"
            f"<h1>SignalLens rough report</h1><p>Generated {escape(generated)}. "
            "Not a finished result and not investment advice.</p>" + "".join(sections) + "</html>")

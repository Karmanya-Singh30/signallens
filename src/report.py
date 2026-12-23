"""Plain report: one self-contained HTML file rendered from the same dict as report.json.

Article titles and links are untrusted text and are always escaped.
"""
from html import escape


def _chart(closes, width=600, height=120):
    lo, hi = min(closes), max(closes)
    points = " ".join(
        f"{i * width / max(len(closes) - 1, 1):.1f},{height - (c - lo) * height / ((hi - lo) or 1):.1f}"
        for i, c in enumerate(closes))
    return (f'<svg viewBox="0 0 {width} {height}" role="img" aria-label="closing price, {lo:g} to {hi:g}">'
            f'<polyline fill="none" stroke="currentColor" points="{points}"/></svg>')


def _link(item):
    url = item.get("url") or ""
    title = escape(item.get("title") or url or "(no title)")
    if url.startswith(("https://", "http://")):
        title = f'<a href="{escape(url)}" rel="noreferrer noopener">{title}</a>'
    return f"<li>{escape((item.get('available_utc') or 'undated')[:16])} {title}</li>"


def _section(s):
    currency = escape(s["currency"])
    forecast = (f"<p>Forecast for {escape(s['target'])}: <strong>{s['predicted_close']:,.2f} {currency}</strong> "
                f"({s['change_pct']:+.2f}%), {escape(s['model'])}.</p>" if s["status"] == "ready"
                else f"<p><strong>Forecast for {escape(s['target'])}: pending.</strong></p>")
    return (f"<section><h2>{escape(s['name'])} ({escape(s['ticker'])})</h2>"
            f"<p>Last close: {s['last_close']:,.2f} {currency} on {escape(s['last_date'])}.</p>"
            f"{_chart(s['closes'])}{forecast}<p>{escape(s['explanation'])}</p>"
            f"<p>{s['news_total']} news items saved, {s['news_in_window']} in the forecast window. "
            "Social posts: unavailable (no source passed the terms check).</p>"
            f"<ul>{''.join(_link(i) for i in s['links'])}</ul></section>")


def render(result):
    steps = "".join(f"<tr><td>{escape(r['step'])}</td><td>{escape(r['status'])}</td>"
                    f"<td>{r['cost_usd']:.3f}</td><td>{escape(r['reason'])}</td></tr>" for r in result["steps"])
    return ('<!doctype html><html lang="en"><meta charset="utf-8">'
            '<meta name="viewport" content="width=device-width,initial-scale=1">'
            "<title>SignalLens report</title>"
            "<style>body{font:16px/1.5 system-ui;max-width:46rem;margin:2rem auto;padding:0 1rem}"
            "svg{width:100%;height:auto}td{padding:0 .75rem 0 0;vertical-align:top}"
            "a{overflow-wrap:anywhere}</style>"
            f"<h1>SignalLens report</h1><p>Generated {escape(result['generated'])} from {escape(result['data'])} "
            "data. Not a finished result and not investment advice.</p>"
            + "".join(_section(s) for s in result["stocks"])
            + f"<h2>Run steps</h2><table><tr><th>Step</th><th>Status</th><th>USD</th><th>Note</th></tr>{steps}"
              "</table></html>")

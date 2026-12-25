"""One self-contained HTML file rendered from the same dict as report.json.

Article titles and links are untrusted text and are always escaped.
"""
from html import escape
from urllib.parse import unquote

EXCHANGES = {"HKD": "Hong Kong", "KRW": "Korea"}
CODES = {"XHKG": "Hong Kong", "XKRX": "Korea"}
MODELS = {"m0": "M0 last close", "m1": "M1 price only", "m2": "M2 price and social",
          "m3": "M3 price and news", "m4": "M4 price, news and social"}

STYLE = """
:root{--ink:#1b2430;--soft:#4c5869;--line:#d8dee7;--tint:#f3f5f9;--blue:#1f4fbf;--paper:#fdfdff}
body{font:16px/1.5 system-ui,sans-serif;color:var(--ink);background:var(--paper);max-width:64rem;margin:0 auto;
  padding:32px 16px 64px;font-variant-numeric:tabular-nums}
h1,h2,h3,h4{line-height:1.25;text-wrap:balance;margin:0 0 8px}h1{font-size:28px}
h2{font-size:22px;margin-top:48px}h3{font-size:18px;margin-top:40px;border-top:1px solid var(--line);padding-top:24px}
h4{font-size:16px;margin-top:24px}p,ul,dl{max-width:68ch;margin:0 0 12px}
a{color:var(--blue);text-underline-offset:2px;overflow-wrap:anywhere}a:hover{text-decoration-thickness:2px}
::selection{background:#cddcff}:focus-visible{outline:2px solid var(--blue);outline-offset:2px}
.status{font-weight:600}.soft{color:var(--soft);font-size:14px}
.scroll{overflow-x:auto;margin-bottom:16px}table{border-collapse:collapse;width:100%;font-size:14px}
th,td{padding:8px 12px;border-bottom:1px solid var(--line);text-align:right;vertical-align:top;white-space:nowrap}
th{font-weight:600;background:var(--tint)}th:first-child,td:first-child{text-align:left;position:sticky;left:0}
td:first-child{background:var(--paper)}td.text{text-align:left;white-space:normal;min-width:12rem}
th button{font:inherit;font-weight:600;color:var(--blue);background:none;border:0;padding:4px 0;min-height:44px;cursor:pointer;
  text-decoration:underline;text-underline-offset:2px}
th button:hover{text-decoration-thickness:2px}th[aria-sort] button{color:var(--ink)}
dl{display:grid;grid-template-columns:max-content 1fr;gap:4px 16px}dt{color:var(--soft)}dd{margin:0}
svg{display:block;width:100%;max-width:40rem;height:auto;margin-bottom:8px}svg text{font-size:12px;fill:var(--soft)}
@media (max-width:40rem){svg text{display:none}}  /* scaled below 12px; values are listed under the chart */
li{margin-bottom:4px}
"""

SCRIPT = """
document.querySelectorAll('th button[data-sort]').forEach(function (button) {
  button.addEventListener('click', function () {
    var head = button.parentNode, table = head.closest('table'), body = table.tBodies[0], key = button.dataset.sort;
    var down = head.getAttribute('aria-sort') !== 'descending';
    table.querySelectorAll('th').forEach(function (th) { th.removeAttribute('aria-sort'); });
    head.setAttribute('aria-sort', down ? 'descending' : 'ascending');
    Array.from(body.rows).sort(function (a, b) {
      var x = a.dataset[key], y = b.dataset[key];
      if (x === '' || y === '') return (x === '') - (y === '');
      return down ? y - x : x - y;
    }).forEach(function (row) { body.appendChild(row); });
  });
});
"""


def _money(value, currency):
    return f"{value:,.0f} KRW" if currency == "KRW" else f"{value:,.2f} {escape(currency)}"


def _range(s):
    low, high = s.get("low_close"), s.get("high_close")
    if low is None or s["status"] != "ready":
        return "none yet"
    clear = "" if not low <= s["base_close"] <= high else '<br><span class="soft">no clear direction</span>'
    return f"{_money(low, s['currency'])} to {_money(high, s['currency'])}{clear}"


def _move(pct):
    """Sign and word, so direction never rests on colour."""
    word = "up" if pct > 0 else "down" if pct < 0 else "flat"
    return f"{pct:+.2f}% {word}"


def _sentiment(score):
    if score is None:
        return "no news"
    word = "bullish" if score > 0 else "bearish" if score < 0 else "neutral"
    return f"{score:+.2f} {word}"


def _table(head, rows, label):
    return (f'<div class="scroll" tabindex="0" role="region" aria-label="{escape(label)}"><table>'
            f"<thead><tr>{head}</tr></thead><tbody>{''.join(rows)}</tbody></table></div>")


def _cells(values):
    return "".join(f"<td>{v}</td>" for v in values)


def _plain_head(*names):
    return "".join(f'<th scope="col">{n}</th>' for n in names)


def _ranked(currency, stocks, scores):
    order = sorted(stocks, key=lambda s: (s["status"] != "ready", -s["news_in_window"]))
    scored = any(s["ticker"] in scores for s in stocks)
    head = _plain_head("Stock", "Last close", "Forecast close", "80% range", "Support / resistance")
    for key, name in (("move", "Forecast move"), ("sent", "News sentiment"), ("mentions", "News mentions")):
        head += f'<th scope="col"><button type="button" data-sort="{key}">{name}</button></th>'
    if scored:
        head += _plain_head("Last scored forecast")
    rows = []
    for s in order:
        ready = s["status"] == "ready"
        move, sent = s.get("change_pct"), s.get("news_score")
        cells = [f'<a href="#{escape(s["ticker"])}">{escape(s["name"])}</a><br>'
                 f'<span class="soft">{escape(s["ticker"])}</span>',
                 f'{_money(s["last_close"], currency)}<br><span class="soft">{escape(s["last_date"])}</span>',
                 (f'{_money(s["predicted_close"], currency)}<br>' if ready else "pending<br>")
                 + f'<span class="soft">for {escape(s["target"])}</span>', _range(s),
                 " / ".join(_money(s[k], currency) if s.get(k) is not None else "n/a" for k in ("support", "resistance")),
                 _move(move) if ready else "pending", _sentiment(sent), str(s["news_in_window"])]
        if scored:
            done = scores.get(s["ticker"])
            cells.append(f'actual {_money(done["actual_close"], currency)}<br><span class="soft">'
                         f'{escape(done["target"])}, error {done["error_bp"]:.0f} bp, '
                         f'{"inside" if done.get("in_range") else "outside"} range</span>' if done else "none yet")
        attrs = "".join(f' data-{k}="{"" if v is None else v}"'
                        for k, v in (("move", move), ("sent", sent), ("mentions", s["news_in_window"])))
        rows.append(f"<tr{attrs}>{_cells(cells)}</tr>")
    return f"<h2>{EXCHANGES.get(currency, escape(currency))}</h2>" + _table(head, rows, f"{currency} stocks")


def _scoreboard(scores):
    """Running result of published forecasts, so the outcome is the first thing read once days are scored."""
    rows = list(scores.values())
    if not rows:
        return ""
    n = len(rows)
    inside = sum(bool(r.get("in_range")) for r in rows)
    closer = sum(r["error_bp"] < r["m0_error_bp"] for r in rows)
    right = sum(bool(r.get("direction_hit")) for r in rows)
    return (f"<h2>Scored forecasts</h2><p>{n} stocks scored (latest published forecast each): actual close inside the "
            f"80% range for {inside}; closer than the last close for {closer}; right direction for {right}.</p>")


def _chart(s, width=640, height=200):
    closes = s["closes"]
    marks = [(n, s.get(n)) for n in ("support", "resistance")]
    marks += [(f"stated {kind}", price) for kind, price, _ in s.get("stated_levels") or []]
    marks = [(n, v) for n, v in marks if v is not None]
    values = closes + [v for _, v in marks]
    lo, hi = min(values), max(values)
    left, top, plot = 8, 16, height - 32

    def y(value):
        return top + plot - (value - lo) * plot / ((hi - lo) or 1)

    points = " ".join(f"{left + i * (width - 2 * left) / max(len(closes) - 1, 1):.1f},{y(c):.1f}"
                      for i, c in enumerate(closes))
    lines = "".join(
        f'<line x1="{left}" x2="{width - left}" y1="{y(v):.1f}" y2="{y(v):.1f}" stroke="var(--soft)" '
        f'stroke-dasharray="4 4"/><text x="{left}" y="{y(v) + (14 if n == "support" else -4):.1f}">'
        f"{escape(n)} {v:,.2f}</text>" for n, v in marks)
    label = f"closing price over {len(closes)} sessions, {min(closes):,.2f} to {max(closes):,.2f}"
    return (f'<svg viewBox="0 0 {width} {height}" role="img" aria-label="{label}">{lines}'
            f'<polyline fill="none" stroke="var(--blue)" stroke-width="2" points="{points}"/></svg>'
            f'<p class="soft">Closes for the {len(closes)} sessions to {escape(s["last_date"])}. '
            "Dashed lines: 20-session low (support) and high (resistance).</p>")


def _link(item):
    url = item.get("url") or ""
    title = escape(item.get("title") or unquote(url) or "(no title)")
    if url.startswith(("https://", "http://")):
        title = f'<a href="{escape(url)}" rel="noreferrer noopener">{title}</a>'
    return f"<li>{escape((item.get('available_utc') or 'undated')[:16])} {title}</li>"


def _stated(s):
    levels = s.get("stated_levels")
    if levels is None:
        return "unavailable: no social posts"
    return "; ".join(f"{escape(kind)} {price:,.2f}, {'a single mention' if n == 1 else f'{n} people'}"
                     for kind, price, n in levels) or "none stated"


def _section(s):
    currency = s["currency"]
    if s["status"] != "ready":
        forecast = f"<p><strong>Forecast for {escape(s['target'])}: pending.</strong></p>"
    else:
        forecast = (f"<dl><dt>Forecast (price only)</dt><dd><strong>{_money(s['predicted_close'], currency)}</strong>, "
                    f"{_move(s['change_pct'])}, for {escape(s['target'])}</dd><dt>80% range</dt><dd>{_range(s)}</dd>"
                    f"<dt>Last close</dt><dd>{_money(s['base_close'], currency)}</dd>"
                    "<dt>With social posts</dt><dd>unavailable</dd></dl>")
    position = s.get("position")
    levels = "".join(f"<dt>{name}</dt><dd>{_money(s[key], currency) if s.get(key) is not None else 'unavailable'}</dd>"
                     for name, key in (("Support", "support"), ("Resistance", "resistance")))
    sources = "; ".join(f"{escape(name)}: {c['items']} items, {c['bullish']} bullish, {c['neutral']} neutral, "
                        f"{c['bearish']} bearish" for name, c in (s.get("sources") or {}).items())
    return (f'<h3 id="{escape(s["ticker"])}">{escape(s["name"])} ({escape(s["ticker"])})</h3>'
            f"{_chart(s)}{forecast}<p>{escape(s['explanation'])}</p><dl>{levels}"
            f"<dt>Stated position</dt><dd>"
            f"{', '.join(f'{k} {v}' for k, v in position.items()) if position else 'unavailable: no social posts'}</dd>"
            f"<dt>Stated levels</dt><dd>{_stated(s)}</dd>"
            f"<dt>Sentiment by source</dt><dd>{sources or 'no items in the window'}</dd>"
            f"<dt>Coverage</dt><dd>{escape(s.get('coverage') or 'news only; no social source')}; "
            f"{s['news_total']} news items saved</dd></dl>"
            "<h4>News in this forecast's window</h4>"
            + (f"<p>Up to 15, newest first. Times are UTC, the earliest each item is known to have been available.</p>"
               f"<ul>{''.join(_link(i) for i in s['links'])}</ul>" if s["links"] else "<p>None.</p>"))


def _verdict(part):
    low, high = part["interval"]
    price, last = part["long"][1], part["long"][0]
    call = ("does worse than" if low > 0 else "beats" if high < 0 else "is not clearly different from")
    return (f"the price model {call} \"tomorrow equals today's close\" "
            f"(average error {price['mae_bp']:.1f} against {last['mae_bp']:.1f} bp over {price['days']} days)")


def _coverage(comparison):
    """How often past actual moves fell inside the 80% range."""
    parts = [f"{CODES.get(code, code)} {r['covered']} of {r['rows']} ({r['covered'] / r['rows']:.0%})"
             for code, part in comparison.items() if (r := part.get("range")) and r["rows"]]
    return ("Stock-days inside the 80% range: " + "; ".join(parts) + ".") if parts else "The 80% range has no past days to check yet."


def _model_row(metric, same):
    name = MODELS[metric["model"]]
    if metric["model"] in same:
        name += f" (same as {same[metric['model']]}, no social source)"
    hits = "no call" if metric["hits"] is None else f"{metric['hits']} of {metric['rows']}"
    always = f"{metric['always_up_hits']} / {metric['always_down_hits']}"
    return f"<tr>{_cells([name, format(metric['mae_bp'], '.1f'), hits, always, metric['rows'], metric['days']])}</tr>"


def _models(comparison):
    head = _plain_head("Model", "Average error (bp)", "Right direction", "Always up / always down", "Rows", "Days")
    out = ["<h2>Model comparison</h2><p>Error is the average size of the miss in basis points of the day's return; "
           "lower is better. M0 is the last close carried forward. M3 and M4 add a news correction; "
           "they are exploratory, were worse than M1 in the sentiment test (only 3 days, 15 rows per market), and are not used for the forecast.</p>"]
    for code, part in comparison.items():
        name = CODES.get(code, code)
        same = {"m2": "M1", "m4": "M3"} if not part["recent_with_social"] else {}
        for title, metrics in ((f"{name}: {part['from']} to {part['to']}", part["long"]),
                               (f"{name}: sentiment test (exploratory)", part["recent"])):
            if not metrics:
                out.append(f"<h3>{escape(title)}</h3><p>No scored rows yet.</p>")
                continue
            rows = [_model_row(m, same) for m in metrics]
            out.append(f"<h3>{escape(title)}</h3>" + _table(head, rows, title))
    return "".join(out)


def _tail(result):
    coverage = [f"<tr>{_cells([escape(c['day']), escape(c['source']), c['items']])}</tr>" for c in result["coverage"]]
    spend = result.get("spend")
    spent = (f"News search: {spend['usd']:.2f} of a {spend['cap']:.2f} USD free-credit cap." if spend
             else "Spending record not available in this copy of the data.")
    steps = [f"<tr>{_cells([escape(r['step']), escape(r['status']), format(r['cost_usd'], '.3f')])}"
             f'<td class="text">{escape(r["reason"])}</td></tr>' for r in result["steps"]]
    limits = ["Social posts are not used, so their value cannot be tested: the planned stock boards either do not allow "
              "collection or have terms not confirmed, and the one usable source found (Bluesky) looked thin and has no "
              "explicit licence for machine learning.",
              "News counts are a sample, not a total: each search returns at most 10 results.",
              "Sentiment labels come from a small local model (qwen2.5:3b). Against 100 posts labelled by one person "
              "it was right on 54 (macro-F1 0.39), roughly half. It found bearish well (25 of 26) but caught only 2 of 9 neutral and never said \"unclear\" (0 of 25 such posts), forcing a bullish or bearish label. With 100 items "
              "and one labeller the error margin is about 10 points, so treat news sentiment as a rough signal.",
              "News was collected after the fact, so what was findable then may differ. This also applies to the "
              "sentiment test and to the days the news correction learned from.",
              "The news correction (M3, M4) learns from very few past days of news and often hits its size limit "
              "(a quarter of the stock's recent daily volatility); it is shown only in the model comparison.",
              "A second, blind labeller (a Claude agent) agreed with the human labels on only 30 of 100 posts, "
              "so the labels themselves are uncertain; sentiment is not used in the forecast.",
              "The price-only figure was chosen as the headline on 24 December, after seeing the first two days "
              "of the sentiment test.",
              "Korean shares go ex-dividend on 29 December; the price model does not adjust for that."]
    limits += [f"{CODES.get(code, code)}: {_verdict(part)}." for code, part in result["comparison"].items()]
    return ("<h2>Coverage by day and source</h2><p>An item known only by its date is counted on the following day, "
            "so the latest days can be after the report date.</p>"
            + _table(_plain_head("Day", "Source", "Items"), coverage, "coverage")
            + f"<h2>Spending</h2><p>{spent}</p>"
            + _table(_plain_head("Step", "Status", "USD", "Note"), steps, "run steps")
            + f"<h2>Limitations</h2><ul>{''.join(f'<li>{escape(x, quote=False)}</li>' for x in limits)}</ul>")


def render(result):
    stocks = result["stocks"]
    ready = [s for s in stocks if s["status"] == "ready"]
    frozen = [s["frozen"] for s in ready if s.get("frozen")]
    status = (f"Frozen: published {escape(max(frozen))}." if ready and len(frozen) == len(ready)
              else "PROVISIONAL: not frozen, numbers can still change.")
    social = any(s.get("position") is not None for s in stocks)
    body = "".join(_ranked(currency, [s for s in stocks if s["currency"] == currency], result.get("scores") or {})
                   for currency in dict.fromkeys(s["currency"] for s in stocks))
    return ('<!doctype html><html lang="en"><head><meta charset="utf-8">'
            '<meta name="viewport" content="width=device-width,initial-scale=1">'
            f"<title>SignalLens report</title><style>{STYLE}</style></head><body><main>"
            f"<h1>SignalLens: next&#8209;day close forecasts</h1>"
            f'<p class="soft">Generated {escape(result["generated"])} from {escape(result["data"])} data. '
            f'Not investment advice.</p><p class="status">{status}</p>'
            "<p>Each forecast is the next session's close, from a price-only model, with an 80% range. "
            "Read the range: the point forecast moves far less than the usual miss. News does not change the forecast. "
            f"{'Social posts and news are used.' if social else 'No social source is used: sentiment is from news only.'}</p>"
            f"<p>{escape(_coverage(result['comparison']), quote=False)}</p>"
            + _scoreboard(result.get("scores") or {})
            + body + "<h2>Stocks</h2>" + "".join(_section(s) for s in stocks)
            + _models(result["comparison"]) + _tail(result)
            + f"</main><script>{SCRIPT}</script></body></html>")

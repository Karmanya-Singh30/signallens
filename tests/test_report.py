from src.report import render


def test_untrusted_text_escaped_bad_links_dropped_and_pending_shown():
    stock = {"ticker": "0700.HK", "name": "Tencent", "currency": "HKD", "status": "pending",
             "target": "2026-12-24", "last_close": 344.6, "last_date": "2026-12-22", "closes": [340.0, 344.6],
             "explanation": "Forecast pending: no close yet from the price source for 2026-12-23.",
             "news_total": 2, "news_in_window": 1,
             "links": [{"title": "<script>x</script>", "url": "javascript:alert(1)", "available_utc": None},
                       {"title": None, "url": "https://example.com/a", "available_utc": None}]}
    html = render({"generated": "2026-12-24T00:00", "data": "demo", "stocks": [stock], "steps": [
        {"step": "collect", "status": "skipped", "cost_usd": 0.0, "reason": "<b>demo</b>"}]})
    assert "<script>" not in html and 'href="javascript' not in html and "<b>demo" not in html
    assert "Forecast for 2026-12-24: pending" in html and "344.60" in html
    assert '>https://example.com/a</a>' in html

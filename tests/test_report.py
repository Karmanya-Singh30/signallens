from src import report
from src.report import render

COMPARISON = {"XHKG": {"from": "2026-01-02", "to": "2026-12-23", "interval": [-1.0, 1.0], "recent": [],
                       "recent_with_social": 0, "long": [
                           {"model": m, "rows": 5, "days": 1, "mae_bp": 100.0, "hits": h, "always_up_hits": 2, "always_down_hits": 3}
                           for m, h in (("m0", None), ("m1", 3))]}}


def stock(**extra):
    return {"ticker": "0700.HK", "name": "Tencent", "currency": "HKD", "status": "pending",
            "target": "2026-12-24", "last_close": 344.6, "last_date": "2026-12-22", "closes": [340.0, 344.6],
            "explanation": "Forecast pending.", "news_total": 2, "news_in_window": 1,
            "links": [{"title": "<script>x</script>", "url": "javascript:alert(1)", "available_utc": None},
                      {"title": None, "url": "https://example.com/a", "available_utc": None}]} | extra


def page(*stocks, **extra):
    return render({"generated": "2026-12-24T00:00", "data": "demo", "stocks": list(stocks),
                   "comparison": COMPARISON, "coverage": [], "spend": None, "scores": {},
                   "steps": [{"step": "collect", "status": "skipped", "cost_usd": 0.0, "reason": "<b>demo</b>"}]}
                  | extra)


def test_untrusted_text_escaped_bad_links_dropped_and_pending_shown():
    html = page(stock())
    assert "<script>x" not in html and "&lt;script&gt;x" in html and html.count("<script") == 1
    assert 'href="javascript' not in html and "<b>demo" not in html
    assert "Forecast for 2026-12-24: pending" in html and "344.60" in html
    assert '>https://example.com/a</a>' in html


def test_missing_data_is_said_not_shown_as_zero_and_frozen_needs_a_saved_forecast():
    ready = stock(status="ready", predicted_close=346.0, change_pct=0.41, news_score=None,
                  base_close=345.0, low_close=335.0, high_close=357.0, stated_levels=None,
                  position=None, support=330.0, resistance=350.0)
    html = page(ready)
    assert "PROVISIONAL" in html and "+0.41% up" in html and "unavailable: no social posts" in html
    assert "Spending record not available" in html and "resistance 350.00" in html
    assert "Frozen: published 2026-12-27" in page(ready | {"frozen": "2026-12-27T12:00"})
    # pending stocks sort after ready ones
    both = page(stock(ticker="9988.HK", name="Alibaba"), ready)
    assert both.index("Tencent") < both.index("Alibaba")


def test_scoreboard_counts_range_and_last_close_comparison():
    rows = {"A": {"error_bp": 10, "m0_error_bp": 20, "in_range": True, "direction_hit": True},
            "B": {"error_bp": 30, "m0_error_bp": 20, "in_range": False, "direction_hit": False}}
    text = report._scoreboard(rows)
    assert "2 stocks scored" in text and "inside the 80% range for 1" in text and "closer than the last close for 1" in text
    assert report._scoreboard({}) == ""

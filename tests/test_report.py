from datetime import date

import pandas as pd

from src.report import stock_section


def test_titles_escaped_bad_links_dropped_and_missing_close_flagged():
    prices = pd.DataFrame({"ticker": "0700.HK", "date": [date(2026, 12, 22), date(2026, 12, 23)],
                           "close": [344.6, float("nan")], "missing": [False, True]})
    items = [{"ticker": "0700.HK", "title": "<script>x</script>", "url": "javascript:alert(1)",
              "available_utc": None, "forecast_session": None}]
    html = stock_section("0700.HK", "Tencent", "HKD", prices, items)
    assert "<script>" not in html and "javascript:" not in html
    assert "No close yet from the price source for 2026-12-23" in html
    assert "Forecast for 2026-12-24" in html and "344.60" in html

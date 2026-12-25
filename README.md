# SignalLens

Next-trading-day close forecasts for five Hong Kong and five Korean stocks, using price history and news. No social source is used.

Each forecast is the next session's close from a price-only ridge model, with an 80% range built from the model's own past misses. News sentiment is shown but does not change the forecast: the news-adjusted variants did worse in testing and are kept only in the model comparison.

Limits, in short: the point forecast moves 0.02-0.30% while the usual miss is about 2% (Hong Kong) and 3.3% (Korea), so read the range, not the point. The price model is not better than "tomorrow equals today": no better on direction and, in Korea, slightly worse on error. Sentiment labels agree with the human labels on 54 of 100 posts, and a second blind labeller agreed on only 30. Nothing here is investment advice.

Forecasts are frozen in `forecasts/` before the market opens on the day they predict (none are published yet), and scored afterwards with `run.py --score`. The full report (`reports/index.html`, built by `run.py`) lists every limit.

## Run

Needs Python 3.12.

```
python -m venv .venv
.venv/Scripts/python -m pip install -r requirements.txt
.venv/Scripts/python run.py --demo
```

The demo uses the saved data in `data/demo` and writes `reports/index.html`. A live run (`run.py --live`) needs a local Ollama with `qwen2.5:3b`. Collecting new news also needs your own free Exa key in `.env` (see `.env.example`); without one the run reuses the saved news, and the price forecast is unchanged because news does not affect it. `python run.py --demo` needs no keys.

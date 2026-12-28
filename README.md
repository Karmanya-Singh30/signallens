# SignalLens

**Next-trading-day close forecasts for ten Hong Kong and Korean stocks, frozen before the market opens and scored after it closes.**

![Python](https://img.shields.io/badge/Python-3.12-blue)
![Tests](https://img.shields.io/badge/tests-56_passing-brightgreen)
![Demo](https://img.shields.io/badge/demo-no_keys_needed-lightgrey)

SignalLens collects news and prices, labels each news item bullish, bearish, neutral or unclear with a
small local model, and forecasts the next close with an 80% range. The forecast itself uses prices only.
News sentiment is shown beside it but does not change it, because the versions that used news did worse
in a small test.

**[First frozen forecast](forecasts/2026-12-28.json)** · **[Source terms checked](docs/sources.md)** · **[Stocks and settings](config.yaml)**

![The SignalLens report: last close, forecast close, 80% range, support and resistance, and news sentiment per stock](docs/images/report.png)

> **Assessment prototype, not investment advice.** In testing, the price model did not beat simply
> assuming "tomorrow's close equals today's". Read the range, not the point forecast.

## Try it

You need Python 3.12. The demo runs on saved data, with no keys and no network.

Windows:

```
python -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
.venv\Scripts\python run.py --demo
```

macOS or Linux:

```
python3.12 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python run.py --demo
```

Then open `reports/index.html`.

A live run also needs [Ollama](https://ollama.com) running locally with `qwen2.5:3b`. Collecting new news
needs your own free Exa key in `.env` (see `.env.example`). Without a key, the run reuses the saved news,
and the price forecast is the same.

## What it does

| Step | How |
|---|---|
| Collects news | Exa search, one request per stock, day and query, with a spending cap |
| Collects prices | Yahoo Finance daily bars, checked against each exchange's calendar |
| Labels sentiment | `qwen2.5:3b` running locally; no news text goes to a paid model |
| Forecasts the close | Ridge regression on past returns, one model per market |
| Sets the 80% range | From the model's own past misses |
| Freezes the forecast | Refuses to publish once that market has opened, and never overwrites a published file |
| Scores it | Compares each frozen forecast with the actual close |

## Commands

| Command | What it does |
|---|---|
| `run.py --demo` | Builds the report from saved data |
| `run.py --validate` | Prints the errors, directions and row counts below |
| `run.py --live` | Refreshes news, prices and sentiment, then builds the report |
| `run.py --live --publish` | Also freezes the forecasts in `forecasts/` |
| `run.py --score` | Compares frozen forecasts with actual closes |
| `run.py --preflight` | Checks the setup before a live run |

## Measured results

Walk-forward test: each day is forecast using only earlier days. Reproduce it with
`run.py --validate`; the report shows the range counts. Figures use prices up to 24 December 2026.

| Market | Test days | Stock-days | Average miss, "same as today" | Average miss, this model | Direction right | Inside the 80% range |
|---|---|---|---|---|---|---|
| Hong Kong | 227 (26 Jan to 24 Dec 2026) | 1135 | 2.03% | 2.04% | 593 (52%) | 905 of 1105 (82%) |
| Korea | 216 (6 Feb to 24 Dec 2026) | 1080 | 3.25% | 3.31% | 527 (49%) | 845 of 1050 (80%) |

- **Hong Kong:** no measurable difference from "same as today". Getting the direction right 593 times is not a
  win: always guessing "down" would have been right 648 times.
- **Korea:** slightly worse than "same as today", and no better on direction: always guessing "down" would
  have been right 531 times.
- **The 80% range** held about as often as it should.
- **News sentiment:** tested on only 3 days per market (15 stock-days each), where adding news made the
  average miss larger in both. That is far too little data to settle the question.

### First frozen forecasts, 28 December 2026

Frozen on 26 December and scored after both markets closed on 28 December ([scores](results/scores.json)).

| Stocks | Average miss, "same as today" | Average miss, this model | Direction right | Inside the 80% range |
|---|---|---|---|---|
| 10 | 3.08% | 3.00% | 8 of 10 | 8 of 10 |

All ten fell that day and the model pointed down for most of them, so one day like this does not show skill.

The [forecasts for 29 December](forecasts/2026-12-29.json) are frozen and not yet scored.

## Has it been tried?

- On 27 December 2026 a fresh clone was installed on Windows with Python 3.12. `--demo` and `--validate` both
  ran without keys and gave the figures above.
- All 56 tests pass on the same machine.

**Not tried:** macOS, Linux, other Python versions, or a live run by anyone but the author.

## Limits

- **No social media.** None of the stock forums checked clearly allowed automated collection. Bluesky had no
  stated restriction, but no explicit licence for machine learning either, and a small test for one Hong Kong
  stock found little about its share price. Korean posts there were not properly tested. So sentiment comes
  from news only. Notes on each site are in [docs/sources.md](docs/sources.md).
- **The point forecast barely moves.** For 28 December it is 0.02% to 0.23% away from the last close,
  against a usual miss of 2% to 3%.
- **Sentiment labels are weak.** The local model matched one person's labels on 54 of 100 posts. A second
  labeller, an AI agent that could not see the first labels, matched that person on only 30.
- **News counts are a sample.** Each search returns at most 10 results, and the news for past days was
  collected afterwards.
- **Korean shares go ex-dividend on 29 December.** The model does not adjust for it.

The report lists every limit.

## Project layout

| Path | What is there |
|---|---|
| `run.py` | The commands above |
| `src/` | Collecting, cleaning, sentiment, model, price levels and report |
| `forecasts/` | Frozen forecasts, each with the exact prices it used and their SHA-256 |
| `data/demo/` | Saved prices and labels for the demo; no article text |
| `docs/sources.md` | What each site's terms say about automated collection |
| `tests/` | 56 tests, including checks that the model never sees future data |

## Author

Karmanya Singh ([Karmanya-Singh30](https://github.com/Karmanya-Singh30))

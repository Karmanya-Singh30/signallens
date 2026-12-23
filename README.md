# SignalLens

Next-trading-day close forecasts for five Hong Kong and five Korean stocks, using price history and news. No social source is used.

Status: in development. Nothing here is a result yet, and nothing here is investment advice.

## Run

Needs Python 3.12.

```
python -m venv .venv
.venv/Scripts/python -m pip install -r requirements.txt
.venv/Scripts/python run.py --demo
```

The demo uses the saved data in `data/demo` and writes `reports/index.html`. A live run (`run.py --live`) needs an Exa key in `.env` (see `.env.example`) and a local Ollama with `qwen2.5:3b`.

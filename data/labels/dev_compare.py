# Model choice: local models vs labels Claude gave the 30 dev items (NOT human labels).
import json, sys, time, yaml
sys.path.insert(0, ".")
from src import sentiment as s
MINE = ['neutral', 'bearish', 'unclear', 'bullish', 'bearish', 'bearish', 'bullish', 'neutral', 'bearish', 'bullish', 'neutral', 'bullish', 'bearish', 'bullish', 'bullish', 'neutral', 'bullish', 'neutral', 'neutral', 'bullish', 'bearish', 'unclear', 'unclear', 'neutral', 'unclear', 'unclear', 'bearish', 'bearish', 'bearish', 'bearish']
ids = json.load(open(s.DEV_IDS))
items = {(i["ticker"], i["url"]): i for i in map(json.loads, open(s.CLEAN, encoding="utf-8"))}
cfg = yaml.safe_load(open("config.yaml", encoding="utf-8"))
names = {t: v["name"] for m in cfg["markets"].values() for t, v in m["stocks"].items()}
for model in ("qwen2.5:3b", "qwen3.5:0.8b"):
    start = time.time()
    got = [s.ask(model, names[k[0]], k[0], items[tuple(k)]) for k in ids]
    exact = sum(a == b for a, b in zip(got, MINE))
    v = s.VALUE.get
    opposite = sum((v(a) or 0) * (v(b) or 0) < 0 for a, b in zip(got, MINE))
    same_sign = sum((v(a) or 0) == (v(b) or 0) for a, b in zip(got, MINE))
    print(model, f"exact {exact}/30 same-score {same_sign}/30 opposite {opposite} {(time.time()-start)/30:.1f}s/item")
    print(" ", {l: got.count(l) for l in s.LABELS})

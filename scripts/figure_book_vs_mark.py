"""Plot the recorded mark against the best bid and ask (docs/assets/book-vs-mark.png).
usage: python scripts/figure_book_vs_mark.py market.jsonl"""
import json
import sys
from datetime import UTC, datetime

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

rows = [json.loads(x) for x in open(sys.argv[1]) if '"mark"' in x]
rows = [r for r in rows if r.get("mark") and r.get("bids") and r.get("asks")]
t = [datetime.fromtimestamp(r["t"] / 1000, tz=UTC) for r in rows]
mark = [float(r["mark"]) for r in rows]
bid = [float(r["bids"][0]["price"]) for r in rows]
ask = [float(r["asks"][0]["price"]) for r in rows]
plt.rcParams.update({"font.family": "IBM Plex Sans", "font.size": 11})
fig, ax = plt.subplots(figsize=(10, 4.2), dpi=150)
ax.fill_between(t, bid, ask, color="#B9D6CF", step="post", label="resting book (best bid to best ask)")
ax.plot(t, mark, color="#0F6B5C", lw=1.6, label="mark price")
for s in ("top", "right"):
    ax.spines[s].set_visible(False)
ax.set_ylabel("BTCUSDC (mock USDC)")
ax.set_xlabel(f"UTC, {t[0]:%d %b %Y}, one public snapshot every ~10 s (n = {len(rows)})")
ax.legend(frameon=False, loc="upper left")
ax.set_title("The FairVenue TESTNET book trails the mark", loc="left", fontsize=13)
fig.tight_layout()
fig.savefig("docs/assets/book-vs-mark.png")
print("ok", len(rows))

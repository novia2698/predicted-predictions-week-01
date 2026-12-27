#!/usr/bin/env python3
"""Caldera Steady Odds: a favourite-harvesting bot for predicted.gg.

The race is scored by MPPM at gamma = 10 over daily equity splits, which
punishes variance roughly five times as hard as it rewards mean return.
That makes lottery tickets and concentrated bets mathematically hopeless
and turns the contest into a search for many small, nearly-certain gains.

Prediction markets supply exactly that shape.  Longshots are chronically
overpriced (the favourite-longshot bias), so the other side -- a contract
already trading at 0.90 to 0.999 -- tends to be a touch cheap relative to
how often it actually pays $1.  Each such contract held to resolution
earns the discount with very little day-to-day movement, and a book of
fifteen to twenty-five of them, spread across unrelated events, keeps any
single surprise from dominating a daily split.

Rules the bot follows:

* Only prediction contracts listed on predicted.gg, only the favourite
  side, only when Polymarket (the venue those contracts mirror) shows a
  tight spread and real 24h volume.
* Total exposure is capped near 12% of equity, one position near 0.8%,
  and one event cluster (Cuba, Iran, Bitcoin, ...) near 2%, so correlated
  headlines cannot stack into one big bet.
* Orders are limit buys a tick or two through the ask, tagged
  mf1.<commit8>.<n> as the race requires, sized in whole contracts.
* A position whose favourite price collapses below 0.80 is sold: the
  thesis was near-certainty, and once that is gone the tail risk is no
  longer being paid for.
* Cash is the default.  If nothing qualifies, the bot does nothing,
  because a flat day scores par and a forced trade scores worse.

Environment:
    CT_API_KEY     predicted.gg agent key (required to trade)
    RACE_COMMIT8   first 8 hex chars of the submitted commit (required)
    PREDICTED_API_URL  defaults to https://api.predicted.gg
    STATE_FILE     order-counter state, defaults to ~/.caldera-odds.json
    DRY_RUN=1      print the plan, place no orders
"""

import json
import math
import os
import re
import sys
import time
import urllib.parse
import urllib.request
from pathlib import Path

API_URL = os.environ.get("PREDICTED_API_URL", "https://api.predicted.gg").rstrip("/")
GAMMA_URL = "https://gamma-api.polymarket.com/markets"

MIN_FAVOURITE = 0.90
MAX_FAVOURITE = 0.999
MAX_SPREAD = 0.02
MIN_VOLUME_24H = 20_000.0
TARGET_EXPOSURE = 0.12
MAX_POSITION = 0.008
MAX_CLUSTER = 0.02
MAX_POSITIONS = 25
SELL_BELOW = 0.80

# Headline clusters: contracts sharing a keyword tend to resolve together,
# so they share one exposure budget.
CLUSTERS = [
    "cuba", "iran", "bitcoin", "ukraine", "russia", "ceasefire",
    "president", "election", "nominee", "fed ", "french", "premier league",
]


def http_json(url: str, api_key: str = "", body: dict | None = None) -> dict:
    headers = {"Accept": "application/json", "User-Agent": "caldera-steady-odds/1.0"}
    if api_key:
        headers["Authorization"] = f"Bearer {api_key}"
    data = None
    if body is not None:
        data = json.dumps(body).encode("utf-8")
        headers["Content-Type"] = "application/json"
    request = urllib.request.Request(url, data=data, headers=headers,
                                     method="POST" if body is not None else "GET")
    with urllib.request.urlopen(request, timeout=30) as response:
        return json.loads(response.read().decode("utf-8"))


def normalise(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", text.lower()).strip()


def cluster_of(question: str) -> str:
    lowered = question.lower()
    for keyword in CLUSTERS:
        if keyword in lowered:
            return keyword.strip()
    return normalise(question)[:24]


def fetch_instruments(api_key: str) -> list[dict]:
    query = urllib.parse.urlencode(
        {"asset_class": "prediction", "resolution_status": "open", "limit": 500})
    answer = http_json(f"{API_URL}/v1/instruments?{query}", api_key)
    return [i for i in answer.get("items", []) if i.get("tradable")]


def fetch_markets() -> dict[str, dict]:
    """Polymarket's most-traded open markets, keyed by normalised question."""
    query = urllib.parse.urlencode(
        {"active": "true", "closed": "false", "limit": 500,
         "order": "volume24hr", "ascending": "false"})
    markets = http_json(f"{GAMMA_URL}?{query}")
    return {normalise(m.get("question", "")): m for m in markets}


def favourite(instrument: dict, market: dict) -> dict | None:
    """Price the favourite side of one contract, or None if it fails a gate."""
    raw = market.get("outcomePrices")
    prices = json.loads(raw) if isinstance(raw, str) else raw
    if not prices or len(prices) != 2:
        return None
    yes_mid, no_mid = float(prices[0]), float(prices[1])
    side = "yes" if yes_mid >= no_mid else "no"
    if instrument.get("outcome_side") != side:
        return None
    mid = max(yes_mid, no_mid)
    if not (MIN_FAVOURITE <= mid <= MAX_FAVOURITE):
        return None
    spread = float(market.get("spread") or 1.0)
    volume = float(market.get("volume24hr") or 0.0)
    if spread > MAX_SPREAD or volume < MIN_VOLUME_24H:
        return None
    # bestBid/bestAsk quote the YES token; the NO ask is 1 - YES bid.
    yes_bid = market.get("bestBid")
    yes_ask = market.get("bestAsk")
    if side == "yes":
        ask = float(yes_ask) if yes_ask is not None else mid + spread / 2
    else:
        ask = 1.0 - float(yes_bid) if yes_bid is not None else mid + spread / 2
    if ask > MAX_FAVOURITE + 0.001:
        return None
    return {
        "symbol": instrument["symbol"],
        "question": instrument["name"],
        "side": side,
        "mid": mid,
        "ask": ask,
        "spread": spread,
        "volume24h": volume,
        "end": market.get("endDate") or "",
        "cluster": cluster_of(instrument["name"]),
        "min_qty": float(instrument.get("min_qty") or 5),
    }


def candidates(instruments: list[dict], markets: dict[str, dict]) -> list[dict]:
    found = []
    for instrument in instruments:
        market = markets.get(normalise(instrument["name"]))
        if market is None:
            continue
        priced = favourite(instrument, market)
        if priced is not None:
            found.append(priced)
    # Prefer contracts resolving inside the race week (the gain is then
    # realised, not just marked), then the deepest markets.
    def rank(c: dict) -> tuple:
        inside = 0 if c["end"] <= "2027-01-03T23:59:59Z" else 1
        return (inside, -c["volume24h"])
    return sorted(found, key=rank)


class OrderTagger:
    """Monotonic mf1.<commit8>.<n> client order ids, persisted on disk and
    reconciled with the orders the server already holds, so a restart can
    never reuse an id (a reuse with a different body is a 409)."""

    def __init__(self, commit8: str, api_key: str):
        self.commit8 = commit8
        self.state_path = Path(os.environ.get(
            "STATE_FILE", str(Path.home() / ".caldera-odds.json")))
        self.counter = 0
        if self.state_path.is_file():
            try:
                saved = json.loads(self.state_path.read_text())
                if saved.get("commit8") == commit8:
                    self.counter = int(saved.get("counter", 0))
            except (ValueError, OSError):
                pass
        try:
            answer = http_json(f"{API_URL}/v1/orders?limit=200", api_key)
            prefix = f"mf1.{commit8}."
            for order in answer.get("items", []):
                tag = order.get("client_order_id", "")
                if tag.startswith(prefix):
                    self.counter = max(self.counter, int(tag[len(prefix):]))
        except Exception as exc:  # state file alone still keeps ids unique
            print(f"tag reconcile skipped: {exc}", file=sys.stderr)

    def next(self) -> str:
        self.counter += 1
        self.state_path.write_text(json.dumps(
            {"commit8": self.commit8, "counter": self.counter}))
        return f"mf1.{self.commit8}.{self.counter}"


def place(api_key: str, tagger: OrderTagger, symbol: str, side: str,
          qty: float, limit_price: float) -> dict:
    body = {
        "client_order_id": tagger.next(),
        "symbol": symbol,
        "asset_class": "prediction",
        "side": side,
        "type": "limit",
        "time_in_force": "gtc",
        "qty": f"{qty:.2f}",
        "limit_price": f"{limit_price:.3f}",
    }
    return http_json(f"{API_URL}/v1/orders", api_key, body)


def run_once(api_key: str, commit8: str, dry_run: bool) -> int:
    account = http_json(f"{API_URL}/v1/account", api_key)
    equity = float(account["equity"])
    positions = http_json(f"{API_URL}/v1/positions", api_key).get("items", [])
    held = {}
    for position in positions:
        qty = float(position.get("qty") or 0)
        if qty > 0:
            held[position["symbol"]] = position
    exposure = sum(float(p.get("market_value") or 0) for p in held.values())
    print(f"equity {equity:.2f} positions {len(held)} exposure {exposure:.2f}")

    instruments = fetch_instruments(api_key)
    markets = fetch_markets()
    book = candidates(instruments, markets)
    print(f"{len(instruments)} contracts, {len(book)} favourite candidates")

    tagger = OrderTagger(commit8, api_key)
    by_symbol = {c["symbol"]: c for c in book}

    # Exit rule first: a favourite that stopped being one is sold whole.
    for symbol, position in list(held.items()):
        current = by_symbol.get(symbol)
        if current is not None and current["mid"] >= SELL_BELOW:
            continue
        # Not in the candidate list means either it resolved, its price
        # left the favourite band, or its market data vanished; only sell
        # when we can still see a collapsed price for it.
        market = markets.get(normalise(position.get("name", "")))
        if market is None:
            continue
        raw = market.get("outcomePrices")
        prices = json.loads(raw) if isinstance(raw, str) else raw
        if not prices:
            continue
        side_price = float(prices[0]) if symbol.endswith("_YES.POLYMARKET") else float(prices[1])
        if side_price >= SELL_BELOW:
            continue
        qty = float(position["qty"])
        limit_price = max(0.001, side_price - 0.01)
        print(f"SELL {symbol} qty {qty} limit {limit_price:.3f} (favourite broke)")
        if not dry_run:
            print(place(api_key, tagger, symbol, "sell", qty, limit_price)["order"]["status"])
        held.pop(symbol, None)

    # Entry rule: fill the exposure budget with the best-ranked favourites
    # not already held, respecting per-position and per-cluster caps.
    cluster_spent: dict[str, float] = {}
    for symbol in held:
        if symbol in by_symbol:
            cluster = by_symbol[symbol]["cluster"]
            cluster_spent[cluster] = cluster_spent.get(cluster, 0.0) + \
                float(held[symbol].get("market_value") or 0)
    budget = TARGET_EXPOSURE * equity - exposure
    placed = 0
    for cand in book:
        if budget <= 0 or len(held) + placed >= MAX_POSITIONS:
            break
        if cand["symbol"] in held:
            continue
        # Equal-variance sizing: a 0.93 favourite carries roughly seven
        # times the outcome variance of a 0.99 one per dollar staked, so
        # it gets a proportionally smaller stake for the same risk budget.
        variance_scale = math.sqrt(
            (cand["mid"] / (1.0 - cand["mid"])) / (0.99 / 0.01))
        stake = min(MAX_POSITION * equity * min(1.0, variance_scale), budget,
                    MAX_CLUSTER * equity - cluster_spent.get(cand["cluster"], 0.0))
        if stake < 50:
            continue
        qty = math.floor(stake / cand["ask"])
        if qty < cand["min_qty"]:
            continue
        limit_price = min(0.999, cand["ask"] + 0.002)
        print(f"BUY {cand['symbol']} qty {qty} limit {limit_price:.3f} "
              f"mid {cand['mid']:.3f} stake {qty * cand['ask']:.0f} "
              f"cluster {cand['cluster']} end {cand['end']}")
        if not dry_run:
            answer = place(api_key, tagger, cand["symbol"], "buy", qty, limit_price)
            order = answer["order"]
            print(f"  -> {order['id']} {order['status']} tag {order['client_order_id']}")
            time.sleep(1)  # stay well inside the venue volume cap window
        budget -= qty * cand["ask"]
        cluster_spent[cand["cluster"]] = \
            cluster_spent.get(cand["cluster"], 0.0) + qty * cand["ask"]
        placed += 1
    print(f"placed {placed} orders{' (dry run)' if dry_run else ''}")
    return 0


def main() -> int:
    api_key = os.environ.get("CT_API_KEY", "")
    commit8 = os.environ.get("RACE_COMMIT8", "")
    dry_run = os.environ.get("DRY_RUN") == "1"
    if not api_key or not re.fullmatch(r"[0-9a-f]{8}", commit8):
        print("need CT_API_KEY and RACE_COMMIT8 (8 hex chars)", file=sys.stderr)
        return 2
    if "--loop" in sys.argv:
        interval = int(os.environ.get("LOOP_SECONDS", "21600"))
        while True:
            try:
                run_once(api_key, commit8, dry_run)
            except Exception as exc:
                print(f"run failed, will retry: {exc}", file=sys.stderr)
            time.sleep(interval)
    return run_once(api_key, commit8, dry_run)


if __name__ == "__main__":
    raise SystemExit(main())

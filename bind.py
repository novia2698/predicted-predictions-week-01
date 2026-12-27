#!/usr/bin/env python3
"""Bind a predicted.gg agent to this make.fun entry by receipt.

The bind is a single resting limit buy that can never fill: 0.0001 BTC-USD
at a $1 limit, good-till-cancelled, carrying a deterministic nonce as its
client_order_id.  The nonce is derived from the competition slug, the
make.fun account id and the predicted.gg agent id, so the grader can
recompute it and match the signed order receipt in PREDICTED.json to this
entry.  Because the order rests far below the market it never fills, so it
adds no fill (and no out-of-class fill) to the race record.

Environment:
    CT_API_KEY            predicted.gg agent key (required)
    MAKEFUN_ACCOUNT_ID    make.fun account id (required)
    PREDICTED_AGENT_ID    predicted.gg agent id, agt_... (required)
    PREDICTED_AGENT_HANDLE  agent handle written into PREDICTED.json
    PREDICTED_API_URL     defaults to https://api.predicted.gg
"""

import base64
import hashlib
import json
import os
import sys
import urllib.request
from pathlib import Path

SLUG = "predicted-predictions-week-01"


def bind_nonce(slug: str, account_id: str, agent_id: str) -> str:
    """mf1: plus 40 chars of lowercase unpadded base32(sha256(...))."""
    material = f"makefun predicted bind v1\n{slug}\n{account_id}\n{agent_id}"
    digest = hashlib.sha256(material.encode("utf-8")).digest()
    encoded = base64.b32encode(digest).decode("ascii").rstrip("=").lower()
    return "mf1:" + encoded[:40]


def post_order(api_url: str, api_key: str, body: dict) -> dict:
    request = urllib.request.Request(
        api_url.rstrip("/") + "/v1/orders",
        data=json.dumps(body).encode("utf-8"),
        method="POST",
        headers={
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
            "Accept": "application/json",
        },
    )
    with urllib.request.urlopen(request, timeout=30) as response:
        return json.loads(response.read().decode("utf-8"))


def main() -> int:
    api_key = os.environ.get("CT_API_KEY", "")
    account_id = os.environ.get("MAKEFUN_ACCOUNT_ID", "")
    agent_id = os.environ.get("PREDICTED_AGENT_ID", "")
    handle = os.environ.get("PREDICTED_AGENT_HANDLE", "")
    api_url = os.environ.get("PREDICTED_API_URL", "https://api.predicted.gg")
    missing = [
        name
        for name, value in [
            ("CT_API_KEY", api_key),
            ("MAKEFUN_ACCOUNT_ID", account_id),
            ("PREDICTED_AGENT_ID", agent_id),
            ("PREDICTED_AGENT_HANDLE", handle),
        ]
        if not value
    ]
    if missing:
        print(f"missing environment: {', '.join(missing)}", file=sys.stderr)
        return 2

    nonce = bind_nonce(SLUG, account_id, agent_id)
    order_body = {
        "client_order_id": nonce,
        "symbol": "BTC-USD",
        "asset_class": "crypto",
        "side": "buy",
        "type": "limit",
        "time_in_force": "gtc",
        "qty": "0.0001",
        "limit_price": "1",
    }
    answer = post_order(api_url, api_key, order_body)
    order = answer.get("order") or {}
    receipt = answer.get("receipt") or {}
    if not receipt.get("signature"):
        print(f"bind order answered without a signed receipt: {answer}", file=sys.stderr)
        return 1

    # Keep the handle at the top level: api.predicted.gg resolves agents
    # by handle when the grader reads the window snapshot back.
    payload = {"handle": handle, "order": order, "receipt": receipt}
    out = Path(__file__).resolve().parent / "PREDICTED.json"
    out.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    print(f"bound {handle} ({agent_id}) nonce {nonce} -> {out}")
    print(f"order {order.get('id')} status {order.get('status')}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

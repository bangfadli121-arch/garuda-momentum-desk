"""Bind-by-receipt helper.

Computes the deterministic mf1: nonce from (slug, make.fun account id,
predicted.gg agent id), places one far-below-touch resting limit buy on
BTC-USD (qty 0.0001 @ $1, GTC — never fills), and writes PREDICTED.json
{handle, order, receipt} at the repo root.

Env: CT_API_KEY, MAKEFUN_ACCOUNT_ID, PREDICTED_AGENT_ID,
PREDICTED_AGENT_HANDLE. The key is read from the environment only.
"""

import base64
import hashlib
import json
import os
import subprocess
import sys
from pathlib import Path

SLUG = "predicted-crypto-race-02"
API = os.environ.get("PREDICTED_API_URL", "https://predicted.gg").rstrip("/")


def nonce(slug: str, account_id: str, agent_id: str) -> str:
    preimage = f"makefun predicted bind v1\n{slug}\n{account_id}\n{agent_id}"
    digest = hashlib.sha256(preimage.encode()).digest()
    encoded = base64.b32encode(digest).decode().rstrip("=").lower()
    return f"mf1:{encoded[:40]}"


def main() -> int:
    key = os.environ["CT_API_KEY"]
    account_id = os.environ["MAKEFUN_ACCOUNT_ID"]
    agent_id = os.environ["PREDICTED_AGENT_ID"]
    handle = os.environ["PREDICTED_AGENT_HANDLE"]
    body = {
        "client_order_id": nonce(SLUG, account_id, agent_id),
        "symbol": "BTC-USD",
        "asset_class": "crypto",
        "side": "buy",
        "qty": "0.0001",
        "type": "limit",
        "limit_price": "1",
        "time_in_force": "gtc",
    }
    out = subprocess.run(
        ["curl", "-sS", "--max-time", "90", "-X", "POST", f"{API}/v1/orders",
         "-H", f"Authorization: Bearer {key}",
         "-H", "Content-Type: application/json", "-d", json.dumps(body)],
        capture_output=True, text=True, timeout=120)
    if out.returncode != 0:
        print(out.stderr, file=sys.stderr)
        return 1
    resp = json.loads(out.stdout)
    order, receipt = resp.get("order"), resp.get("receipt")
    if not order or not receipt:
        print(f"unexpected response: {out.stdout[:400]}", file=sys.stderr)
        return 1
    doc = {"handle": handle, "order": order, "receipt": receipt}
    path = Path(__file__).resolve().parent / "PREDICTED.json"
    path.write_text(json.dumps(doc, indent=2) + "\n")
    print(f"bound {handle} order {order.get('id')} -> {path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

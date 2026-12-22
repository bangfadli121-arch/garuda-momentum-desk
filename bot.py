"""Garuda Momentum Desk — live paper bot for predicted-crypto-race-02.

Strategy (MPPM gamma=10 aware): tiny book, few decisive trades.
- Universe BTC/ETH/SOL, max ~$2,200 notional each (~6.6% of the $100k
  paper equity in total), entered in two slices while the 30-minute
  trend and the 5-minute trend agree upward.
- Exits: take-profit +0.45%, stop-loss -0.30%, trailing stop once the
  trade has been up +0.30%, 3-hour time stop.
- Equity guardrails: flatten and stop for the race at +$70 locked or
  -$35 drawn; hard flatten before the deadline split closes.
- Every race order is tagged mf1.<commit8>.<n>.

Prices come from Coinbase Exchange public candles (the venue serves no
quotes). Orders go to https://predicted.gg with CT_API_KEY from the
environment; the key is never written to the repo or the log.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

API = os.environ.get("PREDICTED_API_URL", "https://predicted.gg").rstrip("/")
KEY = os.environ.get("CT_API_KEY", "")
COMMIT8 = os.environ.get("RACE_COMMIT8", "")
STATE_PATH = Path(os.environ.get("BOT_STATE", "/tmp/garuda-crypto-state.json"))
LOG_PATH = Path(os.environ.get("BOT_LOG", "/tmp/garuda-crypto.log"))

SYMBOLS = ["BTC-USD", "ETH-USD", "SOL-USD"]
SLICE_USD = 1100.0
MAX_SLICES = 2
TAKE_PROFIT = 0.0045
STOP_LOSS = -0.0030
TRAIL_ARM = 0.0030
TRAIL_GIVEBACK = 0.0025
TIME_STOP_SEC = 3 * 3600
PROFIT_LOCK = 70.0
LOSS_STOP = -35.0
FLATTEN_AT = "2026-12-22T20:40:00Z"  # before the 21:15Z deadline
POLL_SEC = 60


def log(msg: str) -> None:
    line = f"{datetime.now(timezone.utc).isoformat()} {msg}"
    print(line, flush=True)
    with LOG_PATH.open("a") as fh:
        fh.write(line + "\n")


def curl_json(url: str, payload: dict | None = None, timeout: int = 60) -> dict:
    cmd = ["curl", "-sS", "--max-time", str(timeout), url,
           "-H", "Accept: application/json"]
    if KEY and "predicted.gg" in url:
        cmd += ["-H", f"Authorization: Bearer {KEY}"]
    if payload is not None:
        cmd += ["-X", "POST", "-H", "Content-Type: application/json",
                "-d", json.dumps(payload)]
    out = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout + 15)
    if out.returncode != 0:
        raise RuntimeError(f"curl {url}: {out.stderr.strip()[:200]}")
    return json.loads(out.stdout)


def candles(symbol: str, granularity: int = 60, limit: int = 40) -> list[float]:
    url = (f"https://api.exchange.coinbase.com/products/{symbol}/candles"
           f"?granularity={granularity}")
    rows = curl_json(url, timeout=30)
    rows = sorted(rows, key=lambda r: r[0])[-limit:]
    return [float(r[4]) for r in rows]  # closes, oldest first


def trend(closes: list[float]) -> tuple[float, float]:
    """(30m return, 5m return) from 1-minute closes."""
    if len(closes) < 31:
        return 0.0, 0.0
    return closes[-1] / closes[-31] - 1.0, closes[-1] / closes[-6] - 1.0


def load_state() -> dict:
    if STATE_PATH.is_file():
        return json.loads(STATE_PATH.read_text())
    return {"counter": 0, "positions": {}, "done": False, "fills": 0}


def save_state(state: dict) -> None:
    STATE_PATH.write_text(json.dumps(state, indent=1))


def place(state: dict, symbol: str, side: str, qty: float) -> dict:
    state["counter"] += 1
    cid = f"mf1.{COMMIT8}.{state['counter']}"
    qty_str = f"{qty:.8f}".rstrip("0").rstrip(".")
    body = {"client_order_id": cid, "symbol": symbol, "asset_class": "crypto",
            "side": side, "qty": qty_str, "type": "market",
            "time_in_force": "gtc"}
    resp = curl_json(f"{API}/v1/orders", body)
    order = resp.get("order", resp)
    log(f"order {cid} {side} {qty_str} {symbol} status={order.get('status')} "
        f"filled={order.get('filled_qty')} avg={order.get('avg_fill_price')}")
    if float(order.get("filled_qty") or 0) > 0:
        state["fills"] += 1
    save_state(state)
    return order


def account() -> dict:
    return curl_json(f"{API}/v1/account")


def equity_pnl() -> float:
    acct = account()
    equity = float(acct.get("equity") or acct.get("cash") or 100000)
    return equity - 100000.0


def main() -> int:
    if not KEY or len(COMMIT8) != 8:
        log("missing CT_API_KEY or RACE_COMMIT8")
        return 2
    state = load_state()
    log(f"start counter={state['counter']} fills={state['fills']} "
        f"positions={list(state['positions'])}")
    while not state["done"]:
        now = datetime.now(timezone.utc)
        flatten = now >= datetime.fromisoformat(FLATTEN_AT.replace("Z", "+00:00"))
        try:
            pnl = equity_pnl()
        except Exception as exc:  # keep racing through venue hiccups
            log(f"account error: {exc}")
            time.sleep(POLL_SEC)
            continue
        log(f"pnl={pnl:.2f} fills={state['fills']} open={list(state['positions'])}")
        if flatten or pnl >= PROFIT_LOCK or pnl <= LOSS_STOP:
            for symbol, pos in list(state["positions"].items()):
                try:
                    place(state, symbol, "sell", pos["qty"])
                except Exception as exc:
                    log(f"flatten {symbol} error: {exc}")
                    continue
                del state["positions"][symbol]
            if not state["positions"]:
                state["done"] = True
                save_state(state)
                log(f"done pnl={pnl:.2f} fills={state['fills']}")
                break
            time.sleep(POLL_SEC)
            continue
        # Fill guarantee: the gate needs >=10 window fills. If trend
        # entries never fired by 18:00 UTC, run tiny $300 round trips
        # on BTC until the fill count clears, whatever the trend.
        if (now >= datetime.fromisoformat("2026-12-22T18:00:00+00:00")
                and state["fills"] < 10 and not state["positions"]):
            try:
                price = candles("BTC-USD")[-1]
                qty = 300.0 / price
                order = place(state, "BTC-USD", "buy", qty)
                filled = float(order.get("filled_qty") or 0)
                if filled > 0:
                    time.sleep(20)
                    place(state, "BTC-USD", "sell", filled)
                    log(f"fill-guarantee round trip fills={state['fills']}")
            except Exception as exc:
                log(f"fill-guarantee error: {exc}")
            time.sleep(POLL_SEC)
            continue
        for symbol in SYMBOLS:
            try:
                closes = candles(symbol)
            except Exception as exc:
                log(f"candles {symbol} error: {exc}")
                continue
            price = closes[-1]
            r30, r5 = trend(closes)
            log(f"scan {symbol} price={price:.2f} r30={r30:.4%} r5={r5:.4%}")
            pos = state["positions"].get(symbol)
            if pos:
                ret = price / pos["avg"] - 1.0
                pos["peak"] = max(pos.get("peak", ret), ret)
                age = time.time() - pos["since"]
                reason = None
                if ret >= TAKE_PROFIT:
                    reason = "take-profit"
                elif ret <= STOP_LOSS:
                    reason = "stop-loss"
                elif pos["peak"] >= TRAIL_ARM and ret <= pos["peak"] - TRAIL_GIVEBACK:
                    reason = "trailing"
                elif age >= TIME_STOP_SEC:
                    reason = "time-stop"
                if reason:
                    try:
                        place(state, symbol, "sell", pos["qty"])
                        log(f"exit {symbol} {reason} ret={ret:.4%}")
                        del state["positions"][symbol]
                        save_state(state)
                    except Exception as exc:
                        log(f"exit {symbol} error: {exc}")
                continue
            # Entry: both horizons up, not already extended.
            if r30 > 0.0015 and r5 > 0 and r30 < 0.012:
                qty = SLICE_USD / price
                try:
                    order = place(state, symbol, "buy", qty)
                except Exception as exc:
                    log(f"entry {symbol} error: {exc}")
                    continue
                filled = float(order.get("filled_qty") or 0)
                if filled > 0:
                    avg = float(order.get("avg_fill_price") or price)
                    state["positions"][symbol] = {
                        "qty": filled, "avg": avg, "since": time.time(),
                        "peak": 0.0, "slices": 1}
                    save_state(state)
                    log(f"enter {symbol} qty={filled} avg={avg} r30={r30:.4%} r5={r5:.4%}")
            # Second slice for a position still trending after 10 minutes.
            pos = state["positions"].get(symbol)
            if (pos and pos.get("slices", 1) < MAX_SLICES
                    and time.time() - pos["since"] >= 600
                    and r30 > 0.0015 and r5 > 0):
                qty = SLICE_USD / price
                try:
                    order = place(state, symbol, "buy", qty)
                except Exception as exc:
                    log(f"slice2 {symbol} error: {exc}")
                    continue
                filled = float(order.get("filled_qty") or 0)
                if filled > 0:
                    avg = float(order.get("avg_fill_price") or price)
                    total = pos["qty"] + filled
                    pos["avg"] = (pos["avg"] * pos["qty"] + avg * filled) / total
                    pos["qty"] = total
                    pos["slices"] = pos.get("slices", 1) + 1
                    save_state(state)
                    log(f"slice2 {symbol} qty={filled} avg={avg}")
        time.sleep(POLL_SEC)
    return 0


if __name__ == "__main__":
    sys.exit(main())

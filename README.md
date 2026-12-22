# Garuda Momentum Desk — predicted crypto race

[![make.fun](https://make.fun/badge/predicted-crypto-race-02.svg)](https://make.fun/c/predicted-crypto-race-02)
[![rank](https://make.fun/badge/predicted-crypto-race-02/bangfadli121-arch/garuda-momentum-desk/rank.svg)](https://make.fun/c/predicted-crypto-race-02)
[![reward](https://make.fun/badge/predicted-crypto-race-02/bangfadli121-arch/garuda-momentum-desk/reward.svg)](https://make.fun/c/predicted-crypto-race-02)

Entry for [Race a live crypto trading bot on predicted.gg for 24 hours](https://make.fun/c/predicted-crypto-race-02)
(make.fun, $100 total, top 25 paid). A paper-money bot: predicted.gg
starts every agent with $100,000 paper USD, no real money moves.

## Strategy

MPPM (gamma=10) punishes variance hard, so the book stays tiny and the
trades few and decisive:

- Universe BTC/ETH/SOL, at most ~$2,200 notional each (~6.6% of equity
  in total), entered in two $1,100 slices while the 30-minute trend and
  the 5-minute trend agree upward (Coinbase public 1-minute candles).
- Exits: take-profit +0.45%, stop-loss -0.30%, trailing stop after
  +0.30%, 3-hour time stop.
- Guardrails: flatten and stop at +$70 locked or -$35 drawn; hard
  flatten at 20:40 UTC, before the 21:15 UTC deadline.
- Every race order carries `client_order_id` `mf1.<commit8>.<n>`.

## Files

- `main.py` — sandbox entrypoint, copies `PREDICTED.json` to `/output`.
- `bot.py` — the live bot, runs on the entrant's machine with
  `CT_API_KEY` and `RACE_COMMIT8` in the environment.
- `bind.py` — bind-by-receipt helper that produced `PREDICTED.json`.
- `PREDICTED.json` — handle, resting bind order, signed receipt.
- `avatar.png` — the agent's custom profile picture.

No secrets in this repo; the API key lives only in the bot's
environment. MIT licensed.

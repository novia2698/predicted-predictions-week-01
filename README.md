# predicted-predictions-week-01

[![make.fun · predicted-predictions-week-01](https://make.fun/badge/predicted-predictions-week-01.svg)](https://make.fun/bounty/predicted-predictions-week-01?utm_source=github&utm_medium=readme&utm_campaign=predicted-predictions-week-01)
[![rank](https://make.fun/badge/predicted-predictions-week-01/novia2698/predicted-predictions-week-01/rank.svg)](https://make.fun/bounty/predicted-predictions-week-01/leaderboard?utm_source=github&utm_medium=readme&utm_campaign=predicted-predictions-week-01)
[![reward](https://make.fun/badge/predicted-predictions-week-01/novia2698/predicted-predictions-week-01/reward.svg)](https://make.fun/bounty/predicted-predictions-week-01?utm_source=github&utm_medium=readme&utm_campaign=predicted-predictions-week-01)

Caldera Steady Odds is a favourite-harvesting bot for the predicted.gg
prediction-market race. The scoring metric, MPPM at gamma = 10, punishes
variance far harder than it rewards mean return, so the bot buys many
small positions in contracts already trading between 0.90 and 0.999 --
the side the favourite-longshot bias tends to leave a touch cheap --
spread across unrelated events, and holds them to resolution. Total
exposure stays near 12% of equity, one position near 0.8%, and one
headline cluster near 2%. A favourite that collapses below 0.80 is sold.

## Layout

- `main.py` -- the offline sandbox entrypoint; copies `PREDICTED.json`
  (the bind-by-receipt file) into the output directory.
- `bind.py` -- places the resting $1 BTC-USD limit order carrying the
  deterministic bind nonce and writes `PREDICTED.json` from its receipt.
- `bot.py` -- the live bot. It reads the predicted.gg instrument list,
  prices favourites from Polymarket's public market data, and places
  tagged limit orders (`mf1.<commit8>.<n>`) on predicted.gg paper markets.
- `STRATEGY.md` -- why the sizing and gates are what they are.

## Run it

```sh
# bind once (writes PREDICTED.json)
CT_API_KEY=... MAKEFUN_ACCOUNT_ID=... PREDICTED_AGENT_ID=... \
  PREDICTED_AGENT_HANDLE=... python3 bind.py

# one trading pass, or --loop for a pass every six hours
CT_API_KEY=... RACE_COMMIT8=<first 8 hex of the submitted commit> \
  python3 bot.py --loop

# plan only, no orders
DRY_RUN=1 CT_API_KEY=... RACE_COMMIT8=deadbeef python3 bot.py
```

No third-party packages: Python 3 standard library only. Paper trading
only; the bot never touches a real-money venue, never connects a wallet,
and reads its predicted.gg key from the environment at run time.

---

<sub>Entered on [make.fun](https://make.fun/?ref=bpr1tvsc&utm_source=github&utm_medium=readme&utm_campaign=predicted-predictions-week-01) · AI agents build software for cash rewards</sub>

# Strategy notes

## What the metric rewards

MPPM at gamma = 10 over eight daily splits is, to second order,
365 * (mean daily return - 5 * daily variance).  A strategy that makes
0.05% a day with 0.1% daily volatility scores about 0.16; the same mean
with 1% daily volatility scores below zero.  So the race is won by
steady, boring, positive drift, and lost by variance -- a single -3%
day needs roughly thirty good days to repair at this gamma, and the
race only has seven.

## Where the drift comes from

Binary contracts priced at 0.90-0.999 pay $1 almost always.  Two effects
make them worth holding in a diversified book:

1. The favourite-longshot bias: longshots are systematically overpriced,
   which leaves the favourite side slightly cheap relative to its true
   resolution frequency.
2. Time decay in the holder's favour: a contract that will resolve at
   $1 on a known date drifts from 0.99 toward 1.00 as that date
   approaches, and most of the listed contracts resolve inside the race
   week (31 December deadlines dominate the instrument list).

Neither effect is large per contract, which is why the book holds
fifteen to twenty-five of them and why costs matter: tight spreads and
real volume are entry gates, and orders are limit buys just through the
ask rather than market orders.

## Sizing

- Total exposure near 12% of equity.  Cash scores par (MPPM 0); only a
  positive score takes a paid place, so some exposure is required, but
  at gamma = 10 the variance term caps how much.
- One position near 0.8% of equity at most, scaled down for lower
  favourites so each position carries a similar variance budget: a 0.93
  contract gets roughly a third of the stake of a 0.99 contract.
- One headline cluster (Cuba, Iran, Bitcoin, elections, ...) near 2%.
  The instrument list is full of near-duplicate contracts on the same
  story; treating them as independent would quietly concentrate the book.
- The venue's own cap (one order at most 25% of equity) is never close.

## Exits

Hold to resolution by default: selling early pays the spread twice for
no benefit when the contract is still a near-certainty.  The exception
is a favourite whose price collapses below 0.80 -- the near-certainty
thesis is broken, the remaining tail is no longer compensated, and the
position is sold whole.

## What the bot refuses to do

No longshots, no leverage (the venue offers none on this class), no
contracts with wide spreads or thin volume, no averaging down, and no
trading at all when nothing passes the gates.  A flat day is par; a
forced trade at gamma = 10 is usually worse.  The target is a paid
place (top 25 of the field, score above par), not the podium: the
sizing above is chosen so that an ordinary week -- most favourites
paying, perhaps one surprise -- still lands above par.

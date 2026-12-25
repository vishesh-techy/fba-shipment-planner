# How it decides

The long version of the table in the README. All of it lives in three short files: `fba_planner/forecast.py`, `fba_planner/planner.py` and `fba_planner/aged.py`. The numbers that drive it are in `config/policy.yaml`.

## 1. The forecast

```
forecast for a future day = recent level x month index x yearly trend
```

I kept it simple on purpose, so every number can be checked by hand.

| Part | How it's worked out | Why |
|---|---|---|
| Level | Average daily sales over the last 8 weeks, with season and trend taken out | Recent enough to follow the SKU, long enough not to chase one good week |
| Stockout days | Skipped | A day with nothing to sell has zero sales, not zero demand. Count it and the forecast learns to order less after every stockout |
| Month index | Each month's sales against its own year's average. The median of the last 1 to 3 years | A sea order placed in October gets sold in December. The median stops a one-off spike from looking like a season |
| Trend | The last 26 weeks against the same 26 weeks a year before | Sea stock is sold 2 to 3 months from now. A SKU growing 30% a year is 5% bigger by then |
| Forecast error | The forecast is replayed on past dates and compared with what really sold over one sea lead time | Safety stock is built from this number, so it should be measured, not assumed |

The baseline uses `method: trailing` instead, a flat 4-week average. That's the forecast most reactive shippers run in their head. It's also why they order too much after a peak and too little before one.

## 2. Sea: top the pipeline up to a target

Sea gets booked every `sea_every_days` (14 in the demo). On a booking day, for each SKU:

```
window   = sea lead time + days until the next booking
target   = forecast demand over the window
         + floor   (min_cover_days of demand: stock that should never be sold into)
         + safety  (safety_z x how much the forecast and the transit time swing)

sea order = target - (on hand + already on the way + air ordered today)
```

Then three checks:

- **Ceiling.** The target is capped at `max_cover_days` (150) of forecast demand. So nothing gets ordered that the forecast says will still be sitting there on day 181. That's also about the size of Amazon's capacity limit.
- **Whole cartons.** Quantities round up to a full carton. They round down if rounding up would break the ceiling.
- **No crumbs.** A line smaller than `min_sea_line_days` (7) of sales waits for the next booking.

## 3. Air: a bridge, decided at the last moment

Air is checked every `review_every_days` (7). The planner projects the stock day by day, using what's on hand and what's on the way. Then it asks one question:

> In the days that only a plane sent **today** can reach, does stock fall below `trigger_cover_days` (14) of demand?

"Only a plane sent today can reach" means from the day air would land, till the day next week's air could land. A gap further out than that is left alone. Next week's review can still fix it, and by then the forecast may have changed or a late vessel may have turned up.

If the answer is yes:

- **How much.** Just enough to keep 14 days of cover till the next sea landing, looking 21 days ahead at most (`bridge_days`). Not a month of stock.
- **Margin check.** If flying a unit costs more than the unit earns, it isn't flown. The plan says so and takes the stockout.

## A worked example: PH-STAND-AL

In the demo plan the phone stand went viral two weeks before the planning day.

| | |
|---|---|
| On hand | 4,720 units |
| Forecast | about 331 a day |
| Already on the way by sea | 11,040 units, landing in 27 days |
| Lane CN-US | air 9 days, sea 40 days (planned) |

With no new orders, stock is down to 1,587 on day 8 and at zero from day 13 till the sea shipment lands on day 27. That gap starts inside the week only today's plane can reach, so air is triggered.

- **Air: 8,720 units.** That keeps 14 days of cover right up to the day-27 sea landing. Air costs $0.84 a unit against $0.24 by sea, on a $5.99 margin, so it passes the margin check.
- **Sea: 11,760 units.** The window is 40 + 14 = 54 days. Demand over the window 17,480 + floor 11,157 + safety 7,590 = target 36,227. On hand and on the way is 15,760, plus the 8,720 by air, which leaves 11,760 after carton rounding.

Now compare DR-ORG-8 in the same plan. It's about to run out too. But flying it costs $5.91 against $1.73 by sea, a premium of $4.18 on a product that earns $1.96 after sea freight. So it isn't flown.

## 4. Aged stock

FBA stock sells first in, first out. For every lot on hand, `aged.py` checks whether the forecast sells it before it turns 181 days old. Whatever is left gets priced at each monthly snapshot, with the fee table that's in force on that date (`config/fba_rules.yaml`).

| What it finds | What it suggests |
|---|---|
| Units already past 180 days | Clear now: markdown, outlet deal or removal |
| Units that will turn 181 within 90 days | Sell down before the date shown |
| More than 150 days of cover, nothing old yet | Hold replenishment |

The planner's side of this is the ceiling in section 2, it won't add stock to a SKU that already has more than 150 days of cover.

## 5. The backtest

`simulate.py` replays the last 52 weeks one day at a time, after 12 warm-up weeks:

1. Shipments that land today become sellable.
2. On a planning day the policy sees sales up to yesterday and decides.
3. The day's demand is sold if there's stock. What can't be sold is lost.
4. Sea shipments take the planned legs plus 0 to 10 random days, and 8% of them are held another 7 to 14 days. Air takes 8 days plus 0 to 2.
5. The planner only finds out a shipment's real landing date about 10 days before the planned one. Till then it plans on the planned date.

Both policies get the same demand and the same delays. And `decide()` is the same function the weekly plan uses, so the backtest tests the real rules.

# Amazon FBA shipment planner

A planner for Amazon FBA stock that sends almost everything by sea. Each week it says what to ship by sea, what really has to fly, and which stock is getting too old to keep.

I made it to work out one question. Say a company ships about 60% of its FBA stock by sea and 40% by air, and wants to get to 90 to 95% sea. What actually has to change?

Air costs 3 to 4 times as much, but it lands in about a week. Sea is cheap and takes 5 to 7 weeks. So nobody really chooses air, it's what happens when the sea order was too small or too late. That makes it a planning problem, not a freight problem.

Everything here runs on made-up data. The SKUs, sales, freight rates and transit times are all invented.

<!-- Screenshots live in docs/screenshots/, regenerate with: python -m fba_planner report && python scripts/make_screenshots.py -->

## What's real and what's simulated

- **Real:** the planning rules (the forecast, the sea target, when air is allowed) and the FBA storage rules they work inside. The FBA rules are from public sources, listed in [docs/fba-inventory-rules.md](docs/fba-inventory-rules.md).
- **Simulated:** everything else. 12 made-up products, four years of fake daily sales, and two example lanes (India to US, China to US) with example rates and transit days.
- **AI-assisted:** the code was written with AI assistance.

## Air vs sea

| | Air | Sea |
|---|---|---|
| Cost | About 3 to 4 times sea, per unit | Cheapest |
| Time | 7 days, plus 1 day to get checked in at Amazon | 5 to 7 weeks, over 6 or 7 legs |
| Size | Any | A full container, or a shared one (LCL) |
| Good for | Sudden demand, covering a gap | Everything you can plan |

## How it decides

| Decision | When | What it does |
|---|---|---|
| Sea top-up | Every 2 weeks, for every SKU | Tops the pipeline up to: sales over the sea lead time + 35 days that should never be sold into + safety stock |
| Air bridge | Stock would fall under 14 days of cover before any sea shipment can land | Flies just the gap. Not a month of stock |
| No air | Flying a unit costs more than the unit earns | Takes the stockout and says so |
| No order | There's already more than 150 days of stock | Nothing, so it doesn't sit past day 181 |
| Aged stock | A lot on hand won't sell before it turns 181 days old | Suggests a promo, a price cut or a removal |

A few things I wanted it to get right:

- **A stockout day is not a zero-demand day.** The forecast skips days when there was nothing to sell. Otherwise every stockout teaches it to order less.
- **Sea stock gets sold 2 to 3 months later.** So the forecast uses the month of the year and the yearly trend, not just last month's sales.
- **Safety stock is measured, not guessed.** It replays the forecast on past dates and checks how wrong it was over one sea lead time.
- **Air waits till the last moment.** It only flies if the gap falls in the week that only today's plane can reach. Anything later can still be fixed next week.
- **Every line comes with its reason**, so you can disagree with it.

The formulas and one worked example are in [docs/how-it-decides.md](docs/how-it-decides.md).

## What the demo shows

The backtest replays the last 52 weeks of fake demand twice. Once the reactive way (the baseline), once with the planner. Same demand, same transit delays, same customs holds.

| Measure | Baseline (reactive) | Planned (sea first) |
|---|---|---|
| Sea share of units shipped | 60.9% | 98.7% |
| Units shipped by air | 189,940 | 6,578 |
| Freight cost | $655,054 | $339,436 |
| Freight cost per unit shipped | $1.35 | $0.65 |
| Demand filled | 100.0% | 100.0% |
| SKU-days under 28 days of supply | 251 | 276 |
| FBA storage cost | $111,182 | $122,703 |
| Unit-months of stock older than 180 days | 13,995 | 0 |
| Average stock at FBA, at cost | $342,568 | $356,024 |
| Average stock in transit, at cost | $211,449 | $325,265 |
| Freight + storage + lost margin | $766,237 | $462,139 |

> Run `python -m fba_planner backtest` to print the table above to your terminal, or `python -m fba_planner report` to get the same thing as an HTML page with charts.

Before you read too much into it:

- **The baseline is a model, not a measurement.** I tuned it till it landed near 60/40: one sea booking a month sized on a 4-week average, and three weeks of stock by air whenever cover drops under 21 days.
- **Sea first isn't free.** About $114,000 more stock is sitting on the water at any time, and storage is about $11,500 a year higher. Freight drops by about $316,000.
- **98.7% is better than real life.** The demo has demand spikes, late vessels and customs holds. It doesn't have late suppliers, failed inspections or new launches. 90 to 95% is the honest target.

## This week's plan

`python -m fba_planner plan` reads the current stock and what's already on the way, and says what to ship, how, and why.

> Run `python -m fba_planner plan` to print the table above to your terminal, or `python -m fba_planner report` for the HTML version with a stock projection chart.

I set up the fake stock position so every case shows up once:

- **Most SKUs:** a sea top-up and nothing by air.
- **PH-STAND-AL** went viral two weeks ago. It runs out 14 days before the next sea shipment lands, so 8,720 units fly to cover exactly that gap.
- **DR-ORG-8** is about to run out too. But it's bulky and low margin, flying it costs more than it earns, so the plan takes the stockout.
- **JT-TOTE-L** and **WC-CLOCK-12** already have more than 150 days of stock. Nothing is ordered.
- **CD-SET-3** just had its Christmas peak. The forecast knows January is slow, so nothing is ordered. A plain 4-week average would have ordered a lot.

This first plan is only 86% sea, under the 90% target. It starts from a reactive stock position and has to fill the sea pipeline first.

## Aged stock

`python -m fba_planner aged` checks every lot on hand against the forecast, oldest first, and flags what will still be there on day 181.

> Run `python -m fba_planner aged` to print this table to your terminal.

About the fees: the storage table uses Amazon's US rates for standard-size items, both the 2026 one and the new one that starts on 1 February 2027. I took the numbers from a summary of Amazon's fee pages, not from Seller Central itself. Check them for your own size tier before using this on real stock. The low-inventory fee isn't priced at all, the backtest only counts the days a SKU sat under 28 days of supply.

## Run it

Python 3.10 or newer.

```bash
git clone https://github.com/vishesh-techy/fba-shipment-planner.git
cd fba-shipment-planner
pip install -r requirements.txt

python -m fba_planner report      # runs everything, writes output/report.html
python -m fba_planner plan        # this week's plan, per SKU and per lane
python -m fba_planner aged        # stock that's old or about to turn 181 days
python -m fba_planner backtest    # replays 52 weeks, baseline vs planner
python -m fba_planner lanes       # lead times, sea legs, rates and the pre-shipment checklist
pytest                            # 29 tests
```

The results of the last run on the demo data are already in `output/`, so you can open `output/report.html` without running anything.

## How it fits together

| File | What it does |
|---|---|
| `fba_planner/forecast.py` | The forecast: recent level x month of the year x yearly trend |
| `fba_planner/planner.py` | The sea and air decision for one SKU, and the weekly plan |
| `fba_planner/aged.py` | Storage fees by age, and lots about to turn 181 days |
| `fba_planner/simulate.py` | The 52-week backtest |
| `fba_planner/freight.py` | Air chargeable weight, LCL against full containers |
| `fba_planner/report.py` | The charts and `report.html` |
| `config/lanes.yaml` | Air and sea for each lane: legs, delays, rates, checklist |
| `config/policy.yaml` | The planning rules, for the planner and for the baseline |
| `config/fba_rules.yaml` | Amazon's storage fees by age and the 28-day threshold |
| `scripts/generate_demo_data.py` | Builds the fake data (seeded, so you get the same numbers every time) |
| `scripts/make_screenshots.py` | Retakes the screenshots in this README from `report.html` |
| `tests/` | 29 tests for the forecast, the freight maths, the decision rules, the fees and the backtest |

The backtest and the weekly plan call the same `decide()` function. So what gets tested is what would get shipped.

## Use your own data

Swap the four files in `data/` and keep the column names. Add `--data my_folder` before the command if you'd rather keep them somewhere else.

| File | One row per | Columns |
|---|---|---|
| `skus.csv` | SKU | `sku, name, lane, price, unit_cost, amazon_fees, weight_kg, length_cm, width_cm, height_cm, carton_qty` |
| `sales_history.csv` | SKU per day, no gaps | `date, sku, units, in_stock` (`in_stock` is 0 on days it couldn't be bought) |
| `inventory_lots.csv` | Receipt still on hand at FBA | `sku, received_date, units` |
| `inbound_shipments.csv` | Shipment on the way | `shipment_id, sku, mode, units, ship_date, eta` |

The plan needs at least 18 months of sales for the trend, and two years or more for a month index you can trust. The backtest needs 27 months. Then put your own lanes and rates in `config/lanes.yaml`.

## What I learned

- Air is mostly a symptom. In the demo the reactive way never ran out of stock either, it just paid almost double in freight to stay safe.
- The expensive mistakes come after a peak. In the baseline all 13,995 unit-months of aged stock are one product, the candle set. A 4-week average kept ordering at Christmas speed, the month index knew January is slow.
- Sea first needs cash before it saves any. The pipeline has to be filled with about $114,000 more stock on the water, the freight saving comes after that.
- The first plan is always the ugly one. You can't judge a sea-first policy on week one, the pipeline has to fill first.

## What it doesn't do

- One FBA destination per lane. No split shipments, no AWD, no third-party warehouse in between.
- Duties, inbound placement fees and fulfilment fees are left out.
- The forecast is simple on purpose. It doesn't know about a promotion you've planned, you'd have to raise the forecast yourself.
- The backtest assumes the supplier always ships on the day it's asked.

## More detail

- [docs/how-it-decides.md](docs/how-it-decides.md): the forecast, the sea target, the air rule, a worked example
- [docs/logistics-rules.md](docs/logistics-rules.md): the sea legs, delays, containers, how often to book, the country checklist
- [docs/fba-inventory-rules.md](docs/fba-inventory-rules.md): the FBA rules it works inside, with sources

## Related

- [amazon-inventory-sync](https://github.com/vishesh-techy/amazon-inventory-sync): Stockroom, a small inventory system that syncs with a mock of Amazon's SP-API and flags ageing FBA stock.

## Notes

Products, sales, freight rates and transit times are all made up. The results describe the demo, not a real business. This project is not affiliated with or endorsed by Amazon.

Vishesh Gyanchandani · [LinkedIn](https://www.linkedin.com/in/vishesh-gyanchandanii) · vigyan86@gmail.com

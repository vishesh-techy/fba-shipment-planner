# Logistics rules

What the planner assumes about moving the goods, and where to change each assumption. Every rate and transit time here is a demo value from `config/lanes.yaml`.

## Air vs sea

| | Air | Sea |
|---|---|---|
| Lead time | 7 days in transit + 1 day to get checked in at Amazon | 35 to 48 days over 6 or 7 legs |
| Lead time used for planning | 9 days (the average delay is added) | 40 to 53 days |
| Cost in the demo | 3.2 to 4.7 times the sea cost per unit | Cheapest |
| Billed on | Chargeable kg: real weight or volume / 6000, whichever is bigger | Cubic metres (LCL), or a flat price per container |
| Use it for | A gap sea can't reach in time | Everything else |

## A sea route, leg by leg

Which legs there are depends on the two countries: the port it loads at, whether the vessel changes at a hub, and what customs wants at each end. I wrote every leg down because every leg is a place where days get added.

**IN-US: Nhava Sheva to the US East Coast, 48 days**

| Days | Leg |
|---|---|
| 5 | Factory to port, export clearance |
| 3 | Vessel cut-off and loading |
| 6 | Ocean: Nhava Sheva to Colombo (transshipment) |
| 22 | Ocean: Colombo to New York / New Jersey |
| 4 | US customs clearance and port pickup |
| 3 | Truck to the Amazon fulfilment centre |
| 5 | Amazon check-in till it's sellable |

**CN-US: Yantian to the US West Coast, 35 days**

| Days | Leg |
|---|---|
| 3 | Factory to port, export clearance |
| 3 | Vessel cut-off and loading |
| 16 | Ocean: Yantian to Los Angeles / Long Beach |
| 4 | US customs clearance and port pickup |
| 4 | Truck or rail to the Amazon fulfilment centre |
| 5 | Amazon check-in till it's sellable |

`python -m fba_planner lanes` prints these from the config.

### Delays

- `delay_days: [0, 10]` is the normal spread. The planner plans on the average (5 extra days) and covers the rest with safety stock.
- `hold_chance: 0.08` with `hold_days: [7, 14]` is the odd customs exam or rolled booking. These aren't planned for. Safety stock takes most of them, an air bridge covers the rest.

Measure both from your own shipment history. They matter more than the transit time on the quote, because late sea freight is the main reason people end up flying.

## LCL or a container

For each lane and booking, `freight.sea_cost()` prices the total volume the cheapest way: full containers, LCL, or a mix. The plan prints what it picked, for example `1 x 40HQ (93% full)` or `1 x 20GP + LCL 7.9 CBM`.

### How often to book sea

Fewer, bigger bookings fill containers and cost less per unit. But each order has to last longer, so more stock sits at FBA. This is the demo backtest with the planner, changing only `sea_every_days`:

| Sea booking | Sea share | Freight | Sea cost per unit | FBA storage | Average stock at FBA |
|---|---|---|---|---|---|
| Weekly | 98.5% | $367,381 | $0.70 | $111,556 | $320,805 |
| Every 2 weeks (default) | 98.7% | $339,436 | $0.64 | $122,703 | $356,024 |
| Every 4 weeks | 99.0% | $296,212 | $0.55 | $142,652 | $413,501 |

With the demo rates, booking every four weeks comes out cheapest overall. With your own rates and cost of capital the answer could be different. Change the setting and run `python -m fba_planner backtest`.

## The rules the planner sticks to

| Rule | Setting | Why |
|---|---|---|
| Sea is the default | n/a | It's the cheap one |
| Air only for a gap inside the next review period | `air.trigger_cover_days` | A later gap can still be fixed next week |
| Air is the gap, not a lot | `air.bridge_days`, `air.lot_cover_days: 0` | A month of stock by air is how 60/40 happens |
| No air when the premium is more than the margin | `air.margin_check` | Flying a unit at a loss is worse than missing the sale |
| At least 35 days of cover at FBA | `min_cover_days` | Amazon's 28-day low-inventory threshold, plus a week |
| Never more than 150 days of cover in the pipeline | `max_cover_days` | Storage steps up at day 181 |
| Whole cartons only | `carton_qty` in `skus.csv` | Amazon receives cartons |
| No tiny sea lines | `min_sea_line_days` | A few units aren't worth a line on the booking |

How much the result moves when you change them, from the demo backtest:

| Change | Sea share | What else moves |
|---|---|---|
| `air.trigger_cover_days` 7 / 14 / 21 | 99.8% / 98.7% / 97.0% | No lost sales in any of the three |
| `min_cover_days` 28 / 35 / 42 | 97.9% / 98.7% / 99.6% | SKU-days under 28 days of supply 474 / 276 / 194, storage $106,724 / $122,703 / $138,541 |

## Before a shipment moves: the country checklist

Every lane in `config/lanes.yaml` has a `compliance` list, and `python -m fba_planner lanes` prints it as a checklist. The demo has:

- **India export:** IEC registered, shipping bill filed, invoice and packing list match the cartons.
- **China export:** export declaration filed by a licensed exporter or agent.
- **US import:** you or your agent are the Importer of Record, with a customs bond. Amazon doesn't act as the importer for FBA shipments.
- **US sea freight:** Importer Security Filing (ISF 10+2) lodged at least 24 hours before loading at origin.
- **Duty:** HTS code and duty rate confirmed per SKU for the ship date. Rates change and aren't modelled here.
- **Amazon inbound:** shipment created in Seller Central before dispatch, FBA box labels on every carton.

This is a planning checklist, not legal advice. Check every item with your customs broker or freight forwarder, for your own products and dates.

## Adding a lane

Copy a block in `config/lanes.yaml`, give it a new code, fill in the legs, rates and checklist, and put that code in the `lane` column of `skus.csv`. That's it, nothing else needs to change.

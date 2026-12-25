# The FBA inventory rules it works inside

US marketplace, checked on 25 December 2026. Amazon changes these every year, usually announcing in the autumn for the next January and February. So check the rates for your own size tier and category in Seller Central before you trust any dollar figure here. The copy the code reads is `config/fba_rules.yaml`.

The short version: Amazon charges you for holding **too little** and for holding it **too long**. The planner tries to keep every SKU between the two.

## Too little: the low-inventory-level fee

| | Rule |
|---|---|
| Till 31 Jan 2027 | Charged when days of supply are under 28 on both the 30-day and the 90-day sales rate. Measured per FNSKU since January 2026 |
| From 1 Feb 2027 | Charged only when stock is under 28 days of supply, measured against shipments in the four weeks before and the four weeks after the assessment date |

**In the planner:** `min_cover_days: 35` in `config/policy.yaml`. The sea target includes 35 days of demand that should never be sold into, with safety stock on top. The backtest counts "SKU-days under 28 days of supply" using the 30-day and 90-day test.

## Too long: storage by age

Storage is charged per cubic foot per month, and the rate goes up with the age of the stock. Standard-size, non-apparel, January to September:

| Age of stock | Till 31 Jan 2027 (base fee + aged inventory surcharge) | From 1 Feb 2027 (one age-based rate) |
|---|---|---|
| 0 to 180 days | $0.78 | $0.78 |
| 181 to 210 days | $1.28 | $2.78 |
| 211 to 240 days | $1.78 | $2.78 |
| 241 to 270 days | $2.28 | $2.78 |
| 271 to 365 days | $6.23 to $6.68 | $6.68 |
| 366 to 455 days | $7.68, or $0.30 a unit on top of base storage if that's higher | same |
| 456 days and over | $8.68, or $0.35 a unit on top of base storage if that's higher | same |

October to December adds $1.62 per cubic foot at every age.

What changes on 1 February 2027:

- The aged inventory surcharge stops being a separate line. It's folded into one monthly storage rate that depends on age.
- The storage utilization surcharge (it applied above a 22-week utilization ratio) is removed.
- Stock that turns in under six months pays the same or less. Stock aged 181 to 270 days pays more than before.

**In the planner:**

- `max_cover_days: 150` stops the sea target from adding stock the forecast says will still be there on day 181.
- `python -m fba_planner aged` checks every lot on hand, first in first out, against the forecast. It reports what will cross 181 days and what that costs over the next six monthly snapshots. It picks the fee table by date, so a snapshot on 15 January 2027 uses the old table and one on 15 February 2027 uses the new one.

## Capacity limits

Amazon sets a monthly capacity limit per storage type. Stock on hand and shipments already created both count against it, and recent guidance put the limit at roughly five months of sales.

**In the planner:** the 150-day ceiling keeps on-hand plus inbound under five months of forecast demand per SKU. Your real limit is in the Capacity Monitor in Seller Central, the planner doesn't read it.

## Not modelled

- Fulfilment fees (up $0.19 a unit on average from 15 January 2027) and referral fees. Put your per-unit Amazon fees in `skus.csv`.
- Inbound placement fees and inbound defect fees.
- The dollar amount of the low-inventory-level fee. The backtest counts days of exposure instead.
- Size tiers other than standard-size, and apparel rates.

## Sources

- Amazon Seller Forums, "2027 Updates to US Referral and Fulfillment by Amazon fees": https://sellercentral.amazon.com/seller-forums/discussions/t/bc3deccc-28c6-47c1-ade3-9fbed1f29316
- Amazon Seller Central, "Monthly inventory storage fees": https://sellercentral.amazon.com/gp/help/external/53921
- Chain Store Age, summary of the 2027 FBA fee changes: https://chainstoreage.com/amazon-increase-streamline-shipping-and-logistics-fees-2027
- Onramp Funds, 2027 storage rates by inventory age (where the rate table above comes from): https://www.onrampfunds.com/resources/amazon-fba-fee-changes-slow-stock
- Feedvisor, aged inventory surcharge rates for 2026: https://www.feedvisor.com/university//Long_Term_Storage_Fees
- Red Stag Fulfillment, how the low-inventory-level fee is triggered: https://redstagfulfillment.com/amazon-low-inventory-level-fee/
- EcomEngine, FBA capacity limits: https://www.ecomengine.com/blog/fba-capacity-limits

The rate table comes from a summary of Amazon's fee pages, not from Seller Central directly. Treat it as a starting point.

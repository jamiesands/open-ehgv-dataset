# TMS daily file format

`raw/<tms.daily_file>` is JSON, keyed by the truck's registration as used in `config.yaml`:

```json
{
  "AB12CDE": {
    "trips":  {"2026-11-24": [2, 27, 17, 23629.0, 16429.0]},
    "orders": {"2026-11-24": [18, 12, 10]}
  }
}
```

`trips` values, per day (trips grouped by the date of their first stop):
1. number of trips with this truck allocated
2. sum over those trips of the most pallet spaces carried at once
3. the highest single-trip pallet spaces
4. sum over those trips of the most weight carried at once (kg)
5. the highest single-trip weight (kg)

`orders` values, per day (orders grouped by requested delivery date, counted where the truck is on any trip of the order):
1. consignments
2. distinct delivery places
3. distinct pickup places

For v1 these came from Qargo's trip and order aggregates. Days with no work can be left out.

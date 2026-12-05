# Contributing data from your own fleet

The aim is a shared, open picture of how electric trucks actually work in UK freight, built operator by operator in one format. If you run battery-electric trucks and want to add a slice, this is how.

## What you need

| Source | What we use | How to get it |
|---|---|---|
| Vehicle telematics with rFMS access | Positions, battery %, charging status and power, energy counters, axle loads, outside temperature | Your OEM's rFMS API. `pipeline/pull_rfms.py` works with Renault Trucks Optifleet and should work with other Volvo Group brands. Other OEMs speak rFMS too, but field names for battery data differ |
| Depot charger records | Each plug-in, energy delivered, battery % at plug-in, 30-minute energy | Your charge point back office. The pipeline reads the Voltempo DepotCharge "Energy intervals" export; other systems need a small adapter |
| TMS daily totals | Trips, pallet spaces, weights, consignments, places served, per truck per day | Any TMS. Format in `docs/tms_daily_format.md` |
| Tariff | Day and night unit rates, band times | Your supply contract |

You don't need all four. A truck with telematics and charger records is already useful.

## What gets published, and what doesn't

The pipeline is built so nothing identifying leaves your hands:

- Trucks are A, B, C. No registrations or VINs.
- No driver fields. Driver-related telematics events are recoded.
- Stops away from your depot are published as the centre of an H3 hexagon (about 5 km²). Every GPS point within 500 m of such a stop moves to that centre too.
- Your depot is published exactly, so only include a depot whose address is public.
- TMS data is daily totals only. No customers, addresses, consignment references or rates.
- Charger IDs, CDR and booking references are dropped. Hub load is aggregate only, so visiting fleets aren't identifiable.

Check the result before you share it. `pipeline/qa.py` writes `QA.md`, which includes a privacy section.

## Steps

1. Copy `config.example.yaml` to `config.yaml` and fill it in. Use `counters_reliable_from_utc` and `battery_signals_reliable_from_utc` to blank out periods where a truck's telematics are known to be wrong, and `day_notes` to explain odd days.
2. Pull telematics with `pipeline/pull_rfms.py` (credentials from environment variables).
3. Drop the charger export and TMS daily file into `raw/`.
4. Run `pipeline/build.py`, then `pipeline/qa.py`.
5. Read `QA.md`. If the checks look right, get in touch with TwentyForty and we'll add your slice as a new operator in the next release.

## Things we learned the hard way

- Optifleet keeps 14 days of history. Archive it as you go.
- The v1.2 Accept header on Optifleet returns 200 with empty lists. Use v1.0.
- A truck's telematics can freeze for days without any error. Check that battery % moves.
- The TMS and the trucks don't always agree on which unit did the work. Flag it rather than fixing it.
- Grid meter data from the supplier portal didn't reconcile with charger metering at our hub. Charger metering is used for hub load until that's resolved.

# TwentyForty Open eHGV Dataset, v1

Twelve days of real operating data from two battery-electric trucks doing everyday commercial work in the UK: where they went, how much energy they used, when and how they charged, and the work they carried.

Published by **TwentyForty**. The trucks are run by **Welch Group**, a TwentyForty operator partner, from its depot at Duxford, Cambridgeshire.

- **Period:** Monday 23 November to Friday 4 December 2026 (12 days, two working weeks)
- **Vehicles:** two, Truck A and Truck B
- **Licence:** data and documentation under Creative Commons Attribution 4.0 (CC BY 4.0), code under MIT. Use it for anything, just credit TwentyForty.

## Why this exists

Most electric truck data that's public is either aggregated to the point of being bland, or American. Most of the good European data stays behind NDAs. Very little of it links the job to the drive, the drive to the battery, and the battery to the charger for a UK operator doing normal work. This dataset does that, for a small slice, so anyone can explore what running an electric truck actually looks like.

## The trucks

| | Truck A | Truck B |
|---|---|---|
| Vehicle | Renault Trucks E-Tech T, 4x2 tractor unit | Renault Trucks D Wide Z.E., rigid |
| Use | 42-tonne artic: Palletline network trunking plus collection and delivery, curtain-side trailer | Multi-drop pallet collection and delivery, tail-lift work |
| Battery | 540 kWh nameplate | Not stated by the telematics; see below |
| Days worked in window | 6 | 9 |
| Distance in window | 1,092 km | 1,424 km |
| Energy used by the truck | 1.41 kWh/km over 6 days (vehicle counters) | 1.17 kWh/km over 3 and 4 Dec only (vehicle counters) |
| Energy from the charger | 1,810 kWh, 1.63 kWh/km over the window | 1,678 kWh, 1.18 kWh/km over the window |
| Regen as share of propulsion energy | 19% | 29% (3 and 4 Dec) |
| Lowest state of charge seen | 19% | 38% (3 and 4 Dec) |
| Lowest battery % at plug-in (charger) | 19% | 4% |
| Charging | All at the depot. 66% of energy through smart (scheduled) sessions, 22% through four rapid top-ups over 100 kW; peak 237 kW | All at the depot. 84% of energy through smart sessions, 16% through four rapid top-ups |

## What's in the box

```
data/
  vehicles            the two trucks
  positions           GPS every 60 s while moving, about hourly parked
  vehicle_status      battery %, range, charging power, axle weights, outside temperature (every 2 to 10 min)
  energy_counters     cumulative energy used, propulsion, regen, auxiliaries, energy from chargers (about hourly)
  stops               every stop of 4 minutes or more, worked out from the GPS trace
  charging_sessions   every charge, worked out from the truck's own charging signals
  charger_sessions    every plug-in as recorded by the depot chargers (Voltempo), with the battery % the truck reported at plug-in
  charger_intervals   energy for each of those plug-ins in 30-minute intervals
  site_charging_load  total charging load at the Duxford hub in 30-minute intervals, all vehicles including visiting fleets
  daily_summary       one row per truck per day, joining all of the above with the job data
  tariff              the depot electricity tariff
web/                  the same data cut into small JSON files for charts and maps
QA.md                 the cross-checks run on this release
DATA_DICTIONARY.md    every column, with units
pipeline/             the code that builds the release from raw extracts
CONTRIBUTING.md       how another operator can produce the same format
```

Every table comes as CSV and as Parquet. They join on `truck_id` and time. All times are UTC, which is also UK local time for the whole window (GMT).

## Where the data comes from

| Source | What it gives | Resolution |
|---|---|---|
| Renault Trucks Optifleet (rFMS vehicle API) | Positions, battery, charging, axle loads, temperature, energy counters | Positions every 60 s moving; status every 10 min driving, every 2 min charging, about hourly parked; counters about hourly |
| Voltempo DepotCharge (depot chargers) | Every plug-in: bay, start and end, energy delivered, battery % at plug-in, smart or walk-up; energy per 30 minutes per plug-in and for the whole hub | Per session and per 30 minutes |
| Qargo (transport management system) | Trips, pallet spaces, weights, consignments, places served | Daily per truck |
| Depot electricity contract | Day and night import rates | Fixed rates |

Values are published as the vehicles sent them. Nothing is smoothed or filled in, except where a column says it's derived.

## What has been removed or blurred

- **No drivers.** Everything is keyed to the truck, never the driver. Driver IDs, tachograph states and login events are removed.
- **No customers.** Stops away from the depot are published as the centre of an H3 resolution-7 hexagon (about 5 km² each), never the real point. Every GPS point within 500 m of a stop away from the depot is moved to that hexagon's centre too, so a trace can't be followed to a customer's gate. Customer names, addresses, consignment numbers and contact details aren't in the release.
- **No registrations or VINs.** The trucks are Truck A and Truck B.
- **The depot is exact.** Welch Group's Duxford address is public, so depot stops and charging keep their real location.
- **No commercial job data.** Job data is daily totals only: no rates, revenue or costs.

## Things to know before you use it

1. **Truck B's battery signals were stuck until 2 December.** Its state of charge read 52.8% and its energy counters didn't move from the start of the window until the telematics reset on 2 December. For 23 November to 1 December, the truck's own battery and energy values are left empty rather than guessed. The depot chargers recorded every one of its charges, so `charger_sessions` and `daily_summary.charger_energy_delivered_kwh` cover Truck B for the whole window.
2. **2 December is a messy day for Truck B.** Around the reset, odometer readings jump about and one speed reading shows 180 km/h, so treat that day's readings with care. Daily distance ignores jumps over 50 km between readings, and speeds over 130 km/h are removed.
3. **State of charge is a gauge, not a kWh figure.** Charging energy against SoC gain shows about 3.5 kWh per percentage point on Truck A (roughly 350 kWh across 0 to 100%, against a 540 kWh nameplate) and about 2.1 kWh per point on Truck B. Use the energy counters for energy, and SoC for how full the battery is.
4. **Energy counters step in whole kWh** and arrive about once an hour, so energy can be split by hour but not by drop.
5. **GPS distance runs 6 to 8% below the odometer.** That's what you'd expect from 60-second sampling cutting corners. Use `odometer_km` for distance. Blurred points make GPS distance worse still, so don't sum the published trace.
6. **The TMS and the trucks don't always agree.** On 26 November Qargo shows a 24-pallet trip on Truck A but the truck only moved 14 km. On 30 November Truck A ran 79 km with no trip booked against it. Swapped units not being updated is a known gap. Both days are flagged in `daily_summary.note`.
7. **Two views of charging, and they agree.** `charging_sessions` comes from the truck, `charger_sessions` from the depot chargers. Where both exist, the charger typically meters a couple of per cent more than the truck receives (median 2.4%), which is charging losses. Long smart sessions (20 hours or more plugged in) show more energy at the charger than the truck recorded, probably because the charger keeps topping up and conditioning the battery after the truck's own session has ended. Several evening plug-ins deliver nothing at first because smart charging holds them for the night.
8. **Energy cost is an estimate.** It uses the depot contract's day and night rates, with night 00:00 to 07:00 as configured on the chargers, and splits each truck-side session's energy between bands by time. The charger-side cost is the chargers' own figure, priced 0.4p/kWh below the contract rate (the supplier's platform fee).
9. **Trailer coupling for Truck A** is inferred from rear axle load above 5,500 kg (about 4,200 kg solo, 6,500 kg or more coupled). `trailer_weight_kg` is reported by the truck on some readings only.
10. **Hub load is the chargers' own metering**, in clock half-hours, not the grid meter.
11. **Truck B ran low before 2 December.** Its own telematics couldn't show it, but the chargers recorded it plugging in at 4%, 6% and 11% on several nights. See `charger_sessions.start_soc_pct`.

## Ideas for what to do with it

- Compare energy per km between the artic and the rigid, and against outside temperature
- Rebuild each truck's day: drive, drop, return, plug in, and how much margin was left
- Look at when charging happens, and what it costs at night against during the day (66% of the hub's energy went in at night; peak hub load was 486 kW over a half-hour)
- Test a simple model of "can this truck do tomorrow's work on tonight's charge?"
- Check how often the plan in the TMS matches what the truck actually did

## Rebuilding it, or building your own

The `pipeline/` folder turns raw extracts into these tables. Nothing operator-specific is in the code: registrations, VINs, depot location, the window, the tariff and known data issues all live in a `config.yaml` that is never committed.

```
pip install -r requirements.txt
cp config.example.yaml config.yaml        # fill in your own trucks, depot and tariff
export RFMS_BASE_URL=... RFMS_USER=... RFMS_PASSWORD=...
python pipeline/pull_rfms.py 2026-11-21T19:00:00Z 2026-12-05T18:45:00Z
# add the charger export and TMS daily file to raw/ (see CONTRIBUTING.md)
python pipeline/build.py
python pipeline/qa.py
```

The raw extracts, the unblurred trace and the config stay on your machine. Only `data/`, `web/` and the docs are meant to be published.

## How to cite

TwentyForty (2026). *TwentyForty Open eHGV Dataset, v1: two battery-electric trucks, 23 November to 4 December 2026.* Operator partner: Welch Group. Licensed CC BY 4.0.

## Versions

- **v1** (December 2026): first release.
- **Planned:** more weeks, stop-level job data, more operators sharing in the same format.

## Contact

TwentyForty, twentyforty.uk

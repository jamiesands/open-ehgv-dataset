# TwentyForty Open eHGV Dataset, v1.1

Twelve days of real operating data from two battery-electric trucks doing everyday commercial work in the UK: where they went, how much energy they used, when and how they charged, and the work they carried.

Published by **TwentyForty**. The trucks are run by **Welch Group**, a TwentyForty operator partner, from its depot at Duxford, Cambridgeshire.

- **Period:** Monday 23 November to Friday 4 December 2026 (12 days, two working weeks)
- **Vehicles:** two, Truck A and Truck B
- **Licence:** data and documentation under Creative Commons Attribution 4.0 (CC BY 4.0), code under MIT. See [How to cite](#how-to-cite) for the credit line.
- **DOI:** [10.6084/m9.figshare.35234818](https://doi.org/10.6084/m9.figshare.35234818)

## Start here

You only need pandas and pyarrow to use the data (`pip install pandas pyarrow`). The Parquet files keep times as proper UTC datetimes; the CSVs hold the same data as text.

```python
import pandas as pd

daily    = pd.read_parquet("data/daily_summary.parquet")      # one row per truck per day: start here
status   = pd.read_parquet("data/vehicle_status.parquet")     # battery %, charging, axle loads, temperature
counters = pd.read_parquet("data/energy_counters.parquet")    # cumulative energy: diff two rows for a period
plugins  = pd.read_parquet("data/charger_sessions.parquet")   # every plug-in, from the depot chargers
flows    = pd.read_parquet("data/charger_intervals.parquet")  # when that energy actually flowed, per half-hour

# energy per km on days over 20 km
d = daily[daily.distance_km > 20]
print(d.groupby("truck_id").apply(lambda g: g.energy_used_kwh.sum() / g.distance_km[g.energy_used_kwh.notna()].sum()))
```

Which table to use for what:

| Question | Use |
|---|---|
| Energy the truck used while working | `energy_counters` or `daily_summary.energy_used_kwh` (Truck B from 3 Dec only) |
| Energy put in, for the whole window | `charger_sessions` and `charger_intervals` |
| When charging happened, and what it cost | `charger_intervals` (energy per half-hour, tagged night or day) |
| Battery level over time | `vehicle_status.soc_pct` |
| Where the trucks went | `positions` and `stops` |
| What work they did | `daily_summary` (`tms_` columns) |
| Load on the hub as a whole | `site_charging_load` |

`positions` and `vehicle_status` have no unique key: one moment can produce two rows with different triggers. Dedupe on `truck_id` and `timestamp_utc` before resampling by time.

## Why this exists

Most electric truck data that's public is either aggregated to the point of being bland, or American. Most of the good European data stays behind NDAs. Very little of it links the job to the drive, the drive to the battery, and the battery to the charger for a UK operator doing normal work. This dataset does that, for a small slice, so anyone can explore what running an electric truck actually looks like.

## The trucks

| | Truck A | Truck B |
|---|---|---|
| Vehicle | Renault Trucks E-Tech T, 4x2 tractor unit | Renault Trucks D Wide Z.E., rigid |
| Use | 42-tonne artic on day work: collection and delivery, some of it pallet network work | Multi-drop collection and delivery, some of it pallet network work |
| Battery | 540 kWh nameplate | Not stated by the telematics; see below |
| Days worked (over 5 km) | 7 | 9 |
| Distance in window | 1,107 km | 1,426 km |
| Energy used by the truck | 1.40 kWh/km (1,534 kWh over 1,092 km on the 6 days over 20 km, vehicle counters) | 1.17 kWh/km (3 and 4 Dec only, vehicle counters) |
| Energy from the charger | 1,810 kWh, 1.63 kWh/km over the window | 1,678 kWh, 1.18 kWh/km over the window |
| Regen as share of propulsion energy | 19% | 29% (3 and 4 Dec) |
| Lowest state of charge seen | 19% | 38% (3 and 4 Dec) |
| Lowest battery % at plug-in (charger) | 19% | 4% |
| Charging | All at the depot. 66% of energy through smart sessions. 34% walk-up: three daytime rapid top-ups (13%) and two early-morning walk-up charges (20%). Peak 237 kW | All at the depot. 84% of energy through smart sessions, 16% through four daytime rapid top-ups |
| Energy that flowed 00:00 to 07:00 | 57% | 74% |
| Energy cost (contract unit rates, priced by when energy flowed) | £368, 33.3p/km | £321, 22.5p/km |

Each figure can be rebuilt from `data/` with a few lines of pandas. The cost excludes VAT and standing and capacity charges.

## What's in the box

```
data/
  vehicles            the two trucks
  positions           GPS every 60 s while moving, about hourly parked
  vehicle_status      battery %, range, charging power, axle weights, outside temperature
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
| Renault Trucks Optifleet (rFMS vehicle API) | Positions, battery, charging, axle loads, temperature, energy counters | Positions every 60 s moving. Status every 10 min driving; while charging, every 2 min on Truck A and about hourly on Truck B; about hourly parked. Counters about hourly |
| Voltempo DepotCharge (depot chargers) | Every plug-in: bay, start and end, energy delivered, battery % at plug-in, smart or walk-up; energy per 30 minutes per plug-in and for the whole hub | Per session and per 30 minutes |
| Qargo (transport management system) | Trips, pallet spaces, weights, consignments, places served | Daily per truck |
| Depot electricity contract | Day and night import rates, standing and capacity charges | Fixed rates |

Values are published as the vehicles and chargers sent them. Nothing is smoothed or filled in, except where a column says it's derived. Welch Group, which runs the trucks and the depot, has agreed to this release; the vehicle and charger data were exported from Welch's own accounts.

## What has been removed or blurred

- **No drivers.** Everything is keyed to the truck, never the driver. Driver IDs, tachograph states and login events are removed.
- **No customers.** Stops away from the depot are published as the centre of an H3 resolution-7 hexagon (about 5 km² each), never the real point. Every GPS point within 500 m of a stop away from the depot is moved to that hexagon's centre too, so a trace can't be followed to a customer's gate. Customer names, addresses, consignment numbers and contact details aren't in the release.
- **No registrations or VINs.** The trucks are Truck A and Truck B.
- **The depot is exact.** Welch Group's Duxford address is public, so depot stops and charging keep their real location.
- **No commercial job data.** Job data is daily totals only: no rates, revenue or costs.
- **Working patterns are still visible.** Departure and return times, breaks and dwell times are in the data, keyed to the truck. With the operator and depot named, they could hint at a regular driver's hours. Please don't use the data to profile or identify individuals.

## Things to know before you use it

1. **Truck B's battery signals were stuck until 2 December.** Its state of charge read a constant 52.8% and its energy counters hadn't moved for weeks before the window started: the telematics reset on 2 December added about 10,000 kWh to its counters in one step. Its state of charge and counter values before then are left empty rather than guessed. The depot chargers recorded every one of its charges, so `charger_sessions`, `charger_intervals` and `daily_summary.charger_energy_delivered_kwh` cover Truck B for the whole window.
2. **2 December is a messy day for Truck B.** Around the reset, the odometer jumps forward and back (to 104,054 km at 16:29, back to 103,914 km at 17:00) and one speed reading shows 180 km/h. Daily distance ignores jumps over 50 km between readings, and speeds over 130 km/h are removed. Readings of 90 to 98 km/h remain as sent: about 20 on Truck A and 60 on Truck B.
3. **State of charge is a gauge, not a kWh figure.** Charging energy against SoC gain shows about 3.5 kWh per percentage point on Truck A (roughly 350 kWh across 0 to 100%, against a 540 kWh nameplate) and about 2.1 kWh per point on Truck B. Use the energy counters for energy, and SoC for how full the battery is.
4. **Energy counters arrive about once an hour.** Truck A's step in whole kWh; Truck B's have decimals. Energy can be split by hour but not by drop.
5. **GPS distance runs 5 to 10% below the odometer**, measured on the unblurred trace before publication (see QA.md). That's 60-second sampling cutting corners. Truck B on 3 December is the exception at 20% below, which we can't explain from the data. Use `odometer_km` for distance. Blurred points make GPS distance worse still, so don't sum the published trace.
6. **The TMS and the trucks don't always agree.** On 26 November Qargo shows a 24-pallet trip on Truck A but the truck only moved 14 km. On 30 November Truck A ran 79 km with no trip booked against it. Swapped units not being updated is a known gap. Both days are flagged in `daily_summary.note`. Consignments are dated by delivery and trips by start, so a day can show consignments with no trip.
7. **Two views of charging.** `charging_sessions` comes from the truck, `charger_sessions` from the depot chargers. On most sessions the charger meters about 2% more than the truck receives (median 2.4%), which is charging losses. On the two long overnight smart sessions where both exist, the charger metered 22 to 24% more than the truck's counter recorded, and most of that extra arrived during the truck's own charging session, not after it. We don't know why. One all-day plug-in (A-V011, 47 kWh) shows only 9 minutes of charging on the truck's side. Treat the charger figure as the energy you paid for. Full list in QA.md.
8. **Smart doesn't mean overnight.** Most evening smart plug-ins trickle at about 5 kW, at the day rate, until midnight, then charge at full power in the night band. That trickle is about 6% of each truck's charger energy. But five smart sessions charged at full power straight after plugging in during the day or early evening (A-V009, A-V011, A-V012, A-V013 and B-V005), and some walk-up charges ran early in the morning, inside the night band. For timing, use `charger_intervals`, not the smart flag.
9. **Price by when the energy flowed.** `charger_intervals` tags each half-hour night (00:00 to 07:00) or day. `charger_sessions.interval_cost_gbp`, `charging_sessions.est_energy_cost_gbp` and `daily_summary.depot_energy_cost_gbp` all price energy that way. `charger_sessions.charger_reported_cost_gbp` is the chargers' own figure, kept as reported. It splits energy between bands by time plugged in, so long plug-ins are mispriced: across the window it comes to £711.56 against £675.65 priced by when the energy flowed. The chargers price at 0.4p/kWh below the contract rate (the supplier's platform fee), so `charger_sessions` costs use the chargers' rates while `charging_sessions` and `daily_summary` use the contract rates. None of the costs include VAT or standing and capacity charges.
10. **Some plug-ins deliver nothing.** Eight plug-ins in `charger_sessions` show 0 kWh, mostly short reconnections or evening plug-ins that were replaced by a later one.
11. **Trailer coupling for Truck A** is inferred from rear axle load above 5,500 kg (median about 4,200 kg solo and 7,700 kg coupled). `trailer_weight_kg` is reported by the truck on some readings only.
12. **Hub load is the chargers' own metering**, in clock half-hours, not the grid meter.
13. **Truck B ran low before 2 December.** Its own telematics couldn't show it, but the chargers recorded it plugging in at 4%, 6% and 11% on several nights. See `charger_sessions.start_soc_pct`.

## Ideas for what to do with it

- Compare energy per km between the artic and the rigid, and against outside temperature
- Rebuild each truck's day: drive, drop, return, plug in, and how much margin was left
- Look at when charging happens and what it costs. 66% of the hub's energy went in at night, and smart charging created its own peak: the hub's highest half-hour was 486 kW at midnight on 2 December, when four smart sessions started together
- Test a simple model of "can this truck do tomorrow's work on tonight's charge?"
- Check how often the plan in the TMS matches what the truck actually did

## Rebuilding it, or building your own

The `pipeline/` folder turns raw extracts into these tables, and `requirements.txt` lists what the pipeline needs (more than you need just to use the data). Nothing operator-specific is in the code: registrations, VINs, depot location, the window, the tariff and known data issues all live in a `config.yaml` that is never committed.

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

> TwentyForty (2026). *TwentyForty Open eHGV Dataset, v1.1.* Operator partner: Welch Group. CC BY 4.0. https://doi.org/10.6084/m9.figshare.35234818

The DOI points to the archived copy on Figshare. The live repository is https://github.com/jamiesands/open-ehgv-dataset.

`CITATION.cff` holds the same, and GitHub's "Cite this repository" button reads it.

## Versions

- **v1.1** (6 December 2026): fixes from an independent review.
  - Costs and night share are now priced by when energy flowed, not by time plugged in. Added `charger_sessions.night_energy_share`, `charger_sessions.interval_cost_gbp` and `charging_sessions.cost_basis`.
  - `daily_summary.est_depot_energy_cost_gbp` is replaced by `depot_energy_cost_gbp`, and `charger_energy_delivered_kwh` now counts energy on the day it flowed.
  - Truck B's charging sessions are no longer cut into pieces, and `stops.charged_here` uses the charger data too.
  - Unknown values are now blank, not zero, including Truck B's truck-side charging counts before 2 Dec. Frozen counter values are blanked. Exact duplicate rows are removed.
  - Parquet times are stored as datetimes, and every timestamp is in one format.
  - README corrections: smart charging, the charger and truck energy gap, the headline table, and a Start here section.
- **v1** (5 December 2026): first release.
- **Planned:** more weeks, stop-level job data, more operators sharing in the same format.

## Contact

TwentyForty, twentyforty.uk

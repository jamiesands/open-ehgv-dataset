# Data dictionary

All times are UTC, written `YYYY-MM-DDTHH:MM:SSZ` in the CSVs and stored as UTC datetimes in the Parquet files. UK local time was GMT throughout, so UTC is UK time. Empty means the value wasn't sent or isn't reliable; zero always means a real zero.

`truck_id` is `A` or `B` in every table that has one (all except `site_charging_load` and `tariff`).

## vehicles

| Column | Meaning |
|---|---|
| vehicle_type | Tractor unit or rigid |
| make, model | Manufacturer and model |
| gross_combination_weight_t | Operating weight class in tonnes (Truck A runs as a 42 t artic) |
| battery_nominal_kwh | Nameplate battery size, where known |
| battery_est_kwh_per_100pct_soc | Median energy received per 100 points of displayed state of charge, measured from this window's charging sessions with at least 20 points of gain |
| depot | Home depot |
| duty | Type of work |
| energy_counters | Whether the energy counters can be trusted, and from when |

## positions

GPS from the vehicle. Every 60 s while moving, about hourly while parked, plus event-triggered points. There's no unique key: one moment can produce more than one row with different triggers, so dedupe on `truck_id` and `timestamp_utc` before resampling by time.

| Column | Unit | Meaning |
|---|---|---|
| timestamp_utc | | When the vehicle created the record |
| lat, lon | degrees | Position. See `location_precision` |
| location_precision | | `exact_on_road`: as sent. `exact_depot`: within 600 m of the Duxford depot, as sent. `h3_r7_centre`: within 500 m of a stop away from the depot, moved to the centre of its H3 resolution-7 cell |
| speed_kmh | km/h | Wheel-based speed. Values over 130 removed. A few readings between 90 and 98 km/h remain, as sent |
| heading_deg | degrees | Heading. Empty where the point is blurred or at the depot |
| altitude_m | m | Altitude. Empty where the point is blurred or at the depot |
| trigger | | What made the vehicle send the record: `TIMER`, `IGNITION_ON`, `IGNITION_OFF`, `MOVEMENT`, `NO_MOVEMENT`, `GEOFENCE`, `BATTERY_PACK_CHARGING_STATUS_CHANGE` and so on. Driver-related triggers are replaced with `OTHER` |

## vehicle_status

Snapshots from the vehicle. Truck A sends every 10 min while driving and every 2 min while charging; Truck B about hourly while charging. Both send about hourly while parked, plus events. As with `positions`, one moment can produce more than one row with different triggers.

| Column | Unit | Meaning |
|---|---|---|
| timestamp_utc, trigger, lat, lon, location_precision, speed_kmh | | As in `positions` |
| odometer_km | km | High-resolution odometer |
| soc_pct | % | Displayed battery state of charge. Empty for Truck B before 2 Dec 19:00 (signal stuck) |
| range_km | km | Vehicle's own estimate of range left |
| charging_status | | `NOT_CHARGING`, `CHARGING_DC`, `CHARGING_AC` or `ERROR`. `ERROR` mostly appears in the minutes after a charge finishes, while still plugged in; Renault doesn't document it, so treat it as not charging |
| charging_power_kw | kW | Charging power at the vehicle. Not sent by Truck B |
| charge_target_pct | % | Charge target set on the vehicle |
| axle_front_kg, axle_rear_kg | kg | Tractor axle loads (Truck A). Rear above about 5,500 kg means a trailer is coupled |
| trailer_weight_kg | kg | Trailer weight where the vehicle reports it |
| ambient_temp_c | °C | Outside air temperature (Truck A only) |
| battery_preconditioning | 0/1 | 1 where the record was triggered by battery preconditioning |

## energy_counters

Lifetime cumulative counters from the vehicle, about hourly and at ignition events. Take the difference between two rows to get energy over a period. Truck A's `energy_used_kwh` steps in whole kWh; Truck B's has decimals. Where `counter_reliable` is false, the energy values are left empty and only the odometer is kept.

| Column | Unit | Meaning |
|---|---|---|
| timestamp_utc | | When the vehicle created the record |
| odometer_km | km | Odometer at the reading |
| energy_used_kwh | kWh | Total battery energy used while driving and running |
| energy_used_incl_plugged_kwh | kWh | As above, including use while plugged in |
| propulsion_kwh | kWh | Energy to the drive |
| regen_kwh | kWh | Energy recovered by regenerative braking |
| aux_hv_kwh, aux_lv_kwh | kWh | Auxiliary use on the high and low voltage systems |
| battery_heating_kwh | kWh | Energy used heating the battery |
| air_compressor_kwh | kWh | Energy used by the air compressor |
| energy_moving_kwh, energy_stationary_kwh | kWh | Energy used with the wheels turning and stationary |
| charged_ac_kwh, charged_dc_kwh | kWh | Energy received from AC and DC chargers |
| motor_hours | h | Electric motor running hours |
| counter_reliable | true/false | False for Truck B before 3 Dec. Its counters were frozen from well before the window (the reset on 2 Dec added about 10,000 kWh in one step) |

## stops

Worked out from positions and status: the truck stays within 200 m for at least 4 minutes.

| Column | Unit | Meaning |
|---|---|---|
| stop_id | | `A-S0001` and so on |
| arrive_utc, depart_utc | | First and last reading at the stop |
| dwell_min | min | Time between them (parked trucks report about hourly, so long stops are approximate) |
| location_type | | `depot` (Duxford) or `away` |
| h3_r7 | | H3 resolution-7 cell for away stops |
| lat, lon | degrees | Depot coordinates, or the cell centre for away stops |
| soc_arrive_pct, soc_depart_pct | % | State of charge at arrival and departure |
| charged_here | true/false | The truck or the depot charger recorded charging during the stop |

## charging_sessions

Worked out from the truck's charging status. A new session starts after 30 minutes without charging, except where the depot chargers show one continuous plug-in covering both pieces, which are then joined. Truck B only has these from the evening of 2 Dec; use `charger_sessions` before that.

| Column | Unit | Meaning |
|---|---|---|
| session_id | | `A-C001` and so on |
| start_utc, end_utc | | First and last charging reading |
| duration_min | min | |
| location_type | | `depot` or `away` |
| charging_mode | | `DC` or `AC` |
| soc_start_pct, soc_end_pct | % | State of charge before and after |
| peak_power_kw, mean_power_kw | kW | From the vehicle's charging power readings. Truck A only; empty for Truck B |
| energy_received_kwh | kWh | Difference in the vehicle's energy-from-charger counters across the session |
| energy_source | | `vehicle_counter`, or `soc_estimate` where counters weren't usable |
| night_share | 0 to 1 | Share of the session's energy that flowed in the night band, from the charger's 30-minute intervals |
| est_energy_cost_gbp | £ | Energy received × contract unit rate, split by `night_share`. Excludes VAT, standing and capacity charges. Depot sessions only |
| cost_basis | | `charger_intervals` (all sessions in this release), or `plugged_time` if no charger intervals match and the split falls back to time |

## charger_sessions

Every plug-in by Truck A or B recorded by the depot chargers (Voltempo DepotCharge, Welch's Duxford site).

| Column | Unit | Meaning |
|---|---|---|
| charger_session_id | | `A-V001` and so on |
| start_utc, end_utc | | Plug-in and unplug |
| plugged_min | min | Time plugged in |
| bay | | Charger bay |
| smart_charging | true/false | Session run under smart (scheduled) charging |
| start_soc_pct | % | Battery % the truck reported to the charger at plug-in |
| energy_delivered_kwh | kWh | Energy metered by the charger |
| charger_reported_cost_gbp | £ | Cost the charger system reports. It splits energy between bands by time plugged in, not by when energy flowed, so long plug-ins are mispriced. Kept as reported |
| night_energy_share | 0 to 1 | Share of the energy that flowed in the night band (from `charger_intervals`). Empty where no energy was delivered |
| interval_cost_gbp | £ | Energy in each half-hour × the charger's configured rate for that band. Use this rather than the reported cost |
| matched_vehicle_sessions | | `charging_sessions` IDs that overlap this plug-in (truck-side data exists for Truck B from 2 Dec evening only) |

## charger_intervals

Energy for each charger session in 30-minute intervals (intervals with energy only).

| Column | Unit | Meaning |
|---|---|---|
| charger_session_id, truck_id | | Joins to `charger_sessions` |
| interval_start_utc, interval_end_utc | | Clock half-hour |
| energy_kwh | kWh | Energy in the interval |
| avg_power_kw | kW | Energy ÷ interval length |
| tariff_band | | `night` (00:00 to 07:00) or `day`. Intervals are clock half-hours, so none straddles a switch-over |

## site_charging_load

Total charging energy at the Duxford hub, all vehicles including visiting fleets, 30-minute intervals.

| Column | Unit | Meaning |
|---|---|---|
| interval_start_utc, interval_end_utc | | As above |
| energy_kwh | kWh | Energy delivered by all bays |
| avg_site_load_kw | kW | Energy ÷ interval length |
| active_sessions, active_vehicles, active_smart_sessions | count | Plug-ins, identified vehicles and smart sessions active in the interval |
| tariff_band | | As above |

## daily_summary

One row per truck per day (UTC day = UK day).

| Column | Unit | Meaning |
|---|---|---|
| date, weekday | | |
| worked | true/false | Ran more than 5 km. Per-km figures in the README use days over 20 km |
| distance_km | km | Sum of odometer increments, ignoring jumps over 50 km |
| energy_used_kwh, propulsion_kwh, regen_kwh | kWh | Counter differences within the day |
| energy_source | | `vehicle_counter`, or `not_available` where the truck's counters and battery signals couldn't be used |
| kwh_per_km | kWh/km | Energy used ÷ distance, days over 20 km |
| soc_min_pct, soc_max_pct | % | Lowest and highest state of charge |
| away_stops | count | Stops away from the depot |
| charging_sessions, charging_sessions_away | count | Truck-side sessions starting that day. Empty where the truck's charging signals weren't working (Truck B to 2 Dec) |
| energy_charged_kwh | kWh | Truck-side energy for sessions starting that day. Empty where the truck's charging signals weren't working (Truck B to 2 Dec) |
| charger_energy_delivered_kwh | kWh | Charger-metered energy that flowed that day (by 30-minute interval, so an overnight charge counts on the day the energy went in) |
| charger_sessions | count | Plug-ins starting that day that delivered energy |
| depot_energy_cost_gbp | £ | That day's charger energy × contract unit rate by band. Excludes VAT, standing and capacity charges |
| trailer_coupled_share | 0 to 1 | Share of status readings with a trailer coupled (Truck A) |
| ambient_temp_mean_c, ambient_temp_min_c | °C | Outside temperature (Truck A) |
| tms_trips | count | Qargo trips starting that day with this truck allocated |
| tms_pallet_spaces | count | Sum over those trips of the most pallet spaces carried at once |
| tms_max_pallet_spaces | count | Highest single-trip figure |
| tms_weight_kg, tms_max_weight_kg | kg | As above for weight |
| tms_consignments | count | Consignments due for delivery that day on any trip this truck worked. Consignments are dated by due delivery and trips by start, so this can be non-zero on a day with no trip starting |
| tms_delivery_places, tms_pickup_places | count | Distinct delivery and pickup locations for those consignments |
| note | | Known issues for that day |

## tariff

| Column | Unit | Meaning |
|---|---|---|
| band | | `night` or `day` |
| start_local, end_local | | Band times as configured on the depot chargers |
| import_p_per_kwh | p/kWh | Import unit rate, excluding VAT |
| standing_charge_p_per_day | p/day | As stated on the rate sheet |
| capacity_charge_p_per_kva_day | p/kVA/day | As stated on the rate sheet |
| charger_configured_p_per_kwh | p/kWh | Rate the depot chargers use to price sessions |
| notes | | Where the rates come from |

## web/

Small JSON files cut from the tables above for charts and maps: `route_A.json` and `route_B.json` (positions), `battery_A.json` and `battery_B.json` (SoC and charging power over time), `charge_curves.json` (SoC and power for each charging session), `daily_summary.json`, `charging_sessions.json`, `charger_sessions.json`, `site_charging_load.json`, `stops.json`.

# QA checks, v1 build

Run on the published files after anonymisation.

## Odometer vs GPS distance (days over 20 km; GPS from the unblurred trace, which is not published)
| truck_id   | date       |   distance_km |   gps_km |   odo_vs_gps_pct |
|:-----------|:-----------|--------------:|---------:|-----------------:|
| A          | 2026-11-24 |         240.8 |    226.6 |             -5.9 |
| A          | 2026-11-25 |         193.1 |    179.7 |             -6.9 |
| A          | 2026-11-27 |         128.8 |    120.8 |             -6.2 |
| A          | 2026-11-30 |          78.7 |     74.5 |             -5.3 |
| A          | 2026-12-01 |         205.6 |    190.5 |             -7.3 |
| A          | 2026-12-03 |         245.2 |    231.1 |             -5.8 |
| B          | 2026-11-23 |         117.2 |    105.9 |             -9.6 |
| B          | 2026-11-24 |         158   |    145.6 |             -7.8 |
| B          | 2026-11-25 |         136.7 |    126.7 |             -7.3 |
| B          | 2026-11-26 |         190.8 |    176.4 |             -7.5 |
| B          | 2026-11-27 |         134.4 |    123.7 |             -8   |
| B          | 2026-11-30 |         170.8 |    160.3 |             -6.1 |
| B          | 2026-12-01 |         186.4 |    174.1 |             -6.6 |
| B          | 2026-12-03 |         161.7 |    129.3 |            -20   |
| B          | 2026-12-04 |         168.5 |    156   |             -7.4 |

## Energy counter vs state-of-charge drop
| truck_id   | date       |   counter_kwh |   soc_points_used |   kwh_per_soc_point |
|:-----------|:-----------|--------------:|------------------:|--------------------:|
| A          | 2026-11-24 |         356   |             104   |                3.42 |
| A          | 2026-11-25 |         270   |              77   |                3.51 |
| A          | 2026-11-27 |         216   |              64   |                3.38 |
| A          | 2026-11-30 |         127   |              37   |                3.43 |
| A          | 2026-12-01 |         255   |              74   |                3.45 |
| A          | 2026-12-03 |         310   |              89   |                3.48 |
| B          | 2026-12-03 |         189.4 |             100.4 |                1.89 |
| B          | 2026-12-04 |         197   |             102.8 |                1.92 |

## Charging: energy received vs SoC gain
| session_id   |   duration_min |   soc_start_pct |   soc_end_pct |   energy_received_kwh |   kwh_per_point |
|:-------------|---------------:|----------------:|--------------:|----------------------:|----------------:|
| A-C001       |           87.1 |            84   |         100   |                    64 |            4    |
| A-C002       |           18.2 |            39   |          58   |                    69 |            3.63 |
| A-C003       |          215.4 |            19   |          21   |                    15 |            7.5  |
| A-C004       |          144.3 |            21   |         100   |                   296 |            3.75 |
| A-C005       |          340.7 |            25   |          38   |                    57 |            4.38 |
| A-C006       |           63.9 |            38   |         100   |                   223 |            3.6  |
| A-C007       |            9   |            93   |         100   |                    25 |            3.57 |
| A-C008       |           64.4 |            37   |         100   |                   220 |            3.49 |
| A-C009       |           43.9 |            58   |         100   |                   148 |            3.52 |
| A-C010       |           14   |            50   |          65   |                    53 |            3.53 |
| A-C011       |          495.2 |            41   |         100   |                   176 |            2.98 |
| A-C012       |          415.9 |            96   |          97   |                    22 |           22    |
| A-C013       |           30.5 |            50   |          81   |                   116 |            3.74 |
| A-C014       |          512.8 |            39   |         100   |                   185 |            3.03 |
| B-C001       |           30.5 |            63.6 |         100   |                    76 |            2.09 |
| B-C002       |          206.3 |            39.2 |          40   |                     6 |            7.5  |
| B-C003       |            7.2 |            39.2 |          96.8 |                   122 |            2.12 |
| B-C004       |           34.5 |            54   |          92   |                    80 |            2.11 |

## TMS and telematics disagree
| truck_id   | date       |   distance_km |   tms_trips |   tms_pallet_spaces | note                                                                                                                              |
|:-----------|:-----------|--------------:|------------:|--------------------:|:----------------------------------------------------------------------------------------------------------------------------------|
| A          | 2026-11-26 |          14.4 |           1 |                  24 | Qargo shows a 24-pallet trip but the truck only ran 14 km; the job was probably run by another unit.                              |
| A          | 2026-11-30 |          78.7 |           0 |                   0 | Qargo has no trip against this truck although it ran 79 km; the work was probably booked against another unit, a known Qargo gap. |

## Privacy
- Driver or VIN columns present: none
- Positions published exact on road: 1699 of 7067; snapped to H3 cell centres near away stops: 3190
- Away stops published as cell centres only: 200

## Row counts
- positions: 7067
- vehicle_status: 8648
- energy_counters: 1434
- stops: 229
- charging_sessions: 18
- daily_summary: 24

## Charger-metered vs truck-received energy (matched sessions)
| session_id   |   duration_min |   energy_received_kwh |   energy_delivered_kwh |   charger_vs_truck_pct |
|:-------------|---------------:|----------------------:|-----------------------:|-----------------------:|
| A-C001       |           87.1 |                    64 |                 65.524 |                    2.4 |
| A-C002       |           18.2 |                    69 |                 70.22  |                    1.8 |
| A-C003       |          215.4 |                    15 |                 16.74  |                   11.6 |
| A-C004       |          144.3 |                   296 |                300.68  |                    1.6 |
| A-C005       |          340.7 |                    57 |                 58.285 |                    2.3 |
| A-C006       |           63.9 |                   223 |                226.216 |                    1.4 |
| A-C007       |            9   |                    25 |                 47.194 |                   88.8 |
| A-C008       |           64.4 |                   220 |                227.776 |                    3.5 |
| A-C009       |           43.9 |                   148 |                157.536 |                    6.4 |
| A-C010       |           14   |                    53 |                 55.719 |                    5.1 |
| A-C011       |          495.2 |                   176 |                217.446 |                   23.5 |
| A-C012       |          415.9 |                    22 |                 21.416 |                   -2.7 |
| A-C013       |           30.5 |                   116 |                118.197 |                    1.9 |
| A-C014       |          512.8 |                   185 |                226.692 |                   22.5 |
| B-C001       |           30.5 |                    76 |                 78.357 |                    3.1 |
| B-C002       |          206.3 |                     6 |                  5.64  |                   -6   |
| B-C003       |            7.2 |                   122 |                124.863 |                    2.3 |
| B-C004       |           34.5 |                    80 |                 81.696 |                    2.1 |

## Hub interval energy vs session totals
Sum of `charger_intervals` per session equals the charger's session energy to within rounding; whole-hub intervals total 6,373 kWh over the window.

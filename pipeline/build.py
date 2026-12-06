"""Build the TwentyForty open eHGV dataset from raw vehicle (rFMS), charger and TMS extracts.

Everything operator-specific (registrations, depot location, window, tariff, known data issues)
lives in config.yaml, which is never committed. Copy config.example.yaml to start.
Run from the repo root: python pipeline/build.py
"""
import json, math, os, csv, collections, sys
from datetime import datetime, timezone, timedelta
import pandas as pd, h3, yaml

CFG = yaml.safe_load(open(os.environ.get("OPEN_EHGV_CONFIG", "config.yaml")))
RAW = CFG.get("raw_dir", "raw")
PRIVATE = CFG.get("private_dir", "private")
os.makedirs(PRIVATE, exist_ok=True)

OUT = CFG.get("out_dir", ".")
DATA = os.path.join(OUT, "data"); WEB = os.path.join(OUT, "web")
os.makedirs(DATA, exist_ok=True); os.makedirs(WEB, exist_ok=True)

START = pd.Timestamp(CFG["window"]["start_utc"]); END = pd.Timestamp(CFG["window"]["end_utc"])
TRUCKS = {t["registration"]: t["truck_id"] for t in CFG["trucks"]}
DEPOT = tuple(CFG["depot"]["lat_lon"])  # depot location is published exactly, so use a public address
DEPOT_R_M = CFG["depot"].get("radius_m", 600)
BLUR_R_M = CFG.get("blur_radius_m", 500)
H3_RES = CFG.get("h3_resolution", 7)
# Per-truck data quality cut-offs: values before these times are blanked or flagged
COUNTER_OK_FROM = {t["truck_id"]: pd.Timestamp(t["counters_reliable_from_utc"]) for t in CFG["trucks"] if t.get("counters_reliable_from_utc")}
SIGNALS_OK_FROM = {t["truck_id"]: pd.Timestamp(t["battery_signals_reliable_from_utc"]) for t in CFG["trucks"] if t.get("battery_signals_reliable_from_utc")}

def hav(a, b, c, d):
    p = math.pi / 180
    x = math.sin((c - a) * p / 2) ** 2 + math.cos(a * p) * math.cos(c * p) * math.sin((d - b) * p / 2) ** 2
    return 12742000 * math.asin(math.sqrt(x))

def lbl(lst, key, field="watthours"):
    for x in lst or []:
        if x.get("label") == key:
            return x.get(field, x.get("value"))
    return None

def wh(v):
    return None if v is None else round(v / 1000, 3)

# ---------- load raw ----------
pos_rows, st_rows, acc_rows = [], [], []
for reg, tid in TRUCKS.items():
    for line in open(f"{RAW}/{reg}_vehiclepositions.jsonl"):
        r = json.loads(line); g = r.get("gnssPosition") or {}
        if g.get("latitude") in (None, 0) or g.get("longitude") in (None, 0):
            continue
        pos_rows.append(dict(truck_id=tid, timestamp_utc=r["createdDateTime"], lat=g["latitude"], lon=g["longitude"],
                             heading_deg=g.get("heading"), altitude_m=g.get("altitude"),
                             speed_kmh=r.get("wheelBasedSpeed"), trigger=r["triggerType"]["triggerType"]))
    for line in open(f"{RAW}/{reg}_vehiclestatuses.jsonl"):
        r = json.loads(line); s = r.get("snapshotData") or {}; v = s.get("volvoGroupSnapshot") or {}; g = s.get("gnssPosition") or {}
        ax = v.get("axleWeights")
        odo = r.get("hrTotalVehicleDistance") or None
        st_rows.append(dict(
            truck_id=tid, timestamp_utc=r["createdDateTime"], trigger=r["triggerType"]["triggerType"],
            lat=g.get("latitude") or None, lon=g.get("longitude") or None,
            speed_kmh=s.get("wheelBasedSpeed"),
            odometer_km=round(odo / 1000, 3) if odo else None,
            soc_pct=v.get("hybridBatteryPackRemainingCharge"),
            range_km=round(((v.get("estimatedDistanceToEmpty") or {}).get("batteryPack") or 0) / 1000, 1) if v.get("estimatedDistanceToEmpty") else None,
            charging_status=v.get("batteryPackChargingStatus"),
            charging_power_kw=round(v["batteryPackChargingPower"] / 1000, 1) if v.get("batteryPackChargingPower") is not None else None,
            charge_target_pct=v.get("batteryPackChargeTarget"),
            axle_front_kg=lbl(ax, "FRONT", "value"), axle_rear_kg=lbl(ax, "REAR", "value"),
            trailer_weight_kg=v.get("trailerTotalWeight"),
            ambient_temp_c=s.get("ambientAirTemperature"),
            battery_preconditioning=1 if r["triggerType"]["triggerType"] == "BATTERY_PRECONDITIONING" else 0))
        a = (r.get("accumulatedData") or {}).get("volvoGroupAccumulated") or {}
        if a.get("totalElectricEnergyUsed") is not None:
            ch = a.get("electricEnergyFromChargingDeviceClass")
            acc_rows.append(dict(
                truck_id=tid, timestamp_utc=r["createdDateTime"], odometer_km=round(odo / 1000, 3) if odo else None,
                energy_used_kwh=wh(a.get("totalElectricEnergyUsed")),
                energy_used_incl_plugged_kwh=wh(a.get("totalElectricEnergyUsedPluggedInIncluded")),
                propulsion_kwh=wh(a.get("electricEnergyPropulsion")),
                regen_kwh=wh((a.get("electricEnergyRecuperation") or {}).get("watthours")),
                aux_hv_kwh=wh(lbl(a.get("electricEnergyAuxClass"), "HV")),
                aux_lv_kwh=wh(lbl(a.get("electricEnergyAuxClass"), "LV")),
                battery_heating_kwh=wh(a.get("electricEnergyBatterypackHeating")),
                air_compressor_kwh=wh(a.get("electricEnergyAirCompressor")),
                energy_moving_kwh=wh(a.get("electricEnergyWheelbasedSpeedOverZero")),
                energy_stationary_kwh=wh(a.get("electricEnergyWheelbasedSpeedZero")),
                charged_ac_kwh=wh(lbl(ch, "AC")), charged_dc_kwh=wh(lbl(ch, "DC")),
                motor_hours=a.get("totalElectricMotorHours"),
                counter_reliable=not (tid in COUNTER_OK_FROM and pd.Timestamp(r["createdDateTime"]) < COUNTER_OK_FROM[tid])))

def frame(rows):
    df = pd.DataFrame(rows)
    df["ts"] = pd.to_datetime(df["timestamp_utc"], utc=True)
    df = df[(df.ts >= START) & (df.ts < END)].copy()
    df["timestamp_utc"] = df.ts.dt.strftime("%Y-%m-%dT%H:%M:%SZ")
    df = df.drop_duplicates().sort_values(["truck_id", "ts"]).reset_index(drop=True)
    return df

pos, st, acc = frame(pos_rows), frame(st_rows), frame(acc_rows)
DRIVER_TRIGGERS = {"DRIVER_1_WORKING_STATE_CHANGED", "DRIVER_2_WORKING_STATE_CHANGED", "DRIVER_LOGIN", "DRIVER_LOGOUT",
                   "DRIVING_WITHOUT_BEING_LOGGEDIN", "DTJ_ACTIVITY"}
for df in (pos, st):
    df.loc[df.trigger.isin(DRIVER_TRIGGERS), "trigger"] = "OTHER"
# recoding driver triggers can make rows identical; keep one of each
pos = pos.drop_duplicates().reset_index(drop=True)
st = st.drop_duplicates().reset_index(drop=True)
pos.drop(columns=["ts"]).to_parquet(f"{PRIVATE}/positions_unblurred.parquet")  # for QA only; never publish
acc = acc.drop_duplicates(["truck_id", "timestamp_utc"])
frozen = pd.Series(False, index=st.index)
for _t, _ok in SIGNALS_OK_FROM.items():
    frozen |= (st.truck_id == _t) & (st.ts < _ok)
st.loc[frozen, ["soc_pct", "range_km", "charging_status", "charging_power_kw", "charge_target_pct"]] = None
st.loc[st.speed_kmh > 130, "speed_kmh"] = None
pos.loc[pos.speed_kmh > 130, "speed_kmh"] = None

# ---------- stops from positions + statuses ----------
def at_depot(lat, lon):
    return hav(lat, lon, *DEPOT) <= DEPOT_R_M

stops = []
loc = pd.concat([pos[["truck_id", "ts", "lat", "lon", "speed_kmh"]],
                 st.dropna(subset=["lat"])[["truck_id", "ts", "lat", "lon", "speed_kmh"]]]).sort_values(["truck_id", "ts"])
for tid, g in loc.groupby("truck_id"):
    g = g.reset_index(drop=True)
    i = 0
    while i < len(g):
        a = g.iloc[i]; j = i
        while j + 1 < len(g) and hav(a.lat, a.lon, g.lat[j + 1], g.lon[j + 1]) < 200:
            j += 1
        dwell = (g.ts[j] - g.ts[i]).total_seconds() / 60
        if dwell >= 2:
            seg = g.iloc[i:j + 1]
            stops.append(dict(truck_id=tid, arrive_utc=g.ts[i], depart_utc=g.ts[j], lat=seg.lat.mean(), lon=seg.lon.mean()))
        i = j + 1
stops = pd.DataFrame(stops)
stops["location_type"] = ["depot" if at_depot(r.lat, r.lon) else "away" for r in stops.itertuples()]

# merge consecutive depot stops that are split by a yard move
merged = []
for tid, g in stops.groupby("truck_id"):
    for r in g.sort_values("arrive_utc").to_dict("records"):
        if merged and merged[-1]["truck_id"] == tid and merged[-1]["location_type"] == r["location_type"] == "depot" \
                and (r["arrive_utc"] - merged[-1]["depart_utc"]).total_seconds() < 1200:
            merged[-1]["depart_utc"] = r["depart_utc"]
        else:
            merged.append(r)
stops = pd.DataFrame(merged)

# ---------- blurring ----------
away = stops[stops.location_type == "away"]
away_pts = list(zip(away.lat, away.lon))

def blur(lat, lon):
    if lat is None or (isinstance(lat, float) and math.isnan(lat)):
        return None, None, None
    if at_depot(lat, lon):
        return round(lat, 5), round(lon, 5), "exact_depot"
    for (a, b) in away_pts:
        if abs(a - lat) < 0.02 and hav(a, b, lat, lon) <= BLUR_R_M:
            c = h3.latlng_to_cell(lat, lon, H3_RES); cl, cn = h3.cell_to_latlng(c)
            return round(cl, 5), round(cn, 5), "h3_r7_centre"
    return round(lat, 5), round(lon, 5), "exact_on_road"

for df in (pos, st):
    out = [blur(a, b) for a, b in zip(df.lat, df.lon)]
    df["lat"] = [o[0] for o in out]; df["lon"] = [o[1] for o in out]; df["location_precision"] = [o[2] for o in out]

stops = stops[(stops.depart_utc - stops.arrive_utc).dt.total_seconds() >= 240].reset_index(drop=True)
stops["h3_r7"] = [h3.latlng_to_cell(a, b, H3_RES) for a, b in zip(stops.lat, stops.lon)]
cent = [h3.cell_to_latlng(c) for c in stops.h3_r7]
stops["lat"] = [round(DEPOT[0], 5) if t == "depot" else round(c[0], 5) for t, c in zip(stops.location_type, cent)]
stops["lon"] = [round(DEPOT[1], 5) if t == "depot" else round(c[1], 5) for t, c in zip(stops.location_type, cent)]
stops.loc[stops.location_type == "depot", "h3_r7"] = None

# ---------- charger sessions (Voltempo DepotCharge 'Energy intervals' export, one site) ----------
VX = f"{RAW}/" + CFG["charger"]["intervals_file"]
REGMAP = {t["charger_registration"]: t["truck_id"] for t in CFG["trucks"]}
vs = pd.read_excel(VX, "Sessions", header=9)
vs["start_utc"] = pd.to_datetime(vs["Started (UTC)"]).dt.tz_localize("UTC")
vs["end_utc"] = pd.to_datetime(vs["Ended (UTC)"]).dt.tz_localize("UTC")
vs["truck_id"] = vs.Registration.map(REGMAP)
vs = vs[vs.truck_id.notna() & (vs.start_utc >= START) & (vs.start_utc < END)].sort_values(["truck_id", "start_utc"]).reset_index(drop=True)

# ---------- charging sessions ----------
st["charging"] = st.charging_status.isin(["CHARGING_DC", "CHARGING_AC"])
sess = []
for tid, g in st.groupby("truck_id"):
    g = g.reset_index(drop=True); cur = None
    for r in g.itertuples():
        if r.charging:
            if cur is None or (r.ts - cur["last"]).total_seconds() > 1800:
                if cur: sess.append(cur)
                cur = dict(truck_id=tid, start=r.ts, last=r.ts, socs=[], kws=[], lat=r.lat, lon=r.lon, prec=r.location_precision, mode=r.charging_status)
            cur["last"] = r.ts
            if r.charging_power_kw is not None: cur["kws"].append(r.charging_power_kw)
        if cur is not None and r.soc_pct is not None and (r.ts - cur["start"]).total_seconds() >= -300 and (r.ts - cur["last"]).total_seconds() <= 600:
            cur["socs"].append((r.ts, r.soc_pct))
        if cur and not r.charging and (r.ts - cur["last"]).total_seconds() > 1800:
            sess.append(cur); cur = None
    if cur: sess.append(cur)

# A truck that reports only about hourly while charging (Truck B) gets one plug-in cut into pieces by the
# 30-minute gap rule. Where the depot chargers show a single plug-in covering consecutive pieces, join them.
def plug_for(s):
    m = vs[(vs.truck_id == s["truck_id"]) & (vs.start_utc <= s["last"] + pd.Timedelta(minutes=10)) & (vs.end_utc >= s["start"] - pd.Timedelta(minutes=10))]
    return set(m.index)
joined = []
for s in sorted(sess, key=lambda x: (x["truck_id"], x["start"])):
    if joined and joined[-1]["truck_id"] == s["truck_id"] and (plug_for(joined[-1]) & plug_for(s)):
        j = joined[-1]; j["last"] = s["last"]; j["kws"] += s["kws"]; j["socs"] += s["socs"]
    else:
        joined.append(s)
sess = joined

def soc_at(tid, t, before=True):
    g = st[(st.truck_id == tid) & st.soc_pct.notna()]
    g = g[g.ts <= t] if before else g[g.ts >= t]
    if not len(g): return None
    return float((g.iloc[-1] if before else g.iloc[0]).soc_pct)

def counter_at(tid, t, col, before=True):
    g = acc[(acc.truck_id == tid) & acc[col].notna() & acc.counter_reliable]
    g = g[g.ts <= t] if before else g[g.ts >= t]
    if not len(g): return None, None
    row = g.iloc[-1] if before else g.iloc[0]
    return float(row[col]), row.ts

ses = []
for k, s in enumerate(sess):
    tid = s["truck_id"]
    soc0 = soc_at(tid, s["start"] - pd.Timedelta(seconds=1)) or (s["socs"][0][1] if s["socs"] else None)
    soc1 = soc_at(tid, s["last"] + pd.Timedelta(minutes=15)) if True else None
    socs = [x[1] for x in s["socs"]]
    if socs: soc1 = max(socs + [soc1 or 0])
    c0, t0 = counter_at(tid, s["start"], "charged_dc_kwh", True)
    c1, t1 = counter_at(tid, s["last"], "charged_dc_kwh", False)
    a0, _ = counter_at(tid, s["start"], "charged_ac_kwh", True)
    a1, _ = counter_at(tid, s["last"], "charged_ac_kwh", False)
    e = None
    if c0 is not None and c1 is not None and (t1 - t0).total_seconds() < (s["last"] - s["start"]).total_seconds() + 4 * 3600:
        e = round((c1 - c0) + ((a1 or 0) - (a0 or 0)), 1)
    lt = "depot" if s["prec"] == "exact_depot" else "away"
    ses.append(dict(session_id=None, truck_id=tid, start_utc=s["start"], end_utc=s["last"],
                    duration_min=round((s["last"] - s["start"]).total_seconds() / 60, 1),
                    location_type=lt, charging_mode=s["mode"].replace("CHARGING_", ""),
                    soc_start_pct=soc0, soc_end_pct=soc1,
                    peak_power_kw=max(s["kws"]) if s["kws"] else None,
                    mean_power_kw=round(sum(x for x in s["kws"] if x > 0) / len([x for x in s["kws"] if x > 0]), 1) if any(x > 0 for x in s["kws"]) else None,
                    energy_received_kwh=e,
                    energy_source="vehicle_counter" if e is not None else None))
ses = pd.DataFrame(ses)
ses = ses[ses.duration_min >= 2].reset_index(drop=True)
ses["session_id"] = [f"{t}-C{n:03d}" for t, n in zip(ses.truck_id, ses.groupby("truck_id").cumcount() + 1)]

# battery capacity estimate (kWh per SoC point) from sessions with counters
cap = {}
for tid, g in ses.dropna(subset=["energy_received_kwh", "soc_start_pct", "soc_end_pct"]).groupby("truck_id"):
    g = g[(g.soc_end_pct - g.soc_start_pct) >= 20]
    if len(g):
        cap[tid] = float(round((g.energy_received_kwh / (g.soc_end_pct - g.soc_start_pct)).median() * 100, 0))
print("usable kWh per 100% SoC (incl. charging losses), from sessions:", cap)

# fill session energy from SoC where counters are not reliable
kwh_per_pt = {t: c / 100 for t, c in cap.items()}
for i, r in ses.iterrows():
    if pd.isna(r.energy_received_kwh) and r.soc_start_pct is not None and r.soc_end_pct is not None and r.truck_id in kwh_per_pt:
        ses.at[i, "energy_received_kwh"] = round((r.soc_end_pct - r.soc_start_pct) * kwh_per_pt[r.truck_id], 1)
        ses.at[i, "energy_source"] = "soc_estimate"

# stop SoC and charging flags
stops["dwell_min"] = ((stops.depart_utc - stops.arrive_utc).dt.total_seconds() / 60).round(1)
stops["soc_arrive_pct"] = [soc_at(r.truck_id, r.arrive_utc + pd.Timedelta(minutes=2)) for r in stops.itertuples()]
stops["soc_depart_pct"] = [soc_at(r.truck_id, r.depart_utc + pd.Timedelta(minutes=2)) for r in stops.itertuples()]
stops["charged_here"] = [bool(((ses.truck_id == r.truck_id) & (ses.start_utc <= r.depart_utc) & (ses.end_utc >= r.arrive_utc)).any()) for r in stops.itertuples()]
stops = stops.sort_values(["truck_id", "arrive_utc"]).reset_index(drop=True)
stops.insert(0, "stop_id", [f"{t}-S{i+1:04d}" for i, t in enumerate(stops.truck_id)])
stops["stop_id"] = [f"{t}-S{n:04d}" for t, n in zip(stops.truck_id, stops.groupby("truck_id").cumcount() + 1)]

# ---------- charger-side data ----------
vs["charger_session_id"] = [f"{t}-V{n:03d}" for t, n in zip(vs.truck_id, vs.groupby("truck_id").cumcount() + 1)]
vs["plugged_min"] = ((vs.end_utc - vs.start_utc).dt.total_seconds() / 60).round(1)
vs["energy"] = pd.to_numeric(vs["CDR energy (kWh)"], errors="coerce")
vs["avg_kw"] = None
def match(r):
    m = ses[(ses.truck_id == r.truck_id) & (ses.start_utc <= r.end_utc + pd.Timedelta(minutes=10)) & (ses.end_utc >= r.start_utc - pd.Timedelta(minutes=10))]
    return ";".join(m.session_id) if len(m) else None
chg = pd.DataFrame(dict(
    charger_session_id=vs.charger_session_id, truck_id=vs.truck_id, start_utc=vs.start_utc, end_utc=vs.end_utc,
    plugged_min=vs.plugged_min, bay=vs.Bay, smart_charging=vs["Smart charged"].eq("Yes"),
    start_soc_pct=pd.to_numeric(vs["Start SoC (%)"], errors="coerce"),
    energy_delivered_kwh=vs.energy.round(3),
    charger_reported_cost_gbp=pd.to_numeric(vs["CDR cost (£)"], errors="coerce"),
    matched_vehicle_sessions=[match(r) for r in vs.itertuples()]))

det = pd.read_excel(VX, "Interval detail", header=9).dropna(subset=["Interval start (UTC)"])
det["truck_id"] = det.Registration.map(REGMAP)
det["istart"] = pd.to_datetime(det["Interval start (UTC)"]).dt.tz_localize("UTC")
det["iend"] = pd.to_datetime(det["Interval end (UTC)"]).dt.tz_localize("UTC")
det["sstart"] = pd.to_datetime(det["Session start (UTC)"]).dt.tz_localize("UTC")
det["e"] = pd.to_numeric(det["Energy (kWh)"], errors="coerce").fillna(0)
d2 = det[det.truck_id.notna() & (det.istart >= START) & (det.istart < END)]
d2 = d2.groupby(["truck_id", "sstart", "istart", "iend"], as_index=False).agg(energy_kwh=("e", "sum"), band=("Tariff band", lambda x: "/".join(sorted(set(str(v).split(" ")[0].lower() for v in x)))))
key = {(t, st): cid for t, st, cid in zip(chg.truck_id, chg.start_utc, chg.charger_session_id)}
d2["charger_session_id"] = [key.get((t, st)) for t, st in zip(d2.truck_id, d2.sstart)]
d2["avg_power_kw"] = (d2.energy_kwh / ((d2.iend - d2.istart).dt.total_seconds() / 3600)).round(2)
chg_int = d2[d2.energy_kwh > 0][["charger_session_id", "truck_id", "istart", "iend", "energy_kwh", "avg_power_kw", "band"]].rename(
    columns={"istart": "interval_start_utc", "iend": "interval_end_utc", "band": "tariff_band"})
chg_int["energy_kwh"] = chg_int.energy_kwh.round(3)

# ---------- tariff and costs ----------
# Costs are priced by when the energy actually flowed (30-minute charger intervals), not by time plugged in.
TARIFF = CFG["tariff"]
def is_night(ts):
    return TARIFF["night_start"] <= ts.hour < TARIFF["night_end"]
chg_int["tariff_band"] = ["night" if is_night(t) else "day" for t in chg_int.interval_start_utc]
ci_night = chg_int.tariff_band.eq("night")
def band_cost(df, night_p, day_p):
    n = df[df.tariff_band == "night"].energy_kwh.sum(); d = df[df.tariff_band == "day"].energy_kwh.sum()
    return (n * night_p + d * day_p) / 100, (n / (n + d) if n + d > 0 else None)
by_cs = {k: g for k, g in chg_int.groupby("charger_session_id")}
chg["night_energy_share"] = [round(band_cost(by_cs[c], 1, 1)[1], 3) if c in by_cs else None for c in chg.charger_session_id]
chg["interval_cost_gbp"] = [round(band_cost(by_cs[c], TARIFF["charger_night_p"], TARIFF["charger_day_p"])[0], 2) if c in by_cs else 0.0 for c in chg.charger_session_id]

def time_split(t0, t1):
    mins = pd.date_range(t0, t1, freq="1min")
    return (sum(1 for m in mins if is_night(m)) / len(mins)) if len(mins) else (1.0 if is_night(t0) else 0.0)
shares, costs, basis = [], [], []
for r in ses.itertuples():
    if r.location_type != "depot" or pd.isna(r.energy_received_kwh):
        shares.append(None); costs.append(None); basis.append(None); continue
    m = chg_int[(chg_int.truck_id == r.truck_id) & (chg_int.interval_end_utc > r.start_utc - pd.Timedelta(minutes=10))
                & (chg_int.interval_start_utc < r.end_utc + pd.Timedelta(minutes=40))]
    if m.energy_kwh.sum() > 0:
        sh = m[m.tariff_band == "night"].energy_kwh.sum() / m.energy_kwh.sum(); basis.append("charger_intervals")
    else:
        sh = time_split(r.start_utc, r.end_utc); basis.append("plugged_time")
    shares.append(round(sh, 2))
    costs.append(round(r.energy_received_kwh * (sh * TARIFF["night_p"] + (1 - sh) * TARIFF["day_p"]) / 100, 2))
ses["night_share"] = shares; ses["est_energy_cost_gbp"] = costs; ses["cost_basis"] = basis

# a depot stop counts as charged if the truck or the depot charger saw charging during it
stops["charged_here"] = [bool(((ses.truck_id == r.truck_id) & (ses.start_utc <= r.depart_utc) & (ses.end_utc >= r.arrive_utc)).any()
                              or ((chg.truck_id == r.truck_id) & (chg.start_utc <= r.depart_utc) & (chg.end_utc >= r.arrive_utc)).any())
                         for r in stops.itertuples()]

sm = pd.read_excel(VX, "Interval summary", header=9).dropna(subset=["Interval start (UTC)"])
sm["istart"] = pd.to_datetime(sm["Interval start (UTC)"]).dt.tz_localize("UTC")
sm["iend"] = pd.to_datetime(sm["Interval end (UTC)"]).dt.tz_localize("UTC")
sm = sm[(sm.istart >= START) & (sm.istart < END)]
site = sm.groupby(["istart", "iend"], as_index=False).agg(
    energy_kwh=("Energy (kWh)", "sum"), active_sessions=("Active sessions", "max"),
    active_vehicles=("Active vehicles", "max"), active_smart_sessions=("Active smart sessions", "max"),
    tariff_band=("Tariff band", lambda x: "/".join(sorted(set(str(v).split(" ")[0].lower() for v in x)))))
site["avg_site_load_kw"] = (site.energy_kwh / ((site.iend - site.istart).dt.total_seconds() / 3600)).round(2)
site["energy_kwh"] = site.energy_kwh.round(3)
site = site.rename(columns={"istart": "interval_start_utc", "iend": "interval_end_utc"})
print("charger window energy (site):", round(site.energy_kwh.sum()), "kWh; trucks A+B:", round(chg.energy_delivered_kwh.sum()))

# ---------- daily summary ----------
q = json.load(open(f"{RAW}/" + CFG["tms"]["daily_file"]))
rev = {v: k for k, v in TRUCKS.items()}
days = pd.date_range(START, END - pd.Timedelta(days=1), freq="D", tz="UTC")
daily = []
for tid in ["A", "B"]:
    for d in days:
        d1 = d + pd.Timedelta(days=1); key = d.strftime("%Y-%m-%d")
        s = st[(st.truck_id == tid) & (st.ts >= d) & (st.ts < d1)]
        o = s.odometer_km.dropna(); o = o[o > 0].diff().dropna()
        km = round(o[(o > 0) & (o < 50)].sum(), 1)
        a = acc[(acc.truck_id == tid) & (acc.ts >= d - pd.Timedelta(hours=2)) & (acc.ts < d1 + pd.Timedelta(hours=2))]
        a_in = acc[(acc.truck_id == tid) & (acc.ts >= d) & (acc.ts < d1)]
        used = prop = regen = None; src = None
        if len(a_in) >= 2 and a_in.counter_reliable.all():
            used = round(a_in.energy_used_kwh.max() - a_in.energy_used_kwh.min(), 1)
            prop = round(a_in.propulsion_kwh.max() - a_in.propulsion_kwh.min(), 1)
            regen = round(a_in.regen_kwh.max() - a_in.regen_kwh.min(), 1)
            src = "vehicle_counter"
        moving = s[(s.speed_kmh.fillna(0) > 3)]
        sd = ses[(ses.truck_id == tid) & (ses.start_utc >= d) & (ses.start_utc < d1)]
        sp = stops[(stops.truck_id == tid) & (stops.arrive_utc >= d) & (stops.arrive_utc < d1)]
        cd = chg[(chg.truck_id == tid) & (chg.start_utc >= d) & (chg.start_utc < d1)]
        ci = chg_int[(chg_int.truck_id == tid) & (chg_int.interval_start_utc >= d) & (chg_int.interval_start_utc < d1)]
        sig_ok = not (tid in SIGNALS_OK_FROM and d1 <= SIGNALS_OK_FROM[tid])
        tq = q[rev[tid]]["trips"].get(key); oq = q[rev[tid]]["orders"].get(key)
        temps = s.ambient_temp_c.dropna()
        daily.append(dict(
            truck_id=tid, date=key, weekday=d.strftime("%a"), worked=km > 5,
            distance_km=km, energy_used_kwh=used, propulsion_kwh=prop, regen_kwh=regen, energy_source=src,
            kwh_per_km=round(used / km, 3) if used and km > 20 else None,
            soc_min_pct=s.soc_pct.min() if s.soc_pct.notna().any() else None,
            soc_max_pct=s.soc_pct.max() if s.soc_pct.notna().any() else None,
            away_stops=int((sp.location_type == "away").sum()),
            charging_sessions=len(sd) if sig_ok else None, charging_sessions_away=int((sd.location_type == "away").sum()) if sig_ok else None,
            energy_charged_kwh=(round(sd.energy_received_kwh.sum(min_count=1), 1) if len(sd) else 0.0) if sig_ok else None,
            charger_energy_delivered_kwh=round(ci.energy_kwh.sum(), 1),
            charger_sessions=int((cd.energy_delivered_kwh > 0).sum()),
            depot_energy_cost_gbp=round(band_cost(ci, TARIFF["night_p"], TARIFF["day_p"])[0], 2),
            trailer_coupled_share=round((s.axle_rear_kg.dropna() > 5500).mean(), 2) if tid == "A" and s.axle_rear_kg.notna().any() else None,
            ambient_temp_mean_c=round(temps.mean(), 1) if len(temps) else None,
            ambient_temp_min_c=temps.min() if len(temps) else None,
            tms_trips=tq[0] if tq else 0, tms_pallet_spaces=tq[1] if tq else 0, tms_max_pallet_spaces=tq[2] if tq else 0,
            tms_weight_kg=tq[3] if tq else 0, tms_max_weight_kg=tq[4] if tq else 0,
            tms_consignments=oq[0] if oq else 0, tms_delivery_places=oq[1] if oq else 0, tms_pickup_places=oq[2] if oq else 0))
daily = pd.DataFrame(daily)
NOTES = {(n["truck_id"], n["date"]): n["note"] for n in CFG.get("day_notes", [])}
daily["note"] = [NOTES.get((t, d), "") for t, d in zip(daily.truck_id, daily.date)]
for c in ["soc_min_pct", "soc_max_pct"]:
    for _t, _ok in SIGNALS_OK_FROM.items():
        daily.loc[(daily.truck_id == _t) & (pd.to_datetime(daily.date, utc=True) < _ok.normalize()), c] = None

# fill Truck B energy from SoC before counters were reliable: sum of SoC drops while not charging
def soc_used(tid, d, d1):
    s = st[(st.truck_id == tid) & (st.ts >= d) & (st.ts < d1) & st.soc_pct.notna()].sort_values("ts")
    drop = 0.0; prev = None
    for r in s.itertuples():
        if prev is not None and r.soc_pct < prev and not r.charging:
            drop += prev - r.soc_pct
        prev = r.soc_pct
    return drop
for i, r in daily.iterrows():
    if r.energy_used_kwh is None or pd.isna(r.energy_used_kwh):
        if r.truck_id in SIGNALS_OK_FROM and pd.Timestamp(r.date, tz="UTC") < SIGNALS_OK_FROM[r.truck_id].normalize():
            daily.at[i, "energy_source"] = "not_available"; continue
        if r.truck_id in kwh_per_pt and r.distance_km > 5:
            d = pd.Timestamp(r.date, tz="UTC")
            e = round(soc_used(r.truck_id, d, d + pd.Timedelta(days=1)) * kwh_per_pt[r.truck_id], 1)
            daily.at[i, "energy_used_kwh"] = e; daily.at[i, "energy_source"] = "soc_estimate"
            daily.at[i, "kwh_per_km"] = round(e / r.distance_km, 3) if r.distance_km > 20 else None
        else:
            daily.at[i, "energy_source"] = "not_available"

# ---------- write ----------
def iso(df, cols):
    df = df.copy()
    for c in cols:
        df[c] = pd.to_datetime(df[c], utc=True).dt.strftime("%Y-%m-%dT%H:%M:%SZ")
    return df

pos_out = pos.drop(columns=["ts"])[["truck_id", "timestamp_utc", "lat", "lon", "location_precision", "speed_kmh", "heading_deg", "altitude_m", "trigger"]]
pos_out.loc[pos_out.location_precision != "exact_on_road", ["heading_deg", "altitude_m"]] = None
st_out = st.drop(columns=["ts", "charging"])[["truck_id", "timestamp_utc", "trigger", "lat", "lon", "location_precision", "speed_kmh", "odometer_km",
                                             "soc_pct", "range_km", "charging_status", "charging_power_kw", "charge_target_pct",
                                             "axle_front_kg", "axle_rear_kg", "trailer_weight_kg", "ambient_temp_c", "battery_preconditioning"]]
acc_out = acc.drop(columns=["ts"])
_ecols = [c for c in acc_out.columns if c.endswith("_kwh") or c == "motor_hours"]
acc_out.loc[~acc_out.counter_reliable, _ecols] = None
stops_out = iso(stops, ["arrive_utc", "depart_utc"])[["stop_id", "truck_id", "arrive_utc", "depart_utc", "dwell_min", "location_type", "h3_r7", "lat", "lon",
                                                       "soc_arrive_pct", "soc_depart_pct", "charged_here"]]
ses_out = iso(ses, ["start_utc", "end_utc"])

vehicles = pd.DataFrame([dict(truck_id=t["truck_id"], **t["public"], battery_est_kwh_per_100pct_soc=cap.get(t["truck_id"])) for t in CFG["trucks"]])
_cols = ["truck_id", "vehicle_type", "make", "model", "gross_combination_weight_t", "battery_nominal_kwh",
         "battery_est_kwh_per_100pct_soc", "depot", "duty", "energy_counters"]
vehicles = vehicles[[c for c in _cols if c in vehicles.columns] + [c for c in vehicles.columns if c not in _cols]]

tariff = pd.DataFrame([dict(band="night", start_local=f'{TARIFF["night_start"]:02d}:00', end_local=f'{TARIFF["night_end"]:02d}:00', import_p_per_kwh=TARIFF["night_p"]),
                       dict(band="day", start_local=f'{TARIFF["night_end"]:02d}:00', end_local="24:00", import_p_per_kwh=TARIFF["day_p"])])
tariff["standing_charge_p_per_day"] = TARIFF.get("standing_charge_p_per_day"); tariff["capacity_charge_p_per_kva_day"] = TARIFF.get("capacity_charge_p_per_kva_day")
tariff["charger_configured_p_per_kwh"] = [TARIFF.get("charger_night_p"), TARIFF.get("charger_day_p")]
tariff["notes"] = TARIFF.get("notes", "")

tables = dict(charger_sessions=iso(chg, ["start_utc", "end_utc"]), charger_intervals=iso(chg_int, ["interval_start_utc", "interval_end_utc"]),
              site_charging_load=iso(site, ["interval_start_utc", "interval_end_utc"]), vehicles=vehicles, positions=pos_out, vehicle_status=st_out, energy_counters=acc_out, stops=stops_out,
              charging_sessions=ses_out, daily_summary=daily, tariff=tariff)
for name, df in tables.items():
    df.to_csv(f"{DATA}/{name}.csv", index=False)
    pq = df.copy()
    for c in [c for c in pq.columns if c.endswith("_utc")]:
        pq[c] = pd.to_datetime(pq[c], utc=True)
    pq.to_parquet(f"{DATA}/{name}.parquet", index=False)
    print(f"{name}: {len(df)} rows")

# ---------- web JSON (for the site build) ----------
def rec(df): return json.loads(df.to_json(orient="records"))
def rows(df):  # list-of-lists with NaN as null, so browsers can JSON.parse it
    return [[None if (isinstance(v, float) and v != v) else v for v in r] for r in df.values.tolist()]
for tid in ["A", "B"]:
    p = pos_out[pos_out.truck_id == tid]
    json.dump({"truck_id": tid, "points": rows(p[["timestamp_utc", "lat", "lon", "speed_kmh", "location_precision"]]),
               "columns": ["timestamp_utc", "lat", "lon", "speed_kmh", "location_precision"]},
              open(f"{WEB}/route_{tid}.json", "w"), separators=(",", ":"))
    s = st_out[(st_out.truck_id == tid) & st_out.soc_pct.notna()]
    json.dump({"truck_id": tid, "points": rows(s[["timestamp_utc", "soc_pct", "charging_power_kw", "speed_kmh"]]),
               "columns": ["timestamp_utc", "soc_pct", "charging_power_kw", "speed_kmh"]},
              open(f"{WEB}/battery_{tid}.json", "w"), separators=(",", ":"))
json.dump(rec(daily), open(f"{WEB}/daily_summary.json", "w"), indent=1)
json.dump(rec(ses_out), open(f"{WEB}/charging_sessions.json", "w"), indent=1)
json.dump(rec(iso(chg, ["start_utc", "end_utc"])), open(f"{WEB}/charger_sessions.json", "w"), indent=1)
json.dump(rec(iso(site, ["interval_start_utc", "interval_end_utc"])), open(f"{WEB}/site_charging_load.json", "w"), separators=(",", ":"))
json.dump(rec(stops_out), open(f"{WEB}/stops.json", "w"), indent=1)
curves = {}
for r in ses.itertuples():
    s = st[(st.truck_id == r.truck_id) & (st.ts >= r.start_utc) & (st.ts <= r.end_utc + pd.Timedelta(minutes=5))]
    curves[r.session_id] = rows(s[["timestamp_utc", "soc_pct", "charging_power_kw"]])
json.dump(curves, open(f"{WEB}/charge_curves.json", "w"), separators=(",", ":"), allow_nan=False)
json.dump(dict(capacity_est=cap, window=[str(START), str(END)]), open(f"{PRIVATE}/build_meta.json", "w"))

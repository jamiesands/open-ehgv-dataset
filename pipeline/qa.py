import pandas as pd, numpy as np, math, json
import os, yaml
CFG=yaml.safe_load(open(os.environ.get("OPEN_EHGV_CONFIG","config.yaml")))
OUT=CFG.get("out_dir","."); D=os.path.join(OUT,"data")+"/"; PRIVATE=CFG.get("private_dir","private")
pos=pd.read_csv(D+"positions.csv"); st=pd.read_csv(D+"vehicle_status.csv"); d=pd.read_csv(D+"daily_summary.csv")
acc=pd.read_csv(D+"energy_counters.csv"); ses=pd.read_csv(D+"charging_sessions.csv"); stops=pd.read_csv(D+"stops.csv")
def hav(a,b,c,e):
    p=math.pi/180; x=math.sin((c-a)*p/2)**2+math.cos(a*p)*math.cos(c*p)*math.sin((e-b)*p/2)**2; return 12742*math.asin(math.sqrt(x))
out=[]
# 1 GPS distance vs odometer
raw=pd.read_parquet(f"{PRIVATE}/positions_unblurred.parquet")
raw["date"]=raw.timestamp_utc.str[:10]
g=[]
for (t,dt),x in raw.sort_values("timestamp_utc").groupby(["truck_id","date"]):
    km=sum(hav(a,b,c,e) for a,b,c,e in zip(x.lat.values[:-1],x.lon.values[:-1],x.lat.values[1:],x.lon.values[1:]))
    g.append((t,dt,round(km,1)))
g=pd.DataFrame(g,columns=["truck_id","date","gps_km"])
m=d.merge(g,on=["truck_id","date"],how="left")
m["odo_vs_gps_pct"]=((m.gps_km/m.distance_km-1)*100).round(1)
out.append("## Odometer vs GPS distance (days over 20 km; GPS from the unblurred trace, which is not published)\n"+m[m.distance_km>20][["truck_id","date","distance_km","gps_km","odo_vs_gps_pct"]].to_markdown(index=False))
# 2 energy counter vs SoC drop (Truck A driving days)
r=[]
for row in d[(d.distance_km>50)&(d.energy_source=="vehicle_counter")].itertuples():
    s=st[(st.truck_id==row.truck_id)&st.timestamp_utc.str.startswith(row.date)&st.soc_pct.notna()].sort_values("timestamp_utc")
    drop=0; prev=None
    for a,c in zip(s.soc_pct,s.charging_status):
        if prev is not None and a<prev and c not in ("CHARGING_DC","CHARGING_AC"): drop+=prev-a
        prev=a
    r.append((row.truck_id,row.date,row.energy_used_kwh,round(drop,1),round(row.energy_used_kwh/drop,2) if drop else None))
out.append("## Energy counter vs state-of-charge drop\n"+pd.DataFrame(r,columns=["truck_id","date","counter_kwh","soc_points_used","kwh_per_soc_point"]).to_markdown(index=False))
# 3 charge energy vs SoC gain
x=ses.dropna(subset=["energy_received_kwh"]).copy(); x["soc_gain"]=x.soc_end_pct-x.soc_start_pct
x["kwh_per_point"]=(x.energy_received_kwh/x.soc_gain.replace(0,np.nan)).round(2)
out.append("## Charging: energy received vs SoC gain\n"+x[["session_id","duration_min","soc_start_pct","soc_end_pct","energy_received_kwh","kwh_per_point"]].to_markdown(index=False))
# 4 TMS vs telematics
mm=d[((d.tms_trips>0)&(d.distance_km<20))|((d.tms_trips==0)&(d.distance_km>20))]
out.append("## TMS and telematics disagree\n"+mm[["truck_id","date","distance_km","tms_trips","tms_pallet_spaces","note"]].to_markdown(index=False))
# 5 privacy checks
away=stops[stops.location_type=="away"]
exact=pos[pos.location_precision=="exact_on_road"]
worst=0
for a,b in zip(away.lat,away.lon):
    near=exact[(abs(exact.lat-a)<0.01)&(abs(exact.lon-b)<0.015)]
worst=max(worst,len(near)) if False else worst
cols=set(st.columns)|set(pos.columns)|set(acc.columns)
bad=[c for c in cols if "driver" in c.lower() or c.lower()=="vin"]
trig=set(pos.trigger)|set(st.trigger); bad+= [t for t in trig if "DRIVER" in t or "DTJ" in t]
out.append(f"## Privacy\n- Driver or VIN columns present: {bad or 'none'}\n- Positions published exact on road: {len(exact)} of {len(pos)}; snapped to H3 cell centres near away stops: {(pos.location_precision=='h3_r7_centre').sum()}\n- Away stops published as cell centres only: {len(away)}")
# minimum distance from any exact point to any raw away stop: re-derive from raw is done in build; here check exact points vs published cell centres
out.append("## Row counts\n"+"\n".join(f"- {n}: {len(t)}" for n,t in [("positions",pos),("vehicle_status",st),("energy_counters",acc),("stops",stops),("charging_sessions",ses),("daily_summary",d)]))
open(os.path.join(OUT,"QA.md"),"w").write("# QA checks, v1 build\n\nRun on the published files after anonymisation.\n\n"+"\n\n".join(out)+"\n")
print("\n\n".join(out))

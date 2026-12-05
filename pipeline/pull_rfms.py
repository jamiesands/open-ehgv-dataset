"""Pull rFMS vehicle statuses and positions from a truck OEM API (tested on Renault Trucks Optifleet,
Volvo Group Vehicle API v1.0) into raw JSON-lines files, one per vehicle and resource.

Credentials come from the environment, never from this file:
  RFMS_BASE_URL   e.g. https://api.renault-trucks.com/vehicle
  RFMS_USER, RFMS_PASSWORD

Vehicles come from config.yaml (registration and vin for each truck).
Usage: python pipeline/pull_rfms.py 2026-11-21T19:00:00Z 2026-12-05T18:45:00Z

Notes from use:
- Optifleet keeps 14 days. A start time more than 14 days back returns HTTP 500.
- The Accept header must be the v1.0 one; v1.2 returns 200 with empty lists.
- Battery state of charge and energy counters need additionalContent=VOLVOGROUPSNAPSHOT,VOLVOGROUPACCUMULATED.
- Paging: when moreDataAvailable is true, call again from just after the last record's time.
"""
import base64, json, os, sys, time, urllib.request, concurrent.futures as cf
from datetime import datetime, timedelta
import yaml

CFG = yaml.safe_load(open(os.environ.get("OPEN_EHGV_CONFIG", "config.yaml")))
RAW = CFG.get("raw_dir", "raw")
BASE = os.environ["RFMS_BASE_URL"].rstrip("/")
AUTH = "Basic " + base64.b64encode(f'{os.environ["RFMS_USER"]}:{os.environ["RFMS_PASSWORD"]}'.encode()).decode()
STATUS_EXTRA = "&contentFilter=ACCUMULATED,SNAPSHOT&additionalContent=VOLVOGROUPSNAPSHOT,VOLVOGROUPACCUMULATED"

def call(resource, query):
    req = urllib.request.Request(f"{BASE}/{resource}?{query}", headers={
        "Authorization": AUTH, "Accept": f"application/x.volvogroup.com.{resource}.v1.0+json; UTF-8"})
    for attempt in range(5):
        try:
            with urllib.request.urlopen(req, timeout=120) as r:
                return json.load(r)
        except Exception as e:
            err = e; time.sleep(3 * (attempt + 1))
    raise err

def pull(reg, vin, resource, start, stop):
    key = "vehicleStatuses" if resource == "vehiclestatuses" else "vehiclePositions"
    wrap = "vehicleStatusResponse" if resource == "vehiclestatuses" else "vehiclePositionResponse"
    cur, n = start, 0
    with open(f"{RAW}/{reg}_{resource}.jsonl", "w") as f:
        while True:
            q = f"vin={vin}&starttime={cur}&stoptime={stop}&datetype=created" + (STATUS_EXTRA if resource == "vehiclestatuses" else "")
            d = call(resource, q)
            recs = (d.get(wrap) or {}).get(key) or []
            for rec in recs:
                f.write(json.dumps(rec) + "\n")
            n += len(recs)
            if not d.get("moreDataAvailable") or not recs:
                return reg, resource, n
            last = max(r["createdDateTime"] for r in recs)
            cur = (datetime.fromisoformat(last.replace("Z", "+00:00")) + timedelta(milliseconds=1)).strftime("%Y-%m-%dT%H:%M:%S.%f")[:-3] + "Z"
            time.sleep(0.3)

if __name__ == "__main__":
    start, stop = sys.argv[1:3]
    os.makedirs(RAW, exist_ok=True)
    jobs = [(t["registration"], t["vin"], res) for t in CFG["trucks"] for res in ("vehiclestatuses", "vehiclepositions")]
    with cf.ThreadPoolExecutor(2) as ex:
        for out in ex.map(lambda j: pull(*j, start, stop), jobs):
            print(*out, flush=True)

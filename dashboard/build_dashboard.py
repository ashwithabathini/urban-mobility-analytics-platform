"""Build a self-contained HTML dashboard + Tableau/Power BI-ready CSV extracts
from the dbt marts. No external JS dependencies: charts are inline SVG
generated from real mart data embedded in the page.
"""
from __future__ import annotations

import json
from pathlib import Path

import duckdb

ROOT = Path(__file__).resolve().parents[1]
WAREHOUSE = ROOT / "data" / "warehouse.duckdb"
EXTRACTS = ROOT / "data" / "extracts"


def export_extracts(con: duckdb.DuckDBPyConnection) -> list[str]:
    EXTRACTS.mkdir(parents=True, exist_ok=True)
    tables = ["mart_daily_station_demand", "mart_rider_behavior",
              "mart_peak_hours", "dim_station"]
    written = []
    for t in tables:
        path = EXTRACTS / f"{t}.csv"
        con.execute(f"COPY main.{t} TO '{path}' (HEADER, DELIMITER ',')")
        written.append(path.name)
    return written


def collect(con) -> dict:
    kpi = con.execute("""
        SELECT count(*) AS trips,
               count(DISTINCT start_station_id) AS stations,
               round(avg(duration_minutes),1) AS avg_min,
               round(100.0*avg(CASE WHEN rider_type='member' THEN 1 ELSE 0 END),1) AS member_pct,
               min(trip_date), max(trip_date)
        FROM main.fact_trips""").fetchone()
    daily = con.execute("""
        SELECT trip_date, sum(trips) FROM main.mart_rider_behavior
        GROUP BY 1 ORDER BY 1""").fetchall()
    top = con.execute("""
        SELECT s.station_name, sum(d.departures) AS dep
        FROM main.mart_daily_station_demand d
        JOIN main.dim_station s USING (station_id)
        GROUP BY 1 ORDER BY 2 DESC LIMIT 10""").fetchall()
    peak = con.execute("""
        SELECT is_weekend, start_hour, trips FROM main.mart_peak_hours
        ORDER BY is_weekend, start_hour""").fetchall()
    split = con.execute("""
        SELECT rider_type, sum(trips), round(avg(avg_duration_min),1)
        FROM main.mart_rider_behavior GROUP BY 1""").fetchall()
    return {
        "kpi": {"trips": kpi[0], "stations": kpi[1], "avg_min": kpi[2],
                "member_pct": kpi[3], "from": str(kpi[4]), "to": str(kpi[5])},
        "daily": [{"date": str(d), "trips": int(t)} for d, t in daily],
        "top_stations": [{"station": s, "departures": int(n)} for s, n in top],
        "peak": [{"weekend": bool(w), "hour": int(h), "trips": int(t)} for w, h, t in peak],
        "split": [{"rider": r, "trips": int(t), "avg_min": a} for r, t, a in split],
    }


HTML = """<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8">
<title>Urban Mobility Analytics — Citi Bike Dashboard</title>
<style>
 body{font-family:system-ui,sans-serif;margin:2rem;background:#0f172a;color:#e2e8f0}
 h1{font-size:1.6rem} .sub{color:#94a3b8}
 .kpis{display:flex;gap:1rem;flex-wrap:wrap;margin:1.5rem 0}
 .kpi{background:#1e293b;border-radius:12px;padding:1rem 1.4rem;min-width:150px}
 .kpi b{font-size:1.7rem;display:block;color:#38bdf8}
 .card{background:#1e293b;border-radius:12px;padding:1.2rem;margin:1rem 0}
 svg{width:100%;height:auto} text{fill:#cbd5e1;font-size:11px}
 .bar{fill:#38bdf8}.bar2{fill:#f59e0b} line{stroke:#475569}
</style></head><body>
<h1>Urban Mobility Analytics Platform</h1>
<p class="sub">NYC Citi Bike &middot; __FROM__ to __TO__ &middot; dbt marts on DuckDB</p>
<div class="kpis">
 <div class="kpi"><b>__TRIPS__</b>total trips</div>
 <div class="kpi"><b>__STATIONS__</b>active stations</div>
 <div class="kpi"><b>__AVGMIN__ min</b>avg trip duration</div>
 <div class="kpi"><b>__MEMBERPCT__%</b>member share</div>
</div>
<div class="card"><h2>Daily trip volume</h2><div id="daily"></div></div>
<div class="card"><h2>Top 10 departure stations</h2><div id="top"></div></div>
<div class="card"><h2>Demand by hour (weekday vs weekend)</h2><div id="peak"></div></div>
<div class="card"><h2>Member vs casual</h2><div id="split"></div></div>
<script>
const D = __DATA__;
function bars(el, rows, label, value, color){
  const max = Math.max(...rows.map(r=>r[value])), W=900, H=rows.length*26+10;
  let s = `<svg viewBox="0 0 ${W} ${H}">`;
  rows.forEach((r,i)=>{ const w=(W-320)*r[value]/max, y=i*26+4;
    s+=`<text x="0" y="${y+14}">${String(r[label]).slice(0,38)}</text>
        <rect class="${color||'bar'}" x="310" y="${y}" width="${w}" height="17" rx="3"/>
        <text x="${316+w}" y="${y+14}">${r[value].toLocaleString()}</text>`;});
  el.innerHTML = s+'</svg>';
}
function line(el, rows){
  const W=900,H=240,P=40, max=Math.max(...rows.map(r=>r.trips));
  const x=i=>P+i*(W-2*P)/(rows.length-1), y=v=>H-P-(H-2*P)*v/max;
  let pts=rows.map((r,i)=>x(i)+','+y(r.trips)).join(' ');
  el.innerHTML=`<svg viewBox="0 0 ${W} ${H}">
    <line x1="${P}" y1="${H-P}" x2="${W-P}" y2="${H-P}"/>
    <polyline fill="none" stroke="#38bdf8" stroke-width="2.5" points="${pts}"/>
    <text x="${P}" y="${H-12}">${rows[0].date}</text>
    <text x="${W-P-70}" y="${H-12}">${rows[rows.length-1].date}</text>
    <text x="${P}" y="18">peak ${max.toLocaleString()} trips/day</text></svg>`;
}
line(document.getElementById('daily'), D.daily);
bars(document.getElementById('top'), D.top_stations, 'station', 'departures');
const wd=D.peak.filter(r=>!r.weekend), we=D.peak.filter(r=>r.weekend);
const peakRows=wd.map((r,i)=>({hour:r.hour+':00', trips:r.trips, we:we[i]?we[i].trips:0}));
bars(document.getElementById('peak'), peakRows, 'hour', 'trips');
bars(document.getElementById('split'), D.split, 'rider', 'trips', 'bar2');
</script></body></html>"""


def build(warehouse: Path = WAREHOUSE) -> Path:
    con = duckdb.connect(str(warehouse), read_only=True)
    data = collect(con)
    extracts = export_extracts(con)
    con.close()
    k = data["kpi"]
    html = (HTML.replace("__DATA__", json.dumps(data))
            .replace("__FROM__", k["from"]).replace("__TO__", k["to"])
            .replace("__TRIPS__", f"{k['trips']:,}")
            .replace("__STATIONS__", f"{k['stations']:,}")
            .replace("__AVGMIN__", str(k["avg_min"]))
            .replace("__MEMBERPCT__", str(k["member_pct"])))
    out = ROOT / "dashboard" / "index.html"
    out.write_text(html)
    print(f"dashboard: {out} ({len(html)/1024:.0f} KB); extracts: {extracts}")
    return out


if __name__ == "__main__":
    build()

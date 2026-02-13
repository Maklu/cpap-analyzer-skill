#!/usr/bin/env python3
"""
CPAP HTML Report Generator (English)
Reads data from CpapStore and generates a complete HTML report with comparative analysis.
Retains original 6 sections + 8 charts + dark theme, plus comparative analysis section.
"""

import json
import os
from datetime import datetime
from collections import defaultdict

from cpap_parser import MODE_DISPLAY, fmt_dur, fmt_dur_short


def generate_html_report(serial, device, sessions, settings, comparison, monthly_trend, output_path):
    """
    Generate a complete HTML report.

    Args:
        serial: Device serial number
        device: Device info dict (from store.get_device)
        sessions: Session list (from store.get_all_sessions)
        settings: Latest device settings dict
        comparison: Recent vs historical comparison dict (from compare.recent_vs_historical)
        monthly_trend: Monthly trend list (from compare.monthly_trend)
        output_path: Output HTML file path
    """
    if not sessions:
        print("No therapy data available. Cannot generate report.")
        return

    # ============================================================
    # Statistical calculations
    # ============================================================
    total_hours = sum(s["hours"] for s in sessions)
    avg_hours = total_hours / len(sessions)
    compliant = [s for s in sessions if s["hours"] >= 4.0]
    comp_rate = len(compliant) / len(sessions) * 100
    ahis = [s["ahi"] for s in sessions]
    avg_ahi = sum(ahis) / len(ahis)
    leaks = [s["leak_avg"] for s in sessions]

    # Monthly data
    monthly = defaultdict(lambda: {"sessions": 0, "hours": 0, "ahi_sum": 0, "events": 0})
    for s in sessions:
        if s["date"]:
            k = s["date"][:7]
            monthly[k]["sessions"] += 1
            monthly[k]["hours"] += s["hours"]
            monthly[k]["ahi_sum"] += s["ahi"]
            monthly[k]["events"] += s["total_events"]
    ms = sorted(monthly.keys())

    # AHI distribution
    an = sum(1 for a in ahis if a < 5)
    am = sum(1 for a in ahis if 5 <= a < 15)
    ao = sum(1 for a in ahis if 15 <= a < 30)
    av = sum(1 for a in ahis if a >= 30)

    # Duration distribution
    d1 = sum(1 for s in sessions if s["hours"] < 1)
    d2 = sum(1 for s in sessions if 1 <= s["hours"] < 2)
    d3 = sum(1 for s in sessions if 2 <= s["hours"] < 4)
    d4 = sum(1 for s in sessions if 4 <= s["hours"] < 6)
    d5 = sum(1 for s in sessions if 6 <= s["hours"] < 8)
    d6 = sum(1 for s in sessions if s["hours"] >= 8)

    # Usage gaps
    gaps = []
    for i in range(1, len(sessions)):
        if sessions[i]["date"] and sessions[i - 1]["date"]:
            try:
                g = (datetime.fromisoformat(sessions[i]["date"]) - datetime.fromisoformat(sessions[i - 1]["date"])).total_seconds() / 86400
                if g > 7:
                    gaps.append({
                        "from": sessions[i - 1]["date"][:16].replace("T", " "),
                        "to": sessions[i]["date"][:16].replace("T", " "),
                        "days": round(g, 1),
                    })
            except (ValueError, TypeError):
                pass

    first_date = sessions[0]["date"][:16].replace("T", " ") if sessions[0]["date"] else "Unknown"
    last_date = sessions[-1]["date"][:16].replace("T", " ") if sessions[-1]["date"] else "Unknown"
    total_days = 0
    if sessions[0]["date"] and sessions[-1]["date"]:
        try:
            total_days = (datetime.fromisoformat(sessions[-1]["date"]) - datetime.fromisoformat(sessions[0]["date"])).days
        except (ValueError, TypeError):
            pass

    # Recent
    recent = [s for s in sessions if s["hours"] > 0.15][-10:]
    recent_ahi = sum(s["ahi"] for s in recent) / len(recent) if recent else 0
    recent_dur = sum(s["hours"] for s in recent) / len(recent) if recent else 0

    # Pressure/leak stats
    max_p_all = max(s["max_pressure"] for s in sessions)
    avg_mean_p = sum(s["mean_pressure"] for s in sessions) / len(sessions)
    avg_p90 = sum(s["p90_pressure"] for s in sessions) / len(sessions)
    avg_leak = sum(leaks) / len(leaks)
    avg_leak90 = sum(s["leak_90"] for s in sessions) / len(sessions)
    ll_cnt = sum(1 for s in sessions if s["large_leak_min"] > 0)
    max_leak_all = max(s["leak_max"] for s in sessions)

    # ============================================================
    # Device settings
    # ============================================================
    mode_display = MODE_DISPLAY.get(settings["mode"], settings["mode"]) if settings else "Unknown"
    prange = f'{settings["min_pressure"]:.1f} ~ {settings["max_pressure"]:.1f}' if settings and settings.get("mode") == "AutoCPAP" else "N/A"
    ramp = f'{settings["ramp_time_min"]} min, start {settings["ramp_pressure"]:.1f} cmH2O' if settings and settings.get("ramp_time_min", 0) > 0 else "Off"
    flex = f'{settings["flex"]["mode"]} Level {settings["flex"]["level"]}' if settings and settings.get("flex") else "N/A"
    hd = settings.get("humidifier", {}) if settings else {}
    if hd.get("type") == "Heated Tube":
        humid_s = f'Heated Tube (Temp {hd["tube_temp"]}, Humidity {hd["tube_humid"]})'
    elif hd.get("type") == "Off":
        humid_s = "Off"
    else:
        humid_s = f'{hd.get("type", "N/A")} Level {hd.get("level", 0)}'

    # ============================================================
    # Device props info
    # ============================================================
    model = device.get("model", "N/A") if device else "N/A"
    sw_ver = device.get("software_version", "N/A") if device else "N/A"

    props = {}
    if device and device.get("props_json"):
        try:
            props = json.loads(device["props_json"])
        except (json.JSONDecodeError, TypeError):
            pass

    # ============================================================
    # JSON data serialization
    # ============================================================
    j = json.dumps
    dates_js = j([s["date"][:16].replace("T", " ") if s["date"] else "" for s in sessions])
    ahi_js = j([s["ahi"] for s in sessions])
    dur_js = j([round(s["hours"], 2) for s in sessions])
    mean_p_js = j([s["mean_pressure"] for s in sessions])
    p90_js = j([s["p90_pressure"] for s in sessions])
    max_p_js = j([s["max_pressure"] for s in sessions])
    leak_avg_js = j([s["leak_avg"] for s in sessions])
    leak_90_js = j([s["leak_90"] for s in sessions])
    ml = j(ms)
    mses = j([monthly[m]["sessions"] for m in ms])
    mhr = j([round(monthly[m]["hours"], 1) for m in ms])
    mahi = j([round(monthly[m]["ahi_sum"] / monthly[m]["sessions"], 2) if monthly[m]["sessions"] > 0 else 0 for m in ms])
    mdur = j([round(monthly[m]["hours"] / monthly[m]["sessions"], 2) if monthly[m]["sessions"] > 0 else 0 for m in ms])

    # ============================================================
    # Comparative analysis HTML
    # ============================================================
    compare_html = ""
    if comparison and comparison["recent"]["count"] > 0:
        r = comparison["recent"]
        h = comparison["historical"]
        d = comparison["delta"]
        days = comparison["days"]

        def arrow(val):
            if val > 0:
                return f'<span style="color:var(--red)">↑ +{val:.2f}</span>'
            elif val < 0:
                return f'<span style="color:var(--green)">↓ {val:.2f}</span>'
            return '<span style="color:var(--text3)">— 0</span>'

        def arrow_inv(val):
            """Inverted arrow (lower is better, e.g. AHI)"""
            if val > 0:
                return f'<span style="color:var(--red)">↑ +{val:.2f}</span>'
            elif val < 0:
                return f'<span style="color:var(--green)">↓ {val:.2f}</span>'
            return '<span style="color:var(--text3)">— 0</span>'

        def arrow_pct(val):
            if val > 0:
                return f'<span style="color:var(--green)">↑ +{val:.1f}%</span>'
            elif val < 0:
                return f'<span style="color:var(--red)">↓ {val:.1f}%</span>'
            return '<span style="color:var(--text3)">— 0%</span>'

        compare_html = f"""
<div class="section">
<h2>7. Comparative Analysis (Last {days} Days vs History)</h2>
<div class="explain">Compares therapy data from the last {days} days with the full historical record to identify trends in treatment effectiveness.</div>
<div class="grid grid-3" style="margin-top:16px">
    <div class="card">
        <div class="card-header">Recent Average AHI</div>
        <div class="card-value {'stat-good' if r['avg_ahi']<5 else 'stat-warn' if r['avg_ahi']<15 else 'stat-bad'}">{r['avg_ahi']:.2f}</div>
        <div class="card-sub">Historical {h['avg_ahi']:.2f} | Change {arrow_inv(d['ahi'])}</div>
    </div>
    <div class="card">
        <div class="card-header">Recent Avg Duration</div>
        <div class="card-value {'stat-good' if r['avg_hours']>=4 else 'stat-warn' if r['avg_hours']>=2 else 'stat-bad'}">{r['avg_hours']:.2f}h</div>
        <div class="card-sub">Historical {h['avg_hours']:.2f}h | Change {arrow(d['hours'])}</div>
    </div>
    <div class="card">
        <div class="card-header">Recent Compliance Rate</div>
        <div class="card-value {'stat-good' if r['compliance_rate']>=70 else 'stat-warn' if r['compliance_rate']>=50 else 'stat-bad'}">{r['compliance_rate']:.1f}%</div>
        <div class="card-sub">Historical {h['compliance_rate']:.1f}% | Change {arrow_pct(d['compliance_rate'])}</div>
    </div>
</div>
"""
        # Monthly trend line chart data
        if monthly_trend:
            trend_months = j([m["month"] for m in monthly_trend])
            trend_ahi = j([m["avg_ahi"] for m in monthly_trend])
            trend_hours = j([m["avg_hours"] for m in monthly_trend])
            trend_comp = j([m["compliance_rate"] for m in monthly_trend])
            compare_html += f"""
<div class="flex-row" style="margin-top:16px">
<div class="flex-1">
<div class="chart-container">
    <div class="chart-title">Monthly AHI Trend (Comparative)</div>
    <canvas id="trendAhiChart"></canvas>
</div>
</div>
<div class="flex-1">
<div class="chart-container">
    <div class="chart-title">Monthly Compliance Rate Trend</div>
    <canvas id="trendCompChart"></canvas>
</div>
</div>
</div>
<script>
new Chart(document.getElementById('trendAhiChart'),{{type:'line',
  data:{{labels:{trend_months},datasets:[
    {{label:'Avg AHI',data:{trend_ahi},borderColor:'#fbbf24',fill:false,pointRadius:4,borderWidth:2}},
    {{label:'Avg Duration (h)',data:{trend_hours},borderColor:'#4ade80',fill:false,pointRadius:4,borderWidth:2,yAxisID:'y1'}}
  ]}},options:{{...CD,scales:{{
    x:{{...CD.scales.x}},
    y:{{...CD.scales.y,position:'left',title:{{display:true,text:'AHI',color:'#fbbf24'}},min:0}},
    y1:{{...CD.scales.y,position:'right',title:{{display:true,text:'Hours',color:'#4ade80'}},min:0,grid:{{drawOnChartArea:false}}}}
  }}}}
}});
new Chart(document.getElementById('trendCompChart'),{{type:'line',
  data:{{labels:{trend_months},datasets:[
    {{label:'Compliance (%)',data:{trend_comp},borderColor:'#38bdf8',fill:true,backgroundColor:'rgba(56,189,248,0.1)',pointRadius:4,borderWidth:2}}
  ]}},options:{{...CD,plugins:{{...CD.plugins,annotation:{{annotations:{{
    c70:{{type:'line',yMin:70,yMax:70,borderColor:'#4ade8060',borderDash:[6,3],borderWidth:1,label:{{content:'70% Recommended',display:true,position:'end',color:'#4ade80',font:{{size:10}}}}}}
  }}}}}},scales:{{x:{{...CD.scales.x}},y:{{...CD.scales.y,min:0,max:100,title:{{display:true,text:'%',color:'#38bdf8'}}}}}}}}
}});
</script>
"""
        compare_html += "</div>"

    # ============================================================
    # Data table rows
    # ============================================================
    rows = ""
    for s in sessions:
        ac = "severe" if s["ahi"] >= 30 else "moderate" if s["ahi"] >= 15 else "mild" if s["ahi"] >= 5 else "normal"
        dc = "compliant" if s["hours"] >= 4 else "non-compliant"
        date_str = s["date"][:16].replace("T", " ") if s["date"] else ""
        rows += (
            f'<tr><td>{date_str}</td>'
            f'<td class="{dc}">{fmt_dur_short(s["duration_sec"])}</td>'
            f'<td class="ahi-{ac}">{s["ahi"]:.2f}</td>'
            f'<td>{s["total_events"]}</td>'
            f'<td>{s["event_count_1"]}</td><td>{s["event_count_2"]}</td>'
            f'<td>{s["mean_pressure"]:.1f}</td><td>{s["p90_pressure"]:.1f}</td><td>{s["max_pressure"]:.1f}</td>'
            f'<td>{s["leak_avg"]}</td><td>{s["leak_90"]}</td><td>{s["leak_max"]}</td></tr>\n'
        )

    # ============================================================
    # Assemble HTML
    # ============================================================
    now_str = datetime.now().strftime("%Y-%m-%d %H:%M")

    html = f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>CPAP Therapy Data Report - {serial}</title>
<script src="https://cdn.jsdelivr.net/npm/chart.js@4.4.7/dist/chart.umd.min.js"></script>
<script src="https://cdn.jsdelivr.net/npm/chartjs-plugin-annotation@3.1.0/dist/chartjs-plugin-annotation.min.js"></script>
<style>
:root {{ --bg:#0f172a;--bg2:#1e293b;--bg3:#334155;--text:#e2e8f0;--text2:#94a3b8;--text3:#64748b;--accent:#38bdf8;--accent2:#818cf8;--green:#4ade80;--yellow:#fbbf24;--orange:#fb923c;--red:#f87171;--pink:#f472b6; }}
*{{margin:0;padding:0;box-sizing:border-box}}
body{{font-family:-apple-system,BlinkMacSystemFont,"Segoe UI","Helvetica Neue",system-ui,sans-serif;background:var(--bg);color:var(--text);line-height:1.8;padding:24px}}
.container{{max-width:1400px;margin:0 auto}}
h1{{font-size:30px;font-weight:700;margin-bottom:8px;background:linear-gradient(135deg,var(--accent),var(--accent2));-webkit-background-clip:text;-webkit-text-fill-color:transparent}}
h2{{font-size:21px;font-weight:600;color:var(--accent);margin:36px 0 16px;padding-bottom:8px;border-bottom:1px solid var(--bg3)}}
h3{{font-size:16px;font-weight:600;color:var(--text);margin:20px 0 10px}}
.subtitle{{color:var(--text2);font-size:14px;margin-bottom:28px}}
.data-source{{background:var(--bg2);border-radius:8px;padding:10px 16px;font-size:12px;color:var(--text3);margin-bottom:20px;border:1px solid var(--bg3)}}
.grid{{display:grid;gap:16px}}.grid-2{{grid-template-columns:repeat(2,1fr)}}.grid-3{{grid-template-columns:repeat(3,1fr)}}.grid-4{{grid-template-columns:repeat(4,1fr)}}
@media(max-width:900px){{.grid-2,.grid-3,.grid-4{{grid-template-columns:1fr}}}}
.card{{background:var(--bg2);border-radius:12px;padding:20px;border:1px solid var(--bg3)}}
.card-header{{font-size:13px;color:var(--text2);letter-spacing:0.5px;margin-bottom:8px}}
.card-value{{font-size:32px;font-weight:700}}.card-sub{{font-size:13px;color:var(--text3);margin-top:4px}}
.stat-good{{color:var(--green)}}.stat-warn{{color:var(--yellow)}}.stat-bad{{color:var(--red)}}.stat-info{{color:var(--accent)}}
.chart-container{{background:var(--bg2);border-radius:12px;padding:20px;border:1px solid var(--bg3);margin-bottom:16px}}
.chart-title{{font-size:15px;font-weight:600;margin-bottom:12px;color:var(--text)}}
canvas{{max-height:350px}}
table{{width:100%;border-collapse:collapse;font-size:13px}}
th{{background:var(--bg3);color:var(--text2);padding:10px 12px;text-align:left;font-weight:600;position:sticky;top:0;white-space:nowrap}}
td{{padding:8px 12px;border-bottom:1px solid var(--bg3)}}
tr:hover td{{background:rgba(56,189,248,0.05)}}
.ahi-normal{{color:var(--green);font-weight:600}}.ahi-mild{{color:var(--yellow);font-weight:600}}.ahi-moderate{{color:var(--orange);font-weight:600}}.ahi-severe{{color:var(--red);font-weight:700}}
.compliant{{color:var(--green)}}.non-compliant{{color:var(--text3)}}
.tag{{display:inline-block;padding:4px 12px;border-radius:6px;font-size:12px;margin:2px 4px 2px 0}}
.tag-setting{{background:rgba(129,140,248,0.15);color:var(--accent2)}}
.interp{{background:var(--bg2);border-radius:12px;padding:24px;border-left:4px solid var(--accent);margin:16px 0;font-size:14px}}
.interp p{{margin-bottom:12px}}.interp strong{{color:var(--accent)}}
.interp ul{{margin:8px 0 12px 20px}}.interp li{{margin-bottom:4px}}
.table-scroll{{max-height:600px;overflow-y:auto;border-radius:12px;border:1px solid var(--bg3)}}
.section{{margin-bottom:40px}}
.flex-row{{display:flex;gap:16px;flex-wrap:wrap}}.flex-1{{flex:1;min-width:300px}}
.explain{{background:var(--bg3);border-radius:8px;padding:12px 16px;font-size:13px;color:var(--text2);margin:6px 0;line-height:1.7}}
.explain b{{color:var(--text)}}
</style>
</head>
<body>
<div class="container">

<h1>CPAP Therapy Data Analysis Report</h1>
<p class="subtitle">Device: Philips Respironics {mode_display} | S/N: {serial} | Model: {model} | Date range: {first_date} to {last_date} | Generated: {now_str}</p>
<div class="data-source">Data source: SQLite database | Records: {len(sessions)} | Last updated: {now_str}</div>

<!-- ======== Key Metrics ======== -->
<div class="section">
<h2>1. Overview</h2>
<div class="explain">
<b>What is CPAP?</b> CPAP (Continuous Positive Airway Pressure) is the primary treatment for Obstructive Sleep Apnea (OSA). The machine delivers pressurized air through a mask to keep the airway open during sleep, preventing apnea and hypopnea events.
</div>
<div class="grid grid-4" style="margin-top:16px">
    <div class="card">
        <div class="card-header">Sessions</div>
        <div class="card-value stat-info">{len(sessions)}</div>
        <div class="card-sub">across {total_days} days</div>
    </div>
    <div class="card">
        <div class="card-header">Total Usage</div>
        <div class="card-value stat-info">{total_hours:.1f} hours</div>
        <div class="card-sub">avg per session {fmt_dur(int(avg_hours * 3600))}</div>
    </div>
    <div class="card">
        <div class="card-header">Average AHI</div>
        <div class="card-value {'stat-good' if avg_ahi < 5 else 'stat-warn' if avg_ahi < 15 else 'stat-bad'}">{avg_ahi:.2f}</div>
        <div class="card-sub">{'Normal' if avg_ahi < 5 else 'Mild' if avg_ahi < 15 else 'Moderate' if avg_ahi < 30 else 'Severe'} (events/hr)</div>
    </div>
    <div class="card">
        <div class="card-header">Compliance Rate</div>
        <div class="card-value {'stat-bad' if comp_rate < 50 else 'stat-warn' if comp_rate < 70 else 'stat-good'}">{comp_rate:.1f}%</div>
        <div class="card-sub">{len(compliant)}/{len(sessions)} sessions >= 4 hours</div>
    </div>
</div>
<div class="explain" style="margin-top:12px">
<b>AHI (Apnea-Hypopnea Index)</b> is the key metric for assessing sleep apnea severity, representing the number of apnea and hypopnea events per hour of sleep. Normal &lt;5 events/hr | Mild 5-15 | Moderate 15-30 | Severe &ge;30.<br>
<b>Compliance Rate</b> is the percentage of sessions with usage &ge;4 hours. Insurance typically requires &ge;4 hours on at least 70% of nights within a 30-day period.
</div>
</div>

<!-- ======== Device Settings ======== -->
<div class="section">
<h2>2. Device Settings (Current Configuration)</h2>
<div class="grid grid-3">
    <div class="card">
        <div class="card-header">Therapy Mode</div>
        <div class="card-value" style="font-size:22px">{mode_display}</div>
        <div class="card-sub">Pressure range: {prange} cmH2O</div>
    </div>
    <div class="card">
        <div class="card-header">Comfort Features</div>
        <div style="margin-top:8px">
            <span class="tag tag-setting">Flex: {flex}</span>
            <span class="tag tag-setting">Ramp: {ramp}</span>
            <span class="tag tag-setting">Humidifier: {humid_s}</span>
        </div>
    </div>
    <div class="card">
        <div class="card-header">Device Info</div>
        <div style="margin-top:8px;font-size:13px;color:var(--text2)">
            S/N: {serial}<br>Model: {model}<br>
            Firmware: v{sw_ver}<br>
            Data format: {props.get("DataFormat", "N/A")} v{props.get("DataFormatVersion", "N/A")}
        </div>
    </div>
</div>
<div class="explain" style="margin-top:12px">
<b>AutoCPAP (Auto-Adjusting Positive Airway Pressure)</b>: The machine automatically adjusts output pressure within the set range. It increases pressure when airway obstruction is detected and decreases when the airway is clear, balancing treatment efficacy and comfort.<br>
<b>Flex (Expiratory Pressure Relief)</b>: Reduces pressure during exhalation to decrease the sensation of breathing against pressure, improving comfort. Higher levels provide greater pressure relief during exhalation.<br>
<b>Ramp</b>: Gradually increases from a lower starting pressure to the treatment pressure after power-on, helping the user fall asleep. Current setting: {ramp}.<br>
<b>cmH2O (centimeters of water)</b>: The unit of measure for airway positive pressure. Higher values mean greater positive pressure delivered to the airway. Typical CPAP treatment pressure ranges from 4 to 20 cmH2O.
</div>
</div>

<!-- ======== Detailed Analysis ======== -->
<div class="section">
<h2>3. Detailed Analysis</h2>

<div class="interp" style="border-left-color:{'var(--red)' if comp_rate < 50 else 'var(--yellow)' if comp_rate < 70 else 'var(--green)'}">
<h3 style="color:{'var(--red)' if comp_rate < 50 else 'var(--yellow)' if comp_rate < 70 else 'var(--green)'};margin-top:0">&#9888; Usage Compliance: {'Critically Low' if comp_rate < 50 else 'Needs Improvement' if comp_rate < 70 else 'Good'}</h3>
<p>Out of {len(sessions)} total sessions, <strong style="color:{'var(--red)' if comp_rate < 50 else 'var(--yellow)' if comp_rate < 70 else 'var(--green)'}">{len(compliant)} sessions ({comp_rate:.1f}%)</strong> met the clinical compliance threshold of &ge;4 hours per session.</p>
<p>Average session duration: <strong>{fmt_dur(int(avg_hours * 3600))}</strong>. {'Well below the recommended minimum of 4 hours per night.' if avg_hours < 4 else 'Meets the recommended minimum of 4 hours per night.'}</p>
</div>

<div class="interp" style="border-left-color:var(--yellow)">
<h3 style="color:var(--yellow);margin-top:0">&#128202; AHI Analysis</h3>
<p>Overall average AHI is <strong>{avg_ahi:.2f} events/hr</strong>, {'within normal range (&lt;5)' if avg_ahi < 5 else 'in the mild range (5-15)' if avg_ahi < 15 else 'in the moderate range (15-30)' if avg_ahi < 30 else 'in the severe range (&ge;30)'}.</p>
<ul>
<li><span style="color:var(--green)">&#9679;</span> Normal (&lt;5): <strong>{an}</strong> sessions ({an / len(sessions) * 100:.0f}%)</li>
<li><span style="color:var(--yellow)">&#9679;</span> Mild (5-15): <strong>{am}</strong> sessions ({am / len(sessions) * 100:.0f}%)</li>
<li><span style="color:var(--orange)">&#9679;</span> Moderate (15-30): <strong>{ao}</strong> sessions ({ao / len(sessions) * 100:.0f}%)</li>
<li><span style="color:var(--red)">&#9679;</span> Severe (&ge;30): <strong>{av}</strong> sessions ({av / len(sessions) * 100:.0f}%)</li>
</ul>
</div>

<div class="interp" style="border-left-color:var(--accent)">
<h3 style="color:var(--accent);margin-top:0">&#128168; Pressure Analysis</h3>
<ul>
<li>Average output pressure: <strong>{avg_mean_p:.1f} cmH2O</strong></li>
<li>90th percentile pressure: <strong>{avg_p90:.1f} cmH2O</strong></li>
<li>Maximum pressure recorded: <strong>{max_p_all:.1f} cmH2O</strong></li>
</ul>
</div>

<div class="interp" style="border-left-color:var(--green)">
<h3 style="color:var(--green);margin-top:0">&#128168; Leak Analysis</h3>
<p>Average leak: <strong>{avg_leak:.1f}</strong> | 90th percentile leak: <strong>{avg_leak90:.1f}</strong></p>
<p>Sessions with large leaks: <strong>{ll_cnt}</strong> out of {len(sessions)} sessions</p>
</div>

{'<div class="interp" style="border-left-color:var(--red)"><h3 style="color:var(--red);margin-top:0">&#9203; Usage Gap Analysis</h3><p>Found <strong>' + str(len(gaps)) + ' gaps exceeding 7 days</strong>:</p><ul>' + "".join(f'<li>{g["from"]} &rarr; {g["to"]} (<strong>{g["days"]:.0f} days</strong>)</li>' for g in gaps) + '</ul></div>' if gaps else ''}

<div class="interp" style="border-left-color:var(--pink)">
<h3 style="color:var(--pink);margin-top:0">&#128338; Recent Performance (Last 10 Valid Sessions)</h3>
<p>Recent avg AHI: <strong style="color:{'var(--red)' if recent_ahi > 10 else 'var(--yellow)' if recent_ahi > 5 else 'var(--green)'}">{recent_ahi:.2f} events/hr</strong> | Recent avg duration: <strong>{fmt_dur(int(recent_dur * 3600))}</strong></p>
</div>
</div>

<!-- ======== Charts ======== -->
<div class="section">
<h2>4. Trend Charts</h2>

<div class="flex-row">
<div class="flex-1">
<div class="chart-container">
    <div class="chart-title">AHI Trend (Per Session)</div>
    <canvas id="ahiChart"></canvas>
</div>
</div>
<div class="flex-1">
<div class="chart-container">
    <div class="chart-title">Session Duration (Hours)</div>
    <canvas id="durationChart"></canvas>
</div>
</div>
</div>

<div class="flex-row">
<div class="flex-1">
<div class="chart-container">
    <div class="chart-title">Pressure Trend (cmH2O)</div>
    <canvas id="pressureChart"></canvas>
</div>
</div>
<div class="flex-1">
<div class="chart-container">
    <div class="chart-title">Leak Trend</div>
    <canvas id="leakChart"></canvas>
</div>
</div>
</div>

<div class="flex-row">
<div class="flex-1">
<div class="chart-container">
    <div class="chart-title">AHI Severity Distribution</div>
    <canvas id="ahiDistChart"></canvas>
</div>
</div>
<div class="flex-1">
<div class="chart-container">
    <div class="chart-title">Duration Distribution</div>
    <canvas id="durDistChart"></canvas>
</div>
</div>
</div>

<div class="flex-row">
<div class="flex-1">
<div class="chart-container">
    <div class="chart-title">Monthly Statistics (Sessions & Total Hours)</div>
    <canvas id="monthlyChart"></canvas>
</div>
</div>
<div class="flex-1">
<div class="chart-container">
    <div class="chart-title">Monthly AHI & Duration</div>
    <canvas id="monthlyAhiChart"></canvas>
</div>
</div>
</div>
</div>

<!-- ======== Data Table ======== -->
<div class="section">
<h2>5. All Sessions ({len(sessions)} total)</h2>
<div class="explain">
The table below lists every therapy session. <b>AHI</b> is color-coded by severity (green=Normal, yellow=Mild, orange=Moderate, red=Severe).<br>
<b>OA+H</b> = Obstructive Apnea + Hypopnea count | <b>CA+H</b> = Central Apnea + Hypopnea count
</div>
<div class="table-scroll" style="margin-top:12px">
<table>
<thead><tr>
<th>Date</th><th>Duration</th><th>AHI</th><th>Events</th><th>OA+H</th><th>CA+H</th><th>Avg P</th><th>P90</th><th>Max P</th><th>Avg Leak</th><th>Leak 90</th><th>Max Leak</th>
</tr></thead>
<tbody>{rows}</tbody>
</table>
</div>
</div>

<!-- ======== Glossary ======== -->
<div class="section">
<h2>6. Glossary</h2>
<div class="card" style="font-size:14px;color:var(--text2);line-height:2">
<p><b style="color:var(--text)">CPAP (Continuous Positive Airway Pressure)</b> — Delivers a continuous stream of pressurized air through a mask to the upper airway, preventing the tongue base and pharyngeal tissues from collapsing and obstructing the airway during sleep.</p>
<p><b style="color:var(--text)">AHI (Apnea-Hypopnea Index)</b> — The total number of apnea and hypopnea events per hour of sleep. Normal &lt;5 | Mild 5-15 | Moderate 15-30 | Severe &ge;30.</p>
<p><b style="color:var(--text)">Leak</b> — The amount of air leaking between the mask and face. Excessive leaks reduce treatment effectiveness.</p>
<p><b style="color:var(--text)">cmH2O (centimeters of water)</b> — The unit of pressure. CPAP treatment pressure typically ranges from 4 to 20 cmH2O.</p>
<p><b style="color:var(--text)">Compliance</b> — Using the device for &ge;4 hours per night, with at least 70% of nights meeting this threshold within a 30-day period.</p>
</div>
</div>

{compare_html}

<p style="text-align:center;color:var(--text3);font-size:12px;margin-top:40px;padding-bottom:20px">
This report was auto-generated by the CPAP Long-Term Therapy Tracker | Data source: SQLite database | For reference only, not a medical diagnosis
</p>
</div>

<!-- ======== Chart.js ======== -->
<script>
const CD={{responsive:true,maintainAspectRatio:true,
  plugins:{{legend:{{labels:{{color:'#94a3b8',font:{{size:11}}}}}}}},
  scales:{{x:{{ticks:{{color:'#64748b',font:{{size:10}},maxRotation:45}},grid:{{color:'rgba(71,85,105,0.3)'}}}},y:{{ticks:{{color:'#64748b'}},grid:{{color:'rgba(71,85,105,0.3)'}}}}}}}};

new Chart(document.getElementById('ahiChart'),{{type:'scatter',
  data:{{datasets:[{{label:'AHI',
    data:{j([{"x": i, "y": s["ahi"]} for i, s in enumerate(sessions)])},
    backgroundColor:{j(['#4ade80' if s["ahi"] < 5 else '#fbbf24' if s["ahi"] < 15 else '#fb923c' if s["ahi"] < 30 else '#f87171' for s in sessions])},
    pointRadius:4}}]}},
  options:{{...CD,plugins:{{...CD.plugins,annotation:{{annotations:{{
    l5:{{type:'line',yMin:5,yMax:5,borderColor:'#fbbf2480',borderDash:[6,3],borderWidth:1,label:{{content:'Normal/Mild',display:true,position:'end',color:'#fbbf24',font:{{size:10}}}}}},
    l15:{{type:'line',yMin:15,yMax:15,borderColor:'#fb923c80',borderDash:[6,3],borderWidth:1,label:{{content:'Mild/Moderate',display:true,position:'end',color:'#fb923c',font:{{size:10}}}}}},
    l30:{{type:'line',yMin:30,yMax:30,borderColor:'#f8717180',borderDash:[6,3],borderWidth:1,label:{{content:'Moderate/Severe',display:true,position:'end',color:'#f87171',font:{{size:10}}}}}}
  }}}}}},scales:{{x:{{...CD.scales.x,title:{{display:true,text:'Session #',color:'#94a3b8'}}}},y:{{...CD.scales.y,title:{{display:true,text:'AHI (events/hr)',color:'#94a3b8'}},min:0}}}}}}
}});

new Chart(document.getElementById('durationChart'),{{type:'bar',
  data:{{labels:{dates_js},datasets:[{{label:'Duration (hours)',data:{dur_js},
    backgroundColor:{j(['#4ade8080' if s["hours"] >= 4 else '#64748b60' for s in sessions])},
    borderColor:{j(['#4ade80' if s["hours"] >= 4 else '#64748b' for s in sessions])},borderWidth:1}}]}},
  options:{{...CD,plugins:{{...CD.plugins,annotation:{{annotations:{{
    c:{{type:'line',yMin:4,yMax:4,borderColor:'#4ade8080',borderDash:[6,3],borderWidth:2,label:{{content:'4h Compliance',display:true,position:'end',color:'#4ade80',font:{{size:10}}}}}}
  }}}}}},scales:{{x:{{display:false}},y:{{...CD.scales.y,title:{{display:true,text:'Hours',color:'#94a3b8'}},min:0}}}}}}
}});

new Chart(document.getElementById('pressureChart'),{{type:'line',
  data:{{labels:{dates_js},datasets:[
    {{label:'Avg Pressure',data:{mean_p_js},borderColor:'#38bdf8',fill:false,pointRadius:2,borderWidth:1.5}},
    {{label:'P90 Pressure',data:{p90_js},borderColor:'#818cf8',fill:false,pointRadius:2,borderWidth:1.5}},
    {{label:'Max Pressure',data:{max_p_js},borderColor:'#f4728650',fill:false,pointRadius:1,borderWidth:1,borderDash:[3,3]}}
  ]}},options:{{...CD,scales:{{x:{{display:false}},y:{{...CD.scales.y,title:{{display:true,text:'cmH2O',color:'#94a3b8'}},min:0}}}}}}
}});

new Chart(document.getElementById('leakChart'),{{type:'line',
  data:{{labels:{dates_js},datasets:[
    {{label:'Avg Leak',data:{leak_avg_js},borderColor:'#fb923c',fill:false,pointRadius:2,borderWidth:1.5}},
    {{label:'Leak 90',data:{leak_90_js},borderColor:'#f4728660',fill:false,pointRadius:1,borderWidth:1,borderDash:[3,3]}}
  ]}},options:{{...CD,scales:{{x:{{display:false}},y:{{...CD.scales.y,title:{{display:true,text:'Leak',color:'#94a3b8'}},min:0}}}}}}
}});

new Chart(document.getElementById('ahiDistChart'),{{type:'doughnut',
  data:{{labels:['Normal (<5)','Mild (5-15)','Moderate (15-30)','Severe (>=30)'],
    datasets:[{{data:[{an},{am},{ao},{av}],backgroundColor:['#4ade80','#fbbf24','#fb923c','#f87171'],borderWidth:0}}]}},
  options:{{responsive:true,plugins:{{legend:{{position:'bottom',labels:{{color:'#94a3b8',padding:16,font:{{size:12}}}}}}}}}}
}});

new Chart(document.getElementById('durDistChart'),{{type:'doughnut',
  data:{{labels:['<1h','1-2h','2-4h','4-6h','6-8h','>8h'],
    datasets:[{{data:[{d1},{d2},{d3},{d4},{d5},{d6}],backgroundColor:['#64748b','#94a3b8','#fbbf24','#4ade80','#38bdf8','#818cf8'],borderWidth:0}}]}},
  options:{{responsive:true,plugins:{{legend:{{position:'bottom',labels:{{color:'#94a3b8',padding:16,font:{{size:12}}}}}}}}}}
}});

new Chart(document.getElementById('monthlyChart'),{{type:'bar',
  data:{{labels:{ml},datasets:[
    {{label:'Sessions',data:{mses},backgroundColor:'#38bdf860',borderColor:'#38bdf8',borderWidth:1,yAxisID:'y'}},
    {{label:'Total Hours',data:{mhr},type:'line',borderColor:'#818cf8',pointRadius:4,borderWidth:2,yAxisID:'y1'}}
  ]}},options:{{...CD,scales:{{
    x:{{...CD.scales.x}},
    y:{{...CD.scales.y,position:'left',title:{{display:true,text:'Sessions',color:'#38bdf8'}}}},
    y1:{{...CD.scales.y,position:'right',title:{{display:true,text:'Hours',color:'#818cf8'}},grid:{{drawOnChartArea:false}}}}
  }}}}
}});

new Chart(document.getElementById('monthlyAhiChart'),{{type:'bar',
  data:{{labels:{ml},datasets:[
    {{label:'Avg AHI',data:{mahi},backgroundColor:'#fbbf2460',borderColor:'#fbbf24',borderWidth:1,yAxisID:'y'}},
    {{label:'Avg Duration (h)',data:{mdur},type:'line',borderColor:'#4ade80',pointRadius:4,borderWidth:2,yAxisID:'y1'}}
  ]}},options:{{...CD,plugins:{{...CD.plugins,annotation:{{annotations:{{
    a5:{{type:'line',yMin:5,yMax:5,borderColor:'#fbbf2440',borderDash:[4,4],borderWidth:1,yScaleID:'y'}}
  }}}}}},scales:{{
    x:{{...CD.scales.x}},
    y:{{...CD.scales.y,position:'left',title:{{display:true,text:'AHI',color:'#fbbf24'}},min:0}},
    y1:{{...CD.scales.y,position:'right',title:{{display:true,text:'Hours',color:'#4ade80'}},min:0,grid:{{drawOnChartArea:false}}}}
  }}}}
}});
</script>
</body></html>"""

    os.makedirs(os.path.dirname(output_path) or ".", exist_ok=True)
    with open(output_path, "w", encoding="utf-8") as f:
        f.write(html)

#!/usr/bin/env python3
"""
CPAP data comparison and analysis engine.
Supports recent vs historical comparison, monthly trend analysis, and anomaly detection.
"""

from datetime import datetime, timedelta


class CpapCompare:
    def __init__(self, store):
        self.store = store

    def recent_vs_historical(self, serial, days=30):
        """
        Compare last N days vs full history for AHI, duration, compliance rate.
        Returns dict: {recent: {...}, historical: {...}, delta: {...}}
        """
        all_sessions = self.store.get_all_sessions(serial)
        if not all_sessions:
            return None

        cutoff = (datetime.now() - timedelta(days=days)).isoformat()
        recent = [s for s in all_sessions if s["date"] and s["date"] >= cutoff]
        historical = all_sessions

        def stats(sessions):
            if not sessions:
                return {"count": 0, "avg_ahi": 0, "avg_hours": 0, "compliance_rate": 0,
                        "avg_leak": 0, "avg_pressure": 0}
            avg_ahi = sum(s["ahi"] for s in sessions) / len(sessions)
            avg_hours = sum(s["hours"] for s in sessions) / len(sessions)
            compliant = sum(1 for s in sessions if s["hours"] >= 4.0)
            avg_leak = sum(s["leak_avg"] for s in sessions) / len(sessions)
            avg_pressure = sum(s["mean_pressure"] for s in sessions) / len(sessions)
            return {
                "count": len(sessions),
                "avg_ahi": round(avg_ahi, 2),
                "avg_hours": round(avg_hours, 2),
                "compliance_rate": round(compliant / len(sessions) * 100, 1),
                "avg_leak": round(avg_leak, 1),
                "avg_pressure": round(avg_pressure, 1),
            }

        r = stats(recent)
        h = stats(historical)

        def delta(rv, hv):
            if hv == 0:
                return 0
            return round(rv - hv, 2)

        return {
            "days": days,
            "recent": r,
            "historical": h,
            "delta": {
                "ahi": delta(r["avg_ahi"], h["avg_ahi"]),
                "hours": delta(r["avg_hours"], h["avg_hours"]),
                "compliance_rate": delta(r["compliance_rate"], h["compliance_rate"]),
                "leak": delta(r["avg_leak"], h["avg_leak"]),
                "pressure": delta(r["avg_pressure"], h["avg_pressure"]),
            },
        }

    def monthly_trend(self, serial, months=12):
        """
        Monthly trend analysis with improving/worsening/stable classification.
        Returns [{"month": ..., "avg_ahi": ..., "avg_hours": ..., "trend": ...}, ...]
        """
        monthly = self.store.get_monthly_summary(serial)
        if not monthly:
            return []

        # Take the most recent N months
        recent_months = monthly[-months:]

        result = []
        for i, m in enumerate(recent_months):
            entry = {
                "month": m["month"],
                "sessions": m["sessions"],
                "total_hours": round(m["total_hours"], 1),
                "avg_hours": round(m["avg_hours"], 2),
                "avg_ahi": round(m["avg_ahi"], 2),
                "compliance_rate": round(m["compliant_count"] / m["sessions"] * 100, 1) if m["sessions"] > 0 else 0,
            }

            # Compare with previous month to determine trend
            if i > 0:
                prev = recent_months[i - 1]
                prev_ahi = prev["avg_ahi"]
                curr_ahi = m["avg_ahi"]
                if prev_ahi > 0:
                    change = (curr_ahi - prev_ahi) / prev_ahi
                    if change < -0.1:
                        entry["ahi_trend"] = "improving"
                    elif change > 0.1:
                        entry["ahi_trend"] = "worsening"
                    else:
                        entry["ahi_trend"] = "stable"
                else:
                    entry["ahi_trend"] = "stable"
            else:
                entry["ahi_trend"] = "baseline"

            result.append(entry)

        return result

    def detect_anomalies(self, serial):
        """
        Anomaly detection: AHI > 2x mean, high leak, abnormally short usage, etc.
        Returns [{"date": ..., "type": ..., "detail": ...}, ...]
        """
        sessions = self.store.get_all_sessions(serial)
        if len(sessions) < 5:
            return []

        # Calculate baseline statistics
        avg_ahi = sum(s["ahi"] for s in sessions) / len(sessions)
        avg_leak = sum(s["leak_avg"] for s in sessions) / len(sessions)
        avg_hours = sum(s["hours"] for s in sessions) / len(sessions)

        anomalies = []
        for s in sessions:
            date_str = s["date"][:10] if s["date"] else "Unknown"

            # Abnormally high AHI
            if avg_ahi > 0 and s["ahi"] > avg_ahi * 2 and s["ahi"] > 10:
                anomalies.append({
                    "date": date_str,
                    "type": "ahi_high",
                    "detail": f'AHI {s["ahi"]:.1f} ({s["ahi"]/avg_ahi:.1f}x mean)',
                    "session_id": s["session_id"],
                })

            # Abnormally high leak
            if avg_leak > 0 and s["leak_avg"] > avg_leak * 2.5 and s["leak_avg"] > 30:
                anomalies.append({
                    "date": date_str,
                    "type": "leak_high",
                    "detail": f'Avg leak {s["leak_avg"]} ({s["leak_avg"]/avg_leak:.1f}x mean)',
                    "session_id": s["session_id"],
                })

            # Abnormally short usage (< 15 min with data)
            if 0 < s["hours"] < 0.25:
                anomalies.append({
                    "date": date_str,
                    "type": "short_usage",
                    "detail": f'Only {s["duration_sec"]//60} min usage',
                    "session_id": s["session_id"],
                })

        return anomalies

    def generate_summary_text(self, serial):
        """Generate a text summary (used by Skill and --summary)"""
        device = self.store.get_device(serial)
        sessions = self.store.get_all_sessions(serial)
        if not sessions:
            return f"Device {serial} has no therapy data."

        count = len(sessions)
        first_date = sessions[0]["date"][:10] if sessions[0]["date"] else "Unknown"
        last_date = sessions[-1]["date"][:10] if sessions[-1]["date"] else "Unknown"
        total_hours = sum(s["hours"] for s in sessions)
        avg_hours = total_hours / count
        avg_ahi = sum(s["ahi"] for s in sessions) / count
        compliant = sum(1 for s in sessions if s["hours"] >= 4.0)
        comp_rate = compliant / count * 100

        # AHI severity level
        if avg_ahi < 5:
            ahi_level = "Normal (<5/hr)"
        elif avg_ahi < 15:
            ahi_level = "Mild (5~15/hr)"
        elif avg_ahi < 30:
            ahi_level = "Moderate (15~30/hr)"
        else:
            ahi_level = "Severe (>=30/hr)"

        lines = [
            f"===== CPAP Therapy Summary =====",
            f"Device: {device['model'] if device else serial} (Serial: {serial})",
            f"Date range: {first_date} to {last_date}",
            f"",
            f"--- Overall Statistics ---",
            f"Sessions: {count}",
            f"Total hours: {total_hours:.1f} hrs",
            f"Avg duration: {avg_hours:.1f} hrs/session",
            f"Avg AHI: {avg_ahi:.2f}/hr ({ahi_level})",
            f"Compliance (>=4hrs): {comp_rate:.1f}% ({compliant}/{count} sessions)",
        ]

        # Recent trend
        compare = self.recent_vs_historical(serial, 30)
        if compare and compare["recent"]["count"] > 0:
            r = compare["recent"]
            d = compare["delta"]
            lines.append("")
            lines.append(f"--- Last 30 Days Trend ---")
            lines.append(f"Recent sessions: {r['count']}")
            lines.append(f"Recent avg AHI: {r['avg_ahi']:.2f} (vs history {'↑' if d['ahi'] > 0 else '↓'}{abs(d['ahi']):.2f})")
            lines.append(f"Recent avg duration: {r['avg_hours']:.2f} hrs (vs history {'↑' if d['hours'] > 0 else '↓'}{abs(d['hours']):.2f})")
            lines.append(f"Recent compliance: {r['compliance_rate']:.1f}% (vs history {'↑' if d['compliance_rate'] > 0 else '↓'}{abs(d['compliance_rate']):.1f}%)")
        else:
            lines.append("")
            lines.append("--- No therapy data in last 30 days ---")

        # Anomaly alerts
        anomalies = self.detect_anomalies(serial)
        recent_anomalies = [a for a in anomalies if a["date"] >= (datetime.now() - timedelta(days=90)).strftime("%Y-%m-%d")]
        if recent_anomalies:
            lines.append("")
            lines.append(f"--- Anomalies (Last 90 Days): {len(recent_anomalies)} found ---")
            for a in recent_anomalies[-5:]:
                type_en = {"ahi_high": "High AHI", "leak_high": "High Leak", "short_usage": "Short Usage"}.get(a["type"], a["type"])
                lines.append(f"  {a['date']}: {type_en} - {a['detail']}")

        # Settings info
        settings = self.store.get_latest_settings(serial)
        if settings:
            from cpap_parser import MODE_DISPLAY
            mode_display = MODE_DISPLAY.get(settings.get("mode", ""), settings.get("mode", "Unknown"))
            flex = settings.get("flex", {})
            lines.append("")
            lines.append(f"--- Current Settings ---")
            lines.append(f"Mode: {mode_display}")
            if settings.get("mode") == "AutoCPAP":
                lines.append(f"Pressure range: {settings['min_pressure']:.1f} ~ {settings['max_pressure']:.1f} cmH2O")
            lines.append(f"Flex: {flex.get('mode', 'N/A')} level {flex.get('level', 0)}")

        return "\n".join(lines)

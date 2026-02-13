#!/usr/bin/env python3
"""
CPAP data SQLite persistent storage.
Supports incremental updates, idempotent inserts, date range queries, and aggregate statistics.
"""

import sqlite3
import os
import json
from datetime import datetime

# Default database path
DEFAULT_DB_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "data", "cpap_history.db")


class CpapStore:
    def __init__(self, db_path=None):
        self.db_path = db_path or DEFAULT_DB_PATH
        os.makedirs(os.path.dirname(self.db_path), exist_ok=True)
        self.conn = sqlite3.connect(self.db_path)
        self.conn.row_factory = sqlite3.Row
        self.conn.execute("PRAGMA journal_mode=WAL")
        self._init_schema()

    def _init_schema(self):
        """Initialize database table schema."""
        self.conn.executescript("""
            CREATE TABLE IF NOT EXISTS devices (
                serial TEXT PRIMARY KEY,
                model TEXT,
                software_version TEXT,
                family INTEGER,
                family_version INTEGER,
                first_date TEXT,
                last_date TEXT,
                is_active INTEGER DEFAULT 0,
                props_json TEXT,
                updated_at TEXT
            );

            CREATE TABLE IF NOT EXISTS sessions (
                session_id INTEGER NOT NULL,
                serial TEXT NOT NULL,
                date TEXT,
                duration_sec INTEGER,
                hours REAL,
                ahi REAL,
                total_events INTEGER,
                event_count_1 INTEGER,
                event_count_2 INTEGER,
                mean_pressure REAL,
                p90_pressure REAL,
                max_pressure REAL,
                min_pressure REAL,
                leak_avg INTEGER,
                leak_90 INTEGER,
                leak_max INTEGER,
                large_leak_min INTEGER,
                file_name TEXT,
                PRIMARY KEY (session_id, serial)
            );

            CREATE TABLE IF NOT EXISTS settings_history (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                serial TEXT NOT NULL,
                recorded_at TEXT NOT NULL,
                mode TEXT,
                min_pressure REAL,
                max_pressure REAL,
                ramp_time_min INTEGER,
                ramp_pressure REAL,
                flex_mode TEXT,
                flex_level INTEGER,
                humidifier_type TEXT,
                humidifier_level INTEGER,
                settings_json TEXT
            );

            CREATE TABLE IF NOT EXISTS parse_state (
                serial TEXT PRIMARY KEY,
                last_parsed_file TEXT,
                last_parsed_at TEXT,
                total_files_parsed INTEGER DEFAULT 0
            );

            CREATE INDEX IF NOT EXISTS idx_sessions_date ON sessions(date);
            CREATE INDEX IF NOT EXISTS idx_sessions_serial ON sessions(serial);
        """)
        self.conn.commit()

    def upsert_device(self, serial, props):
        """Insert or update device information."""
        first_ts = int(props.get("FirstDate", 0))
        last_ts = int(props.get("LastDate", 0))
        first_date = datetime.fromtimestamp(first_ts).isoformat() if first_ts > 0 else None
        last_date = datetime.fromtimestamp(last_ts).isoformat() if last_ts > 0 else None

        self.conn.execute("""
            INSERT INTO devices (serial, model, software_version, family, family_version,
                                 first_date, last_date, is_active, props_json, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(serial) DO UPDATE SET
                model=excluded.model, software_version=excluded.software_version,
                first_date=excluded.first_date, last_date=excluded.last_date,
                is_active=excluded.is_active, props_json=excluded.props_json,
                updated_at=excluded.updated_at
        """, (
            serial,
            props.get("ModelNumber", ""),
            props.get("SoftwareVersion", "").strip(),
            int(props.get("Family", 0)),
            int(props.get("FamilyVersion", 0)),
            first_date, last_date,
            1 if props.get("_is_active") else 0,
            json.dumps(props, ensure_ascii=False),
            datetime.now().isoformat(),
        ))
        self.conn.commit()

    def upsert_sessions(self, serial, sessions):
        """Batch insert session records; skip on primary key conflict. Returns the number of newly inserted records."""
        inserted = 0
        for s in sessions:
            date_str = s["date"].isoformat() if s["date"] else None
            try:
                self.conn.execute("""
                    INSERT OR IGNORE INTO sessions
                    (session_id, serial, date, duration_sec, hours, ahi, total_events,
                     event_count_1, event_count_2, mean_pressure, p90_pressure, max_pressure,
                     min_pressure, leak_avg, leak_90, leak_max, large_leak_min, file_name)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """, (
                    s["session_id"], serial, date_str,
                    s["duration_sec"], s["hours"], s["ahi"], s["total_events"],
                    s["event_count_1"], s["event_count_2"],
                    s["mean_pressure"], s["p90_pressure"], s["max_pressure"], s["min_pressure"],
                    s["leak_avg"], s["leak_90"], s["leak_max"], s["large_leak_min"],
                    s.get("file", ""),
                ))
                if self.conn.total_changes:
                    inserted += 1
            except sqlite3.IntegrityError:
                pass
        self.conn.commit()
        return inserted

    def record_settings(self, serial, settings):
        """Record device settings change (only inserts a new row when settings actually change)."""
        if not settings:
            return

        settings_json = json.dumps(settings, ensure_ascii=False)

        # Check if the latest settings record is the same
        last = self.conn.execute(
            "SELECT settings_json FROM settings_history WHERE serial=? ORDER BY id DESC LIMIT 1",
            (serial,)
        ).fetchone()

        if last and last["settings_json"] == settings_json:
            return  # Settings unchanged, skip

        flex = settings.get("flex", {})
        humid = settings.get("humidifier", {})
        self.conn.execute("""
            INSERT INTO settings_history
            (serial, recorded_at, mode, min_pressure, max_pressure, ramp_time_min, ramp_pressure,
             flex_mode, flex_level, humidifier_type, humidifier_level, settings_json)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            serial, datetime.now().isoformat(),
            settings.get("mode"), settings.get("min_pressure"), settings.get("max_pressure"),
            settings.get("ramp_time_min"), settings.get("ramp_pressure"),
            flex.get("mode"), flex.get("level"),
            humid.get("type"), humid.get("level"),
            settings_json,
        ))
        self.conn.commit()

    def update_parse_state(self, serial, last_file, total_files):
        """Update incremental parse state."""
        self.conn.execute("""
            INSERT INTO parse_state (serial, last_parsed_file, last_parsed_at, total_files_parsed)
            VALUES (?, ?, ?, ?)
            ON CONFLICT(serial) DO UPDATE SET
                last_parsed_file=excluded.last_parsed_file,
                last_parsed_at=excluded.last_parsed_at,
                total_files_parsed=parse_state.total_files_parsed + excluded.total_files_parsed
        """, (serial, last_file, datetime.now().isoformat(), total_files))
        self.conn.commit()

    def get_parse_state(self, serial):
        """Get incremental parse state."""
        row = self.conn.execute(
            "SELECT * FROM parse_state WHERE serial=?", (serial,)
        ).fetchone()
        return dict(row) if row else None

    def get_all_sessions(self, serial=None, date_from=None, date_to=None):
        """Query session records by date range."""
        query = "SELECT * FROM sessions WHERE 1=1"
        params = []
        if serial:
            query += " AND serial=?"
            params.append(serial)
        if date_from:
            query += " AND date>=?"
            params.append(date_from)
        if date_to:
            query += " AND date<=?"
            params.append(date_to)
        query += " ORDER BY date ASC"
        rows = self.conn.execute(query, params).fetchall()
        return [dict(r) for r in rows]

    def get_device(self, serial):
        """Get device information."""
        row = self.conn.execute("SELECT * FROM devices WHERE serial=?", (serial,)).fetchone()
        return dict(row) if row else None

    def get_active_device(self):
        """Get the active device."""
        row = self.conn.execute("SELECT * FROM devices WHERE is_active=1 LIMIT 1").fetchone()
        return dict(row) if row else None

    def get_all_devices(self):
        """Get all devices."""
        rows = self.conn.execute("SELECT * FROM devices ORDER BY is_active DESC").fetchall()
        return [dict(r) for r in rows]

    def get_latest_settings(self, serial):
        """Get the latest device settings."""
        row = self.conn.execute(
            "SELECT * FROM settings_history WHERE serial=? ORDER BY id DESC LIMIT 1",
            (serial,)
        ).fetchone()
        if row:
            return json.loads(row["settings_json"])
        return None

    def get_session_count(self, serial=None):
        """Get session count."""
        if serial:
            row = self.conn.execute("SELECT COUNT(*) as cnt FROM sessions WHERE serial=?", (serial,)).fetchone()
        else:
            row = self.conn.execute("SELECT COUNT(*) as cnt FROM sessions").fetchone()
        return row["cnt"]

    def get_date_range(self, serial=None):
        """Get date range."""
        query = "SELECT MIN(date) as first_date, MAX(date) as last_date FROM sessions"
        params = []
        if serial:
            query += " WHERE serial=?"
            params.append(serial)
        row = self.conn.execute(query, params).fetchone()
        return row["first_date"], row["last_date"]

    def get_monthly_summary(self, serial=None):
        """Get monthly summary."""
        query = """
            SELECT
                strftime('%Y-%m', date) as month,
                COUNT(*) as sessions,
                SUM(hours) as total_hours,
                AVG(hours) as avg_hours,
                AVG(ahi) as avg_ahi,
                SUM(total_events) as total_events,
                SUM(CASE WHEN hours >= 4.0 THEN 1 ELSE 0 END) as compliant_count
            FROM sessions
        """
        params = []
        if serial:
            query += " WHERE serial=?"
            params.append(serial)
        query += " GROUP BY month ORDER BY month"
        rows = self.conn.execute(query, params).fetchall()
        return [dict(r) for r in rows]

    def get_weekly_summary(self, serial=None, weeks=12):
        """Get weekly summary for the last N weeks."""
        query = """
            SELECT
                strftime('%Y-W%W', date) as week,
                COUNT(*) as sessions,
                SUM(hours) as total_hours,
                AVG(hours) as avg_hours,
                AVG(ahi) as avg_ahi,
                SUM(CASE WHEN hours >= 4.0 THEN 1 ELSE 0 END) as compliant_count
            FROM sessions
        """
        params = []
        if serial:
            query += " WHERE serial=?"
            params.append(serial)
        query += f" GROUP BY week ORDER BY week DESC LIMIT {weeks}"
        rows = self.conn.execute(query, params).fetchall()
        return [dict(r) for r in reversed(rows)]

    def get_status(self):
        """Get database status overview."""
        devices = self.get_all_devices()
        status = {
            "db_path": self.db_path,
            "db_size_mb": round(os.path.getsize(self.db_path) / 1024 / 1024, 2) if os.path.exists(self.db_path) else 0,
            "devices": [],
        }
        for dev in devices:
            serial = dev["serial"]
            count = self.get_session_count(serial)
            first, last = self.get_date_range(serial)
            parse_state = self.get_parse_state(serial)
            status["devices"].append({
                "serial": serial,
                "model": dev["model"],
                "is_active": bool(dev["is_active"]),
                "session_count": count,
                "date_range": f"{first or 'N/A'} ~ {last or 'N/A'}",
                "last_parsed": parse_state["last_parsed_at"] if parse_state else "Never",
            })
        return status

    def close(self):
        self.conn.close()

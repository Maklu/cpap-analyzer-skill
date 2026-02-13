#!/usr/bin/env python3
"""
Philips Respironics P-Series CPAP SD card binary data parser.
Based on OSCAR (Open Source CPAP Analysis Reporter) prs1_loader source code.
Supports Family 0, FamilyVersion 5 compliance data (.000 files).
"""

import struct
import os
from datetime import datetime

# ============================================================================
# Constants
# ============================================================================

MODE_MAP = {
    0x00: "CPAP",
    0x20: "BiLevel",
    0x40: "AutoCPAP",
    0x60: "AutoBiLevel",
    0x80: "AutoTrial",
    0xA0: "CPAPCheck",
}

MODE_DISPLAY = {
    "CPAP": "Continuous Positive Airway Pressure (CPAP)",
    "AutoCPAP": "Auto-Adjusting Positive Airway Pressure (AutoCPAP)",
    "BiLevel": "Bilevel Positive Airway Pressure (BiLevel)",
    "AutoBiLevel": "Auto Bilevel (AutoBiLevel)",
    "AutoTrial": "Auto Trial",
    "CPAPCheck": "CPAP Check",
}

FLEX_MODES = {
    "None": "Off",
    "CFlex": "C-Flex",
    "CFlexPlus": "C-Flex+",
    "AFlex": "A-Flex",
    "BiFlex": "Bi-Flex",
    "RiseTime": "Rise Time",
    "Flex": "Flex",
}

# Slice code sizes for F0V5 compliance
F0V5_SLICE_SIZES = {0: 0x0F, 1: 7, 2: 4, 3: 0x0F, 4: 0, 5: 4, 6: 0, 7: 4}


# ============================================================================
# Parse functions
# ============================================================================

def parse_pressure(raw):
    """Convert raw pressure byte to cmH2O."""
    return raw / 10.0


def parse_flex(flex_byte, mode):
    """Decode flex settings byte."""
    enabled = (flex_byte & 0x80) != 0
    lock = (flex_byte & 0x40) != 0
    plain_flex = (flex_byte & 0x20) != 0
    risetime = (flex_byte & 0x10) != 0
    plusmode = (flex_byte & 0x08) != 0
    level = flex_byte & 0x03

    if not enabled:
        return {"mode": "Off", "level": 0, "lock": lock}

    if risetime:
        fm = "RiseTime"
    elif plusmode:
        fm = "CFlexPlus" if mode in ("CPAP", "CPAPCheck") else "AFlex"
    elif plain_flex:
        fm = "Flex"
    else:
        fm = "CFlex" if mode in ("CPAP", "CPAPCheck", "AutoCPAP", "AutoTrial") else "BiFlex"

    return {"mode": FLEX_MODES.get(fm, fm), "level": level, "lock": lock}


def parse_humidifier_60(h1, h2):
    """Decode 60-series humidifier settings."""
    humidlevel = h1 & 0x07
    tubehumidlevel = (h1 >> 4) & 0x07
    tubetemp = (h1 >> 7) | ((h2 & 0x03) << 1)

    tubepresent = (h2 & 0x08) != 0
    humidclassic = (h2 & 0x40) != 0
    humidsystemone = (h2 & 0x04) != 0
    no_data = (h2 & 0x10) != 0

    if tubepresent:
        return {"type": "Heated Tube", "tube_temp": tubetemp, "tube_humid": tubehumidlevel, "level": humidlevel}
    elif humidsystemone:
        return {"type": "System One", "level": humidlevel}
    elif no_data:
        return {"type": "No Data", "level": humidlevel}
    elif humidclassic:
        return {"type": "Classic", "level": humidlevel}
    else:
        return {"type": "Off", "level": 0}


def parse_header(data):
    """Parse 16-byte PRS1 block header."""
    if len(data) < 16:
        return None

    ts = struct.unpack_from("<I", data, 11)[0]
    return {
        "version": data[0],
        "block_size": struct.unpack_from("<H", data, 1)[0],
        "header_type": data[3],
        "family": data[4],
        "family_version": data[5],
        "extension_type": data[6],
        "session_id": struct.unpack_from("<I", data, 7)[0],
        "timestamp": ts,
        "datetime": datetime.fromtimestamp(ts) if 1_000_000_000 < ts < 2_000_000_000 else None,
    }


def parse_settings_f0v45(data):
    """Parse machine settings from compliance data (F0V45 format)."""
    mode_raw = data[0x02]
    mode = MODE_MAP.get(mode_raw, f"Unknown(0x{mode_raw:02x})")

    return {
        "mode": mode,
        "min_pressure": parse_pressure(data[0x03]),
        "max_pressure": parse_pressure(data[0x04]),
        "min_ps": parse_pressure(data[0x05]),
        "max_ps": parse_pressure(data[0x06]),
        "ramp_time_min": data[0x08],
        "ramp_pressure": parse_pressure(data[0x09]),
        "flex": parse_flex(data[0x0A], mode),
        "humidifier": parse_humidifier_60(data[0x0B], data[0x0C]),
    }


def parse_compliance_f0v5(payload):
    """Parse F0V5 compliance data payload (data after the 16-byte header)."""
    data = payload
    chunk_size = len(data) - 2  # last 2 bytes are CRC16
    pos = 0
    tt = 0  # accumulated elapsed seconds
    result = {
        "settings": None,
        "slices": [],
        "duration_sec": 0,
        "mask_events": [],
    }

    while pos < chunk_size:
        code = data[pos]
        pos += 1

        size = F0V5_SLICE_SIZES.get(code, -1)
        if size < 0 or pos + size > chunk_size:
            break

        if code == 0:  # Equipment On
            result["settings"] = parse_settings_f0v45(data)
        elif code == 1:  # Equipment Off
            tt += data[pos] | (data[pos + 1] << 8)
        elif code == 2:  # Mask On
            tt += data[pos] | (data[pos + 1] << 8)
        elif code == 3:  # Mask Off (with statistics)
            delta = data[pos] | (data[pos + 1] << 8)
            tt += delta
            me = {
                "duration_sec": delta,
                "min_pressure": parse_pressure(data[pos + 2]),
                "max_pressure": parse_pressure(data[pos + 3]),
                "pressure_90pct": parse_pressure(data[pos + 4]),
                "mean_pressure": parse_pressure(data[pos + 5]),
                "event_count_1": data[pos + 6] | (data[pos + 7] << 8),
                "event_count_2": data[pos + 8] | (data[pos + 9] << 8),
                "large_leak_min": data[pos + 10] | (data[pos + 11] << 8),
                "leak_90pct": data[pos + 12],
                "leak_avg": data[pos + 13],
                "leak_max": data[pos + 14],
            }
            me["total_events"] = me["event_count_1"] + me["event_count_2"]
            hours = delta / 3600.0
            me["ahi"] = round(me["total_events"] / hours, 2) if hours > 0 else 0
            result["mask_events"].append(me)
        elif code == 5:  # Clock adjustment
            pass
        elif code == 7:  # Humidifier change
            tt += data[pos] | (data[pos + 1] << 8)

        pos += size

    result["duration_sec"] = tt
    return result


def parse_properties(filepath):
    """Parse properties.txt file."""
    props = {}
    with open(filepath, "r") as f:
        for line in f:
            line = line.strip()
            if "=" in line:
                key, value = line.split("=", 1)
                props[key] = value
    return props


# ============================================================================
# SD card detection and device discovery
# ============================================================================

def find_sd_card():
    """Auto-detect mounted SD cards on macOS (scan /Volumes/ and common directories)."""
    candidates = []

    # Scan /Volumes/
    if os.path.isdir("/Volumes"):
        for name in os.listdir("/Volumes"):
            vol_path = os.path.join("/Volumes", name)
            if os.path.isfile(os.path.join(vol_path, "last.txt")):
                candidates.append(vol_path)

    # Check common download directories
    home = os.path.expanduser("~")
    for subdir in ["Downloads/P-Series", "Desktop/P-Series", "Documents/P-Series"]:
        path = os.path.join(home, subdir)
        if os.path.isfile(os.path.join(path, "last.txt")):
            candidates.append(path)

    return candidates


def discover_devices(base_dir):
    """Discover all devices on the SD card. Returns [(serial, props_dict), ...]."""
    devices = []
    last_file = os.path.join(base_dir, "last.txt")
    active_serial = None
    if os.path.exists(last_file):
        with open(last_file, "r") as f:
            active_serial = f.read().strip()

    for d in sorted(os.listdir(base_dir)):
        dpath = os.path.join(base_dir, d)
        props_file = os.path.join(dpath, "properties.txt")
        if os.path.isdir(dpath) and os.path.exists(props_file):
            props = parse_properties(props_file)
            props["_is_active"] = (d == active_serial)
            devices.append((d, props))

    return devices


def parse_device_files(base_dir, serial, file_list=None):
    """
    Parse data files for the specified device.
    file_list: if provided, only parse these files (for incremental updates); otherwise parse all .000 files.
    Returns (valid_sessions, last_settings, total_parsed, last_file_name).
    """
    p0_dir = os.path.join(base_dir, serial, "p0")
    if not os.path.isdir(p0_dir):
        return [], None, 0, None

    if file_list is None:
        file_list = sorted(f for f in os.listdir(p0_dir) if f.endswith(".000"))

    sessions = []
    errors = 0

    for fname in file_list:
        fpath = os.path.join(p0_dir, fname)
        if not os.path.isfile(fpath):
            continue
        with open(fpath, "rb") as f:
            raw = f.read()

        offset = 0
        while offset < len(raw):
            header = parse_header(raw[offset:])
            if header is None:
                break
            block_size = header["block_size"]
            if block_size == 0 or offset + block_size > len(raw):
                break

            payload = raw[offset + 16 : offset + block_size]
            if header["family"] == 0 and header["family_version"] == 5 and len(payload) >= 3:
                try:
                    result = parse_compliance_f0v5(payload)
                    result["header"] = header
                    result["file"] = fname
                    sessions.append(result)
                except Exception:
                    errors += 1

            offset += block_size

    # Extract valid sessions
    valid_sessions = []
    for s in sessions:
        dur = s["duration_sec"]
        if dur > 0 and s["mask_events"]:
            total_events = sum(m["total_events"] for m in s["mask_events"])
            hours = dur / 3600.0
            me = s["mask_events"][0]
            valid_sessions.append({
                "session_id": s["header"]["session_id"],
                "date": s["header"]["datetime"],
                "file": s["file"],
                "duration_sec": dur,
                "hours": round(hours, 4),
                "ahi": round(total_events / hours, 2) if hours > 0 else 0,
                "total_events": total_events,
                "event_count_1": sum(m["event_count_1"] for m in s["mask_events"]),
                "event_count_2": sum(m["event_count_2"] for m in s["mask_events"]),
                "mean_pressure": me["mean_pressure"],
                "p90_pressure": me["pressure_90pct"],
                "max_pressure": me["max_pressure"],
                "min_pressure": me["min_pressure"],
                "leak_avg": me["leak_avg"],
                "leak_90": me["leak_90pct"],
                "leak_max": me["leak_max"],
                "large_leak_min": sum(m["large_leak_min"] for m in s["mask_events"]),
            })

    # Get latest settings
    last_settings = None
    for s in reversed(sessions):
        if s["settings"]:
            last_settings = s["settings"]
            break

    last_file_name = file_list[-1] if file_list else None

    return valid_sessions, last_settings, len(sessions), last_file_name


# ============================================================================
# Helper functions
# ============================================================================

def fmt_dur(seconds):
    """Format seconds as a human-readable duration string."""
    if seconds == 0:
        return "0s"
    h = seconds // 3600
    m = (seconds % 3600) // 60
    sec = seconds % 60
    if h > 0:
        return f"{h}h{m:02d}m"
    elif m > 0:
        return f"{m}m{sec:02d}s"
    else:
        return f"{sec}s"


def fmt_dur_short(seconds):
    """Format seconds as a short duration string."""
    if seconds == 0:
        return "0s"
    h = seconds // 3600
    m = (seconds % 3600) // 60
    sec = seconds % 60
    if h > 0:
        return f"{h}h{m:02d}m"
    elif m > 0:
        return f"{m}m{sec:02d}s"
    else:
        return f"{sec}s"

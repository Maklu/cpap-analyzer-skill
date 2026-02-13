#!/usr/bin/env python3
"""
CPAP Sleep Therapy Long-term Tracking Tool -- Main Entry Point
Supports standalone CLI usage and Claude Code Skill invocation.

Usage:
  python3 cpap_analyzer.py [path]         # Parse SD card + generate report
  python3 cpap_analyzer.py --report       # Generate report from database (no SD card needed)
  python3 cpap_analyzer.py --summary      # Output text summary
  python3 cpap_analyzer.py --compare 30   # Compare last 30 days vs history
  python3 cpap_analyzer.py --status       # Database status
  python3 cpap_analyzer.py --json         # JSON export
"""

import argparse
import json
import os
import sys

# Ensure sibling modules can be imported
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from cpap_parser import find_sd_card, discover_devices, parse_device_files
from cpap_store import CpapStore
from cpap_compare import CpapCompare


def cmd_sync(args, store):
    """Sync data from SD card or specified path to database"""
    base_dir = args.path
    if not base_dir:
        # Auto-detect
        candidates = find_sd_card()
        if not candidates:
            print("Error: SD card or P-Series data directory not found.")
            print("Please specify path: python3 cpap_analyzer.py /path/to/P-Series")
            return False
        base_dir = candidates[0]
        if len(candidates) > 1:
            print(f"Multiple data sources found, using first: {base_dir}")

    if not os.path.isdir(base_dir):
        print(f"Error: Path does not exist - {base_dir}")
        return False

    print(f"Data source: {base_dir}")
    devices = discover_devices(base_dir)
    if not devices:
        print("Error: No device data found.")
        return False

    total_new = 0
    for serial, props in devices:
        print(f"\nDevice: {serial}{' (active)' if props.get('_is_active') else ''}")
        print(f"  Model: {props.get('ModelNumber', 'N/A')} | Firmware: v{props.get('SoftwareVersion', 'N/A').strip()}")

        # Save device info
        store.upsert_device(serial, props)

        # Incremental parsing: check last parse state
        parse_state = store.get_parse_state(serial)
        last_parsed = parse_state["last_parsed_file"] if parse_state else None

        # Get full file list
        p0_dir = os.path.join(base_dir, serial, "p0")
        if not os.path.isdir(p0_dir):
            print("  No patient data directory.")
            continue

        all_files = sorted(f for f in os.listdir(p0_dir) if f.endswith(".000"))

        if last_parsed:
            # Incremental: only parse files newer than last_parsed
            new_files = [f for f in all_files if f > last_parsed]
            if not new_files:
                existing = store.get_session_count(serial)
                print(f"  Already up to date, database has {existing} records.")
                continue
            print(f"  Incremental update: {len(new_files)} new files found (last parsed: {last_parsed})")
        else:
            new_files = all_files
            print(f"  First parse: {len(new_files)} data files total")

        # Parse new files
        sessions, settings, total_parsed, last_file = parse_device_files(base_dir, serial, new_files)

        if sessions:
            # Use transaction for performance
            before_count = store.get_session_count(serial)
            store.upsert_sessions(serial, sessions)
            after_count = store.get_session_count(serial)
            new_count = after_count - before_count
            total_new += new_count
            print(f"  Parsed {total_parsed} blocks, {new_count} new valid records (database total: {after_count})")
        else:
            print(f"  Parsed {total_parsed} blocks, no new valid records")

        # Record settings changes
        if settings:
            store.record_settings(serial, settings)

        # Update parse state
        if last_file:
            store.update_parse_state(serial, last_file, len(new_files))

    print(f"\nSync complete, {total_new} new records total.")

    # Auto-generate report
    if not args.no_report:
        print()
        cmd_report(args, store)

    return True


def cmd_report(args, store):
    """Generate HTML report from database"""
    device = store.get_active_device()
    if not device:
        devices = store.get_all_devices()
        if not devices:
            print("Error: No device data in database. Please run sync first.")
            return False
        device = devices[0]

    serial = device["serial"]
    sessions = store.get_all_sessions(serial)
    if not sessions:
        print(f"Error: Device {serial} has no therapy records.")
        return False

    settings = store.get_latest_settings(serial)
    compare = CpapCompare(store)
    comparison = compare.recent_vs_historical(serial, 30)
    monthly = compare.monthly_trend(serial, 24)

    # Determine output path
    output_dir = os.path.dirname(store.db_path)
    output_path = args.output if hasattr(args, 'output') and args.output else os.path.join(output_dir, "cpap_report.html")

    from cpap_report import generate_html_report
    generate_html_report(serial, device, sessions, settings, comparison, monthly, output_path)
    print(f"Report generated: {output_path}")
    return True


def cmd_summary(args, store):
    """Output text summary"""
    device = store.get_active_device()
    if not device:
        devices = store.get_all_devices()
        if not devices:
            print("Error: No device data in database.")
            return False
        device = devices[0]

    compare = CpapCompare(store)
    summary = compare.generate_summary_text(device["serial"])
    print(summary)
    return True


def cmd_compare(args, store):
    """Comparison analysis"""
    device = store.get_active_device()
    if not device:
        devices = store.get_all_devices()
        if not devices:
            print("Error: No device data in database.")
            return False
        device = devices[0]

    serial = device["serial"]
    compare = CpapCompare(store)
    days = args.compare_days

    result = compare.recent_vs_historical(serial, days)
    if not result:
        print("No data.")
        return False

    r = result["recent"]
    h = result["historical"]
    d = result["delta"]

    print(f"===== Last {days} Days vs History =====")
    print(f"{'Metric':<14} {'Recent':>10} {'History':>10} {'Change':>10}")
    print(f"{'-'*46}")
    print(f"{'Sessions':<14} {r['count']:>10} {h['count']:>10} {'':>10}")
    print(f"{'Avg AHI':<14} {r['avg_ahi']:>10.2f} {h['avg_ahi']:>10.2f} {d['ahi']:>+10.2f}")
    print(f"{'Avg Hours':<14} {r['avg_hours']:>10.2f} {h['avg_hours']:>10.2f} {d['hours']:>+10.2f}")
    print(f"{'Compliance(%)':<14} {r['compliance_rate']:>10.1f} {h['compliance_rate']:>10.1f} {d['compliance_rate']:>+10.1f}")
    print(f"{'Avg Leak':<14} {r['avg_leak']:>10.1f} {h['avg_leak']:>10.1f} {d['leak']:>+10.1f}")
    print(f"{'Avg Pressure':<14} {r['avg_pressure']:>10.1f} {h['avg_pressure']:>10.1f} {d['pressure']:>+10.1f}")

    # Monthly trend
    monthly = compare.monthly_trend(serial, 6)
    if monthly:
        trend_map = {"improving": "↑ Better", "worsening": "↓ Worse", "stable": "— Stable", "baseline": "—"}
        print(f"\n===== Last 6 Months Trend =====")
        print(f"{'Month':<10} {'Count':>5} {'Avg AHI':>9} {'Avg Hrs':>9} {'Compl%':>7} {'Trend':>8}")
        print(f"{'-'*50}")
        for m in monthly:
            print(f"{m['month']:<10} {m['sessions']:>5} {m['avg_ahi']:>9.2f} {m['avg_hours']:>9.2f} {m['compliance_rate']:>6.1f}% {trend_map.get(m['ahi_trend'], ''):>8}")

    return True


def cmd_status(args, store):
    """Show database status"""
    status = store.get_status()
    print(f"===== CPAP Database Status =====")
    print(f"Database path: {status['db_path']}")
    print(f"Database size: {status['db_size_mb']:.2f} MB")

    if not status["devices"]:
        print("\nNo device data. Please run sync first.")
        return

    for dev in status["devices"]:
        print(f"\nDevice: {dev['serial']}{' (active)' if dev['is_active'] else ''}")
        print(f"  Model: {dev['model']}")
        print(f"  Therapy records: {dev['session_count']}")
        print(f"  Date range: {dev['date_range']}")
        print(f"  Last parsed: {dev['last_parsed']}")


def cmd_json_export(args, store):
    """JSON export"""
    device = store.get_active_device()
    if not device:
        devices = store.get_all_devices()
        if not devices:
            print("Error: No device data in database.")
            return False
        device = devices[0]

    serial = device["serial"]
    sessions = store.get_all_sessions(serial)
    settings = store.get_latest_settings(serial)

    compare = CpapCompare(store)
    comparison = compare.recent_vs_historical(serial, 30)

    export = {
        "device": device,
        "sessions": sessions,
        "settings": settings,
        "comparison_30d": comparison,
        "exported_at": __import__("datetime").datetime.now().isoformat(),
    }

    output = json.dumps(export, ensure_ascii=False, indent=2, default=str)
    if hasattr(args, 'output') and args.output:
        with open(args.output, "w", encoding="utf-8") as f:
            f.write(output)
        print(f"JSON exported: {args.output}")
    else:
        print(output)
    return True


def main():
    parser = argparse.ArgumentParser(
        description="CPAP Sleep Therapy Long-term Tracking Tool",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  python3 cpap_analyzer.py ~/Downloads/P-Series   # Parse SD card data
  python3 cpap_analyzer.py --report                # Generate HTML report
  python3 cpap_analyzer.py --summary               # Text summary
  python3 cpap_analyzer.py --compare 30            # Compare last 30 days
  python3 cpap_analyzer.py --status                # Database status
  python3 cpap_analyzer.py --json                  # JSON export
        """,
    )
    parser.add_argument("path", nargs="?", help="SD card or P-Series data directory path")
    parser.add_argument("--report", action="store_true", help="Generate HTML report from database")
    parser.add_argument("--summary", action="store_true", help="Output text summary")
    parser.add_argument("--compare", type=int, dest="compare_days", metavar="DAYS", help="Compare last N days vs history")
    parser.add_argument("--status", action="store_true", help="Show database status")
    parser.add_argument("--json", action="store_true", help="JSON export")
    parser.add_argument("--output", "-o", help="Specify output file path")
    parser.add_argument("--db", help="Specify database path")
    parser.add_argument("--no-report", action="store_true", help="Skip auto report generation after sync")

    args = parser.parse_args()
    store = CpapStore(db_path=args.db)

    try:
        if args.status:
            cmd_status(args, store)
        elif args.summary:
            cmd_summary(args, store)
        elif args.compare_days:
            cmd_compare(args, store)
        elif args.json:
            cmd_json_export(args, store)
        elif args.report:
            cmd_report(args, store)
        elif args.path:
            cmd_sync(args, store)
        else:
            # No arguments: try auto-detecting SD card
            args.path = None
            args.no_report = False
            if not cmd_sync(args, store):
                parser.print_help()
    finally:
        store.close()


if __name__ == "__main__":
    main()

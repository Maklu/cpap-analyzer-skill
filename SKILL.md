---
name: cpap-analyzer
description: Philips Respironics P-Series CPAP long-term therapy tracking and analysis tool
triggers:
  - /cpap
  - CPAP
  - AHI
  - sleep apnea
  - breathing
  - SD card
---

# CPAP Long-Term Therapy Tracking Tool

## Overview

This tool parses binary therapy data from a Philips Respironics P-Series CPAP device's SD card, persists it to a SQLite database, and provides trend analysis and HTML reports.

## Usage

The core script is located at `~/.claude/skills/cpap-analyzer/scripts/cpap_analyzer.py`

### Commands

| Command | Description |
|---------|-------------|
| `python3 cpap_analyzer.py /path/to/P-Series` | Sync data from SD card to database and generate report |
| `python3 cpap_analyzer.py --report` | Generate HTML report from database (no SD card needed) |
| `python3 cpap_analyzer.py --summary` | Print a text summary |
| `python3 cpap_analyzer.py --compare 30` | Compare last 30 days vs. historical data |
| `python3 cpap_analyzer.py --status` | Show database status |
| `python3 cpap_analyzer.py --json` | Export all data in JSON format |

### Typical Workflow

1. **First use**: Insert the SD card and run the sync command — the database is created automatically and a report is generated
2. **Daily review**: Run `--summary` for a quick overview, or `--report` for a full HTML report
3. **New data**: Insert the SD card again and run sync — the tool performs incremental updates (only new files are parsed)
4. **Comparative analysis**: Run `--compare 30` to see recent vs. historical trends

## Key Metrics

| Metric | Description | Normal Range |
|--------|-------------|--------------|
| AHI | Apnea-Hypopnea Index (events/hour) | <5 normal, 5-15 mild, 15-30 moderate, >=30 severe |
| Compliance rate | Percentage of sessions with usage >= 4 hours | >=70% is compliant |
| Leak | Mask leak volume | Lower is better |
| Pressure (cmH2O) | Positive airway pressure | Typically 4-20 |

## Database Structure

The database is located at `~/.claude/skills/cpap-analyzer/data/cpap_history.db`

| Table | Description |
|-------|-------------|
| `devices` | Device metadata (serial number, model, firmware version) |
| `sessions` | Therapy sessions (AHI, duration, pressure, leak, etc.) |
| `settings_history` | Device settings change history |
| `parse_state` | Incremental parsing state |

## Data Sources

- SD card path: On macOS, typically mounted under `/Volumes/`, or manually copied to a local directory
- Data format: Philips P-Series Family 0, Version 5 compliance format (.000 files)
- Compatible devices: Philips Respironics REMstar Auto / Pro and other P-Series models

## Notes

- Pure Python standard library implementation — no external dependencies
- Incremental updates are based on string comparison of .000 file names
- Uses `INSERT OR IGNORE` for idempotency — repeated runs do not produce duplicate data
- Medical terminology in reports is for informational purposes only and does not constitute medical diagnosis

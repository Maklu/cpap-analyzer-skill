# cpap-analyzer-skill

Philips Respironics P-Series CPAP long-term therapy tracking and analysis tool — parses SD card binary data, stores history in SQLite, and generates HTML reports with trend analysis. Also works as a [Claude Code](https://docs.anthropic.com/en/docs/claude-code) Skill.

## Features

- **Binary parsing** — Parses `.000` compliance data files from a Philips P-Series SD card (Family 0, Version 5)
- **SQLite persistence** — View historical data without the SD card; supports incremental updates and idempotent inserts
- **HTML reports** — Dark-themed report with 8+ interactive charts (Chart.js) and 7 detailed analysis sections
- **Comparative analysis** — Recent vs. historical, monthly trends, and anomaly detection
- **Claude Code Skill** — Invoke with the `/cpap` command

## Compatible Devices

Philips Respironics P-Series CPAP / AutoCPAP / BiLevel devices, including:

- REMstar Auto (DS560TS)
- REMstar Pro
- Other models using Family 0 Version 5 data format

## Installation

### As a Standalone CLI

```bash
git clone https://github.com/yourname/cpap-analyzer-skill.git
cd cpap-analyzer-skill

# No dependencies required — pure Python standard library
python3 scripts/cpap_analyzer.py /path/to/P-Series
```

### As a Claude Code Skill

Copy the entire directory to `~/.claude/skills/cpap-analyzer/`:

```bash
cp -r cpap-analyzer-skill ~/.claude/skills/cpap-analyzer
```

Then in Claude Code, use `/cpap` or mention keywords like "CPAP", "AHI", or "sleep apnea" to trigger the skill.

## Usage

```bash
# Sync data from SD card + generate report
python3 scripts/cpap_analyzer.py /path/to/P-Series

# Generate report from database (no SD card needed)
python3 scripts/cpap_analyzer.py --report

# Print text summary
python3 scripts/cpap_analyzer.py --summary

# Compare last 30 days vs. historical data
python3 scripts/cpap_analyzer.py --compare 30

# Database status
python3 scripts/cpap_analyzer.py --status

# JSON export
python3 scripts/cpap_analyzer.py --json
```

### Example Output

```
===== CPAP Therapy Data Summary =====
Device: 507V (Serial: XXXXXXXXXXXX)
Date range: 2019-01-15 to 2026-02-13

--- Overall Statistics ---
Sessions: 201
Total duration: 277.6 hours
Average duration: 1.4 hours/session
Average AHI: 4.35 events/hr (Normal (<5 events/hr))
Compliance rate (>=4 hrs): 1.5% (3/201 sessions)

--- Last 30 Days Trend ---
Recent sessions: 7
Recent avg AHI: 10.58 (vs. historical +6.23)
Recent avg duration: 1.09 hrs (vs. historical -0.29)
```

## Architecture

```
scripts/
├── cpap_analyzer.py    # CLI entry point (sync/report/summary/compare/status/json)
├── cpap_parser.py      # Binary data parser (F0V5 compliance format)
├── cpap_store.py       # SQLite persistence (4 tables)
├── cpap_compare.py     # Comparative analysis engine
└── cpap_report.py      # HTML report generator
```

### Database Tables

| Table | Description | Primary Key |
|-------|-------------|-------------|
| `devices` | Device metadata | `serial` |
| `sessions` | Therapy sessions | `(session_id, serial)` |
| `settings_history` | Settings change history | `id` (auto) |
| `parse_state` | Incremental parsing state | `serial` |

### Design Decisions

- **Pure Python standard library** — no external dependencies (`struct`, `sqlite3`, `json`, `argparse`, `datetime`)
- **Incremental parsing** based on `.000` file name string comparison (monotonically increasing)
- **`INSERT OR IGNORE`** for idempotency — repeated runs do not produce duplicate data
- **SQLite WAL mode** for concurrent read support

## Data Format

The Philips P-Series SD card uses a custom binary format for compliance data. See [references/data_format.md](references/data_format.md) for details.

Parsing logic was informed by the `prs1_loader` module of the [OSCAR](https://www.sleepfiles.com/OSCAR/) open-source project.

## Key Metrics

| Metric | Description | Normal Range |
|--------|-------------|--------------|
| **AHI** | Apnea-Hypopnea Index (events/hour) | <5 normal, 5-15 mild, 15-30 moderate, >=30 severe |
| **Compliance rate** | Percentage of sessions with usage >= 4 hours | >=70% for insurance compliance |
| **Leak** | Mask leak volume | Lower is better |
| **Pressure** | Positive airway pressure (cmH2O) | Typically 4-20 |

## Disclaimer

This tool is intended for personal data analysis only and **does not constitute medical diagnosis or treatment advice**. If you have concerns about sleep-disordered breathing, please consult a qualified healthcare professional.

## License

[MIT](LICENSE)

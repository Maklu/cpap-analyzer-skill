# Philips P-Series CPAP SD Card Data Format

## Overview

Philips Respironics P-Series CPAP devices (e.g., REMstar Auto DS560TS) store therapy data on an SD card.
The data format is based on reverse engineering work from the OSCAR (Open Source CPAP Analysis Reporter) project.

## SD Card Directory Structure

```
/P-Series/
├── last.txt                    # Active device serial number
├── <SERIAL_NUMBER>/            # Device directory (named by serial number)
│   ├── properties.txt          # Device properties
│   └── p0/                     # Patient data directory
│       ├── 00000001.000        # Compliance data file
│       ├── 00000002.000
│       └── ...
└── <SERIAL_NUMBER_2>/          # Additional devices (if any)
    └── ...
```

## properties.txt Format

Key-value pair format containing:
- `ModelNumber`: Device model
- `SoftwareVersion`: Firmware version
- `Family`: Device family (0)
- `FamilyVersion`: Family version (5)
- `FirstDate`: First use Unix timestamp
- `LastDate`: Last use Unix timestamp
- `PatientFileNum`: Number of data files
- `DataFormat`, `DataFormatVersion`: Data format identifiers

## .000 File Format (Compliance Data)

### Block Header (16 bytes)

| Offset | Size | Description |
|--------|------|-------------|
| 0 | 1 | Version number |
| 1 | 2 | Block size (LE) |
| 3 | 1 | Header type |
| 4 | 1 | Family |
| 5 | 1 | FamilyVersion |
| 6 | 1 | Extension type |
| 7 | 4 | Session ID (LE) |
| 11 | 4 | Unix timestamp (LE) |
| 15 | 1 | Reserved |

### Payload Format (Family 0, Version 5)

The payload consists of multiple slices, each beginning with a 1-byte code:

| Code | Name | Size | Description |
|------|------|------|-------------|
| 0 | EquipmentOn | 0x0F | Device powered on; contains full settings data |
| 1 | EquipmentOff | 7 | Device powered off |
| 2 | MaskOn | 4 | Mask applied |
| 3 | MaskOff | 0x0F | Mask removed; contains therapy statistics |
| 4 | (unused) | 0 | - |
| 5 | ClockAdjust | 4 | Clock adjustment |
| 6 | (unused) | 0 | - |
| 7 | HumidifierChange | 4 | Humidifier settings changed |

### MaskOff Slice (Code 3) Detailed Format

| Offset | Size | Description |
|--------|------|-------------|
| 0-1 | 2 | Duration (seconds, LE) |
| 2 | 1 | Minimum pressure (raw / 10.0 = cmH2O) |
| 3 | 1 | Maximum pressure |
| 4 | 1 | 90th percentile pressure |
| 5 | 1 | Average pressure |
| 6-7 | 2 | Event count 1: obstructive apneas + hypopneas (LE) |
| 8-9 | 2 | Event count 2: central apneas + hypopneas (LE) |
| 10-11 | 2 | Large leak minutes (LE) |
| 12 | 1 | 90th percentile leak |
| 13 | 1 | Average leak |
| 14 | 1 | Maximum leak |

### Settings Data Format (EquipmentOn, Code 0)

| Offset | Description |
|--------|-------------|
| 0x02 | Mode: 0x00=CPAP, 0x20=BiLevel, 0x40=AutoCPAP, 0x60=AutoBiLevel, 0x80=AutoTrial, 0xA0=CPAPCheck |
| 0x03 | Minimum pressure (raw) |
| 0x04 | Maximum pressure (raw) |
| 0x05 | Minimum PS (raw) |
| 0x06 | Maximum PS (raw) |
| 0x08 | Ramp time (minutes) |
| 0x09 | Ramp start pressure (raw) |
| 0x0A | Flex settings byte |
| 0x0B | Humidifier byte 1 |
| 0x0C | Humidifier byte 2 |

### Flex Settings Byte Decoding

| Bit | Description |
|-----|-------------|
| 7 | Enabled |
| 6 | Locked |
| 5 | Plain Flex |
| 4 | Rise Time |
| 3 | Plus mode |
| 1-0 | Level (0-3) |

### Humidifier Settings Decoding

**Byte 1 (h1):**
- Bits 2-0: Humidity level
- Bits 6-4: Tube humidity level
- Bit 7 + Byte 2 bits 1-0: Tube temperature

**Byte 2 (h2):**
- Bit 3: Heated tube present
- Bit 6: Classic humidification
- Bit 2: System One
- Bit 4: No data

## CRC

The last 2 bytes of the payload are a CRC16 checksum.

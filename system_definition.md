# Defense-Oriented OT Digital Twin — System Definition (v0.1)

## 1) Purpose
This project implements a **software-only OT (Operational Technology) digital twin** of a defense-oriented production cell and line.  
Goal: demonstrate **virtual commissioning** capability by validating control logic (PLC-style) without real hardware, while providing SCADA-like monitoring via dashboard.

**Defense context (safe framing):** simulated manufacturing/assembly flow for an “electronics/avionics module” (representative), focusing on line control, safety interlocks, alarm/event handling, and telemetry logging. No weapons-specific functionality is included.

## 2) Scope

### In Scope
- Software-based **equipment models** (conveyor, station, quality gate, buffer)
- **PLC-style state machines** for each equipment and the line supervisor
- **Interlocks & permissives** (start conditions, safe stop conditions, blocking rules)
- **Alarm management** (severity, latching, acknowledge, reset rules)
- **Historian logging** (events + telemetry) using SQLite
- **Dashboard (SCADA-like)**: status, alarms, trends, KPIs (throughput/WIP/cycle time)

### Out of Scope (explicitly)
- Real PLC / real I/O modules / field wiring
- Commissioning on real machines, on-site troubleshooting
- Certified safety (SIL/PL), functional safety validation
- Real robot programming (only abstract “robot placeholder” states if needed)
- Any classified / restricted defense-specific content

## 3) High-Level Architecture
The system is organized in layers:

1. **Equipment Layer (Models)**
   - Simulated devices with: `state`, `commands`, `telemetry`
2. **Control Layer (Logic)**
   - State machines, interlocks, alarm evaluation
3. **Orchestration Layer (Line Supervisor)**
   - Global modes, sequencing, routing, blocking/unblocking
4. **Data Layer (Historian)**
   - Persistent storage of events & time-series telemetry (SQLite)
5. **Presentation Layer (Dashboard)**
   - Streamlit UI: KPIs, trends, alarm list, equipment states, commands

## 4) Equipment List (MVP)
| Equipment | Description | Key States | Key Commands | Key Telemetry |
|---|---|---|---|---|
| Conveyor_Infeed | Moves parts to Station_A | STOPPED/RUNNING/BLOCKED/FAULT | start, stop, set_speed | speed, part_count, blocked_reason |
| Buffer | WIP buffer between devices | EMPTY/AVAILABLE/FULL/BLOCKED | accept_part, release_part | wip_count, wip_limit |
| Station_A | Main processing station (e.g., “assembly step”) | IDLE/PROCESSING/WAITING/FAULT | start_cycle, abort, reset | cycle_time, busy, last_cycle_ok |
| Quality_Gate | Pass/Fail inspection gate | READY/CHECKING/PASS/FAIL/BYPASS | check, bypass_on/off | defect_rate, last_result |
| Line_Supervisor | Orchestrates line | INIT/READY/RUN/STOP/FAULT/SAFE_STOP | start_line, stop_line, reset | mode, throughput, avg_cycle_time, WIP |

> Note: “Robot placeholder” may be modeled as part of Station_A if needed, but no real robot programming is implemented.

## 5) Global Modes (OT standard)
- **AUTO**: line runs automatically under permissives/interlocks
- **MANUAL**: operator can step equipment (restricted commands)
- **MAINTENANCE**: service mode; specific bypass actions allowed but must be **logged**

Mode rules (MVP):
- AUTO is inhibited if any **CRITICAL** alarm is active.
- Maintenance bypass actions always create a security/event log entry.

## 6) Interlocks & Permissives (v0.1)

### Start Permissives (must be TRUE to start AUTO)
- `E_STOP == FALSE`
- `SAFETY_DOOR_CLOSED == TRUE`
- No **CRITICAL** alarms active
- Downstream not FULL/BLOCKED
- Historian available (logging enabled)

### Safety Interlocks (force SAFE_STOP)
- `E_STOP == TRUE`  → Line_Supervisor enters **SAFE_STOP** (immediate)
- `SAFETY_DOOR_OPEN == TRUE` → **SAFE_STOP**

### Blocking / Flow Rules
- If Buffer reaches `WIP_LIMIT`, upstream conveyor becomes BLOCKED.
- If downstream device is BLOCKED/FAULT, upstream devices stop safely.

## 7) Alarm Philosophy

### Severity
- **MINOR**: informative / non-critical deviation
- **MAJOR**: operation impacted; requires attention
- **CRITICAL**: unsafe or must stop; AUTO inhibited

### Lifecycle
- **Raise** (condition detected)
- **Latch** (alarm stays active until acknowledged; optional clear condition)
- **Acknowledge (ACK)** (operator acknowledges)
- **Clear** (only when condition removed; for latched alarms requires ACK first)

### Initial Alarm Set (MVP)
| Code | Severity | Meaning | Typical Action |
|---|---|---|---|
| E_STOP | CRITICAL | Emergency stop active | SAFE_STOP, reset requires E_STOP released |
| DOOR_OPEN | MAJOR | Safety door open | inhibit start, SAFE_STOP if during run |
| CONV_JAM | MAJOR | Conveyor jam/blocked too long | stop upstream, require reset |
| STATION_FAULT | MAJOR | Station processing fault | stop routing, require reset |
| QUALITY_FAIL_RATE_HIGH | MINOR/MAJOR | defect rate above threshold | notify, may trigger stop in strict mode |

## 8) Historian & Logging (SQLite)

### Event Log (table: `events`)
Fields:
- `timestamp_utc`, `category` (STATE/ALARM/CMD/SECURITY), `name`, `severity`, `details_json`

### Telemetry Log (table: `telemetry`)
Fields:
- `timestamp_utc`, `equipment`, `tag`, `value`

Minimum telemetry tags:
- line: `mode`, `throughput`, `WIP`, `avg_cycle_time`
- conveyor: `speed`, `part_count`, `blocked_reason`
- station: `cycle_time`, `busy`
- quality: `defect_rate`, `last_result`

## 9) Dashboard (SCADA-like) — What it must show
- **Line status**: mode, state, permissives summary (why start is inhibited)
- **Equipment cards**: each equipment state + key telemetry
- **Alarm list**: active alarms, severity, ACK status, timestamps
- **Trends**: throughput over time, WIP trend, cycle time trend
- **Controls**: Start/Stop/Reset (mode-dependent), Maintenance bypass toggles (logged)

## 10) MVP “Done” Criteria (Acceptance)
The project is considered complete (MVP) when:
1. Line can **START/STOP** in AUTO when permissives are satisfied.
2. Interlocks force **SAFE_STOP** and create correct alarms/events.
3. Alarm ACK/RESET logic behaves correctly (severity rules + latching).
4. Historian persists events + telemetry to SQLite.
5. Dashboard displays states/alarms/trends and allows allowed commands.

## 11) Next Iteration (Optional, after MVP)
- Recipe management (parameter sets): speeds, times, thresholds
- Batch/lot simulation (serial tracking)
- REST API layer (FastAPI) to separate backend from UI
- Role-based access in UI (operator/engineer)
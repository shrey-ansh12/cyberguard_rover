# CyberGuard Rover

**Simulation-Based Autonomous Warehouse Safety Inspection Rover**  
Built for the **Cyberwave Builders Program**

> **Honesty & Verification Notice:** All sensor readings, obstacle ray-casts, thermal hazards, and emergency stops verified in this repository run in **local geometry-based simulation** (`source="simulated"`). Live Cyberwave SDK execution (twin position sync, live sensor streams, workflow triggering, and twin alerts) requires your own Cyberwave API token and configured workspace IDs and has **not** been executed live from this codebase.

---

## Project Overview

**CyberGuard Rover** is a beginner-friendly Python companion project that pairs with an existing **Cyberwave 3D industrial warehouse** environment and **virtual Safety Inspection Rover**. It demonstrates autonomous waypoint patrol, proximity-based obstacle slowdown, latched emergency stopping (E-Stop), thermal hazard alerting, and automated inspection reporting with interactive SVG/HTML warehouse maps.

## Problem Statement

Industrial warehouses face recurring safety risks—blocked aisles, dropped pallets, overheating equipment/battery racks, and low-battery equipment stalling mid-shift. Manual walk-through inspections are slow and inconsistent. CyberGuard Rover demonstrates how a simulation-first autonomous inspection workflow can detect safety anomalies early, halt safely when an obstacle enters the stop envelope, and generate structured audit reports before any physical hardware is deployed.

## Robot Concept & Simulation Environment

- **Cyberwave Workspace (Existing):**
  - 3D industrial warehouse environment
  - Virtual Safety Inspection Rover digital twin
  - Existing visual workflow: **Warehouse Rover Safety Inspection** (`Manual Trigger` → `Twin Control`)
- **Local Python Companion (`cyberguard_rover`):**
  - 16m × 12m virtual warehouse layout with 4 inspection zones:
    - `ZONE-A` — Loading Dock A
    - `ZONE-B` — Rack Aisle B
    - `ZONE-C` — Cold & Hazmat Bay C
    - `ZONE-D` — Charging Bay D
  - Three reproducible scenarios: `normal`, `obstacle_estop`, and `hazard_alert`

## Features

- **Autonomous Waypoint Navigation:** Patrols inspection zones sequentially with heading calculation and slowdown in `CAUTION` zones.
- **Simulated Sensor Suite (`sensors.py`):** Ray-cast front/left/right obstacle distance, ambient/hazard temperature, and battery drain—explicitly tagged `source="simulated"`.
- **Safety Monitor & Latched E-Stop (`safety.py`):**
  - `CAUTION` slowdown when obstacle distance ≤ `1.60m`
  - Latched `EMERGENCY_STOP` when obstacle distance ≤ `0.85m` (requires explicit `reset_estop()`)
  - Deduplicated `THERMAL_HAZARD` alert when temperature ≥ `38.0°C`
  - `LOW_BATTERY` warning at ≤ `20.0%`
- **Honest Cyberwave SDK Bridge (`cyberwave_bridge.py`):** Uses only officially documented `cyberwave==0.7.8` Python SDK calls:
  - Read-only `--check-connection` preflight (never calls `affect()`, never auto-starts billable cloud MuJoCo)
  - Bounded MQTT locomotion (`twin.locomotion.move_forward`, `move_backward`, `turn_left`, `turn_right`, `stop` with `source_type="sim_tele"`) defaulting to non-billable `playground` mode
  - Separate REST scene-editor pose sync (`--sync-strategy rest_edit` using `edit_position` / `edit_rotation`)
  - Honest `--verify-movement` check distinguishing API publish, stored DB pose, and live MQTT telemetry
  - Optional workflow trigger (`cw.workflows.trigger`) and twin alerts tagged `source_type="simulation"`
  - Automatic safe fallback to offline dry-run mode when credentials or the SDK are absent.
- **Automated Reports & Interactive Maps:** Exports `.json`, `.md`, and zero-dependency `.html` SVG route maps for every run.
- **Zero Required Dependencies:** Core local simulation and unit tests run on the Python standard library only.

## Architecture

```mermaid
flowchart LR
    CLI["main.py (CLI)"] --> Mission["mission.py (Patrol Loop)"]
    Config["config.py (Zones & Limits)"] --> Mission
    Sensors["sensors.py (Simulated Ray-Cast)"] --> Mission
    Mission --> Safety["safety.py (Caution & Latched E-Stop)"]
    Mission --> Bridge["cyberwave_bridge.py (Optional SDK)"]
    Bridge -. "if CYBERWAVE_API_KEY set" .-> CW["Cyberwave Twin, Workflow & Alerts"]
    Mission --> Reports["reports/ (.json, .md, _map.html)"]
```

## Capabilities: Local Simulation vs. Cyberwave Integration

| Capability | Cyberwave Platform Support | Status in This Repository |
| :--- | :--- | :--- |
| 3D Warehouse & Virtual Rover | Supported (Digital Twins + Simulation) | Existing workspace preserved |
| Manual Trigger → Twin Control workflow | Supported (Visual Workflow Editor) | Existing workflow preserved; SDK trigger wired |
| Twin MQTT locomotion (`twin.locomotion.*`) | Supported in `playground` / `mujoco` (`sim_tele`) | Implemented & unit-tested; **requires active Playground/sim for visible movement** |
| Twin REST `edit_position` / `edit_rotation` | Scene-editor layout edits only | Available as `--sync-strategy rest_edit` (does not animate runtime simulator) |
| Live camera / LiDAR streams | Supported on paired robots / simulators | **Simulated locally** in `sensors.py` |
| Obstacle caution & latched E-Stop | Platform provides controller contracts & safety nodes | **Functional & verified locally** |

## Installation & Windows PowerShell Run Instructions

Requires **Python 3.10+**. No `pip install` is required for local simulation.

```powershell
git clone https://github.com/shrey-ansh12/cyberguard_rover.git
cd cyberguard_rover

# Run automated unit tests
python -m unittest discover -s tests -v

# Run all 3 inspection scenarios
python main.py --scenario normal --step-delay 0.04
python main.py --scenario obstacle_estop --step-delay 0.12
python main.py --scenario hazard_alert --step-delay 0.03

# Open generated warehouse maps in your browser
start reports\inspection_normal_map.html
start reports\inspection_obstacle_estop_map.html
start reports\inspection_hazard_alert_map.html
```

### Optional: Connecting to Your Cyberwave Workspace

1. Install the official Cyberwave Python SDK:
   ```powershell
   pip install cyberwave
   ```
2. Generate an API token in Cyberwave (**Profile → API Tokens**).
3. Set environment variables in the current PowerShell window (never commit secrets):
   ```powershell
   $env:CYBERWAVE_API_KEY="your_api_key_here"
   $env:CYBERWAVE_WORKSPACE_ID="your_workspace_id"
   $env:CYBERWAVE_ENVIRONMENT_ID="your_environment_id"
   $env:CYBERWAVE_TWIN_SLUG="unitree/go2"   # replace with your rover's catalog slug
   $env:CYBERWAVE_TWIN_ID="your_twin_id"
   $env:CYBERWAVE_WORKFLOW_ID="your_workflow_id"
   $env:CYBERWAVE_MODE="simulation"
   ```
4. Run read-only preflight, then bounded movement verification (with Cyberwave Playground open in your browser):
   ```powershell
   python main.py --check-connection
   python main.py --verify-movement
   python main.py --mode cyberwave --sync-strategy locomotion --scenario obstacle_estop
   ```
   By default, CyberGuard uses free non-billable `playground` mode and never auto-starts a billable cloud MuJoCo simulation unless you explicitly pass `--allow-cloud-sim`. If the SDK is missing, credentials are unset, or the connection fails, the bridge safely falls back to offline simulation and prints the exact reason.

## Demo Video

- **Demo Video (< 3 minutes):** `[ADD YOUR DEMO VIDEO LINK HERE]`
- Full timestamped recording guide: [DEMO_GUIDE.md](DEMO_GUIDE.md)

## Repository Files

```text
cyberguard_rover/
├── config.py               # Warehouse layout, inspection zones, scenarios, env config
├── sensors.py              # Simulated ray-cast distance, temperature & battery sensors
├── safety.py               # Caution slowdown, hazard detection & latched E-Stop
├── cyberwave_bridge.py     # Optional official Cyberwave Python SDK bridge
├── mission.py              # Inspection patrol loop & report writer
├── dashboard.py            # Zero-dependency HTML/SVG warehouse map generator
├── main.py                 # Beginner-friendly CLI entry point
├── tests/
│   └── test_cyberguard.py  # Automated unit & end-to-end tests
├── reports/                # Example generated JSON, Markdown & HTML map reports
├── DEMO_GUIDE.md           # Timestamped 2:45 demo recording script
├── PROJECT_SUMMARY.md      # Concise judge-facing project summary
├── SUBMISSION_CHECKLIST.md # Builders Program submission checklist
├── .env.example            # Template for optional Cyberwave env variables
├── .gitignore              # Keeps secrets & caches out of git; preserves reports/
└── requirements.txt        # Optional cyberwave SDK note (core uses stdlib only)
```

## Documentation

- Judge overview: [PROJECT_SUMMARY.md](PROJECT_SUMMARY.md)
- Demo recording script: [DEMO_GUIDE.md](DEMO_GUIDE.md)
- Final submission checklist: [SUBMISSION_CHECKLIST.md](SUBMISSION_CHECKLIST.md)

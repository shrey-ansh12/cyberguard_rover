# CyberGuard Rover — 3D Cyberwave Demo & Recording Guide

A beginner-friendly guide for configuring your local `.env`, testing your existing **Robotnik RB-Watcher** twin, and recording a clear, honest demonstration.

> **Honesty Rule:**
> - **LIVE (when connected with your `.env`):** MQTT locomotion commands (`twin.locomotion.move_forward`, `turn_left`, `turn_right`, `stop` with `source_type="sim_tele"`), optional REST scene-editor pose sync (`--sync-strategy rest_edit`), optional workflow triggering (`cw.workflows.trigger`), and Cyberwave twin alerts explicitly tagged **`source_type="simulation"`**.
> - **SIMULATED:** Distance ray-casts, dropped pallets, thermal hazard temperatures, battery drain, and E-Stop decisions (`source="simulated"`). This project does **not** claim live physical LiDAR/thermal streams or physical hardware autonomy.

---

## 1. One-Time Local Setup (Windows)

1. Install the official Cyberwave Python SDK (already installed if you followed along):
   ```powershell
   pip install cyberwave
   ```
2. Copy `.env.example` to `.env` inside `cyberguard_rover/`:
   ```powershell
   cd C:\Users\shrey\OneDrive\Desktop\cyberguard_rover
   Copy-Item .env.example .env
   ```
3. Open `.env` in Notepad or VS Code and fill in **only locally** (`.env` is git-ignored — never commit or share your API key):
   ```env
   CYBERWAVE_API_KEY=your_api_token_here
   CYBERWAVE_ENVIRONMENT_ID=your_warehouse_environment_id
   CYBERWAVE_TWIN_ID=your_rb_watcher_twin_id
   CYBERWAVE_WORKFLOW_ID=your_workflow_id_optional
   CYBERWAVE_MODE=simulation
   ```
4. Run the **read-only preflight check** (never moves your rover and never starts a billable cloud MuJoCo simulation):
   ```powershell
   python main.py --check-connection
   ```
   Confirm it prints:
   - `SDK Installed : YES (0.7.8)`
   - `Live Connection : CONNECTED`
   - Your existing RB-Watcher twin name, UUID, initial position, attached controller policy, running simulation status, and discovered workflow `Warehouse Rover Safety Inspection` (`4aac90d9-f0ee-4a9c-9e90-bea2f09ac91f`).

5. Before running live locomotion, **open your warehouse environment in Cyberwave Playground** in your browser (or start a simulation manually). Then run the short bounded movement verification test:
   ```powershell
   python main.py --verify-movement
   ```
   This check honestly separates:
   - `1. API Command Sent`
   - `2. Stored Pose Changed`
   - `3. Live Telemetry Seen` & `VISIBLE MOVEMENT` (`VERIFIED` only when live telemetry shows >= 0.02m displacement).

---

## 2. Calibrating the 3D Warehouse Path (Optional, 2 Minutes)

By default, leaving `CW_ORIGIN_X`, `CW_ORIGIN_Y`, `CW_ORIGIN_Z` blank **auto-anchors** the patrol directly to wherever your RB-Watcher already sits in your 3D warehouse.

If the rover drives into a rack or faces the wrong direction:
- Adjust `CW_SCALE` (e.g., `0.5` for a smaller loop inside an aisle, or `1.0` for full size).
- Adjust `CW_YAW_OFFSET_DEG` (e.g., `90`, `-90`, or `180`) if the 3D model's front faces a different axis.
- Or explicitly set `CW_ORIGIN_X`, `CW_ORIGIN_Y`, `CW_ORIGIN_Z` to your chosen starting spot.

---

## 3. Running the Demo (Easy Way)

Double-click **`run_demo.bat`** inside `C:\Users\shrey\OneDrive\Desktop\cyberguard_rover`, or run these commands in PowerShell:

### Offline Simulation (No Cyberwave Credentials Needed)
```powershell
python main.py --mode sim --scenario normal --step-delay 0.04
python main.py --mode sim --scenario obstacle_estop --step-delay 0.12
python main.py --mode sim --scenario hazard_alert --step-delay 0.04
```

### Live 3D Cyberwave Locomotion (Moves Your Existing RB-Watcher in Playground / Active Sim)
Open your **Cyberwave 3D Warehouse (Playground active)** in one half of your screen and **PowerShell** in the other half, then run:
```powershell
python main.py --verify-movement
python main.py --mode cyberwave --sync-strategy locomotion --scenario normal --step-delay 0.1
python main.py --mode cyberwave --sync-strategy locomotion --scenario obstacle_estop --step-delay 0.1
python main.py --mode cyberwave --sync-strategy locomotion --scenario hazard_alert --step-delay 0.1
```
*Safety note: By default, CyberGuard uses free non-billable `playground` mode and **never** auto-starts a billable cloud MuJoCo simulation. Only pass `--allow-cloud-sim` if you explicitly want to start one.*
*Legacy editor-only pose sync (`edit_position` / `edit_rotation`) is still available via `--sync-strategy rest_edit --return-to-start`, but only updates stored scene-editor coordinates.*

---

## 4. Recommended Recording Flow (< 3 Minutes)

| Time | What to Show | Key Talking Point |
| :--- | :--- | :--- |
| **0:00 – 0:20** | Cyberwave 3D warehouse + existing RB-Watcher twin | "This is CyberGuard Rover running inside our existing Cyberwave warehouse and RB-Watcher twin." |
| **0:20 – 0:45** | PowerShell `--check-connection` output | "Our Python controller attaches safely to the existing twin without creating or replacing it, using verified SDK pose APIs." |
| **0:45 – 1:25** | Side-by-side **normal** patrol (`--mode cyberwave`) | "The rover visibly patrols all 4 zones with synchronized 3D position and yaw rotation. Sensor readings are explicitly simulated." |
| **1:25 – 2:05** | Side-by-side **obstacle_estop** scenario | "When a simulated pallet enters caution range, the rover slows down and latches an Emergency Stop at <= 0.85m, raising a Cyberwave alert tagged `source_type=simulation`." |
| **2:05 – 2:35** | **hazard_alert** scenario + HTML map | "In Zone C, a simulated 44.5°C overheat triggers a deduplicated `THERMAL_HAZARD` alert and exports JSON, Markdown, and HTML map reports." |
| **2:35 – 2:50** | Wrap-up + restore to start | "Everything runs safely offline too, with full automated tests." |

---

## 5. What Is Live vs. Simulated

| Feature | Status |
| :--- | :--- |
| Existing 3D warehouse, RB-Watcher twin & workflow | Preserved & reused (never deleted/recreated) |
| Rover MQTT locomotion (`twin.locomotion.*`, `sim_tele`) | **Implemented & tested**; requires active Playground / running simulator for visible movement |
| REST pose edits (`edit_position`, `edit_rotation`) | Scene-editor DB coordinates only (`--sync-strategy rest_edit`) |
| Cyberwave twin alerts (`source_type="simulation"`) | **Live** when `.env` is configured |
| Workflow trigger (`cw.workflows.trigger`) | **Optional** (`CYBERWAVE_WORKFLOW_ID=4aac90d9-f0ee-4a9c-9e90-bea2f09ac91f`) |
| Obstacle ray-cast distances, pallet, temperature, battery | **Simulated** (`source="simulated"`) |
| Offline mode (`--mode sim`) | **Always works** without credentials |

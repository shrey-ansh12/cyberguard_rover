# CyberGuard Rover Inspection Report

- **Scenario:** `obstacle_estop`
- **Status:** `HALTED_ESTOP`
- **Data Source:** `simulated` (local geometry-based simulation)
- **Cyberwave Connection:** `OFFLINE / DRY-RUN` — Offline simulation mode active (no live Cyberwave API calls).
- **3D Pose Updates Sent:** 0 positions, 0 rotations
- **Live Alerts Sent (`source_type=simulation`):** 0
- **Started:** 2026-12-29T18:12:56+00:00
- **Finished:** 2026-12-29T18:12:56+00:00
- **Zones Inspected:** 1 / 4 (ZONE-A)
- **Steps Taken:** 13
- **Emergency Stop Triggered:** `True`
- **Final Battery (Simulated):** 91.5%

## Safety Alerts

- **[WARNING] `OBSTACLE_CAUTION`** at (5.85, 2.10): Slowing down: Dropped Pallet detected ahead at 1.16m.
- **[CRITICAL] `OBSTACLE_ESTOP`** at (6.29, 2.14): Emergency stop triggered: Dropped Pallet at 0.71m (limit 0.85m).

## Artifacts

- Raw JSON log: `inspection_obstacle_estop.json`
- Warehouse route map: `inspection_obstacle_estop_map.html`

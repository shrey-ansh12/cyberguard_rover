# CyberGuard Rover — 3D Movement Technical Diagnosis Report

**Date:** 2026-12-29  
**Project:** `C:\Users\shrey\OneDrive\Desktop\cyberguard_rover`  
**Cyberwave SDK:** `cyberwave==0.7.8`  
**Environment:** `shreyanshs-workspace/envs/realistic-3d-industrial-warehouse-inspection-environment` (`96366b85-6392-4669-a9bd-5c88fbcfc5e3`)  
**Twin:** `Safety Inspection Rover` (`2d4c9fd4-d4b6-4cf3-a3e0-adb4f77ac35c`)

---

## 1. What Currently Works

- Python SDK `cyberwave==0.7.8` is installed and authenticates cleanly with the workspace.
- Environment lookup resolves the exact existing warehouse (`96366b85-6392-4669-a9bd-5c88fbcfc5e3`).
- Twin lookup resolves the exact existing RB-Watcher twin (`2d4c9fd4-d4b6-4cf3-a3e0-adb4f77ac35c`, class `LocomoteJointDepthCameraTwin`).
- The twin **does** support wheeled locomotion:
  - `capabilities.can_locomote = True`
  - `capabilities.has_wheels = True` (`differential` drive, `max_linear_velocity = 2.5 m/s`, `max_angular_velocity = 2.0 rad/s`)
  - `supported_simulation_backends = ['playground', 'mujoco']`
  - Attached controller policy already present: `36b4d31f-0f3d-4097-9d5e-7ab4c07e59b3` (`Keyboard (Universal)`, `type='teleop'`, `supports_locomotion=True`).
- Existing active workflow discovered via `cw.workflows.list()`:
  - Name: `Warehouse Rover Safety Inspection`
  - UUID: `4aac90d9-f0ee-4a9c-9e90-bea2f09ac91f`
  - Status: `active`
  - (Note: an inactive draft workflow `CyberGuard Rover Safety Inspection`, UUID `f3a055a7-4024-4cb5-9979-896a02f59d97`, also exists.)
- All offline scenarios (`normal`, `obstacle_estop`, `hazard_alert`), report generation (`.json`, `.md`, `_map.html`), and 9 existing unit tests pass.

---

## 2. What Does NOT Work

- During the live `normal` demo, the rover did **not** visibly drive in the Cyberwave 3D warehouse despite logs showing 59 position sync calls and 4 yaw updates.
- `preflight()` / `--check-connection` was calling `connect()`, which invoked `cw.affect("simulation", environment_id=...)`. In `cyberwave==0.7.8`, `affect("simulation")` is documented to **auto-start a billable cloud MuJoCo simulation**.
- `CYBERWAVE_WORKFLOW_ID` is not set in `.env`.
- At diagnosis time, `env.has_running_simulation` is `False` and `running_simulation(twin)` is `None`.

---

## 3. Exact Root Cause

There are **two root causes**, verified directly from the installed `cyberwave==0.7.8` source code and live read-only API inspection:

### Root Cause A (Primary): `edit_position()` and `edit_rotation()` are REST-only scene-editor edits, NOT runtime locomotion commands
- In `site-packages/cyberwave/twin/editor.py`, `TwinEditorMixin` explicitly documents:
  > `"""REST-only scene layout edits."""`
  > `NOTE: Does not move the twin in the real world.`
- They call `self._update_state(update_data)` over REST to update stored database/editor coordinates (`position_x/y/z`, `rotation_x/y/z/w`).
- They do **not** publish runtime MQTT locomotion commands (`move_forward`, `move_backward`, `turn_left`, `turn_right`, `stop`) to a simulator or active browser Playground.
- Therefore, 59 successful REST calls only proved HTTP/DB writes succeeded — not visible 3D locomotion.

### Root Cause B (Runtime & Cost Safety): No active simulator + unsafe `affect("simulation")` default
- The live warehouse environment currently has `has_running_simulation = False` (`running_simulation(twin) = None`).
- Calling `cw.affect("simulation")` (the previous default in `cyberwave_bridge.py`) attempts to **auto-start a billable cloud MuJoCo instance**.
- By contrast, `cw.affect("playground")` does **not** spin up a billable cloud physics instance, and all `LocomotionHandle` methods (`move_forward`, `move_backward`, `turn_left`, `turn_right`, `stop`) are annotated `@simulation_level(SimLevel.PLAYGROUND)`.
- Furthermore, in `cyberwave/twin/transport.py`, the twin's real driver catalog reports `supported_mqtt_commands: []`, **but** Cyberwave explicitly allows standard `LOCOMOTION_COMMANDS` whenever `source_type == "sim_tele"` (used automatically in playground/simulation runtime mode).

### Is the Workflow ID required to move the rover?
- **No.** The active workflow `Warehouse Rover Safety Inspection` (`4aac90d9-f0ee-4a9c-9e90-bea2f09ac91f`) currently only contains a minimal `Manual Trigger -> Twin Control` step with no specific navigation/inspection logic (`ai_objective`: *"executes a twin-control step, with no specific inspection processing or resulting robot action specified"*).
- Triggering it via `CYBERWAVE_WORKFLOW_ID` is **optional** for logging a workflow run in Cyberwave, not what drives the rover step-by-step.

---

## 4. Safest and Smallest Fix

1. **Make `preflight()` strictly read-only:** Do **not** call `cw.affect(...)` during `--check-connection`. Report `has_running_simulation`, active backend, `supported_simulation_backends`, attached controller policy, and discovered workflow UUID.
2. **Prevent accidental billable cloud MuJoCo autostart:** In `connect()`, check `running_simulation(twin)` first. Default to non-billable `"playground"` mode unless a simulation is already running OR the user explicitly passes `--allow-cloud-sim`.
3. **Add real bounded MQTT locomotion methods** using `twin.locomotion.move_forward()`, `move_backward()`, `turn_left()`, `turn_right()`, and `stop()` with `source_type="sim_tele"`, keeping speeds low and durations short. Call `stop()` immediately on E-Stop and disconnect.
4. **Keep `edit_position()` / `edit_rotation()` honestly separated** as `--sync-strategy rest_edit` (scene-editor pose sync), while `--sync-strategy locomotion` uses MQTT locomotion bursts.
5. **Add honest `--verify-movement` test** that distinguishes:
   - `command_sent` (MQTT publish succeeded)
   - `stored_pose_changed` (REST DB pose delta)
   - `live_pose_changed` (actual live MQTT pose telemetry received from a running simulator / browser Playground)
   Never claim visible 3D movement unless live telemetry actually reports displacement.

---

## 5. Live Verification Result (2026-12-30)

Verified end-to-end with `python main.py --verify-movement --allow-cloud-sim` (short bounded cloud MuJoCo run, automatically stopped on exit):

- `Connected`: `YES`
- `Runtime Mode`: `simulation` (`mujoco`)
- `Controller Policy Ready`: `YES` (`Keyboard (Universal)`, `36b4d31f-0f3d-4097-9d5e-7ab4c07e59b3`)
- `MQTT Connected`: `YES`
- `1. API Command Sent`: `YES` (`move_forward` with `source_type="sim_tele"`)
- `2. Stored Pose Changed`: `NO` (`delta = 0.0000m` — confirms REST DB pose is separate from live physics)
- `3. Live Telemetry Seen`: `YES`
- `Live Pose Before -> After`: `{'x': 2.7950, 'y': 2.1376, 'z': 0.1784}` → `{'x': 2.3383, 'y': 2.1442, 'z': 0.1783}` (`delta = 0.4567m`)
- **`VISIBLE MOVEMENT`: `VERIFIED`**
- `Restored To Start`: `YES`
- `Cloud Sim Cleanup`: Session-started MuJoCo simulation stopped on exit.

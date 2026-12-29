"""Autonomous warehouse safety inspection mission runner."""

from __future__ import annotations

import json
import math
import time
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import List

from config import (
    DEFAULT_SAFETY,
    INSPECTION_ZONES,
    ROVER_SPEED_MPS,
    ROVER_START,
    ROVER_STEP_M,
    WAREHOUSE_HEIGHT_M,
    WAREHOUSE_WIDTH_M,
    HazardZone,
    InspectionZone,
    Obstacle,
    SafetyThresholds,
    get_scenario_environment,
)
from cyberwave_bridge import CyberwaveBridge
from dashboard import write_html_map
from safety import SafetyAlert, SafetyMonitor
from sensors import SensorReading, SimulatedSensorSuite


@dataclass
class MissionResult:
    scenario: str
    started_at: str
    finished_at: str
    data_source: str
    cyberwave_mode: str
    cyberwave_connected: bool
    cyberwave_status: str
    overall_status: str  # "COMPLETED", "HALTED_ESTOP", "COMPLETED_WITH_ALERTS"
    zones_total: int
    zones_reached: List[str]
    steps_taken: int
    estop_triggered: bool
    estop_reason: str | None
    alerts: List[SafetyAlert]
    path: List[dict]
    obstacles: List[dict]
    hazards: List[dict]
    zones: List[dict]
    final_battery_pct: float
    bridge_events_count: int
    positions_synced: int = 0
    rotations_synced: int = 0
    locomotion_commands_sent: int = 0
    sync_strategy: str = "locomotion"
    alerts_sent_live: int = 0
    workflow_triggered_live: bool = False
    returned_to_start: bool = False


def _step_toward(
    x: float, y: float, target_x: float, target_y: float, step_m: float
) -> tuple[float, float, float, bool]:
    """Move one step toward target. Returns (new_x, new_y, heading_rad, arrived)."""
    dx = target_x - x
    dy = target_y - y
    dist = math.hypot(dx, dy)
    heading = math.atan2(dy, dx)
    if dist <= step_m:
        return target_x, target_y, heading, True
    ratio = step_m / dist
    return x + dx * ratio, y + dy * ratio, heading, False


def _print_telemetry(
    step: int,
    zone_name: str,
    reading: SensorReading,
    state: str,
    live_3d: bool,
) -> None:
    obs_info = (
        f"{reading.nearest_obstacle} ({reading.front_distance_m:.2f}m)"
        if reading.nearest_obstacle
        else f"clear ({reading.front_distance_m:.2f}m)"
    )
    sync_tag = "LIVE 3D" if live_3d else "OFFLINE"
    print(
        f"[{sync_tag}][Step {step:02d}] -> {zone_name:<20} | "
        f"pos=({reading.x:5.2f}, {reading.y:5.2f}) | "
        f"front={obs_info:<26} | "
        f"temp={reading.temperature_c:4.1f}C | "
        f"bat={reading.battery_pct:4.1f}% | "
        f"safety={state}"
    )


def run_mission(
    scenario: str,
    bridge: CyberwaveBridge,
    thresholds: SafetyThresholds = DEFAULT_SAFETY,
    zones: List[InspectionZone] = INSPECTION_ZONES,
    step_delay: float = 0.0,
    output_dir: Path | None = None,
    verbose: bool = True,
    return_to_start: bool = False,
) -> MissionResult:
    """Run a full CyberGuard Rover inspection mission."""
    started_at = datetime.now(timezone.utc).isoformat(timespec="seconds")
    obstacles: List[Obstacle]
    hazards: List[HazardZone]
    obstacles, hazards = get_scenario_environment(scenario)

    sensor_suite = SimulatedSensorSuite(obstacles=obstacles, hazards=hazards)
    monitor = SafetyMonitor(thresholds=thresholds)

    x, y = ROVER_START
    heading = 0.0
    step = 0
    max_steps = 200
    zones_reached: List[str] = []
    all_alerts: List[SafetyAlert] = []
    seen_alert_keys: set[tuple[str, str]] = set()
    path: List[dict] = [{"x": x, "y": y, "state": "START", "step": 0}]

    bridge.trigger_inspection_workflow(
        inputs={
            "scenario": scenario,
            "zones": [z.zone_id for z in zones],
            "start_position": [x, y, 0.0],
        }
    )

    if verbose:
        print("=" * 78)
        print(f"CYBERGUARD ROVER | Scenario: {scenario} | Source: simulated")
        print(f"Cyberwave Bridge : {bridge.status_message}")
        print(
            f"Safety Limits    : E-Stop <= {thresholds.stop_distance_m:.2f}m | "
            f"Caution <= {thresholds.warning_distance_m:.2f}m | "
            f"Temp >= {thresholds.max_temp_c:.1f}C"
        )
        print("=" * 78)

    estop_triggered = False

    for zone in zones:
        if estop_triggered:
            break

        if verbose:
            print(f"\n>>> Heading to {zone.zone_id}: {zone.name} ({zone.x:.1f}, {zone.y:.1f})")

        arrived = False
        while not arrived and step < max_steps:
            step += 1
            heading = math.atan2(zone.y - y, zone.x - x)
            reading = sensor_suite.read(x, y, heading, drain_battery=True)
            safety = monitor.evaluate(reading)

            for alert in safety.alerts:
                if alert.code == "OBSTACLE_ESTOP":
                    key = (alert.code, "ESTOP")
                elif alert.code == "THERMAL_HAZARD":
                    key = (alert.code, reading.hazard_note or "THERMAL")
                else:
                    key = (alert.code, zone.zone_id)
                if key not in seen_alert_keys:
                    seen_alert_keys.add(key)
                    all_alerts.append(alert)
                    bridge.send_alert(alert)
                    if verbose:
                        print(f"   !! [{alert.severity.upper()}] {alert.code}: {alert.message}")

            if verbose and (step == 1 or step % 3 == 0 or safety.state != "CLEAR"):
                _print_telemetry(step, zone.name, reading, safety.state, bridge.connected)

            if safety.should_stop:
                estop_triggered = True
                if bridge.connected and bridge.sync_strategy == "locomotion":
                    bridge.locomote_stop()
                path.append({"x": round(x, 2), "y": round(y, 2), "state": "EMERGENCY_STOP", "step": step})
                if verbose:
                    print("   [HALT] Rover wheels stopped. Operator reset required before resuming.")
                break

            # Slow down in CAUTION state, normal speed in CLEAR state
            effective_step = ROVER_STEP_M * 0.5 if safety.state == "CAUTION" else ROVER_STEP_M
            x, y, heading, arrived = _step_toward(x, y, zone.x, zone.y, effective_step)
            path.append({"x": round(x, 2), "y": round(y, 2), "state": safety.state, "step": step})
            if bridge.connected and bridge.sync_strategy == "locomotion":
                speed = 0.20 if safety.state == "CAUTION" else 0.35
                bridge.locomote_step(math.degrees(heading), effective_step, speed_mps=speed)
            else:
                bridge.sync_pose(x, y, math.degrees(heading))

            if step_delay > 0:
                time.sleep(step_delay)

        if arrived and not estop_triggered:
            zones_reached.append(zone.zone_id)
            if verbose:
                print(f"   [OK] Reached {zone.zone_id} ({zone.name}) - {zone.description}")

    finished_at = datetime.now(timezone.utc).isoformat(timespec="seconds")

    if estop_triggered:
        overall_status = "HALTED_ESTOP"
    elif any(a.severity == "critical" for a in all_alerts):
        overall_status = "COMPLETED_WITH_ALERTS"
    else:
        overall_status = "COMPLETED"

    returned_to_start = False
    if return_to_start and bridge.connected:
        returned_to_start = bridge.restore_initial_pose()
        if verbose:
            msg = "restored to starting pose." if returned_to_start else "could not restore starting pose."
            print(f"   [RETURN] Rover {msg}")

    final_reading = sensor_suite.read(x, y, heading, drain_battery=False)

    result = MissionResult(
        scenario=scenario,
        started_at=started_at,
        finished_at=finished_at,
        data_source="simulated",
        cyberwave_mode=bridge.requested_mode,
        cyberwave_connected=bridge.connected,
        cyberwave_status=bridge.status_message,
        overall_status=overall_status,
        zones_total=len(zones),
        zones_reached=zones_reached,
        steps_taken=step,
        estop_triggered=estop_triggered,
        estop_reason=monitor.estop_reason,
        alerts=all_alerts,
        path=path,
        obstacles=[asdict(o) for o in obstacles],
        hazards=[asdict(h) for h in hazards],
        zones=[asdict(z) for z in zones],
        final_battery_pct=final_reading.battery_pct,
        bridge_events_count=len(bridge.events),
        positions_synced=bridge.positions_synced,
        rotations_synced=bridge.rotations_synced,
        locomotion_commands_sent=bridge.locomotion_commands_sent,
        sync_strategy=bridge.sync_strategy,
        alerts_sent_live=bridge.alerts_sent_live,
        workflow_triggered_live=bridge.workflow_triggered_live,
        returned_to_start=returned_to_start,
    )

    if output_dir is not None:
        write_reports(result, output_dir)

    if verbose:
        print("\n" + "=" * 78)
        print(f"MISSION SUMMARY  : {result.overall_status}")
        print(f"Sensor Source    : SIMULATED (no live physical sensor streams)")
        print(f"Zones Inspected  : {len(result.zones_reached)}/{result.zones_total} ({', '.join(result.zones_reached) or 'none'})")
        print(f"Steps Taken      : {result.steps_taken} (est. speed {ROVER_SPEED_MPS:.2f} m/s)")
        print(f"Alerts Raised    : {len(result.alerts)} (live Cyberwave alerts sent: {result.alerts_sent_live})")
        print(
            f"Motion Sync      : strategy={result.sync_strategy} | "
            f"{result.positions_synced} positions, "
            f"{result.rotations_synced} yaw rotations, "
            f"{result.locomotion_commands_sent} MQTT loco cmds "
            f"({'LIVE' if result.cyberwave_connected else 'OFFLINE'})"
        )
        print(f"Final Battery    : {result.final_battery_pct:.1f}% (simulated)")
        if output_dir is not None:
            print(f"Reports Saved    : {output_dir}")
        print("=" * 78)

    return result


def write_reports(result: MissionResult, output_dir: Path) -> tuple[Path, Path, Path]:
    """Save JSON, Markdown, and interactive SVG/HTML map reports."""
    output_dir.mkdir(parents=True, exist_ok=True)
    stem = f"inspection_{result.scenario}"

    json_path = output_dir / f"{stem}.json"
    md_path = output_dir / f"{stem}.md"
    html_path = output_dir / f"{stem}_map.html"

    json_path.write_text(json.dumps(asdict(result), indent=2), encoding="utf-8")

    alert_lines = (
        "\n".join(
            f"- **[{a.severity.upper()}] `{a.code}`** at ({a.x:.2f}, {a.y:.2f}): {a.message}"
            for a in result.alerts
        )
        or "- None"
    )

    md_content = f"""# CyberGuard Rover Inspection Report

- **Scenario:** `{result.scenario}`
- **Status:** `{result.overall_status}`
- **Data Source:** `{result.data_source}` (local geometry-based simulation)
- **Cyberwave Connection:** `{'LIVE 3D POSE SYNC' if result.cyberwave_connected else 'OFFLINE / DRY-RUN'}` — {result.cyberwave_status}
- **3D Pose Updates Sent:** {result.positions_synced} positions, {result.rotations_synced} rotations
- **Live Alerts Sent (`source_type=simulation`):** {result.alerts_sent_live}
- **Started:** {result.started_at}
- **Finished:** {result.finished_at}
- **Zones Inspected:** {len(result.zones_reached)} / {result.zones_total} ({', '.join(result.zones_reached) or 'none'})
- **Steps Taken:** {result.steps_taken}
- **Emergency Stop Triggered:** `{result.estop_triggered}`
- **Final Battery (Simulated):** {result.final_battery_pct:.1f}%

## Safety Alerts

{alert_lines}

## Artifacts

- Raw JSON log: `{json_path.name}`
- Warehouse route map: `{html_path.name}`
"""
    md_path.write_text(md_content, encoding="utf-8")

    write_html_map(
        html_path=html_path,
        scenario=result.scenario,
        status=result.overall_status,
        width_m=WAREHOUSE_WIDTH_M,
        height_m=WAREHOUSE_HEIGHT_M,
        path=result.path,
        zones=result.zones,
        obstacles=result.obstacles,
        hazards=result.hazards,
        alerts=[asdict(a) for a in result.alerts],
        estop_triggered=result.estop_triggered,
    )

    return json_path, md_path, html_path

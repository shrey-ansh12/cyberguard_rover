"""CLI entry point for CyberGuard Rover.

Examples:
    python main.py --check-connection
    python main.py --scenario normal
    python main.py --scenario obstacle_estop --step-delay 0.12
    python main.py --scenario hazard_alert --step-delay 0.04
    python main.py --mode cyberwave --scenario normal --step-delay 0.35 --return-to-start
"""

from __future__ import annotations

import argparse
from pathlib import Path

from config import CyberwaveConfig
from cyberwave_bridge import CyberwaveBridge
from mission import run_mission


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="CyberGuard Rover — autonomous warehouse safety inspection companion."
    )
    parser.add_argument(
        "--scenario",
        choices=["normal", "obstacle_estop", "hazard_alert"],
        default="obstacle_estop",
        help="Inspection scenario to simulate (default: obstacle_estop).",
    )
    parser.add_argument(
        "--mode",
        choices=["sim", "cyberwave"],
        default="sim",
        help="Use 'sim' for offline simulation or 'cyberwave' to sync 3D pose with Cyberwave SDK.",
    )
    parser.add_argument(
        "--step-delay",
        type=float,
        default=0.0,
        help="Delay in seconds between steps (e.g. 0.35 for smooth live 3D viewing).",
    )
    parser.add_argument(
        "--return-to-start",
        action="store_true",
        help="Safely restore the rover's initial Cyberwave pose after the mission finishes.",
    )
    parser.add_argument(
        "--sync-strategy",
        choices=["locomotion", "rest_edit"],
        default="locomotion",
        help=(
            "Live Cyberwave movement mode: 'locomotion' sends MQTT velocity commands "
            "(drives Playground/MuJoCo); 'rest_edit' updates stored scene-editor pose only."
        ),
    )
    parser.add_argument(
        "--allow-cloud-sim",
        action="store_true",
        help="Explicitly allow starting a billable cloud MuJoCo simulation if none is running.",
    )
    parser.add_argument(
        "--verify-movement",
        action="store_true",
        help="Run a short, bounded movement verification test and report API vs DB vs live telemetry.",
    )
    parser.add_argument(
        "--check-connection",
        action="store_true",
        help="Run a read-only Cyberwave preflight check without moving the rover.",
    )
    parser.add_argument(
        "--env-file",
        type=Path,
        default=Path(__file__).resolve().parent / ".env",
        help="Path to local .env configuration file (default: cyberguard_rover/.env).",
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=Path(__file__).resolve().parent / "reports",
        help="Directory where JSON, Markdown, and HTML map reports are saved.",
    )
    return parser.parse_args()


def _run_preflight(config: CyberwaveConfig) -> int:
    bridge = CyberwaveBridge(config=config, requested_mode="sim")
    try:
        res = bridge.preflight()
        print("=" * 70)
        print("CYBERGUARD ROVER — CYBERWAVE PREFLIGHT CHECK (READ-ONLY)")
        print("=" * 70)
        print(f"SDK Installed          : {'YES' if res.sdk_installed else 'NO'} ({res.sdk_version})")
        print(f"CYBERWAVE_API_KEY      : {'SET' if res.has_api_key else 'MISSING'}")
        print(f"CYBERWAVE_ENVIRONMENT  : {'SET' if res.has_environment_id else 'MISSING'}")
        print(f"CYBERWAVE_TWIN_ID      : {'SET' if res.has_twin_id else 'MISSING'}")
        print(f"CYBERWAVE_WORKFLOW_ID  : {'SET' if res.has_workflow_id else 'OPTIONAL (not set)'}")
        print(f"Live Connection        : {'CONNECTED' if res.connected else 'NOT CONNECTED'}")
        print(f"Status                 : {res.message}")
        if res.connected:
            print(f"Existing Twin          : {res.twin_name or 'unnamed'} ({res.twin_uuid})")
            print(f"Initial Position       : {res.initial_position}")
            print(f"Locomotion Mode        : {res.locomotion_mode or 'unknown'}")
            print(f"Running Simulation     : {'YES (' + (res.running_simulation_backend or 'unknown') + ')' if res.has_running_simulation else 'NO (no cloud MuJoCo started)'}")
            print(f"Supported Backends     : {', '.join(res.supported_simulation_backends) or 'unknown'}")
            print(f"Controller Policy      : {res.attached_controller_policy_name or 'none'} ({res.attached_controller_policy_uuid or 'none'})")
            if res.discovered_workflow_uuid:
                print(
                    f"Existing Workflow      : {res.discovered_workflow_name} "
                    f"({res.discovered_workflow_uuid}, status={res.discovered_workflow_status})"
                )
            print(f"Supports edit_position : {res.supports_edit_position} (REST scene-editor only)")
            print(f"Supports edit_rotation : {res.supports_edit_rotation} (REST scene-editor only)")
            print(f"Supports alerts        : {res.supports_alerts}")
            print(f"Supports locomotion    : {res.supports_locomotion} (MQTT sim_tele)")
            print("Note                   : Sensors remain SIMULATED (no live stream attached).")
        print("=" * 70)
        return 0 if res.connected else 1
    finally:
        bridge.disconnect()


def _run_verify_movement(config: CyberwaveConfig, allow_cloud_sim: bool) -> int:
    bridge = CyberwaveBridge(
        config=config,
        requested_mode="cyberwave",
        sync_strategy="locomotion",
        allow_cloud_sim=allow_cloud_sim,
    )
    bridge.connect()
    try:
        res = bridge.verify_movement()
        print("=" * 70)
        print("CYBERGUARD ROVER — BOUNDED 3D MOVEMENT VERIFICATION")
        print("=" * 70)
        print(f"Connected              : {'YES' if res.connected else 'NO'}")
        print(f"Runtime Mode           : {res.runtime_mode}")
        print(f"Simulation Running     : {'YES (' + (res.simulation_backend or 'unknown') + ')' if res.simulation_running else 'NO'}")
        print(f"Controller Policy Ready: {'YES' if res.policy_ready else 'NO'}{' (waited after sync/attach)' if res.policy_was_just_attached else ''}")
        print(f"MQTT Connected         : {'YES' if res.mqtt_connected else 'NO'}")
        print(f"1. API Command Sent    : {'YES' if res.command_sent else 'NO'}")
        print(f"2. Stored Pose Changed : {'YES' if res.stored_pose_changed else 'NO'} (delta={res.stored_displacement_m:.4f}m)")
        print(f"   Before -> After     : {res.stored_pose_before} -> {res.stored_pose_after}")
        print(f"3. Live Telemetry Seen : {'YES' if res.live_telemetry_received else 'NO'}")
        print(f"   Live Pose Changed   : {'YES' if res.live_pose_changed else 'NO'} (delta={res.live_displacement_m:.4f}m)")
        print(f"   Before -> After     : {res.live_pose_before} -> {res.live_pose_after}")
        print(f"VISIBLE MOVEMENT       : {'VERIFIED' if res.visible_movement_verified else 'NOT VERIFIED'}")
        print(f"Restored To Start      : {'YES' if res.restored_to_start else 'NO'}")
        print(f"Summary                : {res.summary}")
        if bridge._started_sim is not None:
            print("Cloud Sim Cleanup      : Stopping session-started MuJoCo simulation on exit...")
        print("=" * 70)
        return 0 if res.visible_movement_verified else 2
    finally:
        bridge.disconnect()


def main() -> int:
    args = parse_args()
    cw_config = CyberwaveConfig.from_env(env_path=args.env_file)

    if args.check_connection:
        return _run_preflight(cw_config)

    if args.verify_movement:
        return _run_verify_movement(cw_config, allow_cloud_sim=args.allow_cloud_sim)

    bridge = CyberwaveBridge(
        config=cw_config,
        requested_mode=args.mode,
        sync_strategy=args.sync_strategy,
        allow_cloud_sim=args.allow_cloud_sim,
    )
    bridge.connect()

    try:
        run_mission(
            scenario=args.scenario,
            bridge=bridge,
            step_delay=max(0.0, args.step_delay),
            output_dir=args.output_dir,
            verbose=True,
            return_to_start=args.return_to_start,
        )
    finally:
        bridge.disconnect()

    return 0


if __name__ == "__main__":
    raise SystemExit(main())

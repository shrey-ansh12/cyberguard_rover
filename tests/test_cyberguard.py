"""Focused unit tests for CyberGuard Rover."""

from __future__ import annotations

import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import MagicMock

PROJECT_DIR = Path(__file__).resolve().parent.parent
if str(PROJECT_DIR) not in sys.path:
    sys.path.insert(0, str(PROJECT_DIR))

from config import CyberwaveConfig, HazardZone, Obstacle, PoseTransform, SafetyThresholds, load_dotenv
from cyberwave_bridge import CyberwaveBridge
from mission import run_mission
from safety import SafetyAlert, SafetyMonitor
from sensors import SimulatedSensorSuite


class TestCyberGuardRover(unittest.TestCase):
    def test_obstacle_triggers_caution_then_estop_and_latches(self) -> None:
        obstacles = [Obstacle("Dropped Pallet", 3.0, 0.0, 0.5, "pallet")]
        suite = SimulatedSensorSuite(obstacles=obstacles, hazards=[])
        monitor = SafetyMonitor(SafetyThresholds(stop_distance_m=0.85, warning_distance_m=1.60))

        # Far away -> CLEAR
        r_clear = suite.read(0.0, 0.0, 0.0, drain_battery=False)
        s_clear = monitor.evaluate(r_clear)
        self.assertEqual(s_clear.state, "CLEAR")
        self.assertFalse(s_clear.should_stop)

        # Within warning range -> CAUTION
        r_warn = suite.read(1.0, 0.0, 0.0, drain_battery=False)
        s_warn = monitor.evaluate(r_warn)
        self.assertEqual(s_warn.state, "CAUTION")
        self.assertFalse(s_warn.should_stop)
        self.assertTrue(any(a.code == "OBSTACLE_CAUTION" for a in s_warn.alerts))

        # Within stop range -> EMERGENCY_STOP (latched)
        r_stop = suite.read(1.9, 0.0, 0.0, drain_battery=False)
        s_stop = monitor.evaluate(r_stop)
        self.assertEqual(s_stop.state, "EMERGENCY_STOP")
        self.assertTrue(s_stop.should_stop)
        self.assertTrue(monitor.estop_active)

        # Even if obstacle clears, E-Stop stays latched until explicit reset
        s_latched = monitor.evaluate(r_clear)
        self.assertEqual(s_latched.state, "EMERGENCY_STOP")
        self.assertTrue(s_latched.should_stop)

        monitor.reset_estop()
        s_after_reset = monitor.evaluate(r_clear)
        self.assertEqual(s_after_reset.state, "CLEAR")

    def test_thermal_hazard_and_low_battery_alerts(self) -> None:
        hazards = [HazardZone("Hot Rack", 2.0, 2.0, 1.5, 45.0, "Overheating")]
        suite = SimulatedSensorSuite(obstacles=[], hazards=hazards, initial_battery_pct=18.0)
        monitor = SafetyMonitor(SafetyThresholds(max_temp_c=38.0, min_battery_pct=20.0))

        reading = suite.read(2.0, 2.0, 0.0, drain_battery=False)
        status = monitor.evaluate(reading)
        codes = {a.code for a in status.alerts}
        self.assertIn("THERMAL_HAZARD", codes)
        self.assertIn("LOW_BATTERY", codes)
        self.assertFalse(status.should_stop)

    def test_bridge_never_fakes_live_connection_without_credentials(self) -> None:
        cfg = CyberwaveConfig(api_key="")
        bridge = CyberwaveBridge(config=cfg, requested_mode="cyberwave")
        connected = bridge.connect()
        self.assertFalse(connected)
        self.assertTrue(bridge.dry_run)
        self.assertIn("CYBERWAVE_API_KEY", bridge.status_message)

    def test_end_to_end_scenarios_and_reports(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            out_dir = Path(tmp)

            # Normal scenario finishes all 4 zones
            bridge_normal = CyberwaveBridge(config=CyberwaveConfig(api_key=""), requested_mode="sim")
            bridge_normal.connect()
            res_normal = run_mission("normal", bridge_normal, output_dir=out_dir, verbose=False)
            self.assertEqual(res_normal.overall_status, "COMPLETED")
            self.assertEqual(len(res_normal.zones_reached), 4)
            self.assertFalse(res_normal.estop_triggered)

            # Obstacle E-Stop scenario halts safely
            bridge_estop = CyberwaveBridge(config=CyberwaveConfig(api_key=""), requested_mode="sim")
            bridge_estop.connect()
            res_estop = run_mission("obstacle_estop", bridge_estop, output_dir=out_dir, verbose=False)
            self.assertEqual(res_estop.overall_status, "HALTED_ESTOP")
            self.assertTrue(res_estop.estop_triggered)
            self.assertLess(len(res_estop.zones_reached), 4)

            # Hazard scenario completes with alerts
            bridge_haz = CyberwaveBridge(config=CyberwaveConfig(api_key=""), requested_mode="sim")
            bridge_haz.connect()
            res_haz = run_mission("hazard_alert", bridge_haz, output_dir=out_dir, verbose=False)
            self.assertEqual(res_haz.overall_status, "COMPLETED_WITH_ALERTS")
            self.assertTrue(any(a.code == "THERMAL_HAZARD" for a in res_haz.alerts))

            # Verify reports exist and JSON is valid
            for stem in ("inspection_normal", "inspection_obstacle_estop", "inspection_hazard_alert"):
                json_file = out_dir / f"{stem}.json"
                md_file = out_dir / f"{stem}.md"
                html_file = out_dir / f"{stem}_map.html"
                self.assertTrue(json_file.exists())
                self.assertTrue(md_file.exists())
                self.assertTrue(html_file.exists())
                parsed = json.loads(json_file.read_text(encoding="utf-8"))
                self.assertEqual(parsed["data_source"], "simulated")

    def test_dotenv_loader_and_pose_transform(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            env_file = Path(tmp) / ".env"
            env_file.write_text(
                "# comment line\n"
                "CYBERGUARD_TEST_KEY='hello_world'\n"
                "export CYBERGUARD_TEST_EXISTING=\"from_file\"\n",
                encoding="utf-8",
            )
            old_val = os.environ.get("CYBERGUARD_TEST_EXISTING")
            os.environ["CYBERGUARD_TEST_EXISTING"] = "already_set"
            os.environ.pop("CYBERGUARD_TEST_KEY", None)
            try:
                loaded = load_dotenv(env_file, override=False)
                self.assertEqual(loaded["CYBERGUARD_TEST_KEY"], "hello_world")
                self.assertEqual(os.environ["CYBERGUARD_TEST_KEY"], "hello_world")
                # Existing OS env var is preserved when override=False
                self.assertEqual(os.environ["CYBERGUARD_TEST_EXISTING"], "already_set")
            finally:
                os.environ.pop("CYBERGUARD_TEST_KEY", None)
                if old_val is None:
                    os.environ.pop("CYBERGUARD_TEST_EXISTING", None)
                else:
                    os.environ["CYBERGUARD_TEST_EXISTING"] = old_val

        tf = PoseTransform(origin_x=10.0, origin_y=5.0, origin_z=0.2, scale=0.5, yaw_offset_deg=90.0)
        # At ROVER_START=(1.5, 2.0), mapped pos equals origin exactly
        x0, y0, z0, yaw0 = tf.map_pose(1.5, 2.0, heading_deg=0.0, anchor=(1.5, 2.0))
        self.assertEqual((x0, y0, z0, yaw0), (10.0, 5.0, 0.2, 90.0))
        # Moving +2m local X with scale 0.5 moves +1m world X
        x1, y1, z1, yaw1 = tf.map_pose(3.5, 2.0, heading_deg=180.0, anchor=(1.5, 2.0))
        self.assertEqual((x1, y1, z1, yaw1), (11.0, 5.0, 0.2, -90.0))

    def test_bridge_refuses_live_without_existing_twin_ids(self) -> None:
        cfg = CyberwaveConfig(
            api_key="dummy-secret-token",
            environment_id="",
            twin_id="",
        )
        bridge = CyberwaveBridge(config=cfg, requested_mode="cyberwave")
        self.assertFalse(bridge.connect())
        self.assertTrue(bridge.dry_run)
        self.assertIn("CYBERWAVE_ENVIRONMENT_ID", bridge.status_message)
        self.assertIn("CYBERWAVE_TWIN_ID", bridge.status_message)
        self.assertNotIn("dummy-secret-token", bridge.status_message)

    def test_bridge_sync_pose_rotation_and_restore_with_mock_twin(self) -> None:
        fake_twin = MagicMock()
        cfg = CyberwaveConfig(
            api_key="dummy",
            environment_id="env-123",
            twin_id="twin-456",
            pose_transform=PoseTransform(origin_x=2.0, origin_y=3.0, origin_z=0.1, scale=1.0, yaw_offset_deg=0.0),
        )
        bridge = CyberwaveBridge(config=cfg, requested_mode="cyberwave")
        bridge._twin = fake_twin
        bridge.connected = True
        bridge.dry_run = False
        bridge.initial_position = {"x": 2.0, "y": 3.0, "z": 0.1}
        bridge.initial_quaternion = [0.0, 0.0, 0.0, 1.0]
        bridge.active_transform = cfg.pose_transform

        self.assertTrue(bridge.sync_pose(3.5, 2.0, 0.0))
        fake_twin.edit_position.assert_called_with(x=4.0, y=3.0, z=0.1)
        fake_twin.edit_rotation.assert_called_with(yaw=0.0)
        self.assertEqual(bridge.positions_synced, 1)
        self.assertEqual(bridge.rotations_synced, 1)

        # Tiny yaw change (< 1.5 deg) skips redundant rotation API call
        self.assertTrue(bridge.sync_pose(4.0, 2.0, 0.5))
        self.assertEqual(bridge.positions_synced, 2)
        self.assertEqual(bridge.rotations_synced, 1)

        # Large yaw change triggers rotation update
        self.assertTrue(bridge.sync_pose(4.0, 3.0, 90.0))
        self.assertEqual(bridge.rotations_synced, 2)
        fake_twin.edit_rotation.assert_called_with(yaw=90.0)

        # Restore returns rover to exact initial position & quaternion
        self.assertTrue(bridge.restore_initial_pose())
        fake_twin.edit_position.assert_called_with(x=2.0, y=3.0, z=0.1)
        fake_twin.edit_rotation.assert_called_with(quaternion=[0.0, 0.0, 0.0, 1.0])

    def test_bridge_alerts_use_simulation_source_type(self) -> None:
        fake_twin = MagicMock()
        cfg = CyberwaveConfig(
            api_key="dummy",
            environment_id="env-123",
            twin_id="twin-456",
        )
        bridge = CyberwaveBridge(config=cfg, requested_mode="cyberwave")
        bridge._twin = fake_twin
        bridge.connected = True
        bridge.dry_run = False

        alert = SafetyAlert(
            severity="critical",
            code="THERMAL_HAZARD",
            message="High temp 44.5C",
            x=12.5,
            y=8.5,
            timestamp="2026-12-29T00:00:00+00:00",
        )
        bridge.send_alert(alert)
        self.assertEqual(bridge.alerts_sent_live, 1)
        _, kwargs = fake_twin.alerts.create.call_args
        self.assertEqual(kwargs["source_type"], "simulation")
        self.assertEqual(kwargs["alert_type"], "thermal_hazard")
        self.assertEqual(kwargs["severity"], "critical")
        self.assertEqual(kwargs["environment_uuid"], "env-123")
        self.assertEqual(kwargs["metadata"]["data_source"], "simulated")

    def test_bridge_redacts_api_key_in_errors(self) -> None:
        secret = "super-secret-cw-key-999"
        fake_twin = MagicMock()
        fake_twin.edit_position.side_effect = RuntimeError(f"auth error for {secret}")
        cfg = CyberwaveConfig(api_key=secret, environment_id="env-1", twin_id="twin-1")
        bridge = CyberwaveBridge(config=cfg, requested_mode="cyberwave")
        bridge._twin = fake_twin
        bridge.connected = True
        bridge.dry_run = False
        bridge.active_transform = PoseTransform(origin_x=0.0, origin_y=0.0, origin_z=0.0)

        bridge.sync_pose(1.5, 2.0, 0.0)
        self.assertIsNotNone(bridge.last_error)
        self.assertNotIn(secret, bridge.last_error or "")
        self.assertIn("***REDACTED***", bridge.last_error or "")

    def test_bridge_locomotion_bounded_and_uses_sim_tele(self) -> None:
        fake_twin = MagicMock()
        cfg = CyberwaveConfig(api_key="dummy", environment_id="env-1", twin_id="twin-1", mode="simulation")
        bridge = CyberwaveBridge(config=cfg, requested_mode="cyberwave", sync_strategy="locomotion")
        bridge._twin = fake_twin
        bridge.connected = True
        bridge.dry_run = False
        bridge.runtime_mode_used = "playground"

        # Excessive speed/duration are safely clamped
        self.assertTrue(bridge.locomote_move(9.9, duration_s=10.0))
        args, kwargs = fake_twin.locomotion.move_forward.call_args
        self.assertEqual(args[0], 0.5)
        self.assertEqual(kwargs["duration"], 2.0)
        self.assertEqual(kwargs["source_type"], "sim_tele")

        # Turn command uses sim_tele and clamps rate
        self.assertTrue(bridge.locomote_turn(-5.0, duration_s=0.4))
        args, kwargs = fake_twin.locomotion.turn_right.call_args
        self.assertEqual(args[0], 1.0)
        self.assertEqual(kwargs["duration"], 0.4)
        self.assertEqual(kwargs["source_type"], "sim_tele")

        # Explicit stop
        self.assertTrue(bridge.locomote_stop())
        fake_twin.locomotion.stop.assert_called_with(source_type="sim_tele")
        self.assertEqual(bridge.locomotion_commands_sent, 2)

    def test_verify_movement_distinguishes_api_vs_live_telemetry(self) -> None:
        # Case 1: Command succeeds, NO live telemetry -> NOT VERIFIED
        fake_twin_no_sim = MagicMock()
        fake_twin_no_sim._data.position_x = 1.0
        fake_twin_no_sim._data.position_y = 2.0
        fake_twin_no_sim._data.position_z = 0.2
        fake_pose_none = MagicMock()
        fake_pose_none.translation_dict.return_value = None
        fake_twin_no_sim.pose.get.return_value = fake_pose_none

        bridge1 = CyberwaveBridge(
            config=CyberwaveConfig(api_key="dummy", environment_id="env-1", twin_id="twin-1"),
            requested_mode="cyberwave",
        )
        bridge1._twin = fake_twin_no_sim
        bridge1._cw = MagicMock()
        bridge1._cw.mqtt.connected = True
        bridge1.connected = True
        bridge1.runtime_mode_used = "playground"

        res1 = bridge1.verify_movement(speed_mps=0.25, duration_s=0.5, telemetry_timeout_s=0.1)
        self.assertTrue(res1.command_sent)
        self.assertFalse(res1.live_telemetry_received)
        self.assertFalse(res1.visible_movement_verified)
        self.assertIn("UNVERIFIED", res1.summary)

        # Case 2: Live telemetry reports 0.20m displacement -> VERIFIED + reversed
        fake_twin_live = MagicMock()
        fake_twin_live._data.position_x = 1.0
        fake_twin_live._data.position_y = 2.0
        fake_twin_live._data.position_z = 0.2
        before_pose = MagicMock()
        before_pose.translation_dict.return_value = {"x": 1.0, "y": 2.0, "z": 0.2}
        after_pose = MagicMock()
        after_pose.translation_dict.return_value = {"x": 1.2, "y": 2.0, "z": 0.2}
        fake_twin_live.pose.get.side_effect = [before_pose, after_pose]

        bridge2 = CyberwaveBridge(
            config=CyberwaveConfig(api_key="dummy", environment_id="env-1", twin_id="twin-1"),
            requested_mode="cyberwave",
        )
        bridge2._twin = fake_twin_live
        bridge2._cw = MagicMock()
        bridge2._cw.mqtt.connected = True
        bridge2.connected = True
        bridge2.runtime_mode_used = "playground"

        res2 = bridge2.verify_movement(speed_mps=0.25, duration_s=0.5, telemetry_timeout_s=0.1)
        self.assertTrue(res2.command_sent)
        self.assertTrue(res2.live_telemetry_received)
        self.assertTrue(res2.live_pose_changed)
        self.assertTrue(res2.visible_movement_verified)
        self.assertAlmostEqual(res2.live_displacement_m, 0.2, places=3)
        fake_twin_live.locomotion.move_backward.assert_called_once()

    def test_mission_calls_locomote_stop_on_estop(self) -> None:
        fake_twin = MagicMock()
        cfg = CyberwaveConfig(api_key="dummy", environment_id="env-1", twin_id="twin-1")
        bridge = CyberwaveBridge(config=cfg, requested_mode="cyberwave", sync_strategy="locomotion")
        bridge._twin = fake_twin
        bridge.connected = True
        bridge.dry_run = False
        bridge.runtime_mode_used = "playground"

        res = run_mission("obstacle_estop", bridge, verbose=False)
        self.assertTrue(res.estop_triggered)
        self.assertEqual(res.sync_strategy, "locomotion")
        self.assertGreater(res.locomotion_commands_sent, 0)
        fake_twin.locomotion.stop.assert_called()


if __name__ == "__main__":
    unittest.main()

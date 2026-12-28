"""Focused unit tests for CyberGuard Rover."""

from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

PROJECT_DIR = Path(__file__).resolve().parent.parent
if str(PROJECT_DIR) not in sys.path:
    sys.path.insert(0, str(PROJECT_DIR))

from config import CyberwaveConfig, HazardZone, Obstacle, SafetyThresholds
from cyberwave_bridge import CyberwaveBridge
from mission import run_mission
from safety import SafetyMonitor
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


if __name__ == "__main__":
    unittest.main()

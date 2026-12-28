"""CLI entry point for CyberGuard Rover.

Examples:
    python main.py --scenario normal
    python main.py --scenario obstacle_estop
    python main.py --scenario hazard_alert --step-delay 0.08
    python main.py --mode cyberwave --scenario normal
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
        help="Use 'sim' for offline simulation or 'cyberwave' to sync with Cyberwave SDK.",
    )
    parser.add_argument(
        "--step-delay",
        type=float,
        default=0.0,
        help="Optional delay in seconds between steps (useful for live demo recording).",
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=Path(__file__).resolve().parent / "reports",
        help="Directory where JSON, Markdown, and HTML map reports are saved.",
    )
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    cw_config = CyberwaveConfig()
    bridge = CyberwaveBridge(config=cw_config, requested_mode=args.mode)
    bridge.connect()

    try:
        run_mission(
            scenario=args.scenario,
            bridge=bridge,
            step_delay=max(0.0, args.step_delay),
            output_dir=args.output_dir,
            verbose=True,
        )
    finally:
        bridge.disconnect()

    return 0


if __name__ == "__main__":
    raise SystemExit(main())

"""Configuration for CyberGuard Rover (Cyberwave Builders Program).

All warehouse geometry, safety thresholds, inspection zones, and optional
Cyberwave connection settings live in this single beginner-friendly file.
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from typing import List, Tuple


@dataclass(frozen=True)
class InspectionZone:
    name: str
    zone_id: str
    x: float
    y: float
    description: str


@dataclass(frozen=True)
class Obstacle:
    name: str
    x: float
    y: float
    radius: float
    kind: str = "obstacle"  # e.g., "obstacle", "pallet", "person", "spill"


@dataclass(frozen=True)
class HazardZone:
    name: str
    x: float
    y: float
    radius: float
    temperature_c: float
    note: str


@dataclass(frozen=True)
class SafetyThresholds:
    stop_distance_m: float = 0.85
    warning_distance_m: float = 1.60
    max_temp_c: float = 38.0
    min_battery_pct: float = 20.0


@dataclass(frozen=True)
class CyberwaveConfig:
    api_key: str = field(default_factory=lambda: os.getenv("CYBERWAVE_API_KEY", ""))
    workspace_id: str = field(default_factory=lambda: os.getenv("CYBERWAVE_WORKSPACE_ID", ""))
    environment_id: str = field(default_factory=lambda: os.getenv("CYBERWAVE_ENVIRONMENT_ID", ""))
    twin_slug: str = field(default_factory=lambda: os.getenv("CYBERWAVE_TWIN_SLUG", "unitree/go2"))
    twin_id: str = field(default_factory=lambda: os.getenv("CYBERWAVE_TWIN_ID", ""))
    workflow_id: str = field(default_factory=lambda: os.getenv("CYBERWAVE_WORKFLOW_ID", ""))
    mode: str = field(default_factory=lambda: os.getenv("CYBERWAVE_MODE", "simulation"))

    @property
    def has_credentials(self) -> bool:
        return bool(self.api_key.strip())


# Virtual warehouse footprint (meters)
WAREHOUSE_WIDTH_M: float = 16.0
WAREHOUSE_HEIGHT_M: float = 12.0
ROVER_START: Tuple[float, float] = (1.5, 2.0)
ROVER_STEP_M: float = 0.45
ROVER_SPEED_MPS: float = 0.45

DEFAULT_SAFETY = SafetyThresholds()

INSPECTION_ZONES: List[InspectionZone] = [
    InspectionZone(
        zone_id="ZONE-A",
        name="Loading Dock A",
        x=4.5,
        y=2.0,
        description="Check dock door clearance and pallet staging.",
    ),
    InspectionZone(
        zone_id="ZONE-B",
        name="Rack Aisle B",
        x=11.0,
        y=2.5,
        description="Inspect aisle floor clearance and shelf alignment.",
    ),
    InspectionZone(
        zone_id="ZONE-C",
        name="Cold & Hazmat Bay C",
        x=12.5,
        y=8.5,
        description="Monitor ambient temperature and spill risk.",
    ),
    InspectionZone(
        zone_id="ZONE-D",
        name="Charging Bay D",
        x=2.5,
        y=9.0,
        description="Return checkpoint and battery status verification.",
    ),
]


def get_scenario_environment(scenario: str) -> Tuple[List[Obstacle], List[HazardZone]]:
    """Return simulated obstacles and thermal/safety hazards for a scenario."""
    if scenario == "normal":
        obstacles = [
            Obstacle("Rack Support P1", 8.0, 5.8, 0.7, "rack"),
        ]
        hazards = [
            HazardZone("Warm Compressor Corner", 12.5, 8.5, 1.5, 29.5, "Within normal operating range"),
        ]
        return obstacles, hazards

    if scenario == "obstacle_estop":
        obstacles = [
            Obstacle("Dropped Pallet", 7.8, 2.25, 0.65, "pallet"),
            Obstacle("Rack Support P1", 8.0, 5.8, 0.7, "rack"),
        ]
        hazards = [
            HazardZone("Warm Compressor Corner", 12.5, 8.5, 1.5, 31.0, "Slightly elevated but safe"),
        ]
        return obstacles, hazards

    if scenario == "hazard_alert":
        obstacles = [
            Obstacle("Rack Support P1", 8.0, 5.8, 0.7, "rack"),
        ]
        hazards = [
            HazardZone("Overheated Battery Rack", 12.5, 8.5, 2.0, 44.5, "Exceeds safe warehouse threshold"),
        ]
        return obstacles, hazards

    raise ValueError(
        f"Unknown scenario '{scenario}'. Choose from: normal, obstacle_estop, hazard_alert."
    )

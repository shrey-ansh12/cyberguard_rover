"""Configuration for CyberGuard Rover (Cyberwave Builders Program).

All warehouse geometry, safety thresholds, inspection zones, and optional
Cyberwave connection settings live in this single beginner-friendly file.
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Optional, Tuple


def load_dotenv(env_path: Optional[Path] = None, override: bool = False) -> Dict[str, str]:
    """Safely load KEY=VALUE pairs from a local .env file without extra packages.

    Never overwrites existing environment variables unless ``override=True``.
    Returns the dictionary of keys that were parsed from the file (values are
    never printed).
    """
    path = env_path or (Path(__file__).resolve().parent / ".env")
    loaded: Dict[str, str] = {}
    if not path.exists() or not path.is_file():
        return loaded

    for raw_line in path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("export "):
            line = line[len("export ") :].strip()
        if "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip()
        if not key:
            continue
        if len(value) >= 2 and value[0] == value[-1] and value[0] in {'"', "'"}:
            value = value[1:-1]
        loaded[key] = value
        if override or key not in os.environ:
            os.environ[key] = value

    return loaded


def _env_float(name: str, default: float) -> float:
    raw = os.getenv(name, "").strip()
    if not raw:
        return default
    try:
        return float(raw)
    except ValueError:
        return default


def _env_optional_float(name: str) -> Optional[float]:
    raw = os.getenv(name, "").strip()
    if not raw:
        return None
    try:
        return float(raw)
    except ValueError:
        return None


@dataclass(frozen=True)
class PoseTransform:
    """Maps local 2D patrol coordinates to Cyberwave 3D warehouse coordinates.

    By default, positions are mapped *relative* to ``ROVER_START`` so the rover
    can auto-anchor directly to its current position in the 3D warehouse when
    ``CW_ORIGIN_X/Y/Z`` are not explicitly provided.
    """

    origin_x: Optional[float] = None
    origin_y: Optional[float] = None
    origin_z: Optional[float] = None
    scale: float = 1.0
    yaw_offset_deg: float = 0.0

    @property
    def has_explicit_origin(self) -> bool:
        return (
            self.origin_x is not None
            and self.origin_y is not None
            and self.origin_z is not None
        )

    def with_origin(self, x: float, y: float, z: float) -> "PoseTransform":
        return PoseTransform(
            origin_x=x,
            origin_y=y,
            origin_z=z,
            scale=self.scale,
            yaw_offset_deg=self.yaw_offset_deg,
        )

    def map_pose(
        self,
        local_x: float,
        local_y: float,
        heading_deg: float,
        anchor: Tuple[float, float] = (1.5, 2.0),
    ) -> Tuple[float, float, float, float]:
        """Return (world_x, world_y, world_z, world_yaw_deg)."""
        ox = self.origin_x if self.origin_x is not None else 0.0
        oy = self.origin_y if self.origin_y is not None else 0.0
        oz = self.origin_z if self.origin_z is not None else 0.0
        dx = (local_x - anchor[0]) * self.scale
        dy = (local_y - anchor[1]) * self.scale
        yaw = (heading_deg + self.yaw_offset_deg) % 360.0
        if yaw > 180.0:
            yaw -= 360.0
        return round(ox + dx, 3), round(oy + dy, 3), round(oz, 3), round(yaw, 2)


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
    twin_slug: str = field(default_factory=lambda: os.getenv("CYBERWAVE_TWIN_SLUG", ""))
    twin_id: str = field(default_factory=lambda: os.getenv("CYBERWAVE_TWIN_ID", ""))
    workflow_id: str = field(default_factory=lambda: os.getenv("CYBERWAVE_WORKFLOW_ID", ""))
    mode: str = field(default_factory=lambda: os.getenv("CYBERWAVE_MODE", "simulation"))
    pose_transform: PoseTransform = field(
        default_factory=lambda: PoseTransform(
            origin_x=_env_optional_float("CW_ORIGIN_X"),
            origin_y=_env_optional_float("CW_ORIGIN_Y"),
            origin_z=_env_optional_float("CW_ORIGIN_Z"),
            scale=_env_float("CW_SCALE", 1.0),
            yaw_offset_deg=_env_float("CW_YAW_OFFSET_DEG", 0.0),
        )
    )

    @property
    def has_credentials(self) -> bool:
        return bool(self.api_key.strip())

    @property
    def has_existing_twin_ids(self) -> bool:
        return bool(self.environment_id.strip() and self.twin_id.strip())

    @classmethod
    def from_env(cls, env_path: Optional[Path] = None) -> "CyberwaveConfig":
        load_dotenv(env_path=env_path, override=False)
        return cls()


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

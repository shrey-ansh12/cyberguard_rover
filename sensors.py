"""Sensor data model and truthful local simulation provider.

Cyberwave's live sensor streams (camera frames, LiDAR point clouds, pose) are
provided by paired robots/edge devices or supported simulator setups. Because
this workspace does not have a live hardware sensor stream attached, this
module provides a deterministic, geometry-based simulated sensor suite and
always labels readings with ``source='simulated'``.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import List

from config import HazardZone, Obstacle


@dataclass(frozen=True)
class SensorReading:
    timestamp: str
    source: str
    x: float
    y: float
    heading_deg: float
    front_distance_m: float
    left_distance_m: float
    right_distance_m: float
    nearest_obstacle: str | None
    temperature_c: float
    battery_pct: float
    hazard_note: str | None = None


class SimulatedSensorSuite:
    """Computes synthetic distance, temperature, and battery telemetry."""

    def __init__(
        self,
        obstacles: List[Obstacle],
        hazards: List[HazardZone],
        max_range_m: float = 5.0,
        ambient_temp_c: float = 23.0,
        initial_battery_pct: float = 96.0,
    ) -> None:
        self.obstacles = obstacles
        self.hazards = hazards
        self.max_range_m = max_range_m
        self.ambient_temp_c = ambient_temp_c
        self.battery_pct = initial_battery_pct

    def _ray_distance(
        self, x: float, y: float, angle_rad: float
    ) -> tuple[float, str | None]:
        """Cast a simple 2D ray against circular obstacles."""
        dx = math.cos(angle_rad)
        dy = math.sin(angle_rad)
        closest_dist = self.max_range_m
        closest_name: str | None = None

        for obs in self.obstacles:
            ox = obs.x - x
            oy = obs.y - y
            # Projection along the ray direction
            proj = ox * dx + oy * dy
            if proj < 0:
                continue
            # Perpendicular distance from ray to obstacle center
            perp_sq = (ox * ox + oy * oy) - (proj * proj)
            effective_r = obs.radius + 0.15  # small rover body margin
            if perp_sq <= effective_r * effective_r:
                hit_dist = max(0.0, proj - math.sqrt(max(0.0, effective_r * effective_r - perp_sq)))
                if hit_dist < closest_dist:
                    closest_dist = hit_dist
                    closest_name = obs.name

        return round(closest_dist, 2), closest_name

    def read(
        self,
        x: float,
        y: float,
        heading_rad: float,
        drain_battery: bool = True,
    ) -> SensorReading:
        front_dist, front_name = self._ray_distance(x, y, heading_rad)
        left_dist, _ = self._ray_distance(x, y, heading_rad + math.radians(45))
        right_dist, _ = self._ray_distance(x, y, heading_rad - math.radians(45))

        temperature = self.ambient_temp_c
        hazard_note: str | None = None
        for hz in self.hazards:
            dist = math.hypot(hz.x - x, hz.y - y)
            if dist <= hz.radius:
                if hz.temperature_c > temperature:
                    temperature = hz.temperature_c
                    hazard_note = f"{hz.name}: {hz.note}"

        if drain_battery:
            self.battery_pct = max(5.0, self.battery_pct - 0.35)

        return SensorReading(
            timestamp=datetime.now(timezone.utc).isoformat(timespec="seconds"),
            source="simulated",
            x=round(x, 2),
            y=round(y, 2),
            heading_deg=round(math.degrees(heading_rad), 1),
            front_distance_m=front_dist,
            left_distance_m=left_dist,
            right_distance_m=right_dist,
            nearest_obstacle=front_name if front_dist < self.max_range_m else None,
            temperature_c=round(temperature, 1),
            battery_pct=round(self.battery_pct, 1),
            hazard_note=hazard_note,
        )

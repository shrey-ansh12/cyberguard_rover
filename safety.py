"""Safety evaluation and latched emergency-stop (E-Stop) logic."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import List

from config import SafetyThresholds
from sensors import SensorReading


@dataclass(frozen=True)
class SafetyAlert:
    severity: str  # "info", "warning", "critical"
    code: str
    message: str
    x: float
    y: float
    timestamp: str


@dataclass
class SafetyStatus:
    state: str  # "CLEAR", "CAUTION", "EMERGENCY_STOP"
    should_stop: bool
    alerts: List[SafetyAlert] = field(default_factory=list)


class SafetyMonitor:
    """Checks sensor telemetry against configured thresholds and latches E-Stop."""

    def __init__(self, thresholds: SafetyThresholds) -> None:
        self.thresholds = thresholds
        self.estop_active: bool = False
        self.estop_reason: str | None = None

    def evaluate(self, reading: SensorReading) -> SafetyStatus:
        alerts: List[SafetyAlert] = []
        state = "CLEAR"

        if self.estop_active:
            alerts.append(
                SafetyAlert(
                    severity="critical",
                    code="ESTOP_LATCHED",
                    message=self.estop_reason or "Emergency stop is active.",
                    x=reading.x,
                    y=reading.y,
                    timestamp=reading.timestamp,
                )
            )
            return SafetyStatus(state="EMERGENCY_STOP", should_stop=True, alerts=alerts)

        # 1. Obstacle proximity check (highest priority)
        if reading.front_distance_m <= self.thresholds.stop_distance_m:
            target = reading.nearest_obstacle or "unknown obstacle"
            reason = (
                f"Emergency stop triggered: {target} at "
                f"{reading.front_distance_m:.2f}m (limit {self.thresholds.stop_distance_m:.2f}m)."
            )
            self.estop_active = True
            self.estop_reason = reason
            alerts.append(
                SafetyAlert(
                    severity="critical",
                    code="OBSTACLE_ESTOP",
                    message=reason,
                    x=reading.x,
                    y=reading.y,
                    timestamp=reading.timestamp,
                )
            )
            return SafetyStatus(state="EMERGENCY_STOP", should_stop=True, alerts=alerts)

        if reading.front_distance_m <= self.thresholds.warning_distance_m:
            target = reading.nearest_obstacle or "object"
            state = "CAUTION"
            alerts.append(
                SafetyAlert(
                    severity="warning",
                    code="OBSTACLE_CAUTION",
                    message=(
                        f"Slowing down: {target} detected ahead at "
                        f"{reading.front_distance_m:.2f}m."
                    ),
                    x=reading.x,
                    y=reading.y,
                    timestamp=reading.timestamp,
                )
            )

        # 2. Thermal hazard check
        if reading.temperature_c >= self.thresholds.max_temp_c:
            state = "CAUTION"
            detail = f" ({reading.hazard_note})" if reading.hazard_note else ""
            alerts.append(
                SafetyAlert(
                    severity="critical",
                    code="THERMAL_HAZARD",
                    message=(
                        f"High temperature hazard: {reading.temperature_c:.1f}C "
                        f"(limit {self.thresholds.max_temp_c:.1f}C){detail}."
                    ),
                    x=reading.x,
                    y=reading.y,
                    timestamp=reading.timestamp,
                )
            )

        # 3. Battery check
        if reading.battery_pct <= self.thresholds.min_battery_pct:
            if state == "CLEAR":
                state = "CAUTION"
            alerts.append(
                SafetyAlert(
                    severity="warning",
                    code="LOW_BATTERY",
                    message=(
                        f"Low battery: {reading.battery_pct:.1f}% "
                        f"(return threshold {self.thresholds.min_battery_pct:.1f}%)."
                    ),
                    x=reading.x,
                    y=reading.y,
                    timestamp=reading.timestamp,
                )
            )

        return SafetyStatus(state=state, should_stop=False, alerts=alerts)

    def reset_estop(self) -> None:
        """Manually clear a latched emergency stop after operator inspection."""
        self.estop_active = False
        self.estop_reason = None

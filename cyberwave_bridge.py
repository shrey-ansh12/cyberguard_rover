"""Optional, honest bridge to the official Cyberwave Python SDK (`cyberwave`).

Only officially documented Cyberwave SDK calls are used here:
- ``from cyberwave import Cyberwave``
- ``cw.affect("simulation")`` / ``cw.affect("live")``
- ``cw.twin(slug, twin_id=..., environment_id=...)``
- ``twin.edit_position(x=..., y=..., z=...)``
- ``twin.move_forward(speed)``
- ``twin.alerts.create(name=..., severity=..., description=...)``
- ``cw.workflows.trigger(workflow_id, inputs={...})``

When ``mode="sim"``, when ``cyberwave`` is not installed, or when
``CYBERWAVE_API_KEY`` is missing, this bridge automatically operates in
``dry_run`` (offline simulation) mode and clearly records what would be sent.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, List

from config import CyberwaveConfig
from safety import SafetyAlert


@dataclass
class BridgeEvent:
    action: str
    sent_live: bool
    detail: str


@dataclass
class CyberwaveBridge:
    config: CyberwaveConfig
    requested_mode: str = "sim"  # "sim" or "cyberwave"
    connected: bool = False
    dry_run: bool = True
    status_message: str = ""
    events: List[BridgeEvent] = field(default_factory=list)
    _cw: Any = None
    _twin: Any = None

    def connect(self) -> bool:
        """Attempt to connect to Cyberwave only if explicitly requested."""
        if self.requested_mode != "cyberwave":
            self.connected = False
            self.dry_run = True
            self.status_message = (
                "Offline simulation mode active (no live Cyberwave API calls)."
            )
            return False

        if not self.config.has_credentials:
            self.connected = False
            self.dry_run = True
            self.status_message = (
                "CYBERWAVE_API_KEY is not set; falling back to offline simulation mode."
            )
            return False

        try:
            from cyberwave import Cyberwave  # type: ignore[import-not-found]
        except ImportError:
            self.connected = False
            self.dry_run = True
            self.status_message = (
                "Package 'cyberwave' is not installed (run: pip install cyberwave). "
                "Falling back to offline simulation mode."
            )
            return False

        try:
            self._cw = Cyberwave()
            target_mode = self.config.mode if self.config.mode in {"simulation", "live"} else "simulation"
            self._cw.affect(target_mode)

            twin_kwargs: dict[str, Any] = {}
            if self.config.twin_id:
                twin_kwargs["twin_id"] = self.config.twin_id
            if self.config.environment_id:
                twin_kwargs["environment_id"] = self.config.environment_id

            self._twin = self._cw.twin(self.config.twin_slug, **twin_kwargs)
            self.connected = True
            self.dry_run = False
            self.status_message = (
                f"Connected to Cyberwave ({target_mode}) for twin '{self.config.twin_slug}'."
            )
            return True
        except Exception as exc:
            self.connected = False
            self.dry_run = True
            self.status_message = (
                f"Could not connect to Cyberwave ({type(exc).__name__}: {exc}). "
                "Falling back to offline simulation mode."
            )
            return False

    def trigger_inspection_workflow(self, inputs: dict[str, Any]) -> None:
        """Trigger the configured Cyberwave workflow when connected."""
        if not self.config.workflow_id:
            self.events.append(
                BridgeEvent(
                    action="workflow_trigger",
                    sent_live=False,
                    detail="Skipped: CYBERWAVE_WORKFLOW_ID is not configured.",
                )
            )
            return

        if not self.connected or self._cw is None:
            self.events.append(
                BridgeEvent(
                    action="workflow_trigger",
                    sent_live=False,
                    detail=(
                        f"[dry-run] Would trigger workflow '{self.config.workflow_id}' "
                        f"with inputs={inputs}."
                    ),
                )
            )
            return

        try:
            run = self._cw.workflows.trigger(self.config.workflow_id, inputs=inputs)
            status = getattr(run, "status", "triggered")
            self.events.append(
                BridgeEvent(
                    action="workflow_trigger",
                    sent_live=True,
                    detail=f"Triggered workflow '{self.config.workflow_id}' (status={status}).",
                )
            )
        except Exception as exc:
            self.events.append(
                BridgeEvent(
                    action="workflow_trigger",
                    sent_live=False,
                    detail=f"Workflow trigger failed ({type(exc).__name__}: {exc}).",
                )
            )

    def sync_position(self, x: float, y: float, z: float = 0.0) -> None:
        """Sync simulated rover position to the Cyberwave digital twin."""
        if not self.connected or self._twin is None:
            return

        try:
            self._twin.edit_position(x=round(x, 2), y=round(y, 2), z=round(z, 2))
            self.events.append(
                BridgeEvent(
                    action="edit_position",
                    sent_live=True,
                    detail=f"Updated twin position to ({x:.2f}, {y:.2f}, {z:.2f}).",
                )
            )
        except Exception as exc:
            self.events.append(
                BridgeEvent(
                    action="edit_position",
                    sent_live=False,
                    detail=f"edit_position failed ({type(exc).__name__}: {exc}).",
                )
            )

    def send_alert(self, alert: SafetyAlert) -> None:
        """Create a Cyberwave twin alert when connected, otherwise log dry-run."""
        if not self.connected or self._twin is None:
            self.events.append(
                BridgeEvent(
                    action="alerts.create",
                    sent_live=False,
                    detail=f"[dry-run] {alert.severity.upper()} {alert.code}: {alert.message}",
                )
            )
            return

        try:
            self._twin.alerts.create(
                name=alert.code,
                severity=alert.severity,
                description=alert.message,
            )
            self.events.append(
                BridgeEvent(
                    action="alerts.create",
                    sent_live=True,
                    detail=f"Sent alert '{alert.code}' ({alert.severity}) to Cyberwave.",
                )
            )
        except Exception as exc:
            self.events.append(
                BridgeEvent(
                    action="alerts.create",
                    sent_live=False,
                    detail=f"alerts.create failed ({type(exc).__name__}: {exc}).",
                )
            )

    def disconnect(self) -> None:
        """Cleanly close the Cyberwave client connection if active."""
        if self._cw is not None:
            try:
                self._cw.disconnect()
            except Exception:
                pass
        self.connected = False

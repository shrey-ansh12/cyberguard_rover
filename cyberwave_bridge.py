"""Honest, safe bridge to the verified Cyberwave Python SDK (`cyberwave==0.7.8`).

Verified SDK calls used here (inspected directly from installed package):
- ``from cyberwave import Cyberwave``
- ``cw.affect(mode, environment_id=...)``
- ``cw.twin(asset_key=..., environment_id=..., twin_id=...)``
- ``twin.refresh()``
- ``twin.edit_position(x=..., y=..., z=...)``
- ``twin.edit_rotation(yaw=..., quaternion=...)``
- ``twin.alerts.create(name=..., description=..., alert_type=..., severity=..., source_type="simulation", ...)``
- ``cw.workflows.trigger(workflow_id, inputs={...})``

Safety guarantees:
- NEVER creates, deletes, or replaces an existing Cyberwave twin.
- Refuses live attachment unless BOTH ``CYBERWAVE_ENVIRONMENT_ID`` and
  ``CYBERWAVE_TWIN_ID`` are configured.
- Explicitly tags Cyberwave alerts with ``source_type="simulation"`` and
  ``metadata={"data_source": "simulated", ...}``.
- Automatically falls back to offline dry-run mode when credentials, IDs, or
  the SDK are unavailable—never faking a live connection or sensor stream.
"""

from __future__ import annotations

import math
import time
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Tuple

from config import CyberwaveConfig, PoseTransform, ROVER_START
from safety import SafetyAlert


@dataclass
class BridgeEvent:
    action: str
    sent_live: bool
    detail: str


@dataclass
class PreflightResult:
    sdk_installed: bool
    sdk_version: str
    has_api_key: bool
    has_environment_id: bool
    has_twin_id: bool
    has_workflow_id: bool
    connected: bool
    twin_name: Optional[str] = None
    twin_uuid: Optional[str] = None
    initial_position: Optional[Dict[str, float]] = None
    initial_quaternion: Optional[List[float]] = None
    supports_edit_position: bool = False
    supports_edit_rotation: bool = False
    supports_alerts: bool = False
    supports_locomotion: bool = False
    locomotion_mode: Optional[str] = None
    has_running_simulation: bool = False
    running_simulation_backend: Optional[str] = None
    supported_simulation_backends: List[str] = field(default_factory=list)
    attached_controller_policy_uuid: Optional[str] = None
    attached_controller_policy_name: Optional[str] = None
    discovered_workflow_name: Optional[str] = None
    discovered_workflow_uuid: Optional[str] = None
    discovered_workflow_status: Optional[str] = None
    message: str = ""


@dataclass
class MovementVerificationResult:
    """Honest verification distinguishing API success, DB pose, and live telemetry."""

    connected: bool
    policy_ready: bool = False
    policy_was_just_attached: bool = False
    command_sent: bool = False
    mqtt_connected: bool = False
    runtime_mode: str = "offline"
    simulation_running: bool = False
    simulation_backend: Optional[str] = None
    stored_pose_before: Optional[Dict[str, float]] = None
    stored_pose_after: Optional[Dict[str, float]] = None
    stored_displacement_m: float = 0.0
    stored_pose_changed: bool = False
    live_telemetry_received: bool = False
    live_pose_before: Optional[Dict[str, float]] = None
    live_pose_after: Optional[Dict[str, float]] = None
    live_displacement_m: float = 0.0
    live_pose_changed: bool = False
    visible_movement_verified: bool = False
    restored_to_start: bool = False
    summary: str = ""


def _extract_position(twin: Any) -> Optional[Dict[str, float]]:
    """Read cached position_x/y/z from a twin object without mutating it."""
    data = getattr(twin, "_data", None)
    if data is None:
        return None
    if hasattr(data, "position_x") and hasattr(data, "position_y") and hasattr(data, "position_z"):
        px = getattr(data, "position_x")
        py = getattr(data, "position_y")
        pz = getattr(data, "position_z")
        if px is not None and py is not None and pz is not None:
            return {"x": float(px), "y": float(py), "z": float(pz)}
    if isinstance(data, dict) and all(k in data for k in ("position_x", "position_y", "position_z")):
        return {
            "x": float(data["position_x"] or 0.0),
            "y": float(data["position_y"] or 0.0),
            "z": float(data["position_z"] or 0.0),
        }
    return None


def _extract_quaternion(twin: Any) -> Optional[List[float]]:
    """Read cached rotation_x/y/z/w quaternion from a twin object."""
    data = getattr(twin, "_data", None)
    if data is None:
        return None
    keys = ("rotation_x", "rotation_y", "rotation_z", "rotation_w")
    if all(hasattr(data, k) for k in keys):
        vals = [getattr(data, k) for k in keys]
        if all(v is not None for v in vals):
            return [float(v) for v in vals]
    if isinstance(data, dict) and all(k in data for k in keys):
        vals = [data[k] for k in keys]
        if all(v is not None for v in vals):
            return [float(v) for v in vals]
    return None


def _redact(text: str, secret: str) -> str:
    if secret and secret in text:
        return text.replace(secret, "***REDACTED***")
    return text


def _pose_distance_m(
    a: Optional[Dict[str, float]], b: Optional[Dict[str, float]]
) -> float:
    if not a or not b:
        return 0.0
    return round(
        math.sqrt(
            (b["x"] - a["x"]) ** 2
            + (b["y"] - a["y"]) ** 2
            + (b.get("z", 0.0) - a.get("z", 0.0)) ** 2
        ),
        4,
    )


def _extract_live_pose(pose_view: Any) -> Optional[Dict[str, float]]:
    """Extract {x, y, z} dict from a Cyberwave PoseView if real data arrived."""
    if pose_view is None:
        return None
    trans = None
    if hasattr(pose_view, "translation_dict"):
        try:
            trans = pose_view.translation_dict()
        except Exception:
            trans = None
    if isinstance(trans, dict) and all(k in trans for k in ("x", "y", "z")):
        vals = [trans["x"], trans["y"], trans["z"]]
        if all(v is not None for v in vals):
            return {"x": float(vals[0]), "y": float(vals[1]), "z": float(vals[2])}
    return None


def _discover_named_workflow(cw: Any, target_name: str = "Warehouse Rover Safety Inspection") -> Tuple[Optional[str], Optional[str], Optional[str]]:
    """Read-only lookup of an existing workflow by exact name (never creates/guesses)."""
    try:
        workflows = cw.workflows.list()
    except Exception:
        return None, None, None
    for wf in workflows:
        if getattr(wf, "name", None) == target_name:
            return (
                str(getattr(wf, "uuid", "") or "") or None,
                str(getattr(wf, "name", "") or "") or None,
                str(getattr(wf, "status", "") or "") or None,
            )
    return None, None, None


@dataclass
class CyberwaveBridge:
    config: CyberwaveConfig
    requested_mode: str = "sim"  # "sim" or "cyberwave"
    sync_strategy: str = "locomotion"  # "locomotion" (MQTT) or "rest_edit" (scene editor)
    allow_cloud_sim: bool = False  # NEVER auto-start billable cloud MuJoCo unless True
    connected: bool = False
    dry_run: bool = True
    runtime_mode_used: str = "offline"
    simulation_running: bool = False
    simulation_backend: Optional[str] = None
    status_message: str = ""
    events: List[BridgeEvent] = field(default_factory=list)
    positions_synced: int = 0
    rotations_synced: int = 0
    locomotion_commands_sent: int = 0
    alerts_sent_live: int = 0
    workflow_triggered_live: bool = False
    initial_position: Optional[Dict[str, float]] = None
    initial_quaternion: Optional[List[float]] = None
    active_transform: Optional[PoseTransform] = None
    last_error: Optional[str] = None
    _cw: Any = None
    _twin: Any = None
    _last_yaw: Optional[float] = None
    _locomotion_used: bool = False
    _started_sim: Any = None
    cloud_sim_duration_s: float = 180.0  # Safe 3-min cap if user explicitly passes --allow-cloud-sim

    def _fail_offline(self, reason: str) -> bool:
        self.connected = False
        self.dry_run = True
        safe_reason = _redact(reason, self.config.api_key)
        self.last_error = safe_reason
        self.status_message = f"{safe_reason} Falling back to offline simulation mode."
        return False

    def connect(self) -> bool:
        """Attach to an existing Cyberwave twin only when explicitly requested."""
        self.active_transform = self.config.pose_transform

        if self.requested_mode != "cyberwave":
            self.connected = False
            self.dry_run = True
            self.status_message = (
                "Offline simulation mode active (no live Cyberwave API calls)."
            )
            return False

        if not self.config.has_credentials:
            return self._fail_offline("CYBERWAVE_API_KEY is not set;")

        if not self.config.has_existing_twin_ids:
            return self._fail_offline(
                "Both CYBERWAVE_ENVIRONMENT_ID and CYBERWAVE_TWIN_ID are required "
                "to attach safely to your existing rover without creating a new twin;"
            )

        try:
            from cyberwave import Cyberwave  # type: ignore[import-not-found]
        except ImportError:
            return self._fail_offline(
                "Package 'cyberwave' is not installed (run: pip install cyberwave)."
            )

        try:
            requested_cfg_mode = (self.config.mode or "playground").strip().lower()
            cw_kwargs: Dict[str, Any] = {
                "api_key": self.config.api_key,
                "mode": "simulation" if requested_cfg_mode != "live" else "live",
                "environment_id": self.config.environment_id,
            }
            if self.config.workspace_id:
                cw_kwargs["workspace_id"] = self.config.workspace_id

            self._cw = Cyberwave(**cw_kwargs)

            twin_kwargs: Dict[str, Any] = {
                "twin_id": self.config.twin_id,
                "environment_id": self.config.environment_id,
            }
            asset_key = self.config.twin_slug.strip() or None
            self._twin = self._cw.twin(asset_key=asset_key, **twin_kwargs)

            # Check whether a simulation is ALREADY running before calling affect().
            # Calling affect("simulation") in cyberwave==0.7.8 auto-starts a billable
            # cloud MuJoCo instance, so we default to non-billable "playground" unless
            # a sim is already running or allow_cloud_sim=True is explicitly set.
            sim = None
            try:
                from cyberwave.managers.simulations import running_simulation

                sim = running_simulation(self._twin)
            except Exception:
                sim = None

            if sim is not None and str(getattr(sim, "status", "")).lower() == "running":
                self.simulation_running = True
                self.simulation_backend = str(getattr(sim, "backend", None) or "mujoco")
                target_mode = self.simulation_backend
                self._cw.affect(target_mode, environment_id=self.config.environment_id)
            else:
                self.simulation_running = False
                self.simulation_backend = None
                if requested_cfg_mode == "live":
                    target_mode = "live"
                    self._cw.affect(target_mode, environment_id=self.config.environment_id)
                elif self.allow_cloud_sim and requested_cfg_mode in {"simulation", "mujoco", "sim"}:
                    target_mode = "simulation"
                    # Bounded short cloud MuJoCo run; stopped cleanly on disconnect().
                    self._cw.affect(
                        target_mode,
                        environment_id=self.config.environment_id,
                        duration=self.cloud_sim_duration_s,
                    )
                    try:
                        from cyberwave.managers.simulations import running_simulation

                        started = running_simulation(self._twin)
                        if started is not None and str(getattr(started, "status", "")).lower() == "running":
                            self._started_sim = started
                            self.simulation_running = True
                            self.simulation_backend = str(getattr(started, "backend", None) or "mujoco")
                    except Exception:
                        pass
                else:
                    target_mode = "playground"
                    self._cw.affect(target_mode, environment_id=self.config.environment_id)

            self.runtime_mode_used = target_mode

            # Read starting pose (read-only) so we can auto-anchor and optionally restore.
            try:
                if hasattr(self._twin, "refresh"):
                    self._twin.refresh()
            except Exception:
                pass

            self.initial_position = _extract_position(self._twin)
            self.initial_quaternion = _extract_quaternion(self._twin)

            if not self.config.pose_transform.has_explicit_origin and self.initial_position:
                self.active_transform = self.config.pose_transform.with_origin(
                    self.initial_position["x"],
                    self.initial_position["y"],
                    self.initial_position["z"],
                )
            elif not self.config.pose_transform.has_explicit_origin:
                self.active_transform = self.config.pose_transform.with_origin(0.0, 0.0, 0.0)

            self.connected = True
            self.dry_run = False
            self.last_error = None
            twin_name = getattr(self._twin, "name", None) or self.config.twin_id
            sim_note = (
                f"sim=running({self.simulation_backend})"
                if self.simulation_running
                else "sim=none (no cloud MuJoCo started)"
            )
            self.status_message = (
                f"Connected to Cyberwave ({target_mode}, strategy={self.sync_strategy}, {sim_note}) "
                f"-> existing twin '{twin_name}'. Sensor readings remain SIMULATED."
            )
            return True
        except Exception as exc:
            self._cw = None
            self._twin = None
            return self._fail_offline(
                f"Could not connect to Cyberwave ({type(exc).__name__}: {exc})."
            )

    def preflight(self) -> PreflightResult:
        """Read-only environment, SDK, and twin capability check (never moves the twin)."""
        sdk_installed = False
        sdk_version = "not installed"
        try:
            import cyberwave  # type: ignore[import-not-found]

            sdk_installed = True
            sdk_version = str(getattr(cyberwave, "__version__", "unknown"))
        except ImportError:
            pass

        result = PreflightResult(
            sdk_installed=sdk_installed,
            sdk_version=sdk_version,
            has_api_key=self.config.has_credentials,
            has_environment_id=bool(self.config.environment_id.strip()),
            has_twin_id=bool(self.config.twin_id.strip()),
            has_workflow_id=bool(self.config.workflow_id.strip()),
            connected=False,
        )

        if not sdk_installed:
            result.message = "Install the SDK first: pip install cyberwave"
            return result
        if not result.has_api_key:
            result.message = "CYBERWAVE_API_KEY is missing. Add it to your local .env file."
            return result
        if not result.has_environment_id or not result.has_twin_id:
            result.message = (
                "Set both CYBERWAVE_ENVIRONMENT_ID and CYBERWAVE_TWIN_ID in .env "
                "so CyberGuard attaches to your existing RB-Watcher twin."
            )
            return result

        # Purely read-only preflight: NEVER calls affect(), so it NEVER auto-starts
        # a billable cloud MuJoCo simulation.
        try:
            from cyberwave import Cyberwave  # type: ignore[import-not-found]

            cw_kwargs: Dict[str, Any] = {
                "api_key": self.config.api_key,
                "mode": "simulation",
                "environment_id": self.config.environment_id,
            }
            if self.config.workspace_id:
                cw_kwargs["workspace_id"] = self.config.workspace_id

            cw = Cyberwave(**cw_kwargs)
            try:
                env = cw.environments.get(self.config.environment_id)
                env_dict = env.to_dict() if hasattr(env, "to_dict") else {}
                result.has_running_simulation = bool(env_dict.get("has_running_simulation", False))

                twin = cw.twin(
                    asset_key=self.config.twin_slug.strip() or None,
                    twin_id=self.config.twin_id,
                    environment_id=self.config.environment_id,
                )
                self._twin = twin
                self.initial_position = _extract_position(twin)
                self.initial_quaternion = _extract_quaternion(twin)

                try:
                    from cyberwave.managers.simulations import running_simulation

                    sim = running_simulation(twin)
                    if sim is not None and str(getattr(sim, "status", "")).lower() == "running":
                        result.has_running_simulation = True
                        result.running_simulation_backend = str(getattr(sim, "backend", None) or "unknown")
                except Exception:
                    pass

                result.connected = True
                result.twin_name = getattr(twin, "name", None)
                result.twin_uuid = getattr(twin, "uuid", None)
                result.initial_position = self.initial_position
                result.initial_quaternion = self.initial_quaternion
                result.supports_edit_position = callable(getattr(twin, "edit_position", None))
                result.supports_edit_rotation = callable(getattr(twin, "edit_rotation", None))
                result.supports_alerts = hasattr(twin, "alerts")
                result.supports_locomotion = callable(getattr(twin, "move_forward", None))

                caps = getattr(twin, "capabilities", None) or {}
                if isinstance(caps, dict):
                    result.locomotion_mode = caps.get("locomotion_mode")

                raw_data = getattr(twin, "_data", None)
                raw_dict = raw_data.to_dict() if hasattr(raw_data, "to_dict") else {}
                if isinstance(raw_dict, dict):
                    backends = raw_dict.get("supported_simulation_backends") or []
                    if isinstance(backends, list):
                        result.supported_simulation_backends = [str(b) for b in backends]
                    ctrl_uuid = raw_dict.get("controller_policy_uuid")
                    if ctrl_uuid:
                        result.attached_controller_policy_uuid = str(ctrl_uuid)

                if result.attached_controller_policy_uuid:
                    try:
                        for pol in twin.policy.list():
                            if str(getattr(pol, "uuid", "")) == result.attached_controller_policy_uuid:
                                result.attached_controller_policy_name = str(
                                    getattr(pol, "name", "") or ""
                                ) or None
                                break
                    except Exception:
                        pass

                wf_uuid, wf_name, wf_status = _discover_named_workflow(cw)
                result.discovered_workflow_uuid = wf_uuid
                result.discovered_workflow_name = wf_name
                result.discovered_workflow_status = wf_status

                sim_txt = (
                    f"running ({result.running_simulation_backend})"
                    if result.has_running_simulation
                    else "none running (no cloud MuJoCo started)"
                )
                result.message = (
                    f"Read-only check OK -> existing twin '{result.twin_name or result.twin_uuid}'. "
                    f"Simulation: {sim_txt}."
                )
            finally:
                try:
                    cw.disconnect()
                except Exception:
                    pass
                self._twin = None
        except Exception as exc:
            result.connected = False
            result.message = _redact(
                f"Read-only check failed ({type(exc).__name__}: {exc}).",
                self.config.api_key,
            )
        return result

    def map_local_pose(
        self, local_x: float, local_y: float, heading_deg: float
    ) -> Tuple[float, float, float, float]:
        """Map local 2D patrol coordinates to Cyberwave 3D coordinates."""
        transform = self.active_transform or self.config.pose_transform
        return transform.map_pose(local_x, local_y, heading_deg, anchor=ROVER_START)

    def sync_pose(
        self,
        local_x: float,
        local_y: float,
        heading_deg: float,
        *,
        force_rotation: bool = False,
    ) -> bool:
        """Sync 3D position and yaw rotation to the existing Cyberwave twin."""
        wx, wy, wz, wyaw = self.map_local_pose(local_x, local_y, heading_deg)
        if not self.connected or self._twin is None:
            return False

        ok = True
        try:
            self._twin.edit_position(x=wx, y=wy, z=wz)
            self.positions_synced += 1
            self.events.append(
                BridgeEvent(
                    action="edit_position",
                    sent_live=True,
                    detail=f"Updated twin position to ({wx:.2f}, {wy:.2f}, {wz:.2f}).",
                )
            )
        except Exception as exc:
            ok = False
            msg = _redact(f"{type(exc).__name__}: {exc}", self.config.api_key)
            self.last_error = msg
            self.events.append(
                BridgeEvent(
                    action="edit_position",
                    sent_live=False,
                    detail=f"edit_position failed ({msg}).",
                )
            )

        # Only send yaw update when heading changes meaningfully (reduces API churn).
        should_rotate = (
            force_rotation
            or self._last_yaw is None
            or abs((wyaw - self._last_yaw + 180.0) % 360.0 - 180.0) >= 1.5
        )
        if should_rotate:
            try:
                self._twin.edit_rotation(yaw=wyaw)
                self._last_yaw = wyaw
                self.rotations_synced += 1
                self.events.append(
                    BridgeEvent(
                        action="edit_rotation",
                        sent_live=True,
                        detail=f"Updated twin yaw to {wyaw:.1f} deg.",
                    )
                )
            except Exception as exc:
                ok = False
                msg = _redact(f"{type(exc).__name__}: {exc}", self.config.api_key)
                self.last_error = msg
                self.events.append(
                    BridgeEvent(
                        action="edit_rotation",
                        sent_live=False,
                        detail=f"edit_rotation failed ({msg}).",
                    )
                )

        return ok

    def sync_position(self, x: float, y: float, z: float = 0.0) -> None:
        """Backwards-compatible position-only sync (raw Cyberwave coords)."""
        if not self.connected or self._twin is None:
            return
        try:
            self._twin.edit_position(x=round(x, 3), y=round(y, 3), z=round(z, 3))
            self.positions_synced += 1
            self.events.append(
                BridgeEvent(
                    action="edit_position",
                    sent_live=True,
                    detail=f"Updated twin position to ({x:.2f}, {y:.2f}, {z:.2f}).",
                )
            )
        except Exception as exc:
            msg = _redact(f"{type(exc).__name__}: {exc}", self.config.api_key)
            self.last_error = msg
            self.events.append(
                BridgeEvent(
                    action="edit_position",
                    sent_live=False,
                    detail=f"edit_position failed ({msg}).",
                )
            )

    def restore_initial_pose(self) -> bool:
        """Safely restore the twin's captured starting position and quaternion."""
        if not self.connected or self._twin is None or self.initial_position is None:
            return False

        ok = True
        try:
            self._twin.edit_position(
                x=self.initial_position["x"],
                y=self.initial_position["y"],
                z=self.initial_position["z"],
            )
            self.events.append(
                BridgeEvent(
                    action="restore_position",
                    sent_live=True,
                    detail=(
                        f"Restored twin to start position "
                        f"({self.initial_position['x']:.2f}, "
                        f"{self.initial_position['y']:.2f}, "
                        f"{self.initial_position['z']:.2f})."
                    ),
                )
            )
        except Exception as exc:
            ok = False
            msg = _redact(f"{type(exc).__name__}: {exc}", self.config.api_key)
            self.events.append(
                BridgeEvent(
                    action="restore_position",
                    sent_live=False,
                    detail=f"restore_position failed ({msg}).",
                )
            )

        if self.initial_quaternion is not None:
            try:
                self._twin.edit_rotation(quaternion=self.initial_quaternion)
                self.events.append(
                    BridgeEvent(
                        action="restore_rotation",
                        sent_live=True,
                        detail="Restored twin to initial orientation quaternion.",
                    )
                )
            except Exception as exc:
                ok = False
                msg = _redact(f"{type(exc).__name__}: {exc}", self.config.api_key)
                self.events.append(
                    BridgeEvent(
                        action="restore_rotation",
                        sent_live=False,
                        detail=f"restore_rotation failed ({msg}).",
                    )
                )
        return ok

    def trigger_inspection_workflow(self, inputs: Dict[str, Any]) -> None:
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
            self.workflow_triggered_live = True
            self.events.append(
                BridgeEvent(
                    action="workflow_trigger",
                    sent_live=True,
                    detail=f"Triggered workflow '{self.config.workflow_id}' (status={status}).",
                )
            )
        except Exception as exc:
            msg = _redact(f"{type(exc).__name__}: {exc}", self.config.api_key)
            self.last_error = msg
            self.events.append(
                BridgeEvent(
                    action="workflow_trigger",
                    sent_live=False,
                    detail=f"Workflow trigger failed ({msg}).",
                )
            )

    def send_alert(self, alert: SafetyAlert) -> None:
        """Create a Cyberwave twin alert explicitly tagged as simulation."""
        if not self.connected or self._twin is None:
            self.events.append(
                BridgeEvent(
                    action="alerts.create",
                    sent_live=False,
                    detail=(
                        f"[dry-run][source_type=simulation] "
                        f"{alert.severity.upper()} {alert.code}: {alert.message}"
                    ),
                )
            )
            return

        try:
            alert_kwargs: Dict[str, Any] = {
                "name": f"[SIM] {alert.code}",
                "description": f"{alert.message} (Sensor reading source: simulated)",
                "alert_type": alert.code.lower(),
                "severity": alert.severity,
                "source_type": "simulation",
                "metadata": {
                    "data_source": "simulated",
                    "alert_code": alert.code,
                    "local_x": alert.x,
                    "local_y": alert.y,
                    "timestamp": alert.timestamp,
                },
            }
            if self.config.environment_id:
                alert_kwargs["environment_uuid"] = self.config.environment_id

            self._twin.alerts.create(**alert_kwargs)
            self.alerts_sent_live += 1
            self.events.append(
                BridgeEvent(
                    action="alerts.create",
                    sent_live=True,
                    detail=(
                        f"Sent simulated alert '{alert.code}' ({alert.severity}, "
                        "source_type=simulation) to Cyberwave."
                    ),
                )
            )
        except Exception as exc:
            msg = _redact(f"{type(exc).__name__}: {exc}", self.config.api_key)
            self.last_error = msg
            self.events.append(
                BridgeEvent(
                    action="alerts.create",
                    sent_live=False,
                    detail=f"alerts.create failed ({msg}).",
                )
            )

    def locomote_move(
        self,
        linear_mps: float = 0.25,
        duration_s: float = 0.6,
        *,
        rate_hz: float = 10.0,
    ) -> bool:
        """Send a short, bounded MQTT locomotion command (sim_tele) and then stop."""
        if not self.connected or self._twin is None:
            return False
        speed = max(0.05, min(abs(float(linear_mps)), 0.5))
        duration = max(0.1, min(float(duration_s), 2.0))
        source_type = "tele" if self.runtime_mode_used == "live" else "sim_tele"
        loco = getattr(self._twin, "locomotion", None)
        if loco is None:
            self.events.append(
                BridgeEvent(
                    action="locomotion",
                    sent_live=False,
                    detail="Twin does not expose a locomotion handle.",
                )
            )
            return False
        try:
            if linear_mps >= 0:
                loco.move_forward(speed, duration=duration, rate_hz=rate_hz, source_type=source_type)
                cmd_name = "move_forward"
            else:
                loco.move_backward(speed, duration=duration, rate_hz=rate_hz, source_type=source_type)
                cmd_name = "move_backward"
            self._locomotion_used = True
            self.locomotion_commands_sent += 1
            self.events.append(
                BridgeEvent(
                    action=f"locomotion.{cmd_name}",
                    sent_live=True,
                    detail=f"Sent {cmd_name}({speed:.2f} m/s, duration={duration:.2f}s, source_type={source_type}).",
                )
            )
            return True
        except Exception as exc:
            msg = _redact(f"{type(exc).__name__}: {exc}", self.config.api_key)
            self.last_error = msg
            self.events.append(
                BridgeEvent(
                    action="locomotion.move",
                    sent_live=False,
                    detail=f"Locomotion command failed ({msg}).",
                )
            )
            return False

    def locomote_turn(
        self,
        angular_rad_s: float = 0.4,
        duration_s: float = 0.5,
        *,
        rate_hz: float = 10.0,
    ) -> bool:
        """Send a short, bounded MQTT turn command (sim_tele) and then stop."""
        if not self.connected or self._twin is None:
            return False
        rate = max(0.05, min(abs(float(angular_rad_s)), 1.0))
        duration = max(0.1, min(float(duration_s), 2.0))
        source_type = "tele" if self.runtime_mode_used == "live" else "sim_tele"
        loco = getattr(self._twin, "locomotion", None)
        if loco is None:
            return False
        try:
            if angular_rad_s >= 0:
                loco.turn_left(rate, duration=duration, rate_hz=rate_hz, source_type=source_type)
                cmd_name = "turn_left"
            else:
                loco.turn_right(rate, duration=duration, rate_hz=rate_hz, source_type=source_type)
                cmd_name = "turn_right"
            self._locomotion_used = True
            self.locomotion_commands_sent += 1
            self.events.append(
                BridgeEvent(
                    action=f"locomotion.{cmd_name}",
                    sent_live=True,
                    detail=f"Sent {cmd_name}({rate:.2f} rad/s, duration={duration:.2f}s, source_type={source_type}).",
                )
            )
            return True
        except Exception as exc:
            msg = _redact(f"{type(exc).__name__}: {exc}", self.config.api_key)
            self.last_error = msg
            self.events.append(
                BridgeEvent(
                    action="locomotion.turn",
                    sent_live=False,
                    detail=f"Turn command failed ({msg}).",
                )
            )
            return False

    def locomote_stop(self) -> bool:
        """Immediately publish an MQTT stop command to halt the twin."""
        if not self.connected or self._twin is None:
            return False
        loco = getattr(self._twin, "locomotion", None)
        if loco is None:
            return False
        source_type = "tele" if self.runtime_mode_used == "live" else "sim_tele"
        try:
            loco.stop(source_type=source_type)
            self.events.append(
                BridgeEvent(
                    action="locomotion.stop",
                    sent_live=True,
                    detail=f"Sent stop (source_type={source_type}).",
                )
            )
            return True
        except Exception as exc:
            msg = _redact(f"{type(exc).__name__}: {exc}", self.config.api_key)
            self.events.append(
                BridgeEvent(
                    action="locomotion.stop",
                    sent_live=False,
                    detail=f"stop failed ({msg}).",
                )
            )
            return False

    def locomote_step(self, heading_deg: float, step_m: float, speed_mps: float = 0.35) -> bool:
        """Turn gently when heading changes significantly, then drive one bounded step."""
        if not self.connected or self._twin is None:
            return False
        ok = True
        if self._last_yaw is not None:
            delta = (heading_deg - self._last_yaw + 180.0) % 360.0 - 180.0
            if abs(delta) >= 15.0:
                turn_rad = math.radians(delta)
                turn_rate = 0.6 if turn_rad >= 0 else -0.6
                turn_dur = max(0.15, min(abs(turn_rad) / 0.6, 1.8))
                ok = self.locomote_turn(turn_rate, duration_s=turn_dur) and ok
                self.rotations_synced += 1
        self._last_yaw = heading_deg
        speed = max(0.1, min(speed_mps, 0.5))
        dur = max(0.2, min(step_m / speed, 1.5))
        ok = self.locomote_move(speed, duration_s=dur) and ok
        if ok:
            self.positions_synced += 1
        return ok

    def ensure_policy_ready(self, *, wait_s: float = 2.5) -> Tuple[bool, bool]:
        """Ensure teleop controller policy is attached and settled before first motion command.

        Returns ``(ready, was_just_attached)``. When the policy metadata had to be
        attached or synced, waits ``wait_s`` seconds so the first MQTT command is not lost.
        """
        if not self.connected or self._twin is None:
            return False, False
        policy = getattr(self._twin, "policy", None)
        if policy is None:
            return True, False

        had_teleop = False
        checker = getattr(policy, "_has_attached_teleop_policy", None)
        if callable(checker):
            try:
                had_teleop = bool(checker())
            except Exception:
                had_teleop = False

        try:
            policy.ensure_attached()
        except Exception as exc:
            msg = _redact(f"{type(exc).__name__}: {exc}", self.config.api_key)
            self.last_error = msg
            self.events.append(
                BridgeEvent(
                    action="policy.ensure_attached",
                    sent_live=False,
                    detail=f"Controller policy check failed ({msg}).",
                )
            )
            return False, False

        just_attached = not had_teleop
        if just_attached:
            self.events.append(
                BridgeEvent(
                    action="policy.ensure_attached",
                    sent_live=True,
                    detail=f"Controller policy synced/attached; waiting {wait_s:.1f}s before first command.",
                )
            )
            if wait_s > 0:
                time.sleep(wait_s)
        return True, just_attached

    def _read_live_pose_any_version(self, timeout_s: float) -> Optional[Dict[str, float]]:
        """Try MQTT pose telemetry on both v0 (/position,/rotation) and v1 (/pose)."""
        pose_handle = getattr(self._twin, "pose", None)
        if pose_handle is None:
            return None
        for ver in ("v0", "v1"):
            try:
                pose = _extract_live_pose(pose_handle.get(timeout=timeout_s, version=ver))
                if pose is not None:
                    return pose
            except TypeError:
                # Fallback for simple mocks that accept only timeout=...
                try:
                    return _extract_live_pose(pose_handle.get(timeout=timeout_s))
                except Exception:
                    return None
            except Exception:
                continue
        return None

    def verify_movement(
        self,
        *,
        speed_mps: float = 0.4,
        duration_s: float = 1.5,
        telemetry_timeout_s: float = 8.0,
        policy_wait_s: float = 2.5,
    ) -> MovementVerificationResult:
        """Run a short, safe movement check separating API, DB pose, and live telemetry."""
        res = MovementVerificationResult(
            connected=self.connected,
            runtime_mode=self.runtime_mode_used,
            simulation_running=self.simulation_running,
            simulation_backend=self.simulation_backend,
        )
        if not self.connected or self._twin is None:
            res.summary = "Not connected to Cyberwave."
            return res

        # 0. Ensure controller policy is attached AND settled BEFORE the first command.
        res.policy_ready, res.policy_was_just_attached = self.ensure_policy_ready(
            wait_s=policy_wait_s
        )
        if not res.policy_ready:
            res.summary = (
                "STOPPED: Controller policy is not ready. Verify the RB-Watcher twin "
                "has a teleop policy attached in Cyberwave."
            )
            return res

        # 1. Read stored REST pose before command
        try:
            self._twin.refresh()
        except Exception:
            pass
        res.stored_pose_before = _extract_position(self._twin)

        # 2. Wait for the first live MQTT pose telemetry BEFORE sending the command
        #    (newly started MuJoCo instances can take several seconds to publish frame 1).
        res.live_pose_before = self._read_live_pose_any_version(telemetry_timeout_s)
        if res.live_pose_before is not None:
            # Give the simulator a brief moment to settle physics and subscribe to commands.
            time.sleep(0.5)

        mqtt = getattr(self._cw, "mqtt", None)
        # 3. Send a short, bounded forward command and stop
        res.command_sent = self.locomote_move(speed_mps, duration_s=duration_s, rate_hz=10.0)
        res.mqtt_connected = bool(getattr(mqtt, "connected", False))

        # 4. Wait briefly for post-command MQTT pose telemetry to arrive
        time.sleep(0.6)
        res.live_pose_after = self._read_live_pose_any_version(min(telemetry_timeout_s, 3.0))

        # 5. Read stored REST pose after command
        try:
            self._twin.refresh()
        except Exception:
            pass
        res.stored_pose_after = _extract_position(self._twin)

        # 6. Always stop and restore starting pose if DB pose moved
        self.locomote_stop()
        res.stored_displacement_m = _pose_distance_m(res.stored_pose_before, res.stored_pose_after)
        res.stored_pose_changed = res.stored_displacement_m >= 0.02

        if res.live_pose_before is not None and res.live_pose_after is not None:
            res.live_telemetry_received = True
            res.live_displacement_m = _pose_distance_m(res.live_pose_before, res.live_pose_after)
            res.live_pose_changed = res.live_displacement_m >= 0.02
            res.visible_movement_verified = res.live_pose_changed
            # Gently reverse back to roughly start when live sim actually moved
            if res.live_pose_changed:
                self.locomote_move(-speed_mps, duration_s=duration_s, rate_hz=10.0)
                self.locomote_stop()
        elif res.live_pose_after is not None:
            res.live_telemetry_received = True

        if res.stored_pose_changed and self.initial_position is not None:
            res.restored_to_start = self.restore_initial_pose()
        else:
            res.restored_to_start = True

        if res.visible_movement_verified:
            res.summary = (
                f"VERIFIED: Live simulator reported {res.live_displacement_m:.3f}m movement "
                f"in response to locomotion command."
            )
        elif not res.live_telemetry_received:
            res.summary = (
                "UNVERIFIED: Policy ready and MQTT command published, but NO live pose telemetry "
                "was received. The SDK cannot start browser Playground via API — open your "
                "warehouse in Cyberwave -> switch Edit to Simulate -> Playground Mode -> "
                "Enable Physics, then re-run --verify-movement. (Alternative: cloud MuJoCo "
                "costs 0.01 credits/min = 0.6 credits/hour via --allow-cloud-sim.)"
            )
        elif res.live_pose_before is None:
            res.summary = (
                "UNVERIFIED: Post-command telemetry arrived, but pre-command telemetry had not "
                "started yet. Re-run --verify-movement with the simulator already streaming."
            )
        else:
            res.summary = (
                f"UNVERIFIED: Live telemetry arrived, but measured displacement was "
                f"{res.live_displacement_m:.3f}m (< 0.02m threshold)."
            )
        return res

    def disconnect(self) -> None:
        """Cleanly stop locomotion (if used), stop any session-started cloud sim, and close client."""
        if self._locomotion_used and self._twin is not None:
            try:
                self.locomote_stop()
            except Exception:
                pass
        if self._started_sim is not None:
            try:
                self._started_sim.stop()
            except Exception:
                pass
            self._started_sim = None
        if self._cw is not None:
            try:
                self._cw.disconnect()
            except Exception:
                pass
        self._cw = None
        self._twin = None
        self.connected = False
        self._locomotion_used = False

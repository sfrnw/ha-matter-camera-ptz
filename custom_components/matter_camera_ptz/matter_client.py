"""Async Matter Server WebSocket client for Matter 1.5 Camera PTZ & Privacy clusters."""
from __future__ import annotations

import asyncio
import json
import uuid
from dataclasses import dataclass, field
from typing import Any

from .const import (
    ATTR_FEATURE_MAP,
    ATTR_HARD_PRIVACY,
    ATTR_MAX_PRESETS,
    ATTR_MOVEMENT_STATE,
    ATTR_MPTZ_POSITION,
    ATTR_MPTZ_PRESETS,
    ATTR_PAN_MAX,
    ATTR_PAN_MIN,
    ATTR_SOFT_LIVESTREAM_PRIVACY,
    ATTR_SOFT_RECORDING_PRIVACY,
    ATTR_TILT_MAX,
    ATTR_TILT_MIN,
    ATTR_ZOOM_MAX,
    CLUSTER_AV_SETTINGS_USER_LEVEL,
    CLUSTER_AV_STREAM_MANAGEMENT,
    CLUSTER_BASIC_INFORMATION,
    DEFAULT_RETRY_ATTEMPTS,
    DEFAULT_RETRY_DELAY,
    FEATURE_MPAN,
    FEATURE_MPRESETS,
    FEATURE_MTILT,
    FEATURE_MZOOM,
    FEATURE_PRIVACY,
)


class MatterCameraError(RuntimeError):
    """Error raised when the Matter Server or camera rejects a command."""


@dataclass(frozen=True)
class DiscoveredCamera:
    node_id: int
    endpoint_id: int
    name: str
    vendor: str = ""
    product: str = ""
    has_ptz: bool = False
    has_privacy: bool = False


@dataclass(frozen=True)
class PresetInfo:
    preset_id: int
    name: str
    pan: int | None = None
    tilt: int | None = None
    zoom: int | None = None


@dataclass
class CameraState:
    pan: int | None = None
    tilt: int | None = None
    zoom: int | None = None
    pan_min: int = -180
    pan_max: int = 180
    tilt_min: int = -90
    tilt_max: int = 90
    zoom_max: int = 1
    movement_state: int = 0
    max_presets: int = 0
    presets: list[PresetInfo] = field(default_factory=list)
    ptz_features: int = 0
    stream_features: int = 0
    soft_recording_privacy: bool | None = None
    soft_livestream_privacy: bool | None = None
    hard_privacy: bool | None = None

    @property
    def supports_pan(self) -> bool:
        return bool(self.ptz_features & FEATURE_MPAN)

    @property
    def supports_tilt(self) -> bool:
        return bool(self.ptz_features & FEATURE_MTILT)

    @property
    def supports_zoom(self) -> bool:
        return bool(self.ptz_features & FEATURE_MZOOM)

    @property
    def supports_presets(self) -> bool:
        return bool(self.ptz_features & FEATURE_MPRESETS)

    @property
    def supports_privacy(self) -> bool:
        return bool(self.stream_features & FEATURE_PRIVACY) or (
            self.soft_livestream_privacy is not None or self.soft_recording_privacy is not None
        )

    @property
    def privacy_on(self) -> bool:
        return bool(self.soft_livestream_privacy or self.soft_recording_privacy or self.hard_privacy)


def parse_camera_state(attrs: dict[str, Any], endpoint_id: int) -> CameraState:
    """Parse raw Matter Server node attribute map into a structured CameraState."""
    ep = f"{endpoint_id}"
    ptz_prefix = f"{ep}/{CLUSTER_AV_SETTINGS_USER_LEVEL}"
    av_prefix = f"{ep}/{CLUSTER_AV_STREAM_MANAGEMENT}"

    pos = attrs.get(f"{ptz_prefix}/{ATTR_MPTZ_POSITION}") or {}
    raw_presets = attrs.get(f"{ptz_prefix}/{ATTR_MPTZ_PRESETS}") or []
    presets: list[PresetInfo] = []
    for item in raw_presets:
        if not isinstance(item, dict):
            continue
        pid = item.get("0")
        pname = item.get("1")
        settings = item.get("2") or {}
        if pid is not None and pname is not None:
            presets.append(
                PresetInfo(
                    preset_id=int(pid),
                    name=str(pname),
                    pan=settings.get("0"),
                    tilt=settings.get("1"),
                    zoom=settings.get("2"),
                )
            )

    return CameraState(
        pan=pos.get("0") if isinstance(pos, dict) else None,
        tilt=pos.get("1") if isinstance(pos, dict) else None,
        zoom=pos.get("2") if isinstance(pos, dict) else None,
        pan_min=int(attrs.get(f"{ptz_prefix}/{ATTR_PAN_MIN}", -180)),
        pan_max=int(attrs.get(f"{ptz_prefix}/{ATTR_PAN_MAX}", 180)),
        tilt_min=int(attrs.get(f"{ptz_prefix}/{ATTR_TILT_MIN}", -90)),
        tilt_max=int(attrs.get(f"{ptz_prefix}/{ATTR_TILT_MAX}", 90)),
        zoom_max=int(attrs.get(f"{ptz_prefix}/{ATTR_ZOOM_MAX}", 1)),
        movement_state=int(attrs.get(f"{ptz_prefix}/{ATTR_MOVEMENT_STATE}", 0)),
        max_presets=int(attrs.get(f"{ptz_prefix}/{ATTR_MAX_PRESETS}", 0)),
        presets=presets,
        ptz_features=int(attrs.get(f"{ptz_prefix}/{ATTR_FEATURE_MAP}", 0)),
        stream_features=int(attrs.get(f"{av_prefix}/{ATTR_FEATURE_MAP}", 0)),
        soft_recording_privacy=attrs.get(f"{av_prefix}/{ATTR_SOFT_RECORDING_PRIVACY}"),
        soft_livestream_privacy=attrs.get(f"{av_prefix}/{ATTR_SOFT_LIVESTREAM_PRIVACY}"),
        hard_privacy=attrs.get(f"{av_prefix}/{ATTR_HARD_PRIVACY}"),
    )


def discover_cameras_from_nodes(nodes: list[dict[str, Any]]) -> list[DiscoveredCamera]:
    """Extract all Matter camera endpoints exposing PTZ (0x0552) or AV Stream Management (0x0551)."""
    found: list[DiscoveredCamera] = []
    for node in nodes:
        node_id = node.get("node_id")
        attrs = node.get("attributes") or {}
        if node_id is None or not isinstance(attrs, dict):
            continue

        vendor = str(attrs.get(f"0/{CLUSTER_BASIC_INFORMATION}/1") or "")
        product = str(attrs.get(f"0/{CLUSTER_BASIC_INFORMATION}/3") or "")
        label = str(attrs.get(f"0/{CLUSTER_BASIC_INFORMATION}/5") or "")
        base_name = label or product or f"Matter Camera {node_id}"

        endpoints: dict[int, tuple[bool, bool]] = {}
        for key in attrs:
            parts = key.split("/")
            if len(parts) != 3:
                continue
            try:
                ep = int(parts[0])
                cluster = int(parts[1])
            except ValueError:
                continue
            if cluster in (CLUSTER_AV_SETTINGS_USER_LEVEL, CLUSTER_AV_STREAM_MANAGEMENT):
                has_ptz, has_priv = endpoints.get(ep, (False, False))
                if cluster == CLUSTER_AV_SETTINGS_USER_LEVEL:
                    has_ptz = True
                if cluster == CLUSTER_AV_STREAM_MANAGEMENT:
                    has_priv = True
                endpoints[ep] = (has_ptz, has_priv)

        for ep, (has_ptz, has_priv) in sorted(endpoints.items()):
            found.append(
                DiscoveredCamera(
                    node_id=int(node_id),
                    endpoint_id=ep,
                    name=base_name,
                    vendor=vendor,
                    product=product,
                    has_ptz=has_ptz,
                    has_privacy=has_priv,
                )
            )
    return found


def _is_busy_error(err: Exception) -> bool:
    text = str(err).lower()
    return "busy" in text or "0x9c" in text or "code 156" in text


async def request(session: Any, url: str, command: str, args: dict[str, Any] | None = None, timeout: float = 15.0) -> Any:
    """Send one RPC command to the Matter Server WebSocket and await its response."""
    msg_id = uuid.uuid4().hex[:12]
    payload: dict[str, Any] = {"message_id": msg_id, "command": command}
    if args is not None:
        payload["args"] = args

    async with asyncio.timeout(timeout):
        async with session.ws_connect(url) as ws:
            await ws.receive_json()  # server info banner
            await ws.send_str(json.dumps(payload))
            while True:
                reply = await ws.receive_json()
                if reply.get("message_id") == msg_id:
                    if "error_code" in reply:
                        raise MatterCameraError(
                            f"Matter error {reply['error_code']}: {reply.get('details')}"
                        )
                    return reply.get("result")


async def list_camera_nodes(session: Any, url: str) -> list[DiscoveredCamera]:
    nodes = await request(session, url, "get_nodes")
    return discover_cameras_from_nodes(nodes or [])


async def read_camera_state(session: Any, url: str, node_id: int, endpoint_id: int) -> CameraState:
    node = await request(session, url, "get_node", {"node_id": node_id})
    attrs = (node or {}).get("attributes") or {}
    return parse_camera_state(attrs, endpoint_id)


async def send_ptz_command(
    session: Any,
    url: str,
    node_id: int,
    endpoint_id: int,
    command_name: str,
    payload: dict[str, Any],
    *,
    retries: int = DEFAULT_RETRY_ATTEMPTS,
    retry_delay: float = DEFAULT_RETRY_DELAY,
) -> Any:
    """Send a CameraAvSettingsUserLevelManagement command, retrying on camera Busy responses."""
    last_err: Exception | None = None
    for attempt in range(max(1, retries)):
        try:
            return await request(
                session,
                url,
                "device_command",
                {
                    "node_id": node_id,
                    "endpoint_id": endpoint_id,
                    "cluster_id": CLUSTER_AV_SETTINGS_USER_LEVEL,
                    "command_name": command_name,
                    "payload": payload,
                },
            )
        except MatterCameraError as err:
            last_err = err
            if attempt + 1 < retries and _is_busy_error(err):
                await asyncio.sleep(retry_delay)
                continue
            raise
    assert last_err is not None
    raise last_err


async def read_position(session: Any, url: str, node_id: int, endpoint_id: int) -> dict[str, int | None]:
    path = f"{endpoint_id}/{CLUSTER_AV_SETTINGS_USER_LEVEL}/{ATTR_MPTZ_POSITION}"
    result = await request(session, url, "read_attribute", {"node_id": node_id, "attribute_path": path})
    value = (result or {}).get(path) or {}
    return {"pan": value.get("0"), "tilt": value.get("1"), "zoom": value.get("2")}


async def write_privacy_attribute(
    session: Any,
    url: str,
    node_id: int,
    endpoint_id: int,
    attribute_id: int,
    enabled: bool,
) -> None:
    path = f"{endpoint_id}/{CLUSTER_AV_STREAM_MANAGEMENT}/{attribute_id}"
    result = await request(
        session,
        url,
        "write_attribute",
        {"node_id": node_id, "attribute_path": path, "value": bool(enabled)},
    )
    if any(item.get("Status") for item in (result or []) if isinstance(item, dict)):
        raise MatterCameraError(f"Camera refused privacy change on {path}: {result}")


async def set_privacy_mode(
    session: Any,
    url: str,
    node_id: int,
    endpoint_id: int,
    enabled: bool,
    *,
    recording: bool = True,
    livestream: bool = True,
) -> None:
    """Toggle soft privacy mode on CameraAvStreamManagement (cluster 0x0551)."""
    attrs: list[int] = []
    if recording:
        attrs.append(ATTR_SOFT_RECORDING_PRIVACY)
    if livestream:
        attrs.append(ATTR_SOFT_LIVESTREAM_PRIVACY)
    for attr_id in attrs:
        await write_privacy_attribute(session, url, node_id, endpoint_id, attr_id, enabled)

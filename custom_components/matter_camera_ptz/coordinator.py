"""DataUpdateCoordinator for a Matter 1.5 PTZ & Privacy camera."""
from __future__ import annotations

from collections.abc import Callable
from datetime import datetime, timedelta
import logging
from typing import Any

from aiohttp import ClientError

from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.event import async_call_later
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .const import (
    ATTR_SOFT_LIVESTREAM_PRIVACY,
    ATTR_SOFT_RECORDING_PRIVACY,
    DEFAULT_SCAN_INTERVAL,
    DOMAIN,
    POSITION_SETTLE_DELAY,
)
from .matter_client import (
    CameraState,
    MatterCameraError,
    read_camera_state,
    read_position,
    send_ptz_command,
    set_privacy_mode,
    write_privacy_attribute,
)

_LOGGER = logging.getLogger(__name__)

CONNECTION_ERRORS = (MatterCameraError, ClientError, TimeoutError, OSError)


def get_matter_server_url(hass: HomeAssistant) -> str:
    """Resolve the active Matter Server WebSocket URL from HA's official Matter integration."""
    for entry in hass.config_entries.async_entries("matter"):
        url = entry.data.get("url")
        if url:
            return str(url)
    raise HomeAssistantError("The official Matter integration is not configured in Home Assistant.")


class MatterCameraCoordinator(DataUpdateCoordinator[CameraState]):
    """Polls Matter cluster 0x0551 (AV Stream Management) and 0x0552 (AV Settings / MPTZ)."""

    def __init__(self, hass: HomeAssistant, node_id: int, endpoint_id: int, name: str) -> None:
        super().__init__(
            hass,
            _LOGGER,
            name=f"{DOMAIN}_{node_id}_{endpoint_id}",
            update_interval=timedelta(seconds=DEFAULT_SCAN_INTERVAL),
        )
        self.node_id = node_id
        self.endpoint_id = endpoint_id
        self.camera_name = name
        self._cancel_settle: Callable[[], None] | None = None

    @property
    def device_id_key(self) -> str:
        return f"matter_camera_{self.node_id}_{self.endpoint_id}"

    async def _async_update_data(self) -> CameraState:
        try:
            url = get_matter_server_url(self.hass)
            session = async_get_clientsession(self.hass)
            return await read_camera_state(session, url, self.node_id, self.endpoint_id)
        except (HomeAssistantError, *CONNECTION_ERRORS) as err:
            raise UpdateFailed(f"Failed to read Matter camera state: {err}") from err

    def _schedule_settled_refresh(self) -> None:
        """Refresh once the camera has stopped and reports where it is now."""
        self.cancel_settled_refresh()

        async def _refresh(_now: datetime) -> None:
            self._cancel_settle = None
            await self.async_refresh()

        self._cancel_settle = async_call_later(self.hass, POSITION_SETTLE_DELAY, _refresh)

    def cancel_settled_refresh(self) -> None:
        """Drop a pending refresh, for example when the entry is unloaded."""
        if self._cancel_settle:
            self._cancel_settle()
            self._cancel_settle = None

    async def async_send_ptz(self, command_name: str, payload: dict[str, Any]) -> Any:
        try:
            url = get_matter_server_url(self.hass)
            session = async_get_clientsession(self.hass)
            result = await send_ptz_command(
                session, url, self.node_id, self.endpoint_id, command_name, payload
            )
            self._schedule_settled_refresh()
            return result
        except CONNECTION_ERRORS as err:
            raise HomeAssistantError(f"Camera rejected {command_name}: {err}") from err

    async def async_get_position(self) -> dict[str, int | None]:
        try:
            url = get_matter_server_url(self.hass)
            session = async_get_clientsession(self.hass)
            return await read_position(session, url, self.node_id, self.endpoint_id)
        except CONNECTION_ERRORS as err:
            raise HomeAssistantError(f"Failed to read camera position: {err}") from err

    async def async_set_privacy(self, enabled: bool, *, recording: bool = True, livestream: bool = True) -> None:
        try:
            url = get_matter_server_url(self.hass)
            session = async_get_clientsession(self.hass)
            await set_privacy_mode(
                session,
                url,
                self.node_id,
                self.endpoint_id,
                enabled,
                recording=recording,
                livestream=livestream,
            )
            await self.async_request_refresh()
        except CONNECTION_ERRORS as err:
            raise HomeAssistantError(f"Camera refused privacy change: {err}") from err

    async def async_set_single_privacy(self, kind: str, enabled: bool) -> None:
        attr_id = ATTR_SOFT_LIVESTREAM_PRIVACY if kind == "livestream" else ATTR_SOFT_RECORDING_PRIVACY
        try:
            url = get_matter_server_url(self.hass)
            session = async_get_clientsession(self.hass)
            await write_privacy_attribute(session, url, self.node_id, self.endpoint_id, attr_id, enabled)
            await self.async_request_refresh()
        except CONNECTION_ERRORS as err:
            raise HomeAssistantError(f"Camera refused {kind} privacy change: {err}") from err

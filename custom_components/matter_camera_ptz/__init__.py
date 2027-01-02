"""Matter Camera PTZ & Privacy integration for Home Assistant."""
from __future__ import annotations

from typing import Any

import voluptuous as vol

from homeassistant.config_entries import SOURCE_IMPORT, ConfigEntry
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant, ServiceCall, SupportsResponse
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import config_validation as cv

from .const import CONF_CAMERA_NAME, CONF_ENDPOINT_ID, CONF_NODE_ID, DOMAIN
from .coordinator import MatterCameraCoordinator

PLATFORMS: list[Platform] = [Platform.SWITCH, Platform.SELECT, Platform.SENSOR]

CONFIG_SCHEMA = vol.Schema(
    {
        DOMAIN: vol.Schema(
            {
                vol.Required(CONF_NODE_ID): cv.positive_int,
                vol.Optional(CONF_ENDPOINT_ID, default=2): cv.positive_int,
                vol.Optional(CONF_CAMERA_NAME, default="Matter Camera"): cv.string,
            }
        )
    },
    extra=vol.ALLOW_EXTRA,
)


def _resolve_coordinator(hass: HomeAssistant, entry_id: str | None) -> MatterCameraCoordinator:
    coordinators: dict[str, MatterCameraCoordinator] = hass.data.get(DOMAIN, {})
    if not coordinators:
        raise HomeAssistantError("No Matter PTZ camera entries are configured.")
    if entry_id:
        if entry_id not in coordinators:
            raise HomeAssistantError(f"Unknown config entry_id: {entry_id}")
        return coordinators[entry_id]
    if len(coordinators) == 1:
        return next(iter(coordinators.values()))
    raise HomeAssistantError("Multiple Matter PTZ cameras are configured; specify entry_id.")


async def async_setup(hass: HomeAssistant, config: dict[str, Any]) -> bool:
    """Import legacy YAML configuration if present."""
    if DOMAIN in config:
        hass.async_create_task(
            hass.config_entries.flow.async_init(
                DOMAIN,
                context={"source": SOURCE_IMPORT},
                data=config[DOMAIN],
            )
        )
    return True


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Set up a Matter PTZ camera from a config entry."""
    coordinator = MatterCameraCoordinator(
        hass,
        node_id=int(entry.data[CONF_NODE_ID]),
        endpoint_id=int(entry.data[CONF_ENDPOINT_ID]),
        name=str(entry.data.get(CONF_CAMERA_NAME) or entry.title),
    )
    await coordinator.async_config_entry_first_refresh()

    coordinators: dict[str, MatterCameraCoordinator] = hass.data.setdefault(DOMAIN, {})
    coordinators[entry.entry_id] = coordinator

    _register_services(hass)
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Unload a Matter PTZ camera config entry."""
    unloaded = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    if unloaded:
        coordinators: dict[str, MatterCameraCoordinator] = hass.data.get(DOMAIN, {})
        if coordinator := coordinators.pop(entry.entry_id, None):
            coordinator.cancel_settled_refresh()
        if not coordinators:
            for svc in ("move", "go_to", "get_position", "move_to_preset", "save_preset", "remove_preset"):
                hass.services.async_remove(DOMAIN, svc)
    return unloaded


def _register_services(hass: HomeAssistant) -> None:
    if hass.services.has_service(DOMAIN, "move"):
        return

    async def handle_move(call: ServiceCall) -> None:
        coord = _resolve_coordinator(hass, call.data.get("entry_id"))
        payload: dict[str, int] = {}
        if "pan" in call.data and call.data["pan"] is not None:
            payload["panDelta"] = int(call.data["pan"])
        if "tilt" in call.data and call.data["tilt"] is not None:
            payload["tiltDelta"] = int(call.data["tilt"])
        if "zoom" in call.data and call.data["zoom"] is not None:
            payload["zoomDelta"] = int(call.data["zoom"])
        if not payload:
            raise HomeAssistantError("Specify at least one of pan, tilt, or zoom.")
        await coord.async_send_ptz("MPTZRelativeMove", payload)

    async def handle_go_to(call: ServiceCall) -> None:
        coord = _resolve_coordinator(hass, call.data.get("entry_id"))
        state = coord.data
        payload: dict[str, int] = {}
        if "pan" in call.data and call.data["pan"] is not None:
            pan = int(call.data["pan"])
            if state and not (state.pan_min <= pan <= state.pan_max):
                raise HomeAssistantError(f"Pan {pan} out of range [{state.pan_min}, {state.pan_max}].")
            payload["pan"] = pan
        if "tilt" in call.data and call.data["tilt"] is not None:
            tilt = int(call.data["tilt"])
            if state and not (state.tilt_min <= tilt <= state.tilt_max):
                raise HomeAssistantError(f"Tilt {tilt} out of range [{state.tilt_min}, {state.tilt_max}].")
            payload["tilt"] = tilt
        if "zoom" in call.data and call.data["zoom"] is not None:
            zoom = int(call.data["zoom"])
            if state and not (1 <= zoom <= max(1, state.zoom_max)):
                raise HomeAssistantError(f"Zoom {zoom} out of range [1, {state.zoom_max}].")
            payload["zoom"] = zoom
        if not payload:
            raise HomeAssistantError("Specify at least one of pan, tilt, or zoom.")
        await coord.async_send_ptz("MPTZSetPosition", payload)

    async def handle_get_position(call: ServiceCall) -> dict[str, int | None]:
        coord = _resolve_coordinator(hass, call.data.get("entry_id"))
        return await coord.async_get_position()

    async def handle_move_to_preset(call: ServiceCall) -> None:
        coord = _resolve_coordinator(hass, call.data.get("entry_id"))
        await coord.async_send_ptz("MPTZMoveToPreset", {"presetID": int(call.data["preset_id"])})

    async def handle_save_preset(call: ServiceCall) -> None:
        coord = _resolve_coordinator(hass, call.data.get("entry_id"))
        payload: dict[str, Any] = {"name": str(call.data["name"])}
        if call.data.get("preset_id") is not None:
            payload["presetID"] = int(call.data["preset_id"])
        await coord.async_send_ptz("MPTZSavePreset", payload)

    async def handle_remove_preset(call: ServiceCall) -> None:
        coord = _resolve_coordinator(hass, call.data.get("entry_id"))
        await coord.async_send_ptz("MPTZRemovePreset", {"presetID": int(call.data["preset_id"])})

    hass.services.async_register(
        DOMAIN,
        "move",
        handle_move,
        vol.Schema(
            {
                vol.Optional("entry_id"): cv.string,
                vol.Optional("pan"): vol.All(vol.Coerce(int), vol.Range(min=-180, max=180)),
                vol.Optional("tilt"): vol.All(vol.Coerce(int), vol.Range(min=-180, max=180)),
                vol.Optional("zoom"): vol.All(vol.Coerce(int), vol.Range(min=-100, max=100)),
            }
        ),
    )
    hass.services.async_register(
        DOMAIN,
        "go_to",
        handle_go_to,
        vol.Schema(
            {
                vol.Optional("entry_id"): cv.string,
                vol.Optional("pan"): vol.All(vol.Coerce(int), vol.Range(min=-180, max=180)),
                vol.Optional("tilt"): vol.All(vol.Coerce(int), vol.Range(min=-180, max=180)),
                vol.Optional("zoom"): vol.All(vol.Coerce(int), vol.Range(min=1, max=100)),
            }
        ),
    )
    hass.services.async_register(
        DOMAIN,
        "get_position",
        handle_get_position,
        vol.Schema({vol.Optional("entry_id"): cv.string}),
        supports_response=SupportsResponse.ONLY,
    )
    hass.services.async_register(
        DOMAIN,
        "move_to_preset",
        handle_move_to_preset,
        vol.Schema({vol.Optional("entry_id"): cv.string, vol.Required("preset_id"): cv.positive_int}),
    )
    hass.services.async_register(
        DOMAIN,
        "save_preset",
        handle_save_preset,
        vol.Schema(
            {
                vol.Optional("entry_id"): cv.string,
                vol.Required("name"): cv.string,
                vol.Optional("preset_id"): cv.positive_int,
            }
        ),
    )
    hass.services.async_register(
        DOMAIN,
        "remove_preset",
        handle_remove_preset,
        vol.Schema({vol.Optional("entry_id"): cv.string, vol.Required("preset_id"): cv.positive_int}),
    )

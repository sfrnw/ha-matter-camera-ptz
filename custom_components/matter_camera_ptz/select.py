"""PTZ Preset selector for Matter 1.5 cameras (CameraAvSettingsUserLevelManagement cluster 0x0552)."""
from __future__ import annotations

from homeassistant.components.select import SelectEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN
from .coordinator import MatterCameraCoordinator


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    coordinator: MatterCameraCoordinator = hass.data[DOMAIN][entry.entry_id]
    if not coordinator.data or not coordinator.data.supports_presets:
        return
    async_add_entities([MatterCameraPresetSelect(coordinator)])


class MatterCameraPresetSelect(CoordinatorEntity[MatterCameraCoordinator], SelectEntity):
    """Select entity mapped to the camera's Matter MPTZPresets list."""

    _attr_has_entity_name = True
    _attr_name = "PTZ preset"
    _attr_icon = "mdi:crosshairs-gps"

    def __init__(self, coordinator: MatterCameraCoordinator) -> None:
        super().__init__(coordinator)
        self._attr_unique_id = f"{coordinator.device_id_key}_preset"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, coordinator.device_id_key)},
            name=coordinator.camera_name,
            manufacturer="Matter",
            model="Matter 1.5 PTZ Camera",
        )

    @property
    def options(self) -> list[str]:
        if not self.coordinator.data:
            return []
        return [p.name for p in self.coordinator.data.presets]

    @property
    def current_option(self) -> str | None:
        data = self.coordinator.data
        if not data or data.pan is None or data.tilt is None:
            return None
        for preset in data.presets:
            if preset.pan == data.pan and preset.tilt == data.tilt:
                return preset.name
        return None

    async def async_select_option(self, option: str) -> None:
        data = self.coordinator.data
        if not data:
            raise HomeAssistantError("Camera state not available.")
        for preset in data.presets:
            if preset.name == option:
                await self.coordinator.async_send_ptz("MPTZMoveToPreset", {"presetID": preset.preset_id})
                return
        raise HomeAssistantError(f"Unknown PTZ preset: {option}")

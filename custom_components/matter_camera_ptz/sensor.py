"""Pan and tilt position sensors for Matter 1.5 PTZ cameras."""
from __future__ import annotations

from homeassistant.components.sensor import SensorEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import DEGREE, EntityCategory
from homeassistant.core import HomeAssistant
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
    if not coordinator.data:
        return
    entities: list[SensorEntity] = []
    if coordinator.data.supports_pan or coordinator.data.pan is not None:
        entities.append(MatterCameraAxisSensor(coordinator, "pan"))
    if coordinator.data.supports_tilt or coordinator.data.tilt is not None:
        entities.append(MatterCameraAxisSensor(coordinator, "tilt"))
    if entities:
        async_add_entities(entities)


class MatterCameraAxisSensor(CoordinatorEntity[MatterCameraCoordinator], SensorEntity):
    """Reports the camera's current pan or tilt angle in degrees."""

    _attr_has_entity_name = True
    _attr_native_unit_of_measurement = DEGREE
    _attr_entity_category = EntityCategory.DIAGNOSTIC

    def __init__(self, coordinator: MatterCameraCoordinator, axis: str) -> None:
        super().__init__(coordinator)
        self._axis = axis
        self._attr_name = axis.capitalize()
        self._attr_icon = "mdi:pan-horizontal" if axis == "pan" else "mdi:pan-vertical"
        self._attr_unique_id = f"{coordinator.device_id_key}_{axis}"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, coordinator.device_id_key)},
            name=coordinator.camera_name,
            manufacturer="Matter",
            model="Matter 1.5 PTZ Camera",
        )

    @property
    def native_value(self) -> int | None:
        if not self.coordinator.data:
            return None
        return getattr(self.coordinator.data, self._axis)

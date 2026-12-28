"""Privacy switches for Matter 1.5 cameras (CameraAvStreamManagement cluster 0x0551)."""
from __future__ import annotations

from homeassistant.components.switch import SwitchEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import EntityCategory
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
    if not coordinator.data or not coordinator.data.supports_privacy:
        return
    entities: list[SwitchEntity] = [MatterCameraPrivacySwitch(coordinator)]
    if coordinator.data.soft_livestream_privacy is not None:
        entities.append(MatterCameraGranularPrivacySwitch(coordinator, "livestream"))
    if coordinator.data.soft_recording_privacy is not None:
        entities.append(MatterCameraGranularPrivacySwitch(coordinator, "recording"))
    async_add_entities(entities)


class _BasePrivacySwitch(CoordinatorEntity[MatterCameraCoordinator], SwitchEntity):
    _attr_has_entity_name = True

    def __init__(self, coordinator: MatterCameraCoordinator) -> None:
        super().__init__(coordinator)
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, coordinator.device_id_key)},
            name=coordinator.camera_name,
            manufacturer="Matter",
            model="Matter 1.5 PTZ Camera",
        )


class MatterCameraPrivacySwitch(_BasePrivacySwitch):
    """Unified privacy toggle (sets both soft livestream and soft recording privacy)."""

    _attr_name = "Privacy mode"
    _attr_icon = "mdi:eye-off"

    def __init__(self, coordinator: MatterCameraCoordinator) -> None:
        super().__init__(coordinator)
        self._attr_unique_id = f"{coordinator.device_id_key}_privacy"

    @property
    def is_on(self) -> bool | None:
        return self.coordinator.data.privacy_on if self.coordinator.data else None

    async def async_turn_on(self, **kwargs) -> None:
        data = self.coordinator.data
        await self.coordinator.async_set_privacy(
            True,
            recording=data.soft_recording_privacy is not None if data else True,
            livestream=data.soft_livestream_privacy is not None if data else True,
        )

    async def async_turn_off(self, **kwargs) -> None:
        data = self.coordinator.data
        await self.coordinator.async_set_privacy(
            False,
            recording=data.soft_recording_privacy is not None if data else True,
            livestream=data.soft_livestream_privacy is not None if data else True,
        )


class MatterCameraGranularPrivacySwitch(_BasePrivacySwitch):
    """Optional individual soft livestream or soft recording privacy switch."""

    _attr_entity_category = EntityCategory.CONFIG
    _attr_entity_registry_enabled_default = False

    def __init__(self, coordinator: MatterCameraCoordinator, kind: str) -> None:
        super().__init__(coordinator)
        self._kind = kind
        self._attr_name = f"{kind.capitalize()} privacy"
        self._attr_icon = "mdi:video-off" if kind == "livestream" else "mdi:record-rec"
        self._attr_unique_id = f"{coordinator.device_id_key}_privacy_{kind}"

    @property
    def is_on(self) -> bool | None:
        if not self.coordinator.data:
            return None
        if self._kind == "livestream":
            return self.coordinator.data.soft_livestream_privacy
        return self.coordinator.data.soft_recording_privacy

    async def async_turn_on(self, **kwargs) -> None:
        await self.coordinator.async_set_single_privacy(self._kind, True)

    async def async_turn_off(self, **kwargs) -> None:
        await self.coordinator.async_set_single_privacy(self._kind, False)

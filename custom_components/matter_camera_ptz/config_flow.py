"""Config flow for Matter Camera PTZ & Privacy (auto-discovers Matter 1.5 camera nodes)."""
from __future__ import annotations

from typing import Any

import voluptuous as vol

from homeassistant.config_entries import ConfigFlow, ConfigFlowResult
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .const import CONF_CAMERA_NAME, CONF_ENDPOINT_ID, CONF_NODE_ID, DOMAIN
from .coordinator import get_matter_server_url
from .matter_client import DiscoveredCamera, list_camera_nodes

MANUAL_OPTION = "__manual__"


class MatterCameraPtzConfigFlow(ConfigFlow, domain=DOMAIN):
    """Handle a config flow for Matter Camera PTZ & Privacy."""

    VERSION = 1

    def __init__(self) -> None:
        self._discovered: dict[str, DiscoveredCamera] = {}

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        errors: dict[str, str] = {}

        if user_input is not None:
            choice = user_input.get("camera")
            if choice == MANUAL_OPTION:
                return await self.async_step_manual()
            cam = self._discovered.get(str(choice))
            if cam is not None:
                return await self._create_camera_entry(cam.node_id, cam.endpoint_id, cam.name)
            errors["base"] = "camera_not_found"

        try:
            url = get_matter_server_url(self.hass)
            cameras = await list_camera_nodes(async_get_clientsession(self.hass), url)
        except HomeAssistantError:
            return self.async_abort(reason="matter_not_configured")
        except Exception:
            cameras = []
            errors["base"] = "cannot_connect"

        if not cameras and not errors:
            return await self.async_step_manual()

        self._discovered = {f"{c.node_id}:{c.endpoint_id}": c for c in cameras}
        options = {
            key: f"{c.name} (node {c.node_id}, endpoint {c.endpoint_id})"
            for key, c in self._discovered.items()
        }
        options[MANUAL_OPTION] = "Enter node ID and endpoint ID manually"

        return self.async_show_form(
            step_id="user",
            data_schema=vol.Schema({vol.Required("camera"): vol.In(options)}),
            errors=errors,
        )

    async def async_step_manual(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        if user_input is not None:
            return await self._create_camera_entry(
                int(user_input[CONF_NODE_ID]),
                int(user_input[CONF_ENDPOINT_ID]),
                str(user_input.get(CONF_CAMERA_NAME) or f"Matter Camera {user_input[CONF_NODE_ID]}"),
            )

        return self.async_show_form(
            step_id="manual",
            data_schema=vol.Schema(
                {
                    vol.Required(CONF_NODE_ID): vol.All(vol.Coerce(int), vol.Range(min=1)),
                    vol.Optional(CONF_ENDPOINT_ID, default=2): vol.All(vol.Coerce(int), vol.Range(min=1)),
                    vol.Optional(CONF_CAMERA_NAME, default="Matter Camera"): str,
                }
            ),
        )

    async def async_step_import(self, import_data: dict[str, Any]) -> ConfigFlowResult:
        return await self._create_camera_entry(
            int(import_data[CONF_NODE_ID]),
            int(import_data.get(CONF_ENDPOINT_ID, 2)),
            str(import_data.get(CONF_CAMERA_NAME) or f"Matter Camera {import_data[CONF_NODE_ID]}"),
        )

    async def _create_camera_entry(self, node_id: int, endpoint_id: int, name: str) -> ConfigFlowResult:
        await self.async_set_unique_id(f"{node_id}_{endpoint_id}")
        self._abort_if_unique_id_configured()
        return self.async_create_entry(
            title=name,
            data={
                CONF_NODE_ID: node_id,
                CONF_ENDPOINT_ID: endpoint_id,
                CONF_CAMERA_NAME: name,
            },
        )

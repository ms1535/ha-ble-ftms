"""Config flow for BLE Rower (Concept2 PM5 / FTMS)."""
from __future__ import annotations

from typing import Any
import voluptuous as vol

from homeassistant.components.bluetooth import BluetoothServiceInfoBleak
from homeassistant.config_entries import ConfigFlow, ConfigFlowResult
from homeassistant.const import CONF_ADDRESS, CONF_NAME

from .const import DOMAIN


class BleRowerConfigFlow(ConfigFlow, domain=DOMAIN):
    """Handle a config flow for BLE Rower."""

    VERSION = 1

    def __init__(self) -> None:
        self._discovery_info: BluetoothServiceInfoBleak | None = None

    async def async_step_bluetooth(
        self, discovery_info: BluetoothServiceInfoBleak
    ) -> ConfigFlowResult:
        """Handle Bluetooth auto-discovery of a rowing machine."""
        await self.async_set_unique_id(discovery_info.address.upper())
        self._abort_if_unique_id_configured()
        self._discovery_info = discovery_info
        self.context["title_placeholders"] = {
            "name": discovery_info.name or discovery_info.address
        }
        return await self.async_step_bluetooth_confirm()

    async def async_step_bluetooth_confirm(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Confirm adding the discovered rowing machine."""
        assert self._discovery_info is not None
        name = self._discovery_info.name or f"Rower {self._discovery_info.address[-5:]}"
        if user_input is not None:
            return self.async_create_entry(
                title=name,
                data={
                    CONF_ADDRESS: self._discovery_info.address.upper(),
                    CONF_NAME: name,
                },
            )
        return self.async_show_form(
            step_id="bluetooth_confirm",
            description_placeholders={"name": name},
        )

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Manual setup by Bluetooth MAC address."""
        if user_input is not None:
            address = user_input[CONF_ADDRESS].strip().upper()
            name = user_input[CONF_NAME].strip() or "Rower"
            await self.async_set_unique_id(address)
            self._abort_if_unique_id_configured()
            return self.async_create_entry(
                title=name,
                data={CONF_ADDRESS: address, CONF_NAME: name},
            )

        schema = vol.Schema(
            {
                vol.Required(CONF_ADDRESS): str,
                vol.Optional(CONF_NAME, default="Concept2 PM5 Rower"): str,
            }
        )
        return self.async_show_form(step_id="user", data_schema=schema)

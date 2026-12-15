"""Pair an E-Linter by local address and inverter profile."""

import probatio as vol
from homeassistant.config_entries import ConfigFlow, OptionsFlowWithReload
from homeassistant.core import callback
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.selector import (
    NumberSelector,
    NumberSelectorConfig,
    NumberSelectorMode,
    SelectSelector,
    SelectSelectorConfig,
    SelectSelectorMode,
)

from .api import CannotConnect, ElinterClient, WrongInverter
from .const import DEFAULT_INTERVAL, DOMAIN
from .profiles import PROFILES
from .protocol import ProtocolError, normalize_host


def number(lo, hi):
    return NumberSelector(
        NumberSelectorConfig(min=lo, max=hi, step=1, mode=NumberSelectorMode.BOX)
    )


class DirectFlow(ConfigFlow, domain=DOMAIN):
    VERSION = 1

    @staticmethod
    @callback
    def async_get_options_flow(config_entry):
        return DirectOptions()

    async def async_step_user(self, user_input=None):
        return await self._configure(user_input, None)

    async def async_step_reconfigure(self, user_input=None):
        return await self._configure(user_input, self._get_reconfigure_entry())

    async def _configure(self, supplied, entry):
        defaults = dict(entry.data) if entry else {}
        errors = {}
        if supplied is not None:
            defaults.update(supplied)
            try:
                host = normalize_host(defaults["host"])
            except ValueError:
                errors["host"] = "invalid_host"
            else:
                if any(
                    e != entry and e.data["host"] == host
                    for e in self._async_current_entries()
                ):
                    return self.async_abort(reason="already_configured")
                data = {
                    "model": defaults["model"],
                    "host": host,
                    "address": int(defaults["address"]),
                }
                if entry and data == entry.data:
                    return self.async_abort(reason="unchanged")
                client = ElinterClient(async_get_clientsession(self.hass), **data)
                try:
                    unique_id, _ = await client.snapshot(
                        entry.unique_id if entry else None
                    )
                except (CannotConnect, TimeoutError):
                    errors["base"] = "cannot_connect"
                except ProtocolError:
                    errors["base"] = "invalid_response"
                except WrongInverter:
                    errors["base"] = "wrong_inverter"
                else:
                    if entry:
                        return self.async_update_reload_and_abort(
                            entry, data_updates=data
                        )
                    await self.async_set_unique_id(unique_id)
                    self._abort_if_unique_id_configured()
                    model = PROFILES[data["model"]]
                    return self.async_create_entry(
                        title=f"{model.manufacturer} E-Linter Direct", data=data
                    )
        fields = {vol.Required("host", default=defaults.get("host", "")): str}
        if not entry:
            fields[vol.Required("model")] = SelectSelector(
                SelectSelectorConfig(
                    options=list(PROFILES),
                    translation_key="model",
                    mode=SelectSelectorMode.DROPDOWN,
                )
            )
        fields[vol.Required("address", default=defaults.get("address", 1))] = number(
            1, 247
        )
        return self.async_show_form(
            step_id="reconfigure" if entry else "user",
            data_schema=vol.Schema(fields),
            errors=errors,
        )


class DirectOptions(OptionsFlowWithReload):
    async def async_step_init(self, user_input=None):
        if user_input is not None:
            return self.async_create_entry(
                data={"poll_interval": int(user_input["poll_interval"])}
            )
        interval = self.config_entry.options.get("poll_interval", DEFAULT_INTERVAL)
        return self.async_show_form(
            step_id="init",
            data_schema=vol.Schema(
                {vol.Required("poll_interval", default=interval): number(15, 300)}
            ),
        )

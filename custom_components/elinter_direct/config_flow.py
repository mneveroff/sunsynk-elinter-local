"""Pair an E-Linter by local address and inverter profile."""

import probatio as vol
from homeassistant.config_entries import ConfigFlow, OptionsFlowWithReload
from homeassistant.core import callback
from homeassistant.helpers.selector import (
    NumberSelector,
    NumberSelectorConfig,
    NumberSelectorMode,
    SelectSelector,
    SelectSelectorConfig,
    SelectSelectorMode,
)

from .driver.api import CannotConnect, ElinterClient, WrongInverter
from .driver.const import DEFAULT_INTERVAL, DOMAIN, SUNSYNK
from .driver.controls import CONTROLS, POWER_KEYS
from .driver.profiles import PROFILES
from .driver.protocol import ProtocolError, normalize_host
from .driver.transport import logger_session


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
                try:
                    async with logger_session() as session:
                        client = ElinterClient(session, **data)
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
        entry = self.config_entry
        is_sunsynk = entry.data["model"] == SUNSYNK
        if user_input is not None:
            data = {"poll_interval": int(user_input["poll_interval"])}
            if is_sunsynk and "live_interval" in user_input:
                data["live_interval"] = user_input["live_interval"]
            if is_sunsynk and user_input.get("sync_clock") is True:
                data["sync_clock"] = True
            if is_sunsynk and user_input.get("timer_controls") is True:
                data["timer_controls"] = True
            if is_sunsynk:
                selected = user_input.get("controls", [])
                if selected:
                    data["controls"] = list(selected)
            return self.async_create_entry(data=data)
        fields = {
            vol.Required(
                "poll_interval",
                default=entry.options.get("poll_interval", DEFAULT_INTERVAL),
            ): number(15, 300)
        }
        if is_sunsynk:
            fields[
                vol.Optional(
                    "live_interval", default=entry.options.get("live_interval", "10")
                )
            ] = SelectSelector(
                SelectSelectorConfig(
                    options=["0", "5", "10"], mode=SelectSelectorMode.DROPDOWN
                )
            )
            fields[
                vol.Optional(
                    "sync_clock", default=entry.options.get("sync_clock", False)
                )
            ] = bool
            fields[
                vol.Optional(
                    "timer_controls", default=entry.options.get("timer_controls", False)
                )
            ] = bool
            fields[
                vol.Optional("controls", default=entry.options.get("controls", []))
            ] = SelectSelector(
                SelectSelectorConfig(
                    options=[
                        {"value": spec.key, "label": spec.name}
                        for spec in sorted(
                            CONTROLS.values(), key=lambda item: item.name
                        )
                        if spec.key not in POWER_KEYS
                    ],
                    multiple=True,
                    mode=SelectSelectorMode.DROPDOWN,
                )
            )
        return self.async_show_form(step_id="init", data_schema=vol.Schema(fields))

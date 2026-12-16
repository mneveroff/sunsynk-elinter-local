"""Inverter wall clock, independent of the Home Assistant time zone."""

from homeassistant.components.text import TextEntity

from .control_entity import ControlEntity, setup_controls

PARALLEL_UPDATES = 1


async def async_setup_entry(hass, entry, async_add_entities):
    setup_controls(hass, entry, async_add_entities, "text", InverterClock)


class InverterClock(ControlEntity, TextEntity):
    _attr_native_min = 19
    _attr_native_max = 19
    _attr_pattern = r"20[0-9]{2}-[0-9]{2}-[0-9]{2} [0-9]{2}:[0-9]{2}:[0-9]{2}"

    @property
    def native_value(self):
        return self.current

    async def async_set_value(self, value):
        await self.change(value)

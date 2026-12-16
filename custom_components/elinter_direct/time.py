"""Start times on the inverter's local clock."""

from datetime import time

from homeassistant.components.time import TimeEntity
from homeassistant.exceptions import ServiceValidationError

from .control_entity import ControlEntity, setup_controls

PARALLEL_UPDATES = 1


async def async_setup_entry(hass, entry, async_add_entities):
    setup_controls(hass, entry, async_add_entities, "time", TimerStart)


class TimerStart(ControlEntity, TimeEntity):
    @property
    def native_value(self):
        return time.fromisoformat(self.current) if self.current is not None else None

    async def async_set_value(self, value):
        if value.second or value.microsecond:
            raise ServiceValidationError("Use whole minutes")
        await self.change(value.strftime("%H:%M"))

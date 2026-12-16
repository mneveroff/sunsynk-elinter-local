"""Single-phase inverter switches."""

from homeassistant.components.switch import SwitchEntity

from .control_entity import ControlEntity, setup_controls

PARALLEL_UPDATES = 1


async def async_setup_entry(hass, entry, async_add_entities):
    setup_controls(hass, entry, async_add_entities, "switch", InverterSwitch)


class InverterSwitch(ControlEntity, SwitchEntity):
    @property
    def is_on(self):
        return self.current

    async def async_turn_on(self, **kwargs):
        await self.change(True)

    async def async_turn_off(self, **kwargs):
        await self.change(False)

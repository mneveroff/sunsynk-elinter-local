"""Read local inverter measurements from an E-Linter logger."""

import logging
from datetime import timedelta

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .api import CannotConnect, ElinterClient, WrongInverter
from .const import DEFAULT_INTERVAL, DOMAIN
from .protocol import ProtocolError

CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)
PLATFORMS = [Platform.SENSOR]


class InverterCoordinator(DataUpdateCoordinator):
    """Publish all sensors together after a successful read."""

    def __init__(self, hass, entry):
        self.client = ElinterClient(async_get_clientsession(hass), **entry.data)
        self.interval = entry.options.get("poll_interval", DEFAULT_INTERVAL)
        self.failures = 0
        super().__init__(
            hass,
            logging.getLogger(__name__),
            name=DOMAIN,
            config_entry=entry,
            update_interval=timedelta(seconds=self.interval),
            always_update=False,
        )

    async def _async_update_data(self):
        try:
            _, values = await self.client.snapshot(self.config_entry.unique_id)
        except (CannotConnect, TimeoutError, ProtocolError, WrongInverter) as err:
            self.failures = min(self.failures + 1, 4)
            self.update_interval = timedelta(
                seconds=min(600, self.interval * 2**self.failures)
            )
            raise UpdateFailed(str(err) or "Logger read timed out") from err
        self.failures = 0
        self.update_interval = timedelta(seconds=self.interval)
        return values


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    coordinator = InverterCoordinator(hass, entry)
    await coordinator.async_config_entry_first_refresh()
    entry.runtime_data = coordinator
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)

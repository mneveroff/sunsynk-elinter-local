"""Read local inverter measurements from an E-Linter logger."""

import logging
from datetime import timedelta

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers import issue_registry as ir
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .driver.api import CannotConnect, ElinterClient, WrongInverter
from .driver.const import DEFAULT_INTERVAL, DOMAIN
from .driver.profiles import PROFILES
from .driver.protocol import ProtocolError
from .driver.transport import logger_session

CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)
PLATFORMS = [
    Platform.SENSOR,
    Platform.BINARY_SENSOR,
    Platform.NUMBER,
    Platform.SELECT,
    Platform.SWITCH,
    Platform.TEXT,
    Platform.TIME,
]
RECOVERY_DELAYS = (5, 15)


class InverterCoordinator(DataUpdateCoordinator):
    """Publish all sensors together after a successful read."""

    def __init__(self, hass, entry):
        profile = PROFILES[entry.data["model"]]
        self.device = DeviceInfo(
            identifiers={(DOMAIN, entry.unique_id)},
            manufacturer=profile.manufacturer,
            model=profile.model,
            name=entry.title,
        )
        session = logger_session()
        entry.async_on_unload(session.close)
        self.client = ElinterClient(
            session,
            **entry.data,
            controls=entry.options.get("controls", ()),
            timer_controls=entry.options.get("timer_controls", False),
        )
        self.interval = entry.options.get("poll_interval", DEFAULT_INTERVAL)
        self.failures = 0
        self.successful_polls = 0
        self.failed_polls = 0
        super().__init__(
            hass,
            logging.getLogger(__name__),
            name=DOMAIN,
            config_entry=entry,
            update_interval=timedelta(seconds=self.interval),
            always_update=False,
        )

    def apply_readback(self):
        """Refresh dependent entities together without advancing the last full poll."""
        values = PROFILES[self.client.model].decode(self.client.registers)
        self.data = {**values, "last_report": self.data["last_report"]}
        self.async_update_listeners()

    async def _async_update_data(self):
        issue_id = f"wrong_inverter_{self.config_entry.entry_id}"
        try:
            _, values = await self.client.snapshot(self.config_entry.unique_id)
        except (CannotConnect, TimeoutError, ProtocolError, WrongInverter) as err:
            self.failed_polls += 1
            if isinstance(err, WrongInverter):
                ir.async_create_issue(
                    self.hass,
                    DOMAIN,
                    issue_id,
                    config_entry_id=self.config_entry.entry_id,
                    is_fixable=False,
                    severity=ir.IssueSeverity.ERROR,
                    translation_key="wrong_inverter",
                    translation_placeholders={"name": self.config_entry.title},
                )
            if self.failures < len(RECOVERY_DELAYS):
                delay = RECOVERY_DELAYS[self.failures]
            else:
                exponent = min(5, self.failures - len(RECOVERY_DELAYS))
                delay = min(300, self.interval * 2**exponent)
            self.failures += 1
            self.update_interval = timedelta(seconds=delay)
            raise UpdateFailed(str(err) or "Logger read timed out") from err
        self.successful_polls += 1
        ir.async_delete_issue(self.hass, DOMAIN, issue_id)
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

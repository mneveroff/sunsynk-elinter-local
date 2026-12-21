"""Read local inverter measurements from an E-Linter logger."""

import logging
from collections import deque
from datetime import UTC, datetime, timedelta
from time import monotonic

from homeassistant.config_entries import ConfigEntry, ConfigEntryState
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers import issue_registry as ir
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.event import async_track_time_change
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed
from homeassistant.util.dt import now as local_now

from .driver.api import (
    CLOCK_DRIFT_SECONDS,
    CannotConnect,
    ElinterClient,
    LoggerBusy,
    WrongInverter,
)
from .driver.const import DEFAULT_INTERVAL, DOMAIN, SUNSYNK
from .driver.controls import Unconfirmed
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
BUSY_HOLD_SECONDS = 60


class InverterCoordinator(DataUpdateCoordinator):
    """Refresh live power between complete snapshots on compatible loggers."""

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
            grouped=True,
            on_snapshot_busy=self._hold_readings,
            controls=entry.options.get("controls", ()),
            sync_clock=entry.options.get("sync_clock", False),
            timer_controls=entry.options.get("timer_controls", False),
        )
        self.interval = entry.options.get("poll_interval", DEFAULT_INTERVAL)
        self.live_interval = 0
        if entry.data["model"] == SUNSYNK and self.interval == DEFAULT_INTERVAL:
            self.live_interval = int(entry.options.get("live_interval", "10"))
        self.last_clock_check = None
        self.next_full = 0.0
        self.last_read = None
        self._busy_expiry = None
        self.held_polls = 0
        entry.async_on_unload(self._cancel_hold)
        self.full_polls = 0
        self.recent_reads = deque(maxlen=90)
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

    @property
    def holding_readings(self):
        return self._busy_expiry is not None

    def _cancel_hold(self):
        if self._busy_expiry is not None:
            self._busy_expiry.cancel()
            self._busy_expiry = None

    def _expire_hold(self):
        self._busy_expiry = None
        self.async_set_update_error(UpdateFailed("Logger still busy. Readings expired"))

    def _hold_readings(self):
        if not self.last_update_success or self.last_read is None:
            return False
        deadline = self.last_read + BUSY_HOLD_SECONDS
        if self.hass.loop.time() >= deadline:
            self._cancel_hold()
            self._expire_hold()
            return False
        if not self.holding_readings:
            self._busy_expiry = self.hass.loop.call_at(deadline, self._expire_hold)
            if self.client.enabled:
                self.async_update_listeners()
        return True

    def apply_readback(self):
        """Refresh dependent entities together without advancing the last full poll."""
        values = PROFILES[self.client.model].decode(self.client.registers)
        self.data = {**values, "last_report": self.data["last_report"]}
        self.async_update_listeners()

    async def async_sync_clock(self, now: datetime):
        """Check once at local noon. A missed check waits until the next day."""
        entry = self.config_entry
        today = now.date().isoformat()
        if self.last_clock_check and self.last_clock_check["date"] == today:
            return

        def ready():
            return (
                entry.state is ConfigEntryState.LOADED
                and entry.runtime_data is self
                and entry.options.get("sync_clock") is True
                and self.last_update_success
                and not self.failures
                and not self.holding_readings
                and self.client.last_full is not None
            )

        start = monotonic()
        check = self.last_clock_check = {"date": today, "outcome": "checking"}
        try:
            drift = await self.client.sync_clock(
                entry.unique_id, local_now, ready=ready
            )
        except Unconfirmed:
            check["outcome"] = "unconfirmed"
            self.logger.warning("Clock change unconfirmed. Check the inverter clock")
            self.async_update_listeners()
            await self.async_request_refresh()
        except PermissionError:
            check["outcome"] = "skipped"
        except (CannotConnect, WrongInverter, ProtocolError, ValueError, TimeoutError):
            check["outcome"] = "read_failed"
            self.logger.warning("Daily clock check failed. No change sent")
        else:
            corrected = abs(drift) > CLOCK_DRIFT_SECONDS
            check["outcome"] = "corrected" if corrected else "within_tolerance"
            if corrected and ready():
                self.apply_readback()
        finally:
            check["duration_ms"] = round((monotonic() - start) * 1000)

    async def _async_update_data(self):
        issue_id = f"wrong_inverter_{self.config_entry.entry_id}"
        start = monotonic()
        previous = self.client.last_full
        live = self.client.grouped and start < self.next_full - self.live_interval / 2
        try:
            if live:
                _, values = await self.client.snapshot(
                    self.config_entry.unique_id, live=True
                )
            else:
                _, values = await self.client.snapshot(self.config_entry.unique_id)
        except (CannotConnect, TimeoutError, ProtocolError, WrongInverter) as err:
            self.next_full = 0.0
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
            if isinstance(err, LoggerBusy) and self._hold_readings():
                self.held_polls += 1
                return self.data
            self._cancel_hold()
            raise UpdateFailed(str(err) or "Logger read timed out") from err
        self._cancel_hold()
        self.last_read = self.hass.loop.time()
        self.successful_polls += 1
        ir.async_delete_issue(self.hass, DOMAIN, issue_id)
        self.failures = 0
        now = monotonic()
        full = not live or self.client.last_full != previous
        self.recent_reads.append(
            (datetime.now(UTC).isoformat(timespec="milliseconds"), full)
        )
        if full:
            self.full_polls += 1
        delay = self.interval
        if self.client.grouped and self.live_interval and self.client.last_full:
            # HA rounds timers to a whole second. Keep each slot on the same grid.
            half = self.live_interval / 2
            if full:
                if self.next_full and abs(start - self.next_full) < half:
                    self.next_full += self.interval
                else:
                    self.next_full = start + self.interval
                if self.next_full < now + half:
                    self.next_full = now + self.interval
            target = self.next_full
            while target - self.live_interval >= now + half:
                target -= self.live_interval
            delay = max(1, target - now)
        self.update_interval = timedelta(seconds=delay)
        return values


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    coordinator = InverterCoordinator(hass, entry)
    await coordinator.async_config_entry_first_refresh()
    entry.runtime_data = coordinator
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    if coordinator.client.clock_sync_enabled:
        entry.async_on_unload(
            async_track_time_change(
                hass, coordinator.async_sync_clock, hour=12, minute=0, second=0
            )
        )
    return True


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)

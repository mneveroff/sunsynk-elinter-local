"""Exercise both profiles with a real, temporary HA registry and simulated data."""

import asyncio
import re
import tempfile
import unittest
from datetime import UTC, datetime
from pathlib import Path
from unittest.mock import Mock, patch

import yaml
from homeassistant import bootstrap, config_entries, core, loader
from homeassistant.helpers import issue_registry as ir
from homeassistant.helpers.event import (
    async_track_state_change_event,
    async_track_time_change,
)
from logger_sim import PAIR, Logger

from custom_components.elinter_direct.diagnostics import (
    async_get_config_entry_diagnostics,
)
from custom_components.elinter_direct.driver.api import (
    CannotConnect,
    ElinterClient,
    InvalidEnvelope,
    LoggerBusy,
    WrongInverter,
)
from custom_components.elinter_direct.driver.const import DOMAIN, SOLARK, SUNSYNK
from custom_components.elinter_direct.driver.controls import CONTROLS, POWER_KEYS
from custom_components.elinter_direct.driver.profiles import PROFILES


class Setup(unittest.IsolatedAsyncioTestCase):
    async def test_pair_and_reload(self):
        with tempfile.TemporaryDirectory() as path:
            hass = core.HomeAssistant(path)
            loader.async_setup(hass)
            hass.config.skip_pip = True
            hass.config_entries = config_entries.ConfigEntries(hass, {})
            await loader.async_get_custom_components(hass)
            await bootstrap.async_load_base_functionality(hass)
            from homeassistant.setup import async_setup_component

            await async_setup_component(hass, "network", {})
            try:
                read = ElinterClient.snapshot
                with patch.object(ElinterClient, "snapshot", autospec=True) as snap:
                    for index, model in enumerate((SUNSYNK, SOLARK), 1):
                        data = PROFILES[model].decode(dict.fromkeys(range(316), 42))
                        data["last_report"] = datetime.now(UTC)
                        snap.return_value = (PAIR if model == SUNSYNK else model, data)
                        form = await hass.config_entries.flow.async_init(
                            DOMAIN, context={"source": "user"}
                        )
                        opts = {
                            "host": f"192.0.2.{index}",
                            "model": model,
                            "address": 1,
                        }
                        result = await hass.config_entries.flow.async_configure(
                            form["flow_id"], opts
                        )
                        self.assertEqual(result["type"], "create_entry", result)
                        entry = result["result"]
                        await hass.async_block_till_done()
                        self.assertEqual(
                            entry.state, config_entries.ConfigEntryState.LOADED
                        )
                        sensors = [
                            state
                            for state in hass.states.async_all()
                            if state.domain in ("sensor", "binary_sensor")
                            if PROFILES[model].manufacturer.lower().replace("-", "_")
                            in state.entity_id
                        ]
                        self.assertEqual(len(sensors), len(data), sensors)
                        duplicate = await hass.config_entries.flow.async_init(
                            DOMAIN, context={"source": "user"}, data=opts
                        )
                        self.assertEqual(duplicate["reason"], "already_configured")
                        coordinator = entry.runtime_data
                        diagnostic = await async_get_config_entry_diagnostics(
                            hass, entry
                        )
                        self.assertTrue(diagnostic["last_poll_ok"])
                        self.assertEqual(diagnostic["successful_polls"], 1)
                        self.assertEqual(diagnostic["failed_polls"], 0)
                        self.assertEqual(diagnostic["damaged_frames"], 0)
                        self.assertEqual(diagnostic["busy_responses"], 0)
                        self.assertEqual(diagnostic["busy_recoveries"], 0)
                        self.assertNotIn(opts["host"], repr(diagnostic))
                        self.assertNotIn("unique_id", diagnostic)
                        self.assertEqual(len(sensors), 64 if model == SUNSYNK else 33)
                        if model == SUNSYNK:
                            self.check_examples(
                                {sensor.entity_id for sensor in sensors}
                            )
                            timer = hass.states.get(
                                "sensor.sunsynk_e_linter_direct_timer"
                            )
                            self.assertEqual(len(timer.attributes["slots"]), 6)
                            self.assertIn(
                                "sensor.sunsynk_e_linter_direct_grid_current",
                                hass.states.async_entity_ids(),
                            )
                        snap.side_effect = CannotConnect("test outage")
                        await entry.runtime_data.async_refresh()
                        self.assertTrue(
                            all(
                                hass.states.get(s.entity_id).state == "unavailable"
                                for s in sensors
                            )
                        )
                        self.assertEqual(coordinator.update_interval.total_seconds(), 5)
                        snap.side_effect = InvalidEnvelope("logger not ready")
                        await coordinator.async_refresh()
                        self.assertEqual(
                            coordinator.update_interval.total_seconds(), 15
                        )
                        self.assertFalse(coordinator.last_update_success)
                        snap.side_effect = None
                        await coordinator.async_refresh()
                        self.assertTrue(coordinator.last_update_success)
                        self.assertEqual(
                            coordinator.update_interval.total_seconds(), 30
                        )
                        snap.side_effect = CannotConnect("extended outage")
                        for delay in (5, 15, 30, 60, 120, 240, 300, 300):
                            await coordinator.async_refresh()
                            self.assertEqual(
                                coordinator.update_interval.total_seconds(), delay
                            )
                        snap.side_effect = WrongInverter("address changed")
                        await coordinator.async_refresh()
                        issue_id = f"wrong_inverter_{entry.entry_id}"
                        registry = ir.async_get(hass)
                        self.assertIsNotNone(registry.async_get_issue(DOMAIN, issue_id))
                        snap.side_effect = None
                        await entry.runtime_data.async_refresh()
                        self.assertTrue(
                            all(
                                hass.states.get(s.entity_id).state != "unavailable"
                                for s in sensors
                            )
                        )
                        self.assertEqual(
                            coordinator.update_interval.total_seconds(), 30
                        )
                        self.assertIsNone(registry.async_get_issue(DOMAIN, issue_id))
                        self.assertEqual(coordinator.failed_polls, 11)
                        self.assertEqual(coordinator.successful_polls, 3)
                        self.assertFalse(hass.states.async_all("number"))
                        if model == SUNSYNK:
                            log = Logger()
                            coordinator.client._exchange = log.exchange
                            snap.side_effect = read
                            with patch(
                                "custom_components.elinter_direct.monotonic"
                            ) as clock:
                                for start, reads in (
                                    (0, 3),
                                    (10, 5),
                                    (20, 7),
                                    (30, 10),
                                ):
                                    clock.side_effect = [start, start + 1]
                                    await coordinator.async_refresh()
                                    self.assertTrue(coordinator.last_update_success)
                                    self.assertEqual(log.reads, reads)
                                    self.assertEqual(
                                        coordinator.update_interval.total_seconds(), 9
                                    )
                                self.assertEqual(
                                    [f for _, f in list(coordinator.recent_reads)[-4:]],
                                    [True, False, False, True],
                                )
                                # A callback 1.7 seconds early must replace the full read,
                                # not add an extra live read just before it.
                                for start, delay in (
                                    (39.5, 9.5),
                                    (49.5, 9.5),
                                    (58.3, 10.7),
                                ):
                                    clock.side_effect = [start, start + 1]
                                    await coordinator.async_refresh()
                                    self.assertAlmostEqual(
                                        coordinator.update_interval.total_seconds(),
                                        delay,
                                    )
                                self.assertTrue(coordinator.recent_reads[-1][1])
                                self.assertEqual(log.reads, 17)
                                entity = "sensor.sunsynk_e_linter_direct_inverter_time"
                                times = [hass.states.get(entity).state]

                                @core.callback
                                def track_time(event, times=times):
                                    if new := event.data["new_state"]:
                                        times.append(new.state)

                                remove = async_track_state_change_event(
                                    hass, entity, track_time
                                )
                                log.registers[184] = 150
                                clock.side_effect = [70]
                                await coordinator.async_refresh()
                                self.assertFalse(coordinator.last_update_success)
                                log.registers[184] = 70
                                log.registers[24] = 0x0A05
                                clock.side_effect = [75, 76]
                                await coordinator.async_refresh()
                                self.assertTrue(coordinator.last_update_success)
                                self.assertTrue(coordinator.recent_reads[-1][1])
                                self.assertEqual(log.reads, 22)
                            await hass.async_block_till_done()
                            self.assertEqual(
                                times,
                                [
                                    "2026-01-02 03:04:05",
                                    "unavailable",
                                    "2026-01-02 03:10:05",
                                ],
                            )
                            times.clear()
                            log = Logger()
                            log.registers[24] = 0x1005
                            entry_title = entry.title

                            async def simulate(client, expected_id=None, log=log):
                                client._exchange = log.exchange
                                return await client._read_snapshot(PAIR)

                            snap.side_effect = simulate
                            options = await hass.config_entries.options.async_init(
                                entry.entry_id
                            )
                            result = await hass.config_entries.options.async_configure(
                                options["flow_id"],
                                {
                                    "poll_interval": 30,
                                    "timer_controls": True,
                                    "controls": sorted(CONTROLS.keys() - POWER_KEYS),
                                },
                            )
                            self.assertEqual(result["type"], "create_entry", result)
                            await hass.async_block_till_done()
                            remove()
                            self.assertEqual(
                                [t for t in times if t != "unavailable"],
                                ["2026-01-02 03:16:05"],
                            )
                            self.assertEqual(entry_title, entry.title)
                            platforms = ("number", "time", "select", "switch", "text")
                            states = [
                                s
                                for kind in platforms
                                for s in hass.states.async_all(kind)
                            ]
                            self.assertEqual(72, len(states), states)
                            self.assertFalse(
                                [
                                    s
                                    for s in states
                                    if s.state in ("unknown", "unavailable")
                                ]
                            )
                            await self.check_busy(
                                hass, entry, snap, simulate, states, log
                            )
                            for kind, action, part, payload, expected in [
                                (
                                    "number",
                                    "set_value",
                                    "programme_4_power",
                                    {"value": 3999},
                                    "3999",
                                ),
                                (
                                    "time",
                                    "set_value",
                                    "programme_4_start",
                                    {"time": "13:15:00"},
                                    "13:15:00",
                                ),
                                (
                                    "select",
                                    "select_option",
                                    "programme_4_charge_source",
                                    {"option": "Allow Grid"},
                                    "Allow Grid",
                                ),
                                ("switch", "turn_on", "programme_4_sell", {}, "on"),
                                (
                                    "text",
                                    "set_value",
                                    "inverter_local_clock",
                                    {"value": "2026-02-02 22:10:00"},
                                    "2026-02-02 22:10:00",
                                ),
                            ]:
                                entity = next(
                                    s.entity_id for s in states if part in s.entity_id
                                )
                                await hass.services.async_call(
                                    kind,
                                    action,
                                    dict(entity_id=entity, **payload),
                                    blocking=True,
                                )
                                self.assertEqual(
                                    hass.states.get(entity).state, expected
                                )
                            self.assertEqual(len(log.writes), 5)
                            cancel = await self.check_daily_sync(hass, entry, log)
                            snap.side_effect = None

                        options = await hass.config_entries.options.async_init(
                            entry.entry_id
                        )
                        self.assertEqual(
                            "sync_clock" in options["data_schema"].schema,
                            model == SUNSYNK,
                        )
                        await hass.config_entries.options.async_configure(
                            options["flow_id"],
                            {
                                "poll_interval": 60,
                                **(
                                    {
                                        "timer_controls": False,
                                        "controls": [],
                                        "sync_clock": False,
                                    }
                                    if model == SUNSYNK
                                    else {}
                                ),
                            },
                        )
                        await hass.async_block_till_done()
                        if model == SUNSYNK:
                            cancel.assert_called_once_with()
                            self.assertFalse(
                                entry.runtime_data.client.clock_sync_enabled
                            )
                        self.assertTrue(coordinator.client.session.closed)
                        self.assertEqual(entry.runtime_data.interval, 60)
                        active_session = entry.runtime_data.client.session
                        self.assertFalse(active_session.closed)
                        self.assertFalse(hass.states.async_all("number"))
                        self.assertTrue(
                            await hass.config_entries.async_unload(entry.entry_id)
                        )
                        self.assertTrue(active_session.closed)
            finally:
                await hass.async_stop(force=True)

    async def check_daily_sync(self, hass, entry, log):
        module = "custom_components.elinter_direct"
        options = await hass.config_entries.options.async_init(entry.entry_id)
        cancel = Mock()

        def track(*args, **kwargs):
            cancel.side_effect = async_track_time_change(*args, **kwargs)
            return cancel

        with patch(f"{module}.async_track_time_change", side_effect=track) as schedule:
            await hass.config_entries.options.async_configure(
                options["flow_id"],
                {
                    "poll_interval": 30,
                    "sync_clock": True,
                    "timer_controls": False,
                    "controls": [],
                },
            )
            await hass.async_block_till_done()
        coord = entry.runtime_data
        schedule.assert_called_once_with(
            hass, coord.async_sync_clock, hour=12, minute=0, second=0
        )
        self.assertFalse(coord.client.enabled)
        self.assertFalse(hass.states.async_all("text"))
        self.assertEqual(len(log.writes), 5)
        report = coord.data["last_report"]
        noon = datetime(2026, 2, 3, 12, tzinfo=UTC)
        with patch(f"{module}.local_now", return_value=noon):
            await coord.async_sync_clock(noon)
            await coord.async_sync_clock(noon)
        self.assertEqual(len(log.writes), 6)
        self.assertEqual(log.writes[-1][0], 22)
        self.assertEqual(coord.data["last_report"], report)
        self.assertEqual(
            hass.states.get("sensor.sunsynk_e_linter_direct_inverter_time").state,
            "2026-02-03 12:00:00",
        )
        diagnostics = await async_get_config_entry_diagnostics(hass, entry)
        self.assertEqual(diagnostics["last_clock_check"]["outcome"], "corrected")
        coord.failures = 1
        await coord.async_sync_clock(noon.replace(day=4))
        self.assertEqual(coord.last_clock_check["outcome"], "skipped")
        self.assertEqual(len(log.writes), 6)
        coord.failures = 0
        with (
            patch(f"{module}.local_now", return_value=noon.replace(day=5)),
            patch.object(
                coord.client, "_identity", side_effect=[PAIR, WrongInverter()]
            ),
            self.assertLogs(module, level="WARNING"),
            patch.object(coord, "async_request_refresh") as refresh,
        ):
            await coord.async_sync_clock(noon.replace(day=5))
            await coord.async_sync_clock(noon.replace(day=5))
            refresh.assert_awaited_once()
        self.assertEqual(coord.last_clock_check["outcome"], "unconfirmed")
        self.assertEqual(len(log.writes), 7)
        return cancel

    async def check_busy(self, hass, entry, snap, simulate, controls, log):
        coord = entry.runtime_data
        report = "sensor.sunsynk_e_linter_direct_last_report"
        grid = "binary_sensor.sunsynk_e_linter_direct_grid_connected"
        previous = hass.states.get(report)
        previous_grid = hass.states.get(grid).state
        reads = list(coord.recent_reads)
        snap.side_effect = LoggerBusy("busy")
        await coord.async_refresh()
        self.assertEqual(hass.states.get(report), previous)
        self.assertEqual(hass.states.get(grid).state, previous_grid)
        self.assertEqual(list(coord.recent_reads), reads)
        self.assertEqual(coord.update_interval.total_seconds(), 5)
        diag = await async_get_config_entry_diagnostics(hass, entry)
        self.assertFalse(diag["last_poll_ok"])
        self.assertTrue(diag["holding_readings"])
        self.assertEqual(diag["failed_polls"], 1)
        self.assertEqual(diag["held_polls"], 1)
        self.assertTrue(
            all(hass.states.get(s.entity_id).state == "unavailable" for s in controls)
        )
        power = next(
            s.entity_id for s in controls if "programme_4_power" in s.entity_id
        )
        with patch.object(coord.client, "set_control") as write:
            await hass.services.async_call(
                "number",
                "set_value",
                {"entity_id": power, "value": 3999},
                blocking=True,
            )
        write.assert_not_awaited()
        self.assertFalse(log.writes)
        expiry = coord._busy_expiry
        self.assertAlmostEqual(expiry.when() - coord.last_read, 60)
        await coord.async_refresh()
        self.assertIs(expiry, coord._busy_expiry)
        self.assertEqual(coord.update_interval.total_seconds(), 15)
        snap.side_effect = simulate
        await coord.async_refresh()
        self.assertTrue(expiry.cancelled())
        self.assertTrue(coord.recent_reads[-1][1])
        self.assertTrue(
            all(hass.states.get(s.entity_id).state != "unavailable" for s in controls)
        )

        # A real error ends the grace period. A later busy reply cannot restore it.
        snap.side_effect = LoggerBusy("busy")
        await coord.async_refresh()
        snap.side_effect = CannotConnect("disconnected")
        await coord.async_refresh()
        self.assertEqual(hass.states.get(report).state, "unavailable")
        snap.side_effect = LoggerBusy("busy")
        await coord.async_refresh()
        self.assertEqual(hass.states.get(report).state, "unavailable")
        snap.side_effect = simulate
        await coord.async_refresh()

        # A busy response after a long pause must not revive old readings.
        coord.last_read = hass.loop.time() - 61
        snap.side_effect = LoggerBusy("busy")
        await coord.async_refresh()
        self.assertFalse(coord.holding_readings)
        self.assertEqual(hass.states.get(report).state, "unavailable")
        snap.side_effect = simulate
        await coord.async_refresh()

        # Expire at the original deadline even if a retry is still in flight.
        coord.last_read = hass.loop.time() - 59.95
        snap.side_effect = LoggerBusy("busy")
        await coord.async_refresh()
        self.assertTrue(coord.holding_readings)
        started = asyncio.Event()
        resume = asyncio.Event()

        async def slow(client, expected_id):
            started.set()
            await resume.wait()
            return await simulate(client, expected_id)

        snap.side_effect = slow
        retry = asyncio.create_task(coord.async_refresh())
        try:
            await asyncio.wait_for(started.wait(), 2)
            await asyncio.sleep(0.1)
            self.assertEqual(hass.states.get(report).state, "unavailable")
            self.assertFalse(coord.holding_readings)
        finally:
            resume.set()
            await retry
        self.assertTrue(coord.last_update_success)
        self.assertNotEqual(hass.states.get(report).state, "unavailable")
        snap.side_effect = simulate

    def check_examples(self, entities):
        for example in (Path(__file__).resolve().parents[1] / "examples").glob(
            "*.yaml"
        ):
            with self.subTest(example=example.name):
                text = example.read_text()
                self.assertTrue(yaml.safe_load(text))
                used = set(re.findall(r"(?:binary_)?sensor\.sunsynk_\w+", text))
                self.assertTrue(used)
                self.assertFalse(used - entities, used - entities)

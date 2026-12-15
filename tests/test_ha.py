"""Exercise both profiles with a real, temporary HA registry and simulated data."""

import re
import tempfile
import unittest
from datetime import UTC, datetime
from pathlib import Path
from unittest.mock import patch

import yaml
from homeassistant import bootstrap, config_entries, core, loader
from homeassistant.helpers import issue_registry as ir

from custom_components.elinter_direct.api import (
    CannotConnect,
    ElinterClient,
    InvalidEnvelope,
    WrongInverter,
)
from custom_components.elinter_direct.const import DOMAIN, SOLARK, SUNSYNK
from custom_components.elinter_direct.diagnostics import (
    async_get_config_entry_diagnostics,
)
from custom_components.elinter_direct.profiles import PROFILES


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
                with patch.object(ElinterClient, "snapshot", autospec=True) as snap:
                    for index, model in enumerate((SUNSYNK, SOLARK), 1):
                        data = PROFILES[model].decode(dict.fromkeys(range(316), 42))
                        data["last_report"] = datetime.now(UTC)
                        snap.return_value = (model, data)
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
                        options = await hass.config_entries.options.async_init(
                            entry.entry_id
                        )
                        await hass.config_entries.options.async_configure(
                            options["flow_id"], {"poll_interval": 60}
                        )
                        await hass.async_block_till_done()
                        self.assertEqual(entry.runtime_data.interval, 60)
                        self.assertTrue(
                            await hass.config_entries.async_unload(entry.entry_id)
                        )
            finally:
                await hass.async_stop(force=True)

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

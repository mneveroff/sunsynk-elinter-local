"""Exercise both profiles with a real, temporary HA registry and simulated data."""

import tempfile
import unittest
from unittest.mock import patch

from homeassistant import bootstrap, config_entries, core, loader

from custom_components.elinter_direct.api import CannotConnect, ElinterClient
from custom_components.elinter_direct.const import DOMAIN, SOLARK, SUNSYNK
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
                        data = PROFILES[model].decode(dict.fromkeys(range(200), 42))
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
                            for state in hass.states.async_all("sensor")
                            if PROFILES[model].manufacturer.lower().replace("-", "_")
                            in state.entity_id
                        ]
                        self.assertEqual(len(sensors), len(data), sensors)
                        duplicate = await hass.config_entries.flow.async_init(
                            DOMAIN, context={"source": "user"}, data=opts
                        )
                        self.assertEqual(duplicate["reason"], "already_configured")
                        snap.side_effect = CannotConnect("test outage")
                        await entry.runtime_data.async_refresh()
                        self.assertTrue(
                            all(
                                hass.states.get(s.entity_id).state == "unavailable"
                                for s in sensors
                            )
                        )
                        snap.side_effect = None
                        await entry.runtime_data.async_refresh()
                        self.assertTrue(
                            all(
                                hass.states.get(s.entity_id).state != "unavailable"
                                for s in sensors
                            )
                        )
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

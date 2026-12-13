"""Exercise the logger-to-MQTT boundary without sockets or a broker."""
import json
import unittest
from unittest.mock import patch

from elinter_local import Service, decode_rt, discovery
from test_measurements import make_report


class MQTTTests(unittest.TestCase):
    def test_disable_recording(self):
        with patch("elinter_local.KEEP_DAYS", 0), patch("builtins.open") as file:
            Service.raw_log(None, 51100, "demo", b"demo")
            file.assert_not_called()

    def test_signs_and_summary(self):
        for power, grid in ((-1200, 1320), (400, -180), (0, 0)):
            with self.subTest(power=power, grid=grid):
                state = decode_rt(make_report({268: power, 232: grid, 260: 21, 262: 95}))
                self.assertEqual(state["pv_power"], 116)
                self.assertEqual(state["inverter_time"], "2028-07-19 16:10:09")
                self.assertEqual(state["battery_charge_power"], max(0, -power))
                self.assertEqual(state["battery_discharge_power"], max(0, power))
                self.assertEqual(state["grid_import_power"], max(0, grid))
                self.assertEqual(state["grid_export_power"], max(0, -grid))
                json.dumps(state, allow_nan=False)

    def test_discovery_matches_payload(self):
        state = decode_rt(make_report({276: 1}))
        entries = [info for _, info in discovery("DEMO000001")
                   if info["state_topic"].endswith("/realtime/state")]
        self.assertEqual(len(entries), 35)
        self.assertEqual(len({item["unique_id"] for item in entries}), len(entries))
        for item in entries:
            field = item["value_template"].split("value_json.")[1].split()[0]
            self.assertIn(field, state)

    def test_partial_tcp_read_and_multiple_frames(self):
        packet = make_report({256: 61})
        buf = bytearray(packet[:140])
        self.assertEqual(Service.split(buf), [])
        buf.extend(packet[140:] + packet)
        self.assertEqual(Service.split(buf), [packet, packet])
        self.assertEqual(buf, b"")

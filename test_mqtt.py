"""Exercise the logger-to-MQTT boundary without sockets or a broker."""
import json
import unittest
from unittest.mock import Mock, patch

from elinter_local import Service, decode_rt, discovery
from test_measurements import make_report


class MQTTTests(unittest.TestCase):
    def test_freshness_after_connect(self):
        service = Service.__new__(Service)
        service.serial = None
        service.cli = Mock()
        service.on_connect(service.cli, None, {}, Mock(is_failure=False))
        self.assertEqual((service.t_rt, service.t_set), (0, 0))
        self.assertEqual([call.args for call in service.cli.publish.call_args_list], [
            ("sunsynk/realtime/availability", "offline"),
            ("sunsynk/settings/availability", "offline"),
            ("sunsynk/status", "online")])
        for stream in ("realtime", "settings"):
            service.cli.reset_mock()
            service.cli.publish.return_value.rc = 0
            self.assertEqual(service.publish_report(stream, {}, 42), 42)
            state, available = service.cli.publish.call_args_list
            self.assertEqual(state.args[0], f"sunsynk/{stream}/state")
            self.assertEqual(json.loads(state.args[1])["received_at"], "1970-01-01T00:00:42Z")
            self.assertEqual(available.args, (f"sunsynk/{stream}/availability", "online"))
            service.cli.reset_mock()
            service.cli.publish.return_value.rc = 4
            self.assertEqual(service.publish_report(stream, {}, 43), 0)
            self.assertEqual(service.cli.publish.call_count, 1)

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
        state["received_at"] = "2028-07-19T15:10:11Z"
        entries = [info for _, info in discovery("DEMO000001")
                   if info["state_topic"].endswith("/realtime/state")]
        self.assertEqual(len(entries), 36)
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

class ProgressTests(unittest.TestCase):
    @patch("elinter_local.log")
    def test_wait_then_ready_once(self, log):
        service = Service.__new__(Service)
        service.cli = Mock()
        service.cli.publish.return_value.rc = 0
        service.serial = None
        service.on_connect(service.cli, None, {}, Mock(is_failure=False))
        self.assertIn("Waiting", log.call_args.args[0])
        service.t_set = service.publish_report("settings", {}, 1000)
        self.assertIn("Waiting for measurements", log.call_args.args[0])
        service.t_rt = service.publish_report("realtime", {}, 1001)
        self.assertIn("ready", log.call_args.args[0])
        log.reset_mock()
        service.publish_report("realtime", {}, 1002)
        log.assert_not_called()

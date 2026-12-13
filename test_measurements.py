# SPDX-License-Identifier: MIT
import unittest
from datetime import datetime

from measurements import measurements


def make_report(values):
    buf = bytearray(310)
    buf[:5] = bytes.fromhex("a50e010902")
    buf[9:11] = bytes.fromhex("012b")
    buf[37:43] = bytes((28, 7, 19, 16, 10, 9))
    for offset, count in values.items():
        buf[offset:offset + 2] = (count & 65535).to_bytes(2, "big")
    return bytes(buf)


class MeasurementTests(unittest.TestCase):
    def test_channels_and_units(self):
        packet = make_report({
            82: 11, 86: 22, 94: 33, 96: 4912, 100: 44, 108: 55, 118: 1278,
            120: 1429, 130: 66, 156: 2250, 158: 25, 160: 2129, 162: 34,
            188: 2324, 196: 2331, 208: 123, 210: 987, 216: 234, 232: 811,
            238: -300, 244: 511, 252: 992, 254: 5000, 256: 62, 260: 563,
            262: 724, 268: -200, 270: -400, 272: 4943, 276: 3,
        })
        self.assertEqual(measurements(packet), {
            "device_time": datetime(2028, 7, 19, 16, 10, 9),
            "battery_current": -4.0, "battery_power": -200, "battery_soc": 62,
            "battery_temperature": -0.8, "battery_voltage": 50.0,
            "dc_transformer_temperature": 27.8, "grid_connected": 3,
            "grid_ct_power": 811, "grid_current": 1.23, "grid_frequency": 49.12,
            "grid_voltage": 232.4, "inverter_current": 2.34, "inverter_power": -300,
            "inverter_voltage": 233.1, "load_frequency": 49.43, "load_power": 511,
            "pv1_current": 2.5, "pv1_power": 563, "pv1_voltage": 225.0,
            "pv2_current": 3.4, "pv2_power": 724, "pv2_voltage": 212.9,
            "radiator_temperature": 42.9, "total_battery_charge": 1.1,
            "total_battery_discharge": 2.2, "total_grid_export": 4.4,
            "total_grid_import": 3.3, "total_load_energy": 5.5, "total_pv_energy": 6.6,
        })

    def test_unsigned_counter_pairs(self):
        packet = make_report({82: 65535, 84: 1, 88: 2, 94: 17, 96: 4980, 98: 3,
                              102: 4, 110: 5, 130: 65535, 132: 65535})
        result = measurements(packet)
        self.assertEqual(result["total_battery_charge"], 13107.1)
        self.assertEqual(result["total_battery_discharge"], 13107.2)
        self.assertEqual(result["total_grid_import"], 19662.5)
        self.assertEqual(result["total_grid_export"], 26214.4)
        self.assertEqual(result["total_load_energy"], 32768)
        self.assertEqual(result["total_pv_energy"], 429496729.5)

    def test_sign_boundary_and_invalid_frame(self):
        result = measurements(make_report({232: 32768, 238: 32767, 268: 65535, 270: 250}))
        self.assertEqual(result["grid_ct_power"], -32768)
        self.assertEqual(result["inverter_power"], 32767)
        self.assertEqual(result["battery_power"], -1)
        self.assertEqual(result["battery_current"], 2.5)
        with self.assertRaises(ValueError):
            measurements(b"")

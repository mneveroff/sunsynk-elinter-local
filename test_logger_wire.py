# SPDX-License-Identifier: MIT
import unittest
from datetime import datetime

from logger_wire import read_report


def synthetic_packet():
    buf = bytearray(310)
    buf[:5] = bytes.fromhex("a50e010902")
    buf[9:11] = bytes.fromhex("012b")
    buf[37:43] = bytes((24, 2, 29, 13, 16, 35))
    return buf


class WireTests(unittest.TestCase):
    def test_timestamp_and_word_boundaries(self):
        buf = synthetic_packet()
        for pos in range(58, 288, 2):
            buf[pos:pos + 2] = (0x8000 + pos).to_bytes(2, "big")
        report = read_report(bytes(buf))
        self.assertEqual(report.device_time, datetime(2024, 2, 29, 13, 16, 35))
        words = report.registers
        self.assertEqual(set(words), set(range(60, 125)) | set(range(150, 200)))
        for number, offset in [(60, 58), (119, 176), (124, 186),
                               (150, 188), (190, 268), (199, 286)]:
            self.assertEqual(words[number], 0x8000 + offset)
        buf[11:37] = bytes(range(26))
        self.assertEqual(report, read_report(bytes(buf)))

    def test_invalid_envelope_or_clock(self):
        buf = synthetic_packet()
        for bad in (buf[:-1], buf + b'\0', b''):
            with self.assertRaises(ValueError):
                read_report(bad)
        for pos, value in [(0, 0), (4, 0), (10, 0), (37, 100), (38, 0),
                           (39, 30), (40, 24), (41, 60), (42, 60)]:
            bad = buf.copy()
            bad[pos] = value
            with self.assertRaises(ValueError):
                read_report(bytes(bad))

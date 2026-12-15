"""Local protocol checks. No live inverter is required."""

import struct
import unittest
from unittest.mock import AsyncMock

from custom_components.elinter_direct.api import ElinterClient, WrongInverter
from custom_components.elinter_direct.const import SOLARK, SUNSYNK
from custom_components.elinter_direct.profiles import PROFILES
from custom_components.elinter_direct.protocol import (
    ProtocolError,
    crc16,
    decode_response,
    normalize_host,
    read_frame,
)


class Reads(unittest.TestCase):
    def test_read_only(self):
        self.assertEqual(read_frame(1, 3, 5).hex(), "01030003000575c9")
        for args in ((0, 3, 5), (248, 3, 5), (1, 0, 22), (1, 65535, 2)):
            with self.assertRaises(ValueError):
                read_frame(*args)
        for profile in PROFILES.values():
            for start, count in profile.ranges:
                self.assertEqual(read_frame(1, start, count)[1], 3)

    def test_frame_validation(self):
        def frame(raw):
            return raw + struct.pack("<H", crc16(raw))

        data = bytes.fromhex("0103020005")
        self.assertEqual(decode_response(frame(data), 1, 1), [5])
        for bad in (
            b"",
            data + b"\0\0",
            frame(b"\2" + data[1:]),
            frame(b"\1\4" + data[2:]),
            frame(data[:-1]),
            frame(bytes.fromhex("018302")),
        ):
            with self.assertRaises(ProtocolError):
                decode_response(bad, 1, 1)

    def test_host(self):
        for addr in (
            "localhost",
            "127.0.0.1",
            "0.0.0.0",
            "https://example.org",
            "224.0.0.1",
            "169.254.1.1",
            "8.8.8.8",
        ):
            with self.assertRaises(ValueError):
                normalize_host(addr)

    def test_profiles(self):
        for model, scale, solar in [(SOLARK, 10, 600), (SUNSYNK, 1, 300)]:
            profile = PROFILES[model]
            registers = {
                i: 0 for start, n in profile.ranges for i in range(start, start + n)
            }
            registers.update(
                {
                    172: 65375,
                    182: 1250,
                    183: 5560,
                    184: 55,
                    186: 100,
                    187: 200,
                    188: 300,
                    190: 65526,
                    191: 65534,
                }
            )
            values = profile.decode(registers)
            self.assertEqual(values["battery_power"], -10)
            self.assertEqual(values["battery_current"], -0.02)
            self.assertEqual(values["battery_temperature"], 25)
            self.assertEqual(values["grid_ct_power"], -161 * scale)
            self.assertEqual(values["pv_power"], solar)
            self.assertEqual(len(values), len(profile.sensors))
            registers[184] = 101
            with self.assertRaises(ProtocolError):
                profile.decode(registers)

    def test_energy_high_word(self):
        r = dict.fromkeys(range(200), 0)
        r.update({78: 13, 79: 5000, 80: 1})
        v = PROFILES[SUNSYNK].decode(r)
        self.assertEqual(v["total_grid_import"], 6554.9)
        self.assertEqual(v["grid_frequency"], 50)


class Connection(unittest.IsolatedAsyncioTestCase):
    async def test_identity_before_read(self):
        for model in PROFILES:
            reader = ElinterClient(None, "192.0.2.1", model)
            identity = list(struct.unpack(">5H", b"TESTABC123"))
            if model == SUNSYNK:
                identity = [3, 0, 0] + identity
            reader._read = AsyncMock(return_value=identity)
            with self.assertRaises(WrongInverter):
                await reader.snapshot("different")
            self.assertEqual(reader._read.await_count, 1)

    async def test_partial_reads(self):
        reader = ElinterClient(None, "192.0.2.1")
        reader._read = AsyncMock(
            side_effect=[
                [3, 0, 0, *struct.unpack(">5H", b"TESTABC123")],
                [0] * 17,
                ProtocolError("truncated"),
            ]
        )
        with self.assertRaises(ProtocolError):
            await reader.snapshot()

    async def test_adapter_envelope(self):
        import json
        from unittest.mock import MagicMock

        from custom_components.elinter_direct.api import CannotConnect

        session = MagicMock()
        response = session.post.return_value.__aenter__.return_value
        response.status = 200
        data = bytes.fromhex("0103020042")
        payload = json.dumps(
            {"data": (data + struct.pack("<H", crc16(data))).hex(" ")}
        ).encode()

        async def body(content):
            yield content

        reader = ElinterClient(session, "192.0.2.1", delay=0)
        response.content.iter_chunked = MagicMock(return_value=body(payload))
        self.assertEqual(await reader._read(184, 1), [66])
        kwargs = session.post.call_args.kwargs
        self.assertFalse(kwargs["allow_redirects"])
        self.assertEqual(
            bytes.fromhex(json.loads(kwargs["data"])["data"]), read_frame(1, 184, 1)
        )
        for bad in (b"{}", b"not json", b"x" * 4097, b'{"data":"no"}'):
            response.content.iter_chunked.return_value = body(bad)
            with self.assertRaises(ProtocolError):
                await reader._read(184, 1)
        session.post.side_effect = TimeoutError
        with self.assertRaises(CannotConnect):
            await reader._read(184, 1)

    def test_ha_labels(self):
        import json
        from pathlib import Path

        base = Path(__file__).resolve().parents[1] / "custom_components/elinter_direct"
        strings = json.loads((base / "strings.json").read_text())
        self.assertEqual(
            strings, json.loads((base / "translations/en.json").read_text())
        )
        for profile in PROFILES.values():
            for spec in profile.sensors:
                self.assertIn(spec.key, strings["entity"]["sensor"])
        for spec in PROFILES[SUNSYNK].sensors:
            self.assertEqual(strings["entity"]["sensor"][spec.key]["name"], spec.name)

"""Local protocol checks. No live inverter is required."""

import struct
import unittest
from unittest.mock import AsyncMock

from custom_components.elinter_direct.driver.api import ElinterClient, WrongInverter
from custom_components.elinter_direct.driver.const import SOLARK, SUNSYNK
from custom_components.elinter_direct.driver.profiles import PROFILES
from custom_components.elinter_direct.driver.protocol import (
    ProtocolError,
    crc16,
    decode_response,
    normalize_host,
    read_frame,
)


class Reads(unittest.TestCase):
    def test_read_only(self):
        self.assertEqual(read_frame(1, 3, 5).hex(), "01030003000575c9")
        for args in ((0, 3, 5), (248, 3, 5), (1, 0, 126), (1, 65535, 2)):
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
            self.assertEqual(
                len(values) + 1, len(profile.sensors) + len(profile.binary)
            )
            registers[184] = 101
            with self.assertRaises(ProtocolError):
                profile.decode(registers)

    def test_solark_pv_is_unsigned(self):
        r = dict.fromkeys(range(200), 0)
        r.update({186: 32768, 187: 32768, 188: 32768})
        self.assertEqual(PROFILES[SOLARK].decode(r)["pv_power"], 3 * 32768)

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

        from custom_components.elinter_direct.driver.api import CannotConnect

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

    async def test_one_timeout_does_not_drop_a_poll(self):
        from custom_components.elinter_direct.driver.api import CannotConnect

        client = ElinterClient(None, "192.0.2.1", delay=0)
        serial = list(struct.unpack(">5H", b"TESTABC123"))
        calls = []

        async def read(start, count):
            calls.append(start)
            if len(calls) == 2:
                raise CannotConnect("temporary timeout")
            if start == 0:
                return [3, 0, 0, *serial]
            return [0] * count

        client._read = read
        _, values = await client.snapshot()
        self.assertEqual(values["battery_soc"], 0)
        self.assertEqual(calls[:3], [0, 70, 70])

    async def test_bounded_retries_and_no_retry_on_protocol_failure(self):
        from custom_components.elinter_direct.driver.api import CannotConnect

        for error, attempts in ((CannotConnect(), 3), (ProtocolError(), 1)):
            reader = ElinterClient(None, "192.0.2.1")
            reader._read = AsyncMock(side_effect=error)
            with self.assertRaises(type(error)):
                await reader.snapshot()
            self.assertEqual(reader._read.await_count, attempts)

    async def test_unsupported_timer_isolated(self):
        from custom_components.elinter_direct.driver.protocol import UnsupportedRange

        client = ElinterClient(None, "192.0.2.1")

        async def fetch(start, count):
            if start == 0:
                return [3, 0, 0, *struct.unpack(">5H", b"TESTABC123")]
            if start == 268:
                raise UnsupportedRange()
            return [0] * count

        client._read = AsyncMock(side_effect=fetch)
        for _ in range(2):
            _, values = await client.snapshot()
            self.assertIsNone(values["timer"])
            self.assertEqual(values["grid_import_power"], 0)
        self.assertEqual(sum(c.args[0] == 268 for c in client._read.await_args_list), 1)
        self.assertEqual(client.unsupported, {268})

    def test_sunsynk_settings(self):
        regs = dict.fromkeys(range(316), 0)
        regs.update(
            {
                16: 50000,
                22: 0x1A0C,
                23: 0x0F13,
                24: 0x012B,
                59: 2,
                103: 4096,
                106: 32768,
                172: 65526,
                190: 12,
                194: 1,
                232: 1,
                248: 255,
                250: 30,
                251: 530,
                256: 4000,
                268: 100,
                274: 5,
            }
        )
        data = PROFILES[SUNSYNK].decode(regs)
        self.assertEqual(data["inverter_time"], "2026-12-15 19:01:43")
        self.assertEqual(data["rated_power"], 5000)
        self.assertEqual(data["fault"], "F13 F64")
        self.assertEqual(data["overall_state"], "ok")
        self.assertTrue(data["use_timer"])
        self.assertEqual(
            data["timer"][0],
            {
                "start": "00:30",
                "end": "05:30",
                "power_w": 4000,
                "soc": 100,
                "grid_charge": True,
                "gen_charge": False,
                "flags_raw": 5,
            },
        )
        self.assertEqual(data["timer"][-1]["end"], "00:30")
        self.assertEqual(
            (data["grid_export_power"], data["grid_import_power"]), (10, 0)
        )
        self.assertEqual(
            (data["battery_charge_power"], data["battery_discharge_power"]), (0, 12)
        )
        regs.update({22: 65535, 250: 2360, 194: 65535, 218: 110, 314: 65535})
        data = PROFILES[SUNSYNK].decode(regs)
        for key in (
            "inverter_time",
            "timer",
            "grid_connected",
            "battery_restart_capacity",
            "battery_charge_limit_current",
        ):
            self.assertIsNone(data[key], key)

    async def test_poll_deadline_and_recovery(self):
        import asyncio
        from unittest.mock import patch

        client = ElinterClient(None, "192.0.2.1")

        async def blocked(*args):
            await asyncio.Event().wait()

        client._read = blocked
        with (
            patch("custom_components.elinter_direct.driver.api.POLL_TIMEOUT", 0.01),
            self.assertRaises(TimeoutError),
        ):
            await client.snapshot()
        self.assertFalse(client._lock.locked())

    async def test_malformed_reply_after_retry_fails_closed(self):
        from custom_components.elinter_direct.driver.api import CannotConnect

        client = ElinterClient(None, "192.0.2.1")
        client._read = AsyncMock(side_effect=[CannotConnect(), ProtocolError()])
        with self.assertRaises(ProtocolError):
            await client.snapshot()
        self.assertEqual(client.retries, 1)
        self.assertEqual(client._read.await_count, 2)

    async def test_transient_bad_http_body(self):
        import json
        from unittest.mock import MagicMock

        session = MagicMock()
        response = session.post.return_value.__aenter__.return_value
        response.status = 200

        async def body(limit):
            if session.post.call_count == 1:
                yield b"invalid"
                return
            request = bytes.fromhex(
                json.loads(session.post.call_args.kwargs["data"])["data"]
            )
            _, _, start, count = struct.unpack(">BBHH", request[:6])
            words = (
                struct.pack(">3H", 3, 0, 0) + b"TESTABC123"
                if start == 0
                else bytes(count * 2)
            )
            raw = bytes([1, 3, len(words)]) + words
            yield json.dumps(
                {"data": (raw + crc16(raw).to_bytes(2, "little")).hex()}
            ).encode()

        response.content.iter_chunked = MagicMock(side_effect=body)
        client = ElinterClient(session, "192.0.2.1", delay=0)
        _, values = await client.snapshot()
        self.assertEqual(client.retries, 1)
        self.assertEqual(values["battery_soc"], 0)

    async def test_transient_burst_and_separate_block_recover_in_same_poll(self):
        from unittest.mock import patch

        from custom_components.elinter_direct.driver.api import (
            CannotConnect,
            InvalidEnvelope,
        )

        client = ElinterClient(None, "192.0.2.1")
        failures = {0: [CannotConnect()], 230: [InvalidEnvelope(), InvalidEnvelope()]}

        async def read(start, count):
            if failures.get(start):
                raise failures[start].pop()
            if start == 0:
                return [3, 0, 0, *struct.unpack(">5H", b"TESTABC123")]
            return [0] * count

        client._read = read
        with patch(
            "custom_components.elinter_direct.driver.api.asyncio.sleep",
            new_callable=AsyncMock,
        ) as pause:
            _, values = await client.snapshot()
        self.assertEqual(client.retries, 3)
        self.assertEqual([call.args[0] for call in pause.await_args_list], [1, 1, 3])
        self.assertEqual(values["grid_charge_current"], 0)
        self.assertIn("last_report", values)

    async def test_busy_logger_gets_time_to_finish(self):
        from unittest.mock import MagicMock, patch

        session = MagicMock()
        response = session.post.return_value.__aenter__.return_value
        response.status = 200
        elapsed = 0

        async def wait(seconds):
            nonlocal elapsed
            elapsed += seconds

        async def body(limit):
            if elapsed < 10:
                yield b'{"data":"Device is BUSY"}'
            else:
                yield b'{"data":"01 03 02 00 01 79 84"}'

        response.content.iter_chunked = MagicMock(side_effect=body)
        client = ElinterClient(session, "192.0.2.1", delay=0)
        with patch("custom_components.elinter_direct.driver.api.asyncio.sleep", wait):
            self.assertEqual(await client._read_block(184, 1), [1])
        self.assertEqual(elapsed, 15)
        self.assertEqual(session.post.call_count, 3)
        self.assertEqual(client.busy_responses, 2)

    async def test_busy_restart_discards_partial_snapshot(self):
        from unittest.mock import patch

        from custom_components.elinter_direct.driver.api import (
            CannotConnect,
            LoggerBusy,
        )

        for errors, batch_attempts in (
            ([LoggerBusy()], 1),
            ([LoggerBusy(), LoggerBusy(), LoggerBusy()], 1),
            ([CannotConnect(), CannotConnect(), LoggerBusy()], 3),
        ):
            client = ElinterClient(None, "192.0.2.1")
            identities = 0
            calls = []

            async def read(start, count, errors=errors, calls=calls):
                nonlocal identities
                calls.append(start)
                if start == 0 and identities and errors:
                    raise errors.pop(0)
                if start == 0:
                    identities += 1
                    return [3, 0, 0, *struct.unpack(">5H", b"TESTABC123")]
                if start == 230 and errors:
                    raise errors.pop(0)
                return [identities] * count

            client._read = read
            with patch(
                "custom_components.elinter_direct.driver.api.asyncio.sleep"
            ) as wait:
                _, values = await client.snapshot()
            wait.assert_any_await(5)
            self.assertEqual(calls[calls.index(230) + batch_attempts], 0)
            self.assertEqual(identities, 2)
            self.assertEqual(values["battery_soc"], 2)
            self.assertEqual(client.busy_recoveries, 1)

    async def test_persistent_busy_stops_after_one_restart(self):
        from unittest.mock import patch

        from custom_components.elinter_direct.driver.api import LoggerBusy

        client = ElinterClient(None, "192.0.2.1")
        client._read = AsyncMock(side_effect=LoggerBusy())
        with (
            patch("custom_components.elinter_direct.driver.api.asyncio.sleep"),
            self.assertRaises(LoggerBusy),
        ):
            await client.snapshot()
        self.assertEqual(client._read.await_count, 6)
        self.assertEqual(client.busy_recoveries, 0)

    async def test_busy_restart_rechecks_paired_identity(self):
        from hashlib import sha256
        from unittest.mock import patch

        from custom_components.elinter_direct.driver.api import LoggerBusy

        client = ElinterClient(None, "192.0.2.1")
        client._read = AsyncMock(
            side_effect=[
                [3, 0, 0, *struct.unpack(">5H", b"TESTABC123")],
                LoggerBusy(),
                LoggerBusy(),
                LoggerBusy(),
                [3, 0, 0, *struct.unpack(">5H", b"OTHER12345")],
            ]
        )
        with (
            patch("custom_components.elinter_direct.driver.api.asyncio.sleep"),
            self.assertRaises(WrongInverter),
        ):
            await client.snapshot(sha256(b"TESTABC123").hexdigest())
        self.assertEqual(client.busy_recoveries, 0)

    async def test_busy_pause_obeys_extended_deadline(self):
        from unittest.mock import patch

        from custom_components.elinter_direct.driver.api import LoggerBusy

        client = ElinterClient(None, "192.0.2.1")
        client._read_block = AsyncMock(side_effect=LoggerBusy())
        with (
            patch("custom_components.elinter_direct.driver.api.BUSY_GRACE", 0.01),
            patch("custom_components.elinter_direct.driver.api.POLL_TIMEOUT", 0.01),
            self.assertRaises(TimeoutError),
        ):
            await client.snapshot()
        self.assertFalse(client._lock.locked())
        self.assertEqual(client._read_block.await_count, 1)

    async def test_recovery_budget_only_after_explicit_busy(self):
        from unittest.mock import MagicMock, patch

        from custom_components.elinter_direct.driver.api import LoggerBusy

        client = ElinterClient(None, "192.0.2.1")
        client._identity = AsyncMock(return_value="first")
        client._read_snapshot = AsyncMock(side_effect=[LoggerBusy(), ("first", {})])
        deadline = MagicMock()
        deadline.when.return_value = 140
        with (
            patch(
                "custom_components.elinter_direct.driver.api.asyncio.timeout"
            ) as timeout,
            patch("custom_components.elinter_direct.driver.api.asyncio.sleep"),
        ):
            timeout.return_value.__aenter__.return_value = deadline
            await client.snapshot()
            timeout.assert_called_once_with(40)
            deadline.reschedule.assert_called_once_with(160)
            client._identity.assert_awaited_with("first")
            deadline.reset_mock()
            client._read_snapshot.side_effect = ProtocolError()
            with self.assertRaises(ProtocolError):
                await client.snapshot()
            deadline.reschedule.assert_not_called()

"""Exercise clock sync against the simulated logger at the wire boundary."""

import unittest
from datetime import datetime, timedelta
from unittest.mock import Mock, patch
from zoneinfo import ZoneInfo

from logger_sim import PAIR, Logger

from custom_components.elinter_direct.driver.api import ElinterClient, WrongInverter
from custom_components.elinter_direct.driver.const import SOLARK
from custom_components.elinter_direct.driver.controls import CLOCK, Unconfirmed


class ClockSync(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.log = Logger()
        self.client = ElinterClient(None, "192.0.2.1", sync_clock=True)
        self.client._exchange = self.log.exchange
        self.now = datetime(2026, 1, 2, 3, 4, 5)
        self.ready = Mock(return_value=True)

    async def sync(self, seconds):
        return await self.client.sync_clock(
            PAIR, lambda: self.now + timedelta(seconds=seconds), ready=self.ready
        )

    async def test_monitoring_and_manual_clock_do_not_authorise_sync(self):
        for args in (
            {},
            {"controls": ["date_time"]},
            {"sync_clock": "false"},
            {"model": SOLARK, "sync_clock": True},
        ):
            self.client = ElinterClient(None, "192.0.2.1", **args)
            self.client._exchange = self.log.exchange
            with self.assertRaises(PermissionError):
                await self.sync(90)
        self.assertEqual(self.log.reads, 0)

    async def test_strict_threshold_in_both_directions(self):
        for seconds in (-30, 0, 30):
            self.assertEqual(await self.sync(seconds), seconds)
        self.assertFalse(self.log.writes)
        self.assertFalse(self.client.enabled)

    async def test_uses_local_time_and_updates_only_clock(self):
        before = self.log.registers.copy()
        self.now = datetime(2026, 7, 1, 12, 0, 2, tzinfo=ZoneInfo("Europe/London"))
        await self.sync(0)
        self.assertEqual(self.log.writes, [(22, (0x1A07, 0x010C, 2))])
        self.assertEqual(
            self.client.control_value("date_time"), self.now.strftime(CLOCK)
        )
        self.assertEqual(
            {i for i in before if before[i] != self.log.registers[i]}, {22, 23, 24}
        )
        with self.assertRaises(PermissionError):
            await self.client.set_control(
                PAIR, "date_time", self.now.strftime(CLOCK), "old"
            )

    async def test_rechecks_before_write_and_fails_closed(self):
        self.ready.side_effect = [True, False]
        with self.assertRaises(PermissionError):
            await self.sync(60)
        self.ready.side_effect = None
        self.log.registers[3] = 0x4154
        with self.assertRaises(WrongInverter):
            await self.sync(60)
        self.assertFalse(self.log.writes)

    async def test_invalid_clock_and_unsupported_rating_do_not_trigger_writes(self):
        for address, word in [(23, 0x0218), (16, 50001)]:
            with (
                self.subTest(address=address),
                patch.dict(self.log.registers, {address: word}),
                self.assertRaises(ValueError),
            ):
                await self.sync(90)
        self.assertFalse(self.log.writes)

    async def test_fresh_read_beats_stale_snapshot(self):
        await self.client.snapshot(PAIR)
        self.log.registers[24] = 0x0505
        self.assertEqual(await self.sync(60), 0)
        self.assertFalse(self.log.writes)

    async def test_lost_ack_readback_and_no_replay(self):
        self.log.drop_ack = True
        with patch("asyncio.sleep"):
            self.assertEqual(await self.sync(-31), -31)
            self.assertEqual(await self.sync(-31), 0)
        self.assertEqual(len(self.log.writes), 1)
        self.assertEqual(self.client.control_value("date_time"), "2026-01-02 03:03:34")

    async def test_bad_readback_never_repeats_write(self):
        async def mismatch(request):
            reply = await self.log.exchange(request)
            if request[1] == 16:
                self.log.registers[24] = 0
            return reply

        self.client._exchange = mismatch
        with self.assertRaises(Unconfirmed):
            await self.sync(31)
        self.assertEqual(len(self.log.writes), 1)
        self.assertFalse(self.client.registers)

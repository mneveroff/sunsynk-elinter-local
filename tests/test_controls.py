"""No network access. Simulate exactly one write and independent register reads."""

import struct
import unittest
from hashlib import sha256
from unittest.mock import AsyncMock, patch

from custom_components.elinter_direct.driver.api import (
    CannotConnect,
    ElinterClient,
    WrongInverter,
)
from custom_components.elinter_direct.driver.const import SOLARK
from custom_components.elinter_direct.driver.controls import Unconfirmed
from custom_components.elinter_direct.driver.protocol import (
    ProtocolError,
    crc16,
    timer_power_frame,
)

SERIAL = b"TESTABC123"
PAIR = sha256(SERIAL).hexdigest()
IDENT = [3, 0, 0, *struct.unpack(">5H", SERIAL)]
FRAME = bytes.fromhex("01 10 01 03 00 01 02 13 87")
ACK = FRAME[:6] + crc16(FRAME[:6]).to_bytes(2, "little")


class Controls(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.client = ElinterClient(None, "192.0.2.1", timer_controls=True)
        self.client._read = AsyncMock(
            side_effect=[IDENT, [50000, 0], [5000], IDENT, [4999]]
        )
        self.client._exchange = AsyncMock(return_value=ACK)

    async def test_wire_format_and_ack(self):
        self.assertTrue(await self.client.set_timer_power(PAIR, 4, 4999, 5000))
        self.client._exchange.assert_awaited_once_with(
            FRAME + crc16(FRAME).to_bytes(2, "little")
        )
        self.assertEqual(
            [c.args for c in self.client._read.await_args_list],
            [(0, 8), (16, 2), (259, 1), (0, 8), (259, 1)],
        )

    async def test_lost_or_invalid_ack_verifies_once(self):
        with patch("custom_components.elinter_direct.driver.api.asyncio.sleep"):
            for reply in [
                CannotConnect(),
                ACK[:-1],
                b"bad",
                ACK[:-1] + bytes([ACK[-1] ^ 1]),
            ]:
                self.setUp()
                self.client._exchange.side_effect = [reply]
                self.assertFalse(await self.client.set_timer_power(PAIR, 4, 4999, 5000))
                self.client._exchange.assert_awaited_once()
                self.assertEqual(self.client._read.await_count, 5)

    async def test_refuse_write(self):
        for replies, error in [
            ([IDENT], WrongInverter),
            ([IDENT, [36000, 0]], ValueError),
            ([IDENT, [50000, 0], [4000]], ProtocolError),
        ]:
            self.client._read.side_effect = replies
            with self.assertRaises(error):
                await self.client.set_timer_power(
                    "unpaired" if error is WrongInverter else PAIR, 4, 4999, 5000
                )
        self.client._exchange.assert_not_awaited()

    async def test_readback_required(self):
        for reply in [[5000], CannotConnect()]:
            self.setUp()
            self.client._read.side_effect = [
                IDENT,
                [50000, 0],
                [5000],
                IDENT,
                reply,
                reply,
                reply,
            ]
            with (
                patch("custom_components.elinter_direct.driver.api.asyncio.sleep"),
                self.assertRaises(Unconfirmed),
            ):
                await self.client.set_timer_power(PAIR, 4, 4999, 5000)
            self.client._exchange.assert_awaited_once()

    async def test_noop(self):
        self.assertTrue(await self.client.set_timer_power(PAIR, 4, 5000, 5000))
        self.client._exchange.assert_not_awaited()

    async def test_default_and_solark_are_read_only(self):
        for opts in ({}, {"model": SOLARK, "timer_controls": True}):
            with self.assertRaises(PermissionError):
                await ElinterClient(None, "192.0.2.1", **opts).set_timer_power(
                    PAIR, 4, 4999, 5000
                )
        for slot, watts in [(0, 1), (7, 1), (1, 0), (1, 5001), (True, 1), (2, 1.5)]:
            with self.assertRaises(ValueError):
                timer_power_frame(1, slot, watts)

    async def test_changed_identity_after_write(self):
        changed = [3, 0, 0, *struct.unpack(">5H", b"OTHER12345")]
        self.client._read.side_effect = [IDENT, [50000, 0], [5000], changed]
        with self.assertRaises(Unconfirmed):
            await self.client.set_timer_power(PAIR, 4, 4999, 5000)
        self.client._exchange.assert_awaited_once()
        self.assertFalse(self.client._lock.locked())

    async def test_zero_original_cannot_be_restored(self):
        self.client._read.side_effect = [IDENT, [50000, 0], [0]]
        with self.assertRaises(ProtocolError):
            await self.client.set_timer_power(PAIR, 4, 4999, 0)
        self.client._exchange.assert_not_awaited()

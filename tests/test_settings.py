"""Exercise each control against simulated registers with full frame checks."""

import unittest
from unittest.mock import patch

from logger_sim import PAIR, Logger

from custom_components.elinter_direct.driver.api import ElinterClient
from custom_components.elinter_direct.driver.const import SOLARK
from custom_components.elinter_direct.driver.controls import CONTROLS, Unconfirmed
from custom_components.elinter_direct.driver.protocol import ProtocolError


class Settings(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.logger = Logger()
        self.client = ElinterClient(None, "192.0.2.1", controls=CONTROLS)
        self.client._exchange = self.logger.exchange
        await self.client.snapshot(PAIR)

    async def test_round_trip(self):
        self.assertEqual(len(CONTROLS), 72)
        for key, spec in CONTROLS.items():
            with self.subTest(key=key):
                old = self.client.control_value(key)
                self.assertIsNotNone(old)
                if spec.choices:
                    new = next(o for o in spec.choices if o != old)
                elif spec.platform == "switch":
                    new = not old
                elif spec.platform == "time":
                    new = old[:3] + "15"
                elif spec.platform == "text":
                    new = "2027-01-02 03:04:05"
                else:
                    new = round(old + 1 / spec.scale, 2)
                before = dict(self.logger.registers)
                self.assertTrue(await self.client.set_control(PAIR, key, new, old))
                self.assertEqual(self.client.control_value(key), new)
                self.assertEqual(self.logger.writes[-1][0], spec.register)
                await self.client.set_control(PAIR, key, old, new)
                self.assertEqual(before, self.logger.registers)
        self.assertEqual(len(self.logger.writes), 144)

    async def test_shared_register_and_retries(self):
        self.logger.registers[274] = 0x8444
        self.logger.reads = 0
        self.logger.busy_at = {1, 3, 5, 7, 9}
        self.logger.drop_ack = True
        with patch("custom_components.elinter_direct.driver.api.asyncio.sleep"):
            ack = await self.client.set_control(
                PAIR, "prog1_charge", "Allow Grid", "No Grid or Gen"
            )
        self.assertFalse(ack)
        self.assertEqual(self.client.retries, 5)
        self.assertEqual(self.logger.writes, [(274, (0x8445,))])
        self.assertTrue(self.client.control_value("prog1_sell"))

    async def test_unsafe_or_stale(self):
        for key, value in [
            ("prog1_time", "05:30"),
            ("prog2_time", "00:00"),
            ("prog1_time", "24:00"),
            ("prog1_power", 5001),
            ("prog1_capacity", 10),
            ("prog1_voltage", 51.001),
            ("prog1_charge", "grid"),
            ("bms_protocol", "02"),
            ("prog1_voltage", "51.000000000000000000000000001"),
            ("prog1_sell", 1),
            ("date_time", "2026-02-31 00:00:00"),
            ("battery_low_capacity", 60),
            ("grid_charge_battery_current", "NaN"),
        ]:
            with self.subTest(key=key), self.assertRaises(ValueError):
                await self.client.set_control(
                    PAIR, key, value, self.client.control_value(key)
                )
        self.logger.registers[230] = 70
        with self.assertRaises(ProtocolError):
            await self.client.set_control(PAIR, "grid_charge_battery_current", 50, 60)
        self.assertFalse(self.logger.writes)

    async def test_verification_outage(self):
        self.logger.reads = 0
        self.logger.busy_at = {4, 5, 6}
        with (
            patch("custom_components.elinter_direct.driver.api.asyncio.sleep"),
            self.assertRaises(Unconfirmed),
        ):
            await self.client.set_control(PAIR, "prog1_power", 3999, 4000)
        self.assertIsNone(self.client.control_value("prog1_power"))
        self.assertEqual(len(self.logger.writes), 1)
        await self.client.snapshot(PAIR)
        self.assertEqual(self.client.control_value("prog1_power"), 3999)

    async def test_permissions(self):
        for options in (
            {},
            {"timer_controls": True},
            {"controls": ["use_timer"]},
            {"model": SOLARK, "controls": CONTROLS},
        ):
            client = ElinterClient(None, "192.0.2.1", **options)
            with self.assertRaises(PermissionError):
                await client.set_control(PAIR, "inverter_enabled", False, True)
        self.assertEqual(self.client.control_value("generator_input"), "Disable")
        await self.client.set_control(PAIR, "grid_trickle_feed_power", -20, 20)
        self.assertEqual(self.logger.registers[206], 65516)

    async def test_midnight_and_ordered_writes(self):
        import asyncio

        self.logger.registers.update(enumerate([2330, 500, 900, 1300, 1700, 2100], 250))
        await self.client.snapshot(PAIR)
        await asyncio.gather(
            self.client.set_control(PAIR, "prog5_time", "18:00", "17:00"),
            self.client.set_control(PAIR, "prog4_time", "17:00", "13:00"),
        )
        self.assertEqual(self.logger.writes, [(254, (1800,)), (253, (1700,))])
        with self.assertRaises(ValueError):
            await self.client.set_control(PAIR, "prog1_time", "00:00", "23:30")
        self.assertEqual(len(self.logger.writes), 2)

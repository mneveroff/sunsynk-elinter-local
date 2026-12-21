# Adapted from jayburkard/ha-solark-local. See LICENSE-solark.txt.
"""Asynchronous access to the factory E-Linter adapter."""

import asyncio
import json
import struct
from datetime import UTC, datetime
from hashlib import sha256
from time import monotonic

import aiohttp

from .const import SUNSYNK
from .controls import (
    CLOCK,
    CONTROLS,
    POWER_KEYS,
    Unconfirmed,
    canonical,
    clock_value,
    control_frame,
    rating,
)
from .profiles import PROFILES
from .protocol import (
    DamagedFrame,
    ProtocolError,
    UnsupportedLength,
    UnsupportedRange,
    crc16,
    decode_response,
    normalize_host,
    read_frame,
    timer_power_frame,
)


class CannotConnect(Exception):
    """The adapter could not be reached."""


class InvalidEnvelope(ProtocolError):
    """No usable HTTP payload from the logger."""


class LoggerBusy(InvalidEnvelope):
    """The logger answered but could not serve a register request yet."""


class WrongInverter(Exception):
    """The configured address now points to a different inverter."""


MAX_RESPONSE = 4096
POLL_TIMEOUT = 40
BUSY_GRACE = 20
CLOCK_DRIFT_SECONDS = 30


async def response_frame(response: aiohttp.ClientResponse) -> bytes:
    if response.status in (502, 503, 504):
        raise CannotConnect(f"Temporary HTTP error {response.status}")
    if response.status != 200:
        raise ProtocolError(f"Logger returned HTTP {response.status}")
    raw = bytearray()
    async for chunk in response.content.iter_chunked(MAX_RESPONSE):
        raw.extend(chunk)
        if len(raw) > MAX_RESPONSE:
            raise ProtocolError("Logger response too large")
    try:
        if raw.strip().lower() == b"busy":
            raise LoggerBusy("Logger busy")
        obj = json.loads(raw)
        if isinstance(obj, dict) and isinstance(obj.get("data"), str):
            if "busy" in obj["data"].casefold():
                raise LoggerBusy("Logger busy")
            return bytes.fromhex(obj["data"])
    except (ValueError, RecursionError):
        pass
    raise InvalidEnvelope("Invalid logger response")


class ElinterClient:
    """Use an injected HA session; serialize complete transactions for this client."""

    def __init__(
        self,
        session: aiohttp.ClientSession,
        host: str,
        model=SUNSYNK,
        address=1,
        *,
        port=80,
        delay=0.4,
        grouped=False,
        sync_clock=False,
        timer_controls=False,
        controls=(),
        timeout=4,
        on_snapshot_busy=None,
    ):
        self.host = normalize_host(host)
        if model not in PROFILES:
            raise ValueError("Unsupported model")
        read_frame(address, 3, 5)  # Validate the address before any I/O.
        self.clock_sync_enabled = sync_clock is True and model == SUNSYNK
        self.timer_controls = timer_controls is True and model == SUNSYNK
        enabled = {canonical(key) for key in controls} if model == SUNSYNK else set()
        if not enabled <= CONTROLS.keys():
            raise ValueError("Unknown control")
        self.enabled = frozenset(enabled) | (
            POWER_KEYS if self.timer_controls else frozenset()
        )
        self.registers = {}
        self.grouped = grouped and model == SUNSYNK
        self.last_full = None
        self.requests = 0
        self._extras = self._optional_ranges(PROFILES[model])
        self.model, self.address = model, address
        self.session, self.delay = session, delay
        self.on_snapshot_busy = on_snapshot_busy
        self.timeout = aiohttp.ClientTimeout(total=timeout)
        self.unsupported = set()
        self.retries = 0
        self.damaged_frames = 0
        self.busy_responses = 0
        self.busy_recoveries = 0
        self.url = f"http://{self.host}:{port}/fdbg.cgi"
        self._lock = asyncio.Lock()

    async def _read(self, start: int, count: int) -> list[int]:
        request = read_frame(self.address, start, count)
        reply = await self._exchange(request)
        try:
            return decode_response(reply, self.address, count)
        except DamagedFrame:
            self.damaged_frames += 1
            raise

    async def _exchange(self, request: bytes) -> bytes:
        self.requests += 1
        body = b'{"data":"' + request.hex(" ").upper().encode("ascii") + b'"}'
        try:
            async with self.session.post(
                self.url,
                data=body,
                timeout=self.timeout,
                headers={
                    "Connection": "close",
                    "Content-Type": "application/octet-stream",
                },
                allow_redirects=False,
            ) as response:
                return await response_frame(response)
        except LoggerBusy:
            self.busy_responses += 1
            raise
        except (aiohttp.ClientError, TimeoutError) as error:
            raise CannotConnect(
                f"{type(error).__name__} at register {int.from_bytes(request[2:4], 'big')}"
            ) from error
        finally:
            await asyncio.sleep(self.delay)

    async def _read_block(
        self, start: int, count: int, *, in_snapshot: bool = False
    ) -> list[int]:
        """Retry transient read failures within the shared poll deadline."""
        for pause, busy_pause in ((1, 5), (3, 10)):
            try:
                return await self._read(start, count)
            except (CannotConnect, InvalidEnvelope, DamagedFrame) as err:
                if in_snapshot and isinstance(err, LoggerBusy):
                    raise
                await asyncio.sleep(
                    busy_pause if isinstance(err, LoggerBusy) else pause
                )
                self.retries += 1
        return await self._read(start, count)

    async def snapshot(self, expected_id: str | None = None, *, live=False):
        """Only return complete readings from the paired inverter."""
        async with self._lock, asyncio.timeout(POLL_TIMEOUT) as deadline:
            try:
                if self.grouped:
                    return await self._grouped_snapshot(expected_id, live)
                expected_id = await self._identity(expected_id)
                return await self._read_snapshot(expected_id)
            except LoggerBusy:
                if self.on_snapshot_busy is not None:
                    self.on_snapshot_busy()
                # A late busy period can leave too little time to re-read the whole set.
                deadline.reschedule(deadline.when() + BUSY_GRACE)
                await asyncio.sleep(5)
            if self.grouped:
                result = await self._grouped_snapshot(expected_id, False)
            else:
                identity = await self._identity(expected_id)
                result = await self._read_snapshot(identity)
            self.busy_recoveries += 1
            return result

    async def _identity(self, expected_id: str | None) -> str:
        identity = (
            await self._read_block(0, 8)
            if self.model == SUNSYNK
            else await self._read_block(3, 5)
        )
        return self._check_identity(identity, expected_id)

    def _check_identity(self, identity, expected_id):
        if self.model == SUNSYNK and identity[0] not in (3, 0x103):
            raise ProtocolError("Unexpected inverter type")
        serial = struct.pack(">5H", *identity[-5:]).strip(b"\x00 ")
        if not serial.isalnum() or len(serial) < 5 or len(set(serial)) < 2:
            raise ProtocolError("Invalid inverter identity")
        unique_id = sha256(serial).hexdigest()
        if expected_id is not None and unique_id != expected_id:
            raise WrongInverter("The inverter at this address has changed")
        return unique_id

    def _optional_ranges(self, profile):
        covered = {i for a, n in profile.extras for i in range(a, a + n)}
        needed = set()
        for key in self.enabled:
            control = CONTROLS[key]
            needed.update(control.dependencies)
            needed.add(control.register)
        extras = []
        for index in sorted(needed - covered):
            if extras and extras[-1][0] + extras[-1][1] == index:
                a, n = extras.pop()
                extras.append((a, n + 1))
            else:
                extras.append((index, 1))
        return (*profile.extras, *extras)

    async def _grouped_snapshot(self, expected_id, live):
        live = bool(live and expected_id and self.last_full and self.registers)
        registers = self.registers.copy() if live else {}
        try:
            first = await self._read_block(0, 8 if live else 113, in_snapshot=True)
            expected_id = self._check_identity(first[:8], expected_id)
            registers.update(enumerate(first))
            power = await self._read_block(150, 45, in_snapshot=True)
            registers.update(enumerate(power, 150))
            if not live:
                settings = await self._read_block(204, 112, in_snapshot=True)
                registers.update(enumerate(settings, 204))
        except (UnsupportedRange, UnsupportedLength):
            self.grouped = False
            identity = await self._identity(expected_id)
            return await self._read_snapshot(identity)

        if live:
            return self._commit_snapshot(expected_id, registers, True)
        return await self._read_snapshot(expected_id, registers)

    async def _read_snapshot(self, unique_id: str, registers=None):
        profile = PROFILES[self.model]
        if registers is None:
            registers = {}
        for start, count in (*profile.ranges, *self._extras):
            if start in self.unsupported or all(
                i in registers for i in range(start, start + count)
            ):
                continue
            try:
                words = await self._read_block(start, count, in_snapshot=True)
            except UnsupportedRange:
                if (start, count) not in self._extras:
                    raise
                self.unsupported.add(start)
                continue
            registers.update(enumerate(words, start))
        if self.model != SUNSYNK and registers[150] > 1800 and registers[151] < 500:
            raise ProtocolError("Expected a split-phase inverter")
        return self._commit_snapshot(unique_id, registers, False)

    def _commit_snapshot(self, unique_id, registers, live):
        values = PROFILES[self.model].decode(registers)
        self.registers = registers
        if not live:
            self.last_full = datetime.now(UTC)
        values["last_report"] = self.last_full
        return unique_id, values

    def control_value(self, key):
        """Return the most recent usable value, or None for an unavailable control."""
        control = CONTROLS[canonical(key)]
        try:
            rating(self.registers)
            return control.read(self.registers)
        except (ValueError, KeyError):
            return None

    async def set_timer_power(self, expected_id, slot, watts, previous):
        timer_power_frame(self.address, slot, watts)
        return await self.set_control(expected_id, f"prog{slot}_power", watts, previous)

    async def set_control(self, expected_id, key, value, previous, *, ready=None):
        """Serialize the complete transaction. Recheck limits and never replay a write."""
        key = canonical(key)
        if self.model != SUNSYNK or key not in self.enabled or not expected_id:
            raise PermissionError("Control is disabled or the inverter is not paired")
        control = CONTROLS[key]
        async with self._lock:
            if ready is not None and not ready():
                raise PermissionError("Waiting for a fresh inverter reading")
            await self._identity(expected_id)
            reg = dict(enumerate(await self._read_block(16, 2), 16))
            watts = rating(reg)
            if key in POWER_KEYS and (
                type(value) not in (int, float, str) or float(value) > watts
            ):
                raise ValueError("Power exceeds inverter rating")
            for index in sorted(control.dependencies):
                (reg[index],) = await self._read_block(index, 1)
            start, count = (
                (250, 6)
                if control.platform == "time"
                else (control.register, control.size)
            )
            reg.update(enumerate(await self._read_block(start, count), start))
            try:
                current = control.read(reg)
            except ValueError as exc:
                raise ProtocolError("Current setting is unavailable") from exc
            if previous is None or (control.platform != "text" and current != previous):
                raise ProtocolError("Setting changed. Refresh and check the value")
            words = control.encode(value, reg)
            if all(reg[control.register + i] == word for i, word in enumerate(words)):
                self.registers.update(reg)
                return True
            return await self._write_verified(expected_id, control, words, reg)

    async def sync_clock(self, expected_id, now, *, ready) -> int:
        """Check fresh local time under the transaction lock. Return signed drift."""
        if not self.clock_sync_enabled or not expected_id:
            raise PermissionError(
                "Daily sync is disabled or the inverter is not paired"
            )
        control = CONTROLS["date_time"]
        async with self._lock:
            if not ready():
                raise PermissionError("Waiting for a fresh inverter reading")
            await self._identity(expected_id)
            reg = dict(enumerate(await self._read_block(16, 2), 16))
            rating(reg)
            current = clock_value(
                await self._read_block(control.register, control.size)
            )
            local = now().replace(tzinfo=None, microsecond=0)
            drift = int((local - current).total_seconds())
            if abs(drift) > CLOCK_DRIFT_SECONDS:
                if not ready():
                    raise PermissionError("Clock sync no longer active")
                words = control.encode(local.strftime(CLOCK), reg)
                await self._write_verified(expected_id, control, words, reg)
            return drift

    async def _write_verified(self, expected_id, control, words, reg):
        frame = control_frame(self.address, control, words)
        sent = monotonic()
        try:
            try:
                ack = await self._exchange(frame)
                acknowledged = len(ack) == 8 and ack[:6] == frame[:6] and not crc16(ack)
            except (CannotConnect, ProtocolError):
                acknowledged = False
            if not acknowledged:
                await asyncio.sleep(1)
            await self._identity(expected_id)
            actual = tuple(await self._read_block(control.register, control.size))
            matches = actual == words
            if control.platform == "text":
                drift = (clock_value(actual) - clock_value(words)).total_seconds()
                matches = 0 <= drift <= monotonic() - sent + 1
            if not matches:
                raise ProtocolError("Readback differs")
        except (
            CannotConnect,
            ProtocolError,
            WrongInverter,
            ValueError,
            TimeoutError,
        ) as exc:
            self.registers.clear()
            self.last_full = None
            raise Unconfirmed(
                "Outcome unknown. Check the inverter before retrying"
            ) from exc
        reg.update(enumerate(actual, control.register))
        self.registers.update(reg)
        return acknowledged

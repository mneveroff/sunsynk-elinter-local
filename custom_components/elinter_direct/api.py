# Adapted from jayburkard/ha-solark-local. See LICENSE-solark.txt.
"""Asynchronous, read-only access to the factory E-Linter adapter."""

import asyncio
import json
import struct
from datetime import UTC, datetime
from hashlib import sha256

import aiohttp

from .const import SUNSYNK
from .profiles import PROFILES
from .protocol import (
    ProtocolError,
    UnsupportedRange,
    decode_response,
    normalize_host,
    read_frame,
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
        timeout=4,
    ):
        self.host = normalize_host(host)
        if model not in PROFILES:
            raise ValueError("Unsupported model")
        read_frame(address, 3, 5)  # Validate the address before any I/O.
        self.model, self.address = model, address
        self.session, self.delay = session, delay
        self.timeout = aiohttp.ClientTimeout(total=timeout)
        self.unsupported = set()
        self.retries = 0
        self.busy_responses = 0
        self.busy_recoveries = 0
        self.url = f"http://{self.host}:{port}/fdbg.cgi"
        self._lock = asyncio.Lock()

    async def _read(self, start: int, count: int) -> list[int]:
        request = read_frame(self.address, start, count)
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
                return decode_response(
                    await response_frame(response), self.address, count
                )
        except LoggerBusy:
            self.busy_responses += 1
            raise
        except (aiohttp.ClientError, TimeoutError) as error:
            raise CannotConnect(
                f"{type(error).__name__} reading register {start}"
            ) from error
        finally:
            await asyncio.sleep(self.delay)

    async def _read_block(self, start: int, count: int) -> list[int]:
        """Give a busy logger time to respond within the shared poll deadline."""
        for pause, busy_pause in ((1, 5), (3, 10)):
            try:
                return await self._read(start, count)
            except (CannotConnect, InvalidEnvelope) as err:
                await asyncio.sleep(
                    busy_pause if isinstance(err, LoggerBusy) else pause
                )
                self.retries += 1
        return await self._read(start, count)

    async def snapshot(self, expected_id: str | None = None):
        """Only return complete readings from the paired inverter."""
        async with asyncio.timeout(POLL_TIMEOUT), self._lock:
            try:
                return await self._snapshot_once(expected_id)
            except LoggerBusy:
                # Start over so readings from before and after a busy period never mix.
                await asyncio.sleep(5)
            result = await self._snapshot_once(expected_id)
            self.busy_recoveries += 1
            return result

    async def _snapshot_once(self, expected_id: str | None):
        profile = PROFILES[self.model]
        identity = (
            await self._read_block(0, 8)
            if self.model == SUNSYNK
            else await self._read_block(3, 5)
        )
        if self.model == SUNSYNK and identity[0] not in (3, 0x103):
            raise ProtocolError("Unexpected inverter type")
        serial = struct.pack(">5H", *identity[-5:]).strip(b"\x00 ")
        if not serial.isalnum() or len(serial) < 5 or len(set(serial)) < 2:
            raise ProtocolError("Invalid inverter identity")
        unique_id = sha256(serial).hexdigest()
        if expected_id is not None and unique_id != expected_id:
            raise WrongInverter("The inverter at this address has changed")
        registers = {}
        for start, count in profile.ranges + profile.extras:
            if start in self.unsupported:
                continue
            try:
                words = await self._read_block(start, count)
            except UnsupportedRange:
                if (start, count) not in profile.extras:
                    raise
                self.unsupported.add(start)
                continue
            registers.update(enumerate(words, start))
        if self.model != SUNSYNK and registers[150] > 1800 and registers[151] < 500:
            raise ProtocolError("Expected a split-phase inverter")
        values = profile.decode(registers)
        values["last_report"] = datetime.now(UTC)
        return unique_id, values

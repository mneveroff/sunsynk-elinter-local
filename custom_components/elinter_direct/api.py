# Adapted from jayburkard/ha-solark-local. See LICENSE-solark.txt.
"""Asynchronous, read-only access to the factory E-Linter adapter."""

import asyncio
import json
import struct
from hashlib import sha256

import aiohttp

from .const import SUNSYNK
from .profiles import PROFILES
from .protocol import (
    ProtocolError,
    decode_response,
    normalize_host,
    read_frame,
)


class CannotConnect(Exception):
    """The adapter could not be reached."""


class WrongInverter(Exception):
    """The configured address now points to a different inverter."""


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
        authority = f"[{self.host}]" if ":" in self.host else self.host
        self.url = f"http://{authority}:{port}/fdbg.cgi"
        self._lock = asyncio.Lock()

    async def _read(self, start, count):
        frame = read_frame(self.address, start, count)
        payload = json.dumps({"data": frame.hex(" ").upper()}, separators=(",", ":"))
        try:
            async with self.session.post(
                self.url,
                data=payload,
                headers={
                    "Content-Type": "application/octet-stream",
                    "Connection": "close",
                },
                timeout=self.timeout,
                allow_redirects=False,
            ) as response:
                if response.status != 200:
                    raise ProtocolError(f"Adapter HTTP status {response.status}")
                body = bytearray()
                async for chunk in response.content.iter_chunked(4096):
                    body.extend(chunk)
                    if len(body) > 4096:
                        raise ProtocolError("Oversized adapter response")
                try:
                    result = json.loads(body)
                    frame = bytes.fromhex(result["data"])
                except (ValueError, KeyError, TypeError) as error:
                    raise ProtocolError("Invalid adapter response") from error
                return decode_response(frame, self.address, count)
        except (aiohttp.ClientError, TimeoutError) as error:
            raise CannotConnect(
                "Could not communicate with the local adapter"
            ) from error
        finally:
            await asyncio.sleep(self.delay)

    async def snapshot(self, expected_id: str | None = None):
        """Only return complete readings from the paired inverter."""
        async with self._lock, asyncio.timeout(24):
            profile = PROFILES[self.model]
            identity = (
                await self._read(0, 8)
                if self.model == SUNSYNK
                else await self._read(3, 5)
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
            for start, count in profile.ranges:
                words = await self._read(start, count)
                registers.update(enumerate(words, start))
            return unique_id, profile.decode(registers)

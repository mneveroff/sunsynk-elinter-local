# Adapted from jayburkard/ha-solark-local. See LICENSE-solark.txt.
"""Read-only protocol and model-specific register definitions; no Home Assistant dependency."""

import ipaddress
import struct
from dataclasses import dataclass


def normalize_host(value: str) -> str:
    """Accept an IP address, without a scheme, port, credentials, or URL path."""
    address = ipaddress.ip_address(value.strip())
    if (
        address.is_unspecified
        or address.is_multicast
        or address.is_loopback
        or address.is_link_local
        or not address.is_private
        or address.version != 4
    ):
        raise ValueError("Enter a unicast IP address")
    return str(address)


class ProtocolError(Exception):
    pass


def crc16(data):
    crc = 0xFFFF
    for byte in data:
        crc ^= byte
        for _ in range(8):
            crc = (crc >> 1) ^ 0xA001 if crc & 1 else crc >> 1
    return crc


def read_frame(address, start, count):
    # There is deliberately no function-code argument or raw-command interface.
    if (
        not 1 <= address <= 247
        or not 1 <= count <= 21
        or not 0 <= start <= 65536 - count
    ):
        raise ValueError(
            "Invalid read range/address (maximum 21 registers per request)"
        )
    frame = struct.pack(">BBHH", address, 3, start, count)
    return frame + struct.pack("<H", crc16(frame))


def decode_response(frame, address, count):
    if len(frame) < 5:
        raise ProtocolError("Truncated Modbus response")
    if crc16(frame[:-2]) != int.from_bytes(frame[-2:], "little"):
        raise ProtocolError("Modbus CRC mismatch")
    if frame[0] != address:
        raise ProtocolError("Wrong Modbus address")
    if frame[1] == 0x83:
        raise ProtocolError(f"Modbus read exception {frame[2]}")
    if frame[1] != 3 or frame[2] != count * 2 or len(frame) != count * 2 + 5:
        raise ProtocolError("Wrong function, byte count, or response length")
    return list(struct.unpack(f">{count}H", frame[3:-2]))


@dataclass(frozen=True)
class Sensor:
    key: str
    name: str
    register: int | tuple[int, int]
    unit: str
    device_class: str
    scale: float = 1
    signed: bool = False
    offset: float = 0
    state_class: str = "measurement"

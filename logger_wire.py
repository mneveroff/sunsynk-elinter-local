# SPDX-License-Identifier: MIT
"""Read the observed 310-byte solar logger report, without I/O or scaling."""

from datetime import datetime
from typing import NamedTuple


class Report(NamedTuple):
    device_time: datetime
    registers: dict[int, int]


def read_report(packet: bytes) -> Report:
    """Decode one complete binary report. Raise ValueError for bad framing or date.

    The device clock has no known offset. Register values are unsigned 16-bit
    words in wire order, with no interpretation of sign, units or word pairs.
    Only the two ranges supported by an adjacent independent snapshot are
    exposed. The correspondence of constant words within each range is
    inferred from their neighbours. No checksum or model check is known.
    """
    if len(packet) != 310:
        raise ValueError("Expected a complete 310-byte report")
    if packet[:5] != b"\xa5\x0e\x01\x09\x02" or packet[9:11] != b"\x01\x2b":
        raise ValueError("Unsupported report header")
    if packet[37] > 99:
        raise ValueError("Expected a two-digit device year")
    device_time = datetime(2000 + packet[37], *packet[38:43])

    registers = {}
    # Each tuple gives the first register, last register and first byte.
    for first, last, start in ((60, 124, 58), (150, 199, 188)):
        for number in range(first, last + 1):
            pos = start + 2 * (number - first)
            registers[number] = int.from_bytes(packet[pos:pos + 2], "big")
    return Report(device_time, registers)

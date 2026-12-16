"""HTTP frame simulator with a known single-phase configuration."""

import struct
from hashlib import sha256

from custom_components.elinter_direct.driver.protocol import crc16

SERIAL = b"TESTABC123"
PAIR = sha256(SERIAL).hexdigest()


class Logger:
    def __init__(self):
        reg = self.registers = dict.fromkeys(range(326), 0)
        reg.update(
            {
                0: 3,
                16: 50000,
                22: 0x1A01,
                23: 0x0203,
                24: 0x0405,
                43: 1,
                184: 65,
                201: 5400,
                202: 5400,
                203: 5400,
                206: 20,
                210: 90,
                211: 90,
                217: 10,
                218: 20,
                219: 15,
                220: 4250,
                221: 4700,
                222: 4600,
                230: 60,
            }
        )
        reg.update(enumerate(struct.unpack(">5H", SERIAL), 3))
        for start, values in [
            (250, [30, 530, 900, 1300, 1700, 2100]),
            (256, [4000] * 6),
            (262, [5000] * 6),
            (268, [50] * 6),
            (274, [4] * 6),
        ]:
            reg.update(enumerate(values, start))
        self.writes = []
        self.reads = 0
        self.busy_at = set()
        self.drop_ack = False

    async def exchange(self, frame):
        from custom_components.elinter_direct.driver.api import LoggerBusy

        assert not crc16(frame)
        address, function, start, count = struct.unpack(">BBHH", frame[:6])
        assert address == 1
        if function == 3:
            self.reads += 1
            if self.reads in self.busy_at:
                raise LoggerBusy()
            values = [self.registers[i] for i in range(start, start + count)]
            payload = bytes([1, 3, count * 2]) + struct.pack(f">{count}H", *values)
        else:
            assert function == 16 and frame[6] == count * 2
            values = struct.unpack(f">{count}H", frame[7:-2])
            self.writes.append((start, values))
            self.registers.update(enumerate(values, start))
            if self.drop_ack:
                raise LoggerBusy()
            payload = frame[:6]
        return payload + crc16(payload).to_bytes(2, "little")

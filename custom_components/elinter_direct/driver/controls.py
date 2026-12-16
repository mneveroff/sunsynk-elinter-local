"""Single-phase hybrid settings. Limits are in register units, including centivolts."""

import re
import struct
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal, InvalidOperation

from .protocol import ProtocolError, crc16

CLOCK = "%Y-%m-%d %H:%M:%S"
POWER_KEYS = frozenset(f"prog{i}_power" for i in range(1, 7))
ALIASES = {"generator_input": "aux_port_usage"}


def canonical(key):
    return ALIASES.get(key, key)


def clock_value(words):
    year, *rest = struct.pack(">3H", *words)
    if year > 99:
        raise ValueError("Invalid inverter year")
    return datetime(2000 + year, *rest)


def check_times(times):
    if any(t < 0 or t > 2359 or t % 100 >= 60 for t in times):
        raise ValueError("Invalid slot time")
    first = times.index(min(times))
    if times[first:] + times[:first] != sorted(set(times)):
        raise ValueError("Use six distinct slot times in order")
    return first


def limit(bound, registers):
    if isinstance(bound, int):
        return bound
    if bound == "rated":
        return rating(registers)
    word = registers[int(bound)]
    if word == 65535:
        raise ValueError("Missing inverter limit")
    return word


def rating(registers):
    low, high = registers[16], registers[17]
    watts = (high << 16 | low) / 10
    if low == 65535 or not 1 <= watts <= 5000:
        raise ValueError("Unsupported inverter rating")
    return int(watts)


@dataclass(frozen=True)
class Control:
    key: str
    name: str
    register: int
    platform: str
    unit: str = ""
    minimum: int | str = 0
    maximum: int | str = 1
    mask: int = 0
    options: tuple[str, ...] = ()

    @property
    def choices(self):
        return tuple(name for name in self.options if name)

    @property
    def size(self):
        return 3 if self.platform == "text" else 1

    @property
    def scale(self):
        return 100 if self.unit == "V" else 1

    @property
    def dependencies(self):
        return {
            int(n)
            for n in (self.minimum, self.maximum)
            if isinstance(n, str) and n.isdigit()
        }

    @property
    def offset(self):
        return (self.mask & -self.mask) if self.mask else 1

    def bounds(self, reg):
        lo = limit(self.minimum, reg)
        hi = limit(self.maximum, reg)
        if self.unit == "V":
            lo, hi = max(4100, lo), min(6000, hi)
        if self.unit == "%" and not 0 <= lo <= hi <= 100:
            raise ValueError("Invalid SOC limits")
        if lo > hi:
            raise ValueError("Invalid inverter limits")
        return lo, hi

    def read(self, reg):
        raw = reg[self.register]
        if self.platform == "text":
            return clock_value([reg[i] for i in range(22, 25)]).strftime(CLOCK)
        if self.key == "grid_trickle_feed_power" and raw >= 32768:
            raw -= 65536
        elif raw == 65535:
            raise ValueError("Setting unavailable")
        if self.mask:
            raw = (raw & self.mask) // self.offset
        if self.platform == "time":
            times = [reg[i] for i in range(250, 256)]
            check_times(times)
            return f"{raw // 100:02}:{raw % 100:02}"
        if self.options:
            if raw >= len(self.options) or not self.options[raw]:
                raise ValueError("Unknown setting")
            return self.options[raw]
        lo, hi = self.bounds(reg)
        if not lo <= raw <= hi:
            raise ValueError("Setting outside supported range")
        if self.platform == "switch":
            return bool(raw)
        return raw if self.scale == 1 else raw / self.scale

    def encode(self, value, reg):
        if self.platform == "text":
            if not isinstance(value, str) or not re.fullmatch(
                r"20[0-9]{2}-[0-9]{2}-[0-9]{2} [0-9]{2}:[0-9]{2}:[0-9]{2}", value
            ):
                raise ValueError("Use YYYY-MM-DD HH:MM:SS in inverter local time")
            dt = datetime.strptime(value, CLOCK)
            return (
                dt.year - 2000 << 8 | dt.month,
                dt.day << 8 | dt.hour,
                dt.minute << 8 | dt.second,
            )
        if self.platform == "time":
            if not isinstance(value, str) or not re.fullmatch(
                "[0-9]{2}:[0-9]{2}", value
            ):
                raise ValueError("Use HH:MM")
            raw = int(value.replace(":", ""))
            times = [reg[i] for i in range(250, 256)]
            first = check_times(times)
            times[self.register - 250] = raw
            if check_times(times) != first:
                raise ValueError("Keep the same first slot after midnight")
        elif self.platform == "switch":
            if type(value) is not bool:
                raise ValueError("Use true or false")
            raw = int(value)
        elif self.options:
            if value not in self.choices:
                raise ValueError("Unsupported selection")
            raw = self.options.index(value)
        else:
            if type(value) not in (int, float, str) or len(str(value)) > 32:
                raise ValueError("Expected a number")
            try:
                number = Decimal(str(value))
            except InvalidOperation as exc:
                raise ValueError("Invalid number") from exc
            lo, hi = self.bounds(reg)
            if (
                not number.is_finite()
                or abs(number.as_tuple().exponent) > 32
                or not lo / self.scale <= float(number) <= hi / self.scale
            ):
                raise ValueError("Outside inverter limits")
            numerator, denominator = number.as_integer_ratio()
            scaled, remainder = divmod(numerator * self.scale, denominator)
            if remainder or not lo <= scaled <= hi:
                raise ValueError("Invalid step or limit")
            raw = int(scaled) & 65535
        if self.mask:
            raw = (reg[self.register] & ~self.mask) | (raw * self.offset)
        return (raw,)


def definitions():
    def switch(key, name, register, mask=1):
        return Control(key, name, register, "switch", mask=mask)

    def choice(key, name, register, options, mask=0):
        return Control(key, name, register, "select", mask=mask, options=options)

    def number(key, name, register, unit, lo, hi):
        return Control(key, name, register, "number", unit, lo, hi)

    for i in range(6):
        key, name = f"prog{i + 1}_", f"Programme {i + 1} "
        yield Control(key + "time", name + "start", 250 + i, "time")
        yield number(key + "power", name + "power", 256 + i, "W", 1, "rated")
        yield number(key + "capacity", name + "target SOC", 268 + i, "%", "219", 100)
        yield choice(
            key + "charge",
            name + "charge source",
            274 + i,
            ("No Grid or Gen", "Allow Grid", "Allow Gen", "Allow Grid & Gen"),
            3,
        )
        yield choice(
            key + "mode",
            name + "mode",
            274 + i,
            ("None", "General", "Backup", "Charge"),
            28,
        )
        yield switch(key + "sell", name + "sell", 274 + i, 64)
        yield number(key + "voltage", name + "voltage", 262 + i, "V", "222", "203")
    yield Control("date_time", "Inverter local clock", 22, "text")
    yield switch("inverter_enabled", "Inverter enabled", 43, 0)
    yield switch("grid_charge_enabled", "Grid charge enabled", 232)
    yield switch("priority_load", "Priority load", 243)
    yield switch("solar_export", "Solar export", 247)
    yield switch("use_timer", "Use timer", 248)
    for i, key in enumerate(
        ("peak_shaving", "gen_peak_shaving", "grid_peak_shaving", "grid_always_on")
    ):
        yield switch(key, key.replace("_", " ").capitalize(), 280, 15 << (4 * i))
    yield choice(
        "aux_port_usage", "Auxiliary port", 235, ("Disable", "Smartload", "Generator")
    )
    yield choice(
        "load_limit", "Load limit", 244, ("Allow Export", "Essentials", "Zero Export")
    )
    yield choice(
        "bms_protocol",
        "BMS protocol",
        325,
        (
            "PYLON CAN",
            "SACRED SUN RS485",
            "",
            "DYNESS CAN",
            "",
            "",
            "GenixGreen RS485",
            "",
            "",
            "",
            "",
            "",
            "PYLON RS485",
            "VISION CAN",
            "WATTSONIC RS485",
            "UNIPOWER RS485",
            "",
            "LD RS485",
            "",
            "",
        ),
    )
    yield number(
        "grid_trickle_feed_power", "Grid trickle feed power", 206, "W", -500, 500
    )
    for reg, key in [
        (53, "max_solar_power"),
        (245, "max_sell_power"),
        (292, "gen_peak_shaving_power"),
        (293, "grid_peak_shaving_power"),
    ]:
        yield number(key, key.replace("_", " ").capitalize(), reg, "W", 0, "rated")
    for reg, key in [
        (230, "grid_charge_battery_current"),
        (210, "battery_max_charge_current"),
        (211, "battery_max_discharge_current"),
    ]:
        yield number(key, key.replace("_", " ").capitalize(), reg, "A", 0, 185)
    yield number(
        "battery_shutdown_capacity", "Battery shutdown SOC", 217, "%", 0, "219"
    )
    yield number(
        "battery_restart_capacity", "Battery restart SOC", 218, "%", "217", 100
    )
    yield number("battery_low_capacity", "Battery low SOC", 219, "%", "217", 50)
    for reg, kind in [
        (201, "equalization"),
        (202, "absorption"),
        (203, "float"),
        (220, "shutdown"),
        (221, "restart"),
        (222, "low"),
    ]:
        yield number(
            f"battery_{kind}_voltage",
            f"Battery {kind} voltage",
            reg,
            "V",
            "220" if reg > 220 else 4100,
            6000,
        )


CONTROLS = {c.key: c for c in definitions()}


def control_frame(address, control, words):
    if CONTROLS.get(control.key) is not control or len(words) != control.size:
        raise ValueError("Unsupported control")
    payload = struct.pack(
        ">BBHHB", address, 16, control.register, control.size, control.size * 2
    )
    payload += struct.pack(f">{control.size}H", *words)
    return payload + crc16(payload).to_bytes(2, "little")


class Unconfirmed(ProtocolError):
    """A write was sent but the inverter state could not be confirmed."""

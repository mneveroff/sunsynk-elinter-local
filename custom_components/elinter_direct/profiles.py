"""Model-specific register layouts for E-Linter Direct."""

from dataclasses import dataclass

from .const import SOLARK, SUNSYNK
from .protocol import ProtocolError, Sensor
from .solark import SOLARK_SENSORS


@dataclass(frozen=True)
class Profile:
    manufacturer: str
    model: str
    ranges: tuple[tuple[int, int], ...]
    fields: tuple[Sensor, ...]

    @property
    def sensors(self):
        return (*self.fields, Sensor("pv_power", "PV power", 0, "W", "power"))

    def decode(self, registers):
        values = {}
        for field in self.fields:
            if isinstance(field.register, tuple):
                lo, hi = field.register
                raw = registers[lo] | (registers[hi] << 16)
            else:
                raw = registers[field.register]
            if field.device_class == "temperature" and raw in (0, 65535):
                values[field.key] = None
                continue
            if field.signed and raw >= 32768:
                raw -= 65536
            values[field.key] = round(raw * field.scale + field.offset, 3)
        if not 0 <= values["battery_soc"] <= 100:
            raise ProtocolError("Invalid battery percentage")
        values["pv_power"] = sum(
            v for k, v in values.items() if k.startswith("pv") and k.endswith("_power")
        )
        return values


def energy(key, address):
    return Sensor(
        key,
        key.replace("_", " ").capitalize().replace("pv ", "PV "),
        address,
        "kWh",
        "energy",
        0.1,
        state_class="total_increasing",
    )


# Same quantities and polarity as the receiver in measurements.py.
SUNSYNK_FIELDS = (
    Sensor("battery_soc", "Battery SOC", 184, "%", "battery"),
    Sensor("battery_voltage", "Battery voltage", 183, "V", "voltage", 0.01),
    Sensor("battery_current", "Battery current", 191, "A", "current", 0.01, True),
    Sensor("battery_power", "Battery power", 190, "W", "power", signed=True),
    Sensor(
        "battery_temperature",
        "Battery temperature",
        182,
        "°C",
        "temperature",
        0.1,
        offset=-100,
    ),
    Sensor(
        "dc_transformer_temperature",
        "DC transformer temperature",
        90,
        "°C",
        "temperature",
        0.1,
        offset=-100,
    ),
    Sensor(
        "radiator_temperature",
        "Radiator temperature",
        91,
        "°C",
        "temperature",
        0.1,
        offset=-100,
    ),
    Sensor("grid_frequency", "Grid frequency", 79, "Hz", "frequency", 0.01),
    Sensor("grid_voltage", "Grid voltage", 150, "V", "voltage", 0.1),
    Sensor("grid_power", "Grid power", 169, "W", "power", signed=True),
    Sensor("grid_ct_power", "Grid CT power", 172, "W", "power", signed=True),
    Sensor("inverter_voltage", "Inverter voltage", 154, "V", "voltage", 0.1),
    Sensor("inverter_current", "Inverter current", 164, "A", "current", 0.01),
    Sensor("inverter_power", "Inverter power", 175, "W", "power", signed=True),
    Sensor("inverter_frequency", "Inverter frequency", 193, "Hz", "frequency", 0.01),
    Sensor("load_power", "Load power", 178, "W", "power", signed=True),
    Sensor("load_frequency", "Load frequency", 192, "Hz", "frequency", 0.01),
    Sensor("pv1_power", "PV1 power", 186, "W", "power", signed=True),
    Sensor("pv1_voltage", "PV1 voltage", 109, "V", "voltage", 0.1),
    Sensor("pv1_current", "PV1 current", 110, "A", "current", 0.1),
    Sensor("pv2_power", "PV2 power", 187, "W", "power", signed=True),
    Sensor("pv2_voltage", "PV2 voltage", 111, "V", "voltage", 0.1),
    Sensor("pv2_current", "PV2 current", 112, "A", "current", 0.1),
    energy("total_battery_charge", (72, 73)),
    energy("total_battery_discharge", (74, 75)),
    energy("total_grid_import", (78, 80)),
    energy("total_grid_export", (81, 82)),
    energy("total_load_energy", (85, 86)),
    energy("total_pv_energy", (96, 97)),
    energy("day_battery_charge", 70),
    energy("day_battery_discharge", 71),
    energy("day_grid_import", 76),
    energy("day_grid_export", 77),
    energy("day_load_energy", 84),
    energy("day_pv_energy", 108),
)

PROFILES = {
    SUNSYNK: Profile(
        "Sunsynk",
        "SYNK-5K-SG04LP1",
        ((70, 17), (90, 8), (108, 5), (150, 20), (172, 12), (184, 10)),
        SUNSYNK_FIELDS,
    ),
    SOLARK: Profile(
        "Sol-Ark",
        "18K PV",
        ((79, 21), (100, 20), (120, 20), (140, 20), (160, 20), (180, 20)),
        tuple(SOLARK_SENSORS),
    ),
}

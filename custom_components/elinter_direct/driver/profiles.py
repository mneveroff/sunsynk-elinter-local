"""Model-specific register layouts for E-Linter Direct."""

from dataclasses import dataclass, replace

from .const import SOLARK, SUNSYNK
from .protocol import ProtocolError, Sensor
from .status import BLOCKS, SETTINGS, STATUS, SWITCHES, status


@dataclass(frozen=True)
class Profile:
    manufacturer: str
    model: str
    ranges: tuple[tuple[int, int], ...]
    fields: tuple[Sensor, ...]

    extras: tuple[tuple[int, int], ...] = ()

    @property
    def binary(self):
        return SWITCHES if self.extras else {}

    @property
    def sensors(self):
        powers = ["pv_power", "battery_charge_power", "battery_discharge_power"]
        if self.extras:
            powers.extend(["grid_import_power", "grid_export_power"])
        derived = tuple(
            Sensor(
                k,
                "PV power" if k == "pv_power" else k.replace("_", " ").capitalize(),
                None,
                "W",
                "power",
            )
            for k in powers
        )
        return (
            *self.fields,
            *derived,
            Sensor(
                "last_report", "Last report", None, None, "timestamp", state_class=None
            ),
            *(
                (*STATUS, Sensor("grid_current", "Grid current", None, "A", "current"))
                if self.extras
                else ()
            ),
        )

    def decode(self, registers):
        values = {field.key: field.read(registers) for field in self.fields}
        if not 0 <= values["battery_soc"] <= 100:
            raise ProtocolError("Invalid battery percentage")
        values["pv_power"] = sum(
            v for k, v in values.items() if k.startswith("pv") and k.endswith("_power")
        )
        watts = values["battery_power"]
        values.update(
            battery_charge_power=max(0, -watts), battery_discharge_power=max(0, watts)
        )
        if self.extras:
            values["grid_current"] = round(
                sum(
                    registers[i] if registers[i] < 32768 else registers[i] - 65536
                    for i in (160, 161)
                )
                / 100,
                2,
            )
            ct = values["grid_ct_power"]
            values.update(grid_import_power=max(0, ct), grid_export_power=max(0, -ct))
            values.update(status(registers))
            for key in (
                "battery_low_capacity",
                "battery_restart_capacity",
                "battery_shutdown_capacity",
            ):
                if (values[key] or 0) > 100:
                    values[key] = None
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


# Keep energy words in low, high order even when frequency separates them.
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


# Split-phase voltage and CT conventions follow Sol-Ark Local (LICENSE-solark.txt).
def split_phase_fields():
    for field in SUNSYNK_FIELDS:
        if field.key.startswith(("battery_", "pv1_", "pv2_")) or field.key in (
            "inverter_power",
            "inverter_frequency",
            "grid_frequency",
        ):
            yield (
                replace(field, signed=False)
                if field.key in ("pv1_power", "pv2_power")
                else field
            )
    for group, start in (("grid", 150), ("inverter", 154)):
        for index, leg in enumerate(("_l1", "_l2", "")):
            label = leg[1:].upper() or "L1-L2"
            yield Sensor(
                f"{group}_voltage{leg}",
                f"{group.title()} {label} voltage",
                start + index,
                "V",
                "voltage",
                0.1,
            )
    for kind, start in (("grid", 167), ("grid_ct", 170)):
        for index, leg in enumerate(("_l1", "_l2", "")):
            label = "Grid CT" if kind == "grid_ct" else "Grid internal"
            yield Sensor(
                f"{kind}_power{leg}",
                f"{label} {leg[1:].upper() or 'total'} power",
                start + index,
                "W",
                "power",
                10,
                True,
            )
    yield Sensor("pv3_power", "PV3 power", 188, "W", "power")
    yield Sensor("pv3_voltage", "PV3 voltage", 113, "V", "voltage", 0.1)
    yield Sensor("pv3_current", "PV3 current", 114, "A", "current", 0.1)


PROFILES = {
    SUNSYNK: Profile(
        "Sunsynk",
        "SYNK-5K-SG04LP1",
        ((70, 17), (90, 8), (108, 5), (150, 20), (172, 12), (184, 10)),
        SUNSYNK_FIELDS + SETTINGS,
        BLOCKS,
    ),
    SOLARK: Profile(
        "Sol-Ark",
        "18K PV",
        ((79, 21), (100, 20), (120, 20), (140, 20), (160, 20), (180, 20)),
        tuple(split_phase_fields()),
    ),
}

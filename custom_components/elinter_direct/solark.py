# Adapted from jayburkard/ha-solark-local. See LICENSE-solark.txt.
"""Sol-Ark 18K PV. Positive battery power denotes discharge in both profiles."""

from .protocol import Sensor

SOLARK_SENSORS = [
    Sensor("grid_frequency", "Grid frequency", 79, "Hz", "frequency", 0.01),
    Sensor("grid_voltage_l1", "Grid L1 voltage", 150, "V", "voltage", 0.1),
    Sensor("grid_voltage_l2", "Grid L2 voltage", 151, "V", "voltage", 0.1),
    Sensor("grid_voltage", "Grid L1-L2 voltage", 152, "V", "voltage", 0.1),
    Sensor("inverter_voltage_l1", "Inverter L1 voltage", 154, "V", "voltage", 0.1),
    Sensor("inverter_voltage_l2", "Inverter L2 voltage", 155, "V", "voltage", 0.1),
    Sensor("inverter_voltage", "Inverter L1-L2 voltage", 156, "V", "voltage", 0.1),
    Sensor("grid_power_l1", "Grid internal L1 power", 167, "W", "power", 10, True),
    Sensor("grid_power_l2", "Grid internal L2 power", 168, "W", "power", 10, True),
    Sensor("grid_power", "Grid internal total power", 169, "W", "power", 10, True),
    Sensor("grid_ct_power_l1", "Grid CT L1 power", 170, "W", "power", 10, True),
    Sensor("grid_ct_power_l2", "Grid CT L2 power", 171, "W", "power", 10, True),
    Sensor("grid_ct_power", "Grid CT total power", 172, "W", "power", 10, True),
    Sensor("inverter_power", "Inverter power", 175, "W", "power", signed=True),
    Sensor(
        "battery_temperature",
        "Battery temperature",
        182,
        "°C",
        "temperature",
        0.1,
        offset=-100,
    ),
    Sensor("battery_voltage", "Battery voltage", 183, "V", "voltage", 0.01),
    Sensor("battery_soc", "Battery state of charge", 184, "%", "battery"),
    Sensor("battery_power", "Battery power", 190, "W", "power", 1, True),
    Sensor("battery_current", "Battery current", 191, "A", "current", 0.01, True),
    Sensor("inverter_frequency", "Inverter frequency", 193, "Hz", "frequency", 0.01),
]
for number in range(1, 4):
    SOLARK_SENSORS.extend(
        [
            Sensor(
                f"pv{number}_voltage",
                f"PV{number} voltage",
                107 + 2 * number,
                "V",
                "voltage",
                0.1,
            ),
            Sensor(
                f"pv{number}_current",
                f"PV{number} current",
                108 + 2 * number,
                "A",
                "current",
                0.1,
            ),
            Sensor(
                f"pv{number}_power", f"PV{number} power", 185 + number, "W", "power"
            ),
        ]
    )

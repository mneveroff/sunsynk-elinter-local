# SPDX-License-Identifier: MIT
"""Physical measurements from the observed single-phase solar logger.

The channel names and register assignments follow the independent meter's
labels. Battery current and power are positive on discharge. Positive inverter
power supplies the load. Both directions were observed for these three fields.
Grid CT power was positive on import. Its negative direction is inferred.
Other currents and load/PV power are treated as unsigned magnitudes.

Only the first grid current channel (160) varied. Register 161 is ignored
for this single-phase installation. Grid connection code, PV2 current and
power, grid export energy and all counter high words were constant. Their
behaviour outside those values is unverified. PV2 uses the PV1 scales.
"""

from datetime import datetime
from typing import Union

from logger_wire import read_report


def _signed(word: int) -> int:
    return word - 65536 if word >= 32768 else word


def measurements(packet: bytes) -> dict[str, Union[datetime, int, float]]:
    """Return device time and readings in A, W, %, °C, V, Hz and kWh.

    The clock is naive. grid_connected is the unmodified integer device code.
    Invalid packets raise ValueError. No smoothing or sampling is applied.
    """
    report = read_report(packet)
    r = report.registers

    def energy(low: int, high: int) -> float:
        return (r[low] | (r[high] << 16)) / 10

    return {
        "device_time": report.device_time,
        "battery_current": _signed(r[191]) / 100,
        "battery_power": _signed(r[190]),
        "battery_soc": r[184],
        "battery_temperature": (r[182] - 1000) / 10,
        "battery_voltage": r[183] / 100,
        "dc_transformer_temperature": (r[90] - 1000) / 10,
        "grid_connected": r[194],
        "grid_ct_power": _signed(r[172]),
        "grid_current": r[160] / 100,
        "grid_frequency": r[79] / 100,
        "grid_voltage": r[150] / 10,
        "inverter_current": r[164] / 100,
        "inverter_power": _signed(r[175]),
        "inverter_voltage": r[154] / 10,
        "load_frequency": r[192] / 100,
        "load_power": r[178],
        "pv1_current": r[110] / 10,
        "pv1_power": r[186],
        "pv1_voltage": r[109] / 10,
        "pv2_current": r[112] / 10,
        "pv2_power": r[187],
        "pv2_voltage": r[111] / 10,
        "radiator_temperature": (r[91] - 1000) / 10,
        "total_battery_charge": energy(72, 73),
        "total_battery_discharge": energy(74, 75),
        "total_grid_export": energy(81, 82),
        "total_grid_import": energy(78, 80),  # 79 is grid frequency.
        "total_load_energy": energy(85, 86),
        "total_pv_energy": energy(96, 97),
    }

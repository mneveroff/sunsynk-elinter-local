"""Send synthetic registers and results as JSON to an isolated Sunsynk library install."""

import json
import subprocess
import sys

from custom_components.elinter_direct.driver.profiles import PROFILES, SUNSYNK

cases = []
for direction in (-1, 1):
    registers = {i: i * 2 for i in range(316)}
    registers.update(
        {
            194: 1,
            217: 10,
            218: 25,
            219: 15,
            232: 1,
            243: 1,
            247: 1,
            248: 255,
            79: 4999,
            182: 1265,
            184: 65,
            90: 1111,
            91: 1122,
            80: 1,
            186: 8,
            187: 20,
        }
    )
    for reg in (160, 169, 172, 175, 178, 190, 191):
        registers[reg] = (direction * reg) & 65535
    profile = PROFILES[SUNSYNK]
    values = profile.decode(registers)
    keys = (
        [field.key for field in profile.fields if field.key != "battery_capacity"]
        + list(profile.binary)
        + ["grid_current"]
    )
    cases.append([registers, {k: values[k] for k in keys}])
subprocess.run(
    [
        sys.argv[1],
        "-c",
        """
import json,sys,math
from sunsynk.definitions.single_phase import SENSORS
for regs,values in json.load(sys.stdin):
    for key,value in values.items():
        field=SENSORS.all["grid_charge_battery_current" if key=="grid_charge_current" else key]
        other=field.reg_to_value(tuple(regs[str(i)] for i in field.address))
        assert math.isclose(other,value), (key,value,other)
    print(len(values),"matching readings")
""",
    ],
    input=json.dumps(cases),
    text=True,
    check=True,
)

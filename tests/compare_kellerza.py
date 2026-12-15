"""Send synthetic registers and results as JSON to an isolated Sunsynk library install."""

import json
import subprocess
import sys

from custom_components.elinter_direct.profiles import PROFILES, SUNSYNK

cases = []
for direction in (-1, 1):
    registers = {i: i * 2 for i in range(200)}
    registers.update(
        {79: 4999, 182: 1265, 184: 65, 90: 1111, 91: 1122, 80: 1, 186: 8, 187: 20}
    )
    for reg in (169, 172, 175, 178, 190, 191):
        registers[reg] = (direction * reg) & 65535
    cases.append([registers, PROFILES[SUNSYNK].decode(registers)])
subprocess.run(
    [
        sys.argv[1],
        "-c",
        """
import json,sys,math
from sunsynk.definitions.single_phase import SENSORS
for regs,values in json.load(sys.stdin):
    for key,value in values.items():
        if key=="pv_power":
            other=sum(values[k] for k in ("pv1_power","pv2_power"))
        else:
            field=SENSORS.all[key]
            other=field.reg_to_value(tuple(regs[str(i)] for i in field.address))
        assert math.isclose(other,value), (key,value,other)
    print(len(values)-1,"direct matches plus the sum of the two PV inputs")
""",
    ],
    input=json.dumps(cases),
    text=True,
    check=True,
)

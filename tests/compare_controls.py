"""Compare encoded words against the optional KellerZA driver in a second venv."""

import json
import subprocess
import sys

from logger_sim import Logger

from custom_components.elinter_direct.driver.controls import (
    ALIASES,
    CONTROLS,
    canonical,
)

reg = Logger().registers
reg[274] = 0x8444
cases = []
for key in (*CONTROLS, *ALIASES):
    spec = CONTROLS[canonical(key)]
    current = spec.read(reg)
    if spec.choices:
        samples = spec.choices
    elif spec.platform == "switch":
        samples = [True, False]
    elif spec.platform == "time":
        samples = [current[:3] + "15"]
    elif spec.platform == "text":
        samples = ["2026-12-17 11:10:09"]
    else:
        samples = [bound / spec.scale for bound in spec.bounds(reg)]
    for sample in samples:
        cases.append((key, spec.register, sample, spec.encode(sample, reg)))
subprocess.run(
    [
        sys.argv[1],
        "-c",
        """
import json,sys
from sunsynk.elinter_controls import BUILTINS,command_words
from sunsynk.state import InverterState
from sunsynk.rwsensors import SwitchRWSensor
regs,cases=json.load(sys.stdin)
assert {case[0] for case in cases}==set(BUILTINS)
for key,address,value,words in cases:
    spec=BUILTINS[key]
    state=InverterState()
    assert spec.address[0]==address
    for dep in spec.dependencies:
        state.values[dep]=dep.reg_to_value(tuple(regs[str(i)] for i in dep.address))
    if isinstance(spec,SwitchRWSensor):
        value="ON" if value else "OFF"
    got=command_words(spec,value,tuple(regs[str(i)] for i in spec.address),state)
    assert list(got)==words,(key,value,got,words)
print(len(BUILTINS),"control names,",len(cases),"matching encodings")
""",
    ],
    input=json.dumps((reg, cases)),
    text=True,
    check=True,
)

# Reading a real-time report

The reader targets the 310-byte type `0x09` packet observed on a single-phase Sunsynk inverter.
The rest of the service handles the network session, settings and MQTT.
No logger captures, serial numbers or meter exports are needed to run the tests.

## Where the measurements come from

An independent analysis used 433 reports with the identifier region blanked, covering 430 distinct device timestamps.
The inputs were the recorded packets, a separate battery monitor and the inverter’s Modbus readings.
The analyst had no existing decoder or upstream field table.
First the analysis located changing quantities by their daily patterns, units and physical relationships.
A near-simultaneous Modbus read then located two contiguous blocks of register values.
The channel metadata of the installed [Sunsynk add-on](https://github.com/kellerza/sunsynk) helped distinguish several readings that tracked each other.

| Modbus registers, inclusive | Packet bytes, zero-based | Exact matches in the paired read | Largest difference in raw counts |
| --- | --- | ---: | ---: |
| 60–124 | 58–187 | 61 of 65 | 1 |
| 150–199 | 188–287 | 37 of 50 | 14 |

The meter was read about four seconds before the report arrived.
A constant word alone cannot establish an address, so its position is inferred from its neighbours.
The gap in register numbers matters.

[The packet reader](../logger_wire.py) checks length, header and calendar fields, reads the local device time at bytes 37–42 and unpacks the two blocks as unsigned big-endian words.
[The measurement layer](../measurements.py) handles signed values, scaling and energy counters.
[The MQTT adapter](../elinter_local.py) retains the existing topic and entity IDs.
The disabled-by-default `load_voltage` and `load_current` IDs refer to the inverter AC terminals and have corresponding display names.

## Checks and limits

- Battery watts matched volts times signed amps, truncated toward zero, at every distinct device time.
  The separate battery monitor reports the opposite sign convention.
- Load power equalled grid power plus inverter power on this installation.
  Several AC channels were identical throughout the sample, so their roles rely on the independent register labels.
- The one active PV string produced power in daylight.
  Voltage times current was within 19 W of the power reading, consistent with coarse current resolution.
- The packets did not exercise a grid disconnect, negative grid power, generation on the second string or nonzero high words in the totals.
  Positive grid CT power means import.
  The decoder assumes negative values mean export and applies the first string’s scales to the second.
  Totals combine unsigned low and high words in tenths of a kWh.
  The grid import pair skips the frequency register between the two words.
- After implementation, a compatibility replay against the previous private version matched all 35 MQTT values across 434 packets, including the extra report paired with the meter.
  Agreement with another decoder cannot validate an unobserved operating state.

## Running the tests

Use Python 3.12 and install the same MQTT client as the container, then run the tests from the repository root.

```sh
python3 -m pip install paho-mqtt==2.1.0
python3 -m unittest discover -v
```

Tests construct synthetic packets, including sign changes, larger totals and two nonzero PV inputs.
They require no broker, logger, inverter or internet access after installation.

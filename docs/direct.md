# How Direct reads the logger

[Installation](install/README.md) · [Migration](migration.md) · [Example dashboards](../examples/README.md)

The logger carries Modbus RTU reads over local HTTP.
Direct uses function 03 for all reads.
[Optional controls](controls.md) use function 16 for one named setting on a single-phase Sunsynk.
The clock uses three registers in one request.
The other settings use one register each.
Direct preserves unrelated bits in shared registers.
Before a change, Direct checks the paired inverter identity, rated power and previous setting and any dependent limits.
It sends at most one write and checks the identity and value again, even if the acknowledgement was lost.
Only a matching readback confirms the change.
A timeout can leave the outcome unknown, so check the inverter before trying again.
It checks the address, length and CRC of each reply and checks the inverter identity on each poll.
Choose the exact model because the serial number alone cannot identify the register layout.

## Readings

| Group | Sunsynk SYNK-5K-SG04LP1 | Sol-Ark 18K PV |
| --- | --- | --- |
| PV | Two inputs and total power | Three inputs and total power |
| Battery | Charge, voltage, current, temperature, signed power, charge and discharge power | Same |
| Grid | Frequency, voltage, current, internal and CT power, import, export, connection | Frequency, split-phase voltages, internal and CT power for each leg and total |
| Inverter | Voltage, current, power, frequency, two temperatures, rated power, clock, state and fault codes | Split-phase voltages, power and frequency |
| House | Demand and frequency | Unverified |
| Energy | Daily and lifetime solar, load, battery charge, battery discharge, import and export | Unverified |
| Settings | Timer, six slots, battery limits, grid charging, export and load priority | Unverified |

Battery power and current are positive during discharge and negative during charging.
This differs from the sign used by Sol-Ark Local.
For Sunsynk, positive grid CT power means import.
Check CT direction against a known import.
The two profiles use different CT scales.
Each poll takes several seconds, so power readings can differ briefly as demand changes.

**Timer** shows the start time and SOC target of each period.
The `slots` attribute includes the end time, power in watts, grid and generator charge flags and raw flags.
**Use timer** shows whether the timer is enabled.
**Inverter time** is the inverter’s local wall clock.
**Last report** is the time Home Assistant finished a successful full poll.

## Recovery

With the default 30-second interval, Home Assistant refreshes Sunsynk power readings, battery readings and grid connection every 10 seconds.
Every third read includes all readings, settings and fault codes.
Select 5 seconds for faster live updates or 0 to disable extra reads.
Other full intervals and Sol-Ark keep the configured delay after each full poll.
The standalone client reads complete snapshots only.

Direct checks the inverter identity every time.
It reads three groups for a standard Sunsynk snapshot and two for live updates.
Additional controls can require extra reads.
If the logger rejects the address or length of a group, Direct uses smaller reads without extra live polls until reload.
After a failed poll, recovery always starts with a full read.

Direct asks the operating system for a local TCP port for each connection.
It skips ports that Direct used in the last three minutes in the same process.
The Ethernet logger tested here rejected connections on recently used ports.
This does not change network settings for other integrations.

A normal poll has a 40-second deadline.
If a read times out, the HTTP payload is invalid or the reply is truncated or fails its checksum, Direct retries that group up to twice.
It waits one second before the first retry and three seconds before the second.
These failures share one retry limit, even when they occur during readback after a write.
For identity and control checks, a `busy` reply delays the first retry by five seconds and the second by ten.
If the logger replies `busy` during a data read, Direct immediately discards the partial set.
It waits five seconds, checks the inverter identity and starts the full set again once.
The same restart applies if the final identity attempt returns `busy`.
Only this restart extends the deadline to 60 seconds from the start of the poll.
It does not repeat a write.
During that time Home Assistant keeps the last complete readings.
Check Last report to see when they were collected.
Direct discards a poll if it runs out of retries.
A valid frame with the wrong unit ID or an unexpected register count ends the poll immediately, as does a change of inverter identity.
If the logger replies `busy`, Home Assistant keeps the last sensor readings for up to 60 seconds from the last successful live or full read.
Retries do not extend this deadline or change **Last report**, which records the last full read.
Controls stay unavailable until a fresh full read succeeds.
If the deadline passes or a poll fails for another reason, the readings become unavailable.
Direct never restores old readings after an outage.

After a failed poll, Direct tries a full read after five seconds.
If the next poll also fails, Direct waits 15 seconds before trying again.
Further failures use the configured interval, then double it on each failure up to five minutes.
Diagnostics count successful polls, failed polls, busy responses and individual retries since the integration loaded.
`damaged_frames` counts short or checksum-invalid register replies, including failures recovered by a later read.
A failed poll still counts as a failure while the last readings are visible.
`holding_readings` shows whether the grace period is active and `held_polls` counts failed polls covered by it.
`busy_recoveries` counts complete polls that succeeded after this restart.
If another inverter answers, Home Assistant also raises a repair notice.
A complete poll restores the normal delay.
If firmware explicitly rejects an optional register group as an illegal address, its readings stay unknown until reload.
Other groups continue updating.

## Development

The [Sunsynk definitions](../custom_components/elinter_direct/driver/profiles.py) use the names, units and signs from [KellerZA Sunsynk](https://github.com/kellerza/sunsynk/tree/7da179e625dffe0c4a0faecf0ac1801464e40d24).
[PR 708](https://github.com/kellerza/sunsynk/pull/708) prompted the test on this logger.
The HTTP client, frame checks and split-phase mapping draw on [Sol-Ark Local](https://github.com/jayburkard/ha-solark-local/tree/9ad28b01c4d5dd0841b1891ef0183de14c129a63) under its [MIT licence](../custom_components/elinter_direct/LICENSE-solark.txt).

Use Python 3.14 and Home Assistant Core 2026.12.2.
The integration has no extra runtime dependencies.
The optional comparison uses KellerZA’s actual sensor decoders in a separate Python environment at the revision linked above.
It checks 52 fields in two synthetic scenarios.
For the optional control comparison use the [E-Linter branch of KellerZA Sunsynk](https://github.com/mneveroff/sunsynk/tree/22f7f5f29ae59ca7165c2e69476eac6f8a7cc4dd).
The comparison checks register addresses and encoded values with synthetic data.
Neither command contacts an inverter.

```sh
python -m unittest discover -s tests
PYTHONPATH=. python tests/compare_kellerza.py /path/to/sunsynk/.venv/bin/python
PYTHONPATH=. python tests/compare_controls.py /path/to/sunsynk/.venv/bin/python
```

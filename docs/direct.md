# E-Linter Direct for Home Assistant

Read your inverter over the local network using the E-Linter logger already plugged into it.
Home Assistant requests measurements directly from the logger.
You do not need an MQTT broker, DNS overrides, cloud credentials or a separate Modbus adapter.

This is an experimental, read-only integration.
Keep your existing monitoring in place until you have checked the readings.

## Check your equipment

| Inverter | Status | Readings |
| --- | --- | --- |
| Sunsynk SYNK-5K-SG04LP1 | Tested on one AEMT-0005-01 on Ethernet | Two PV inputs, grid, load, battery, temperatures and daily and lifetime energy |
| Sol-Ark 18K PV | Experimental, tested with simulated readings only | Three PV inputs, split-phase voltages, grid, battery and temperature |

Choose the exact model.
The same register can mean different things on different inverters.
For example, the 18K PV profile scales grid power by ten.
The integration checks identity on each update but cannot identify every model from the serial number.
Other models, the Wi-Fi-only stick and Solarman loggers are outside this test.

## Install the preview

1. Use Home Assistant Core 2026.12 or later.
   Reserve the logger's IPv4 address in your router.
   Allow Home Assistant to reach that address on TCP port 80.
2. Copy the entire [elinter_direct folder](../custom_components/elinter_direct) into the Home Assistant configuration directory under `custom_components`.
   Check that the resulting path is `custom_components/elinter_direct/manifest.json`.
3. Restart Home Assistant Core.
4. Open **Settings → Devices & services → Add integration** and search for **E-Linter Direct**.
5. Enter the logger's local IPv4 address and choose your inverter model.
   Leave the Modbus unit ID at 1 unless your installer changed it.
6. Open the device and check battery charge, power and grid readings against the inverter display.
   Use **Configure** to set the interval from 15 to 300 seconds.
   The default is 30 seconds.

Use **Reconfigure** if the logger moves to a different address.
The integration checks the inverter identity before reusing the existing entities.
It does not send settings or clock updates.
It cannot restore cloud access if the logger is already redirected or blocked.
The direct reader has been tested with the existing local receiver running.
Simultaneous operation with Sunsynk Connect still needs testing.

## Using the readings
For Sunsynk, paste the [example card](../examples/direct.yaml) into a manual card on a dashboard.
Check the entity IDs against the ones on your device.

Battery power and current are positive during discharge and negative during charging for both profiles.
The sign for the 18K PV differs from Sol-Ark Local.
Check your CT direction against a known import before relying on grid power.
The Sunsynk profile reads energy counters directly from the inverter.
Only add one source per meter to the Energy dashboard.

One poll collects several groups of registers over a few seconds.
If any request fails, the integration marks the readings unavailable and increases the time between attempts.
It resumes normal polling after a complete successful read.
Do not use two HTTP readers on the same logger.
Keep the HTTP interface on a trusted local network.

## Existing MQTT installations

E-Linter Direct creates a separate device.
It does not rename entities or copy history.
The existing app can continue to receive pushed reports while you compare readings.
The [MQTT dashboard](../examples/dashboard.yaml) and existing automations still use the original entities.
Check energy counters and automations before switching any references.
To stop the preview, disable or remove E-Linter Direct in **Devices & services**.
Remove only its directory and restart Core to uninstall the code.

## Implementation and credits

The logger transports Modbus RTU reads over HTTP.
The client issues only function 03 and checks the device address, response length and CRC.
Profiles specify read ranges, units, signs and scales.
No raw device identity appears in the entity names.

The HTTP client, frame checks and Sol-Ark map are adapted from [jayburkard/ha-solark-local](https://github.com/jayburkard/ha-solark-local/tree/9ad28b01c4d5dd0841b1891ef0183de14c129a63) under its [MIT licence](../custom_components/elinter_direct/LICENSE-solark.txt).
The Sunsynk profile builds on the existing local measurements and uses the sensor names and conventions in [KellerZA Sunsynk](https://github.com/kellerza/sunsynk/tree/7da179e625dffe0c4a0faecf0ac1801464e40d24).
[Draft PR 708](https://github.com/kellerza/sunsynk/pull/708) prompted testing on this logger.
The [comparison script](../tests/compare_kellerza.py) checks synthetic readings against a separate installation of that library.
Home Assistant does not load KellerZA or an MQTT client to use this integration.

## Run the checks

Use Python 3.14 with Home Assistant Core 2026.12.2 and paho-mqtt installed.
Run the following from the repository root.

```sh
python -m unittest
python -m unittest discover -s tests
```

For an independent check, install KellerZA Sunsynk in a separate environment.
Pass the path to its Python executable to the comparison script.

```sh
PYTHONPATH=. python tests/compare_kellerza.py /path/to/sunsynk/.venv/bin/python
```

The test compares 35 measurements in each of two scenarios.
It checks the sum of the two PV inputs separately.

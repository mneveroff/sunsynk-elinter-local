# elinter-local

A local stand-in for the Sunsynk cloud that the **E-Linter** data logger reports to.
It answers the logger the way the cloud does, decodes the inverter data the logger sends, and publishes it to Home Assistant over MQTT with discovery.
The logger can then be cut off from the internet completely.

Status: works on one installation (Sunsynk SYNK-5K-SG04LP1 with an E-Linter Ethernet logger, December 2026).
Other inverters and logger firmwares may use different field offsets.

![Home Assistant showing solar production, house demand, grid import and battery charging](docs/inverter.png)

## Home Assistant dashboard

Copy [the dashboard YAML](examples/dashboard.yaml) into the **Raw configuration editor** of a new, empty dashboard.
The example uses only built-in cards and the MQTT entities from this service.
It was tested on Home Assistant 2026.12.2.

The header shows the inverter’s last report time.
The two charts show five-minute averages over the last day and fill in as Home Assistant collects statistics.
The separate charging and discharging tiles use positive values for each direction.

<details>
<summary>See the device’s Sensors card in Home Assistant</summary>

<img src="docs/logger-sensors.png" width="440" alt="Part of the inverter’s MQTT Sensors card with battery, grid, load and PV readings">

</details>

## Why

Newer Sunsynk installs ship with an E-Linter logger instead of the older Solarman-based dongles.
It has no local API (only a web config page on port 80) and sends everything to the cloud over a custom TCP protocol on port 51100.
Projects that handle the older Solarman dongles locally don't apply to it.

If you can wire into the inverter's RS485 Modbus port, a Modbus gateway plus [kellerza/sunsynk](https://github.com/kellerza/sunsynk) is the better route: faster polling, more registers, and settings control.
This project is for when you want local data from the logger you already have, without opening the inverter.

## How it works

1. Your router's DNS answers the logger's lookups of `ukiot.sunsynk.net` (data) and `iot.e-linter.com` (heartbeat) with the IP of the host running this container.
2. The logger connects to TCP 51100 on that host. This service answers each frame the way the real cloud did in a recorded session: acks, the current time, and a fixed parameter list.
3. Realtime frames (type 0x09, about every 5 minutes) and holding-register dumps (type 0x0a, about every 40 s) are decoded and published to MQTT.
4. Every raw frame is also written to `data/frames/` (kept `KEEP_DAYS`) so more fields can be decoded later.

In normal operation it sends no control commands.
It does answer the logger's time requests, so it sets the inverter's clock from `TIME_ZONE`, just as the cloud would.

## Setup

1. Give the logger a fixed IP and, ideally, block its internet access (it doesn't need any once this runs).
2. Add DNS overrides on your router: `ukiot.sunsynk.net` and `iot.e-linter.com` → the Docker host.
   If your logger talks to a different regional host, check your router's DNS log for what it looks up.
3. If the logger and the host are on different VLANs, allow logger → host TCP 51100.
4. Create an MQTT user for it in Home Assistant (Mosquitto add-on users or an HA user).
5. `cp .env.example .env`, fill it in, `chmod 600 .env`, then `docker compose up -d --build`.
6. Within a few minutes a device **"Sunsynk inverter"** appears under Settings → Devices & services → MQTT.
   Power-cycle the logger after the DNS change so it looks the hosts up again.

## Entities

All sensors are `sensor.sunsynk_*` (MQTT discovery):

- Energy totals (kWh, `total_increasing`): PV production, battery charged / discharged, grid import / export, load consumption.
- Power (W): PV (and PV1/PV2), battery (+ discharge / − charge), grid CT (+ import / − export), inverter, load, and split charge/discharge and import/export helpers.
- Voltage, current and frequency for PV strings, battery, grid and load.
- Battery SOC, battery temperature, inverter DC and AC temperatures.
- `last_report`: the inverter's own timestamp from the frame, which is useful for spotting clock drift.
- Settings from the register dump: the six timer slots (`timer` summary), battery capacity, max charge/discharge current, shutdown/restart/low-battery SOC.
- `binary_sensor.sunsynk_grid_connected`.

The PV and energy totals plug straight into the Energy dashboard.
The disabled-by-default load voltage and current IDs show inverter AC readings on this model.

## Protocol notes

Plain TCP, no TLS:

```
a5 | dev (0e) | dir (01 = from logger) | type | flag | seq (4) | len (2, big endian) | payload
reply: a5 | dev | a1 | type | flag | seq | len | payload
```

| Type | From logger | Reply |
|---|---|---|
| 0x00 | 11-byte heartbeat (to `iot.e-linter.com`) | `a5 02 02` + 8 zero bytes |
| 0x01 | login (logger ID) | current time (YY MM DD hh mm ss) + `00 1d` |
| 0x02 | device info (flag 02) | empty, flag 03 |
| 0x05 | time request | current time |
| 0x09 | 310-byte realtime data | ack |
| 0x0a | 647-byte holding-register dump, registers 170–470: offset = 205 + 2 × (reg − 250) | ack |
| 0x0b | versions | fixed parameter list (`BLOB_0B`, as captured from the cloud) |
| other | – | ack (`a5 0e a1 type 01 seq 00 00`) |

`RELAY=1` is a research mode: it forwards the logger's sessions to the real cloud servers and logs both directions raw.
The capture behind the table above was made this way.

## Decoder and provenance

The current decoder reads two register blocks directly from the recorded packet format.
See [how the decoder was developed and tested](docs/decoder.md) for the evidence, limits and offline test instructions.

An earlier private prototype used [bmerry/sunsniff](https://github.com/bmerry/sunsniff) as a reference for field offsets.
The independent reader replaces that table.
The MQTT adapter keeps the existing entity IDs.

## Licence

[MIT](LICENSE) for the current implementation.

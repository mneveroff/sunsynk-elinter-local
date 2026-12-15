# Local Sunsynk monitoring in Home Assistant with E-Linter

[![HA apps release](https://img.shields.io/github/v/release/mneveroff/home-assistant-apps?include_prereleases&label=HA%20apps)](https://github.com/mneveroff/home-assistant-apps/releases)
[![App image builds](https://img.shields.io/github/actions/workflow/status/mneveroff/home-assistant-apps/images.yml?event=push&label=app%20images)](https://github.com/mneveroff/home-assistant-apps/actions/workflows/images.yml)
[![MIT licence](https://img.shields.io/badge/licence-MIT-blue)](LICENSE)
[![Sponsor on GitHub](https://img.shields.io/badge/Sponsor-mneveroff-ea4aaa)](https://github.com/sponsors/mneveroff)

See solar production, household demand, grid use and battery charging in Home Assistant. Connect your E-Linter logger over Ethernet or Wi-Fi. No Modbus adapter or extra inverter wiring is needed.

## Choose how to connect

- **[E-Linter Direct](docs/direct.md)** is a native Home Assistant integration in preview.
  It reads the logger every 30 seconds by default, without DNS changes or MQTT.
  Tested on a Sunsynk SYNK-5K-SG04LP1 over Ethernet.
  The Sol-Ark 18K PV profile has only been tested with simulated readings.
- **[E-Linter Local](#installation)** is the existing Home Assistant app and Docker receiver.
  It uses local DNS and MQTT.
  Its installation button, dashboard and instructions are below.

[![Add the app repository to Home Assistant](https://my.home-assistant.io/badges/supervisor_add_addon_repository.svg)](https://my.home-assistant.io/redirect/supervisor_add_addon_repository/?repository_url=https%3A%2F%2Fgithub.com%2Fmneveroff%2Fhome-assistant-apps)

[Installation guide](#installation) · [Compatibility](#logger-and-inverter-compatibility) · [Dashboard YAML](examples/dashboard.yaml) · [Standalone Docker](#standalone-docker) · [HA Community](https://community.home-assistant.io/t/1039837)

![E-Linter readings alone, with solar and house power, grid import and export, battery readings and daily charts](docs/inverter.png)

**Tested on one Sunsynk SYNK-5K-SG04LP1 in the UK, using the same E-Linter logger over Ethernet and Wi-Fi.**
Power readings arrived about every five minutes.

E-Linter Local is an unofficial app. It receives logger reports on your own network and publishes them through MQTT discovery.
You need control of local DNS. Redirecting the logger interrupts updates to Sunsynk Connect.

If this helped you, you can [sponsor me on GitHub](https://github.com/sponsors/mneveroff) or [buy me a pint](https://donate.stripe.com/dR6fZJ5Tu4yA2pq145).

## Installation

[Step-by-step installation with screenshots](docs/install/README.md)

Use **Home Assistant OS** with a running MQTT broker and the [MQTT integration](https://www.home-assistant.io/integrations/mqtt/).
If you need a broker, install **Mosquitto broker** from **Settings → Apps → Install app**, start it and confirm MQTT under **Settings → Devices & services**.

1. [Add the app repository](https://my.home-assistant.io/redirect/supervisor_add_addon_repository/?repository_url=https%3A%2F%2Fgithub.com%2Fmneveroff%2Fhome-assistant-apps) and confirm **Add**. To add it manually, open **Settings → Apps → Install app → ⋮ → Repositories**, paste `https://github.com/mneveroff/home-assistant-apps` and select **Add**.
2. Open **Settings → Apps → Install app**, search for **E-Linter Local for Sunsynk** and select **Install**. Leave the MQTT host blank if you use the Mosquitto app.
3. In **Configuration**, set the inverter’s time zone. The app answers the logger’s clock requests. Save, start the app and check **Log** for MQTT and a listener on TCP 51100.
4. [Point the logger at Home Assistant using local DNS](#route-the-logger). This interrupts updates to Sunsynk Connect. Keep the previous records for rollback.
5. Allow about five minutes for power readings. Check **Log** for both measurements and settings, then open **Settings → Devices & services → MQTT** to find the inverter.

[Configuration guide](https://github.com/mneveroff/home-assistant-apps/blob/main/elinter/DOCS.md) · [Dashboard YAML](examples/dashboard.yaml)

## Route the logger

Choose Ethernet or Wi-Fi on the logger. The app uses the same settings for both. If you switch, check the new connection’s MAC and IP addresses and update any DNS or firewall rules tied to the old ones.

Check which hostnames your logger uses before changing DNS.
For the tested UK logger, replace the example address `192.0.2.20` in both records with the LAN address of your Home Assistant OS or Docker host.

| Name | Local A record |
| --- | --- |
| `ukiot.sunsynk.net` | `192.0.2.20` |
| `iot.e-linter.com` | `192.0.2.20` |

Scope the overrides to the logger where possible.
Allow the logger to reach that host on TCP 51100 across any VLANs.
The service binds to all host interfaces and uses unencrypted TCP, so keep the listener on a trusted network.
Once the logger reconnects and resolves the local addresses, [check both MQTT feeds](examples/README.md).
Block the logger’s internet access if you want local-only operation and verify that new readings continue to arrive.

To return to cloud monitoring, restore the previous DNS and network rules, then let the logger reconnect.
Stopping the app or container alone leaves the logger pointing at the local host.

## Logger and inverter compatibility

Check the **logger** as well as the inverter model.
The logger determines how reports arrive and the inverter determines what the numbers mean.

| Inverter and logger | Status | Evidence |
| --- | --- | --- |
| Sunsynk SYNK-5K-SG04LP1 · E-Linter AEMT-0005-01 | **Verified** | The same logger sent measurements and settings over Ethernet and 2.4 GHz Wi-Fi. One active PV string. See [decoder checks and limits](docs/decoder.md). |
| Sunsynk SYNK-3.6K-SG04LP1 · E-Linter Ethernet | **Untested candidate** | The [ECCO datasheet](https://www.sunsynk.org/uploads/1779869600190-Sunsynk_Ecco_SG04LP1_Datasheet_v12_English.pdf) covers both models. The register layout still needs checking. |
| Sunsynk ECCO · E-Linter Wi-Fi-only stick | **Untested candidate** | [Sunsynk's Wi-Fi guide](https://support.sunsynk.com/support/solutions/articles/103000400844-set-fail-error) lists the same two destinations on TCP 51100. The reports may differ. |
| Any inverter with a Solarman V5 logger | **Unsupported** | The receiver does not implement Solarman V5. |

There is no verified pairing here for Deye, Sol-Ark, split-phase or three-phase inverters.
A matching port or logger brand alone cannot establish compatibility.
Use one inverter per MQTT broker.

If you're testing another pairing, compare the charge level, power direction and an energy counter against the inverter display.
[Report your results](#reporting-another-model) even if only one feed works.

## Community reports

| Inverter and logger | Connection | Result | Report |
| --- | --- | --- | --- |
| No independent reports yet | | | |

[Report your setup](https://github.com/mneveroff/home-assistant-apps/issues/new?template=elinter.yml) · [Browse all reports](https://github.com/mneveroff/home-assistant-apps/issues?q=is%3Aissue%20label%3Acompatibility%20label%3Aelinter) · [Discuss on the HA forum](https://community.home-assistant.io/t/1039837)

I’ll add results here after checking the hardware details.
A report applies to the model and connection tested.

## Add individual battery packs

For a compact view, the [Battery Stack Card](https://github.com/mneveroff/battery-stack-card) uses pack sensors from a separate battery reader.
E-Linter alone provides inverter readings only.

![Unified dashboard combining E-Linter power flow with charge, temperature and cell spread for each of four packs](docs/unified.png)

[Unified dashboard YAML](examples/unified.yaml) · [All four demo views](https://github.com/mneveroff/home-assistant-apps/tree/main/examples/demo)

E-Linter supplies the solar, house and grid readings.
Choose one Seplos reader for the battery stack and individual packs.

- **[Seplos USB](https://github.com/mneveroff/seplos-v3-rs485)** listens to the existing RS485 link between packs through one USB cable.
  This is the battery source shown above.
- **[Seplos Bluetooth](https://github.com/mneveroff/seplos-v3-ble)** reads the stack wirelessly.
  Use its Home Assistant app in primary mode for the same battery entity IDs.

Only one reader should publish the primary battery entities at a time.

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

## Which connection should I use?

- **Poll the stock logger directly** with [E-Linter Direct](docs/direct.md) on supported models.
- **Keep Sunsynk Connect** with the [built-in Home Assistant integration](https://www.home-assistant.io/integrations/sunsynk/), which reads from the cloud.
- **Use the existing E-Linter logger locally** with E-Linter Local if you can [set local DNS records](#route-the-logger). Check the hostnames in your region first.
- **Read the inverter directly** with [KellerZA Sunsynk](https://github.com/kellerza/sunsynk) if you have an RS485 Modbus connection and want faster polling or settings control.

## How it works

1. Your router's DNS answers the logger's lookups of `ukiot.sunsynk.net` (data) and `iot.e-linter.com` (heartbeat) with the IP of the host running this container.
2. The logger connects to TCP 51100 on that host. This service answers each frame the way the real cloud did in a recorded session: acks, the current time, and a fixed parameter list.
3. Realtime frames (type 0x09, about every 5 minutes) and holding-register dumps (type 0x0a, about every 40 s) are decoded and published to MQTT.
4. Real-time and settings frames are saved under `data/frames/` for `KEEP_DAYS` days. Other frame types are sampled in local mode.
   Set `KEEP_DAYS=0` to disable recording and rotation, leaving existing files untouched.
   Keep these files private because they can contain serial numbers and network addresses.

In normal operation it sends no control commands.
It does answer the logger's time requests, so it sets the inverter's clock from `TIME_ZONE`, just as the cloud would.

## Standalone Docker

Skip this section if you installed the Home Assistant app.

Use a Linux host with a stable LAN address and a broker connected to Home Assistant.
Create an MQTT user for the logger service.
From the repository root, run `cp -n .env.example .env` and `chmod 600 .env`.
Edit the example values to match your broker and local time zone.

```dotenv
MQTT_HOST=broker.example.org
MQTT_PORT=1883
MQTT_USER=elinter
MQTT_PASS=replace-me
TIME_ZONE=Europe/London
LISTEN_PORTS=51100
KEEP_DAYS=14
STALE_AFTER=900
```

This example listens only on the observed port.
The default also listens on 6666.
Leave `RELAY` unset for local operation.
`INVERTER_MODEL` only changes the display label.
The current MQTT topics, discovery IDs and client ID assume one inverter per broker.

For a fresh installation with standard Linux Docker, create the bind mount for the container’s UID 65534 before starting Compose.
If you already have a data directory or use user namespace remapping, check its ownership instead.

```sh
sudo install -d -m 0700 -o 65534 -g 65534 ./data
docker compose up -d --build
docker compose logs --tail=30 elinter_local
```

Look for `listening on` and an MQTT connection.
A permission error creating `/data/frames` means the container cannot write to the host’s `./data` directory.

Next, [route the logger](#route-the-logger) to the Docker host.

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

The tested device reported version strings `1.5.1.6` and `3.3.8.9`.
The decoder handles 310-byte measurement reports (type `0x09`) and 647-byte settings reports (type `0x0a`).
The fixed reply to type `0x0b` comes from one observed session and may differ on other firmware.
The [decoder comparison](docs/decoder.md) covers 434 reports from the same installation.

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

## Monitoring the feed

Subscribe to `sunsynk/status` for the MQTT connection and check `sunsynk/realtime/availability` and `sunsynk/settings/availability` independently.
After MQTT reconnects, each stream waits for its next valid report before returning online.
The corresponding `sunsynk/realtime/state` and `sunsynk/settings/state` JSON messages carry `received_at` in UTC, stamped by the reader.
Home Assistant exposes these as `sensor.sunsynk_realtime_received_at` and `sensor.sunsynk_settings_received_at` by default.
The separate `sensor.sunsynk_last_report` shows the inverter clock and can drift.

For example, alert if the connection or real-time stream goes offline, or if its receipt time is more than 900 seconds old.
Treat a missing timestamp as unknown until the first report.
Settings alone can keep arriving when measurements stop.
A retained message on subscription does not prove that the feed is live.

Configure notifications in the system consuming these signals.
If upgrading a deployment with direct HTTP push monitoring, move those alerts to a subscriber before switching readers.
The reader no longer sends monitoring webhooks.

## Reporting another model

[Open the compatibility form](https://github.com/mneveroff/home-assistant-apps/issues/new?template=elinter.yml) with the inverter model, phase configuration, logger make and model, Ethernet or Wi-Fi, and firmware versions if known.
Include which of the real-time and settings topics updated and which readings you compared with the display.
If only one feed works, say which one.
Omit serials, registration keys, QR codes, raw frames, full logs and personal network details.

## Decoder and provenance

The current decoder reads two register blocks directly from the recorded packet format.
See [how the decoder was developed and tested](docs/decoder.md) for the evidence, limits and offline test instructions.

An earlier private prototype used [bmerry/sunsniff](https://github.com/bmerry/sunsniff) as a reference for field offsets.
The independent reader replaces that table.
The MQTT adapter keeps the existing entity IDs.

## Support my work

If this project has helped you, you can [sponsor me on GitHub](https://github.com/sponsors/mneveroff), [buy me a pint via Stripe](https://donate.stripe.com/dR6fZJ5Tu4yA2pq145) or [donate with crypto](https://neveroff.dev/blog/2024-03-12-stripe-payment-link-file-download-with-email#support-me-directly).

If you're in the UK and already planning to switch to Octopus Energy, you can use [my referral link](https://share.octopus.energy/vivid-trumpet-837).
If your switch qualifies, both you and I receive account credit.

## Licence

[MIT](LICENSE).
The direct reader also includes code from [Sol-Ark Local under its MIT licence](custom_components/elinter_direct/LICENSE-solark.txt).

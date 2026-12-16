# E-Linter Direct for Home Assistant

[![E-Linter Direct release](https://img.shields.io/github/v/release/mneveroff/sunsynk-elinter-local?label=release)](https://github.com/mneveroff/sunsynk-elinter-local/releases)
[![Integration validation](https://img.shields.io/github/actions/workflow/status/mneveroff/sunsynk-elinter-local/validate.yml?branch=main&event=push&label=validation)](https://github.com/mneveroff/sunsynk-elinter-local/actions/workflows/validate.yml)
[![MIT licence](https://img.shields.io/badge/licence-MIT-blue)](LICENSE)
[![Sponsor on GitHub](https://img.shields.io/badge/Sponsor-mneveroff-ea4aaa)](https://github.com/sponsors/mneveroff)

Monitor solar generation, house demand, grid use and battery charge in Home Assistant through the E-Linter logger that came with your Sunsynk.
Choose which settings you want to control, such as when the battery charges and how much power each timer slot allows.
Direct reads the inverter over your local network and leaves all controls off by default.
You need no extra Modbus adapter, DNS changes or MQTT broker.

[![Open E-Linter Direct in Home Assistant Marketplace](https://my.home-assistant.io/badges/marketplace_repository.svg)](https://my.home-assistant.io/redirect/marketplace_repository/?owner=mneveroff&repository=sunsynk-elinter-local&category=integration)

[Installation guide](#installation) · [Compatibility](#compatibility) · [Controls](docs/controls.md) · [Python and Docker](docs/standalone.md) · [Dashboard YAML](examples/dashboard.yaml) · [Switch from MQTT](docs/migration.md) · [HA Community](https://community.home-assistant.io/t/1039837)

![Home Assistant showing live inverter readings, solar and demand, battery power and fault status](docs/inverter.png)

## Installation

1. Use Home Assistant Core 2026.12 or later.
   Find the logger’s IPv4 address in your router and reserve it.
   Check the [tested models](#compatibility) below.
2. Open **Settings → Marketplace → Add from link** and enter `mneveroff/sunsynk-elinter-local`.
   Choose **Integration** if asked, install **E-Linter Direct** and restart Home Assistant.
3. Under **Settings → Devices & services → Add integration**, search for **E-Linter Direct**.
   Enter the logger address and select your inverter model.
   Leave the unit ID at 1 unless your installer changed it.
4. Open the device and check that **Last report** advances.
   You can then add the [inverter dashboard](examples/dashboard.yaml).

[Setup screenshots, HACS and manual installation](docs/install/README.md) · [Dashboard examples](examples/README.md)

## Compatibility

| Inverter | Logger | What I tested |
| --- | --- | --- |
| Sunsynk SYNK-5K-SG04LP1, single phase | AEMT-0005-01, firmware 48G0125302R | Ethernet on one installation. All 64 entities returned readings. |
| Sol-Ark 18K PV, split phase | Factory E-Linter adapter | Experimental. I tested the 33 sensors with simulated data only. |

Wi-Fi on the same adapter worked with the old receiver.
I have yet to verify direct polling over Wi-Fi or with a Wi-Fi-only stick.
Other models and three-phase inverters are unverified.
Solarman V5 loggers use a different protocol.

### Community reports

[Report your hardware](https://github.com/mneveroff/home-assistant-apps/issues/new?template=elinter.yml) · [Discuss on the HA forum](https://community.home-assistant.io/t/1039837)

I’ll add reviewed results here.
Please include the inverter model, logger model, firmware and connection type.
Leave out serial numbers and network addresses.

## What you can monitor

Both profiles show solar inputs, battery readings, grid and inverter power.
Sunsynk also shows daily and lifetime energy, house demand, fault codes, the inverter clock, charge limits and all six timer slots.
[See the readings, signs and update intervals](docs/direct.md).

## Optional controls

On a supported single-phase Sunsynk, [choose the settings you need](docs/install/README.md#optional-controls) in the integration options.
For example, you can set the start time, power, target SOC and charge source for each of the six programmes.
Direct reads back each change and leaves the existing sensors in place.

Open the inverter device to see its readings under **Sensors**.
If you enable controls, they appear under **Configuration** on the same page.
This example uses a simulated logger.

| Monitoring only | Six power limits and three extra controls for Programme 4 |
| --- | --- |
| <img src="docs/install/device-monitoring.png" width="340" alt="Sunsynk device showing battery charge power, current, temperature and state of charge"> | <img src="docs/install/device-controls.png" width="340" alt="Six power limits plus the charge source, start time and target SOC for Programme 4"> |

You can also put one timer slot on a built-in Home Assistant card.
[Use this card on your dashboard](examples/README.md#programme-4-controls).

<img src="docs/programme-4.png" alt="Programme 4 controls for start time, power limit, target charge and charge source" width="564">

I tested timer power on hardware with Direct.
The [control list](docs/controls.md) explains which settings I checked through the same logger with a separate driver and which I tested in simulation.
Sol-Ark is monitoring only.
Keep the logger on a trusted network and use one local HTTP reader at a time.

## Add battery packs

[Seplos USB](https://github.com/mneveroff/seplos-v3-rs485) or [Seplos Bluetooth](https://github.com/mneveroff/seplos-v3-ble) adds individual packs and cells to the [combined dashboard](examples/unified.yaml).
You only need one battery reader.

![Sunsynk inverter readings and four Seplos packs on the same dashboard](docs/unified.png)

## Support my work

If this project has helped you, you can [sponsor me on GitHub](https://github.com/sponsors/mneveroff), [buy me a pint via Stripe](https://donate.stripe.com/dR6fZJ5Tu4yA2pq145) or [donate with crypto](https://neveroff.dev/blog/2024-03-12-stripe-payment-link-file-download-with-email#support-me-directly).

If you're in the UK and already planning to switch to Octopus Energy, you can use [my referral link](https://share.octopus.energy/vivid-trumpet-837).
If your switch qualifies, both you and I receive account credit.

## Licence

[MIT](LICENSE).
The direct reader also includes code from [Sol-Ark Local under its MIT licence](custom_components/elinter_direct/LICENSE-solark.txt).

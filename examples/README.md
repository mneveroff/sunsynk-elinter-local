# Checking the E-Linter feed

In Home Assistant’s MQTT integration, listen to `sunsynk/#`.
The examples below use fictional readings and show selected fields only.
The [inverter dashboard](dashboard.yaml) uses the default discovery IDs.

## What should arrive?

| Topic | What it tells you |
| --- | --- |
| `sunsynk/status` | The service connected to the MQTT broker. It may still be waiting for the logger. |
| `sunsynk/settings/state` | The timer and settings report arrived, roughly every 40 seconds on the tested logger. |
| `sunsynk/realtime/state` | A measurement report arrived, roughly every five minutes on the tested logger. |
| `sunsynk/settings/availability` and `sunsynk/realtime/availability` | Each stream has its own freshness check. The default timeout is 900 seconds. |

A retained message can appear as soon as you subscribe.
Check for a new report and a changing timestamp.
Under **Settings → Devices & services → MQTT**, look for **Sunsynk inverter**.

## Example 1 — charging from the grid at night

The following fields from `sunsynk/realtime/state` show a 900 W house load and 3,100 W of grid import.

```json
{
  "inverter_time": "2026-01-15 02:10:00",
  "pv_power": 0,
  "load_power": 900,
  "grid_power_ct": 3100,
  "grid_import_power": 3100,
  "grid_export_power": 0,
  "battery_soc": 62,
  "battery_power": -2000,
  "battery_charge_power": 2000,
  "battery_discharge_power": 0
}
```

The battery is charging at 2,000 W on the DC side.
AC import and DC charging power need not balance exactly because they are measured at different points.

| If you want… | Home Assistant entity | Example |
| --- | --- | ---: |
| Signed battery power, positive on discharge | `sensor.sunsynk_battery_power` | −2,000 W |
| Charging as a positive number | `sensor.sunsynk_battery_charge_power` | 2,000 W |
| Signed grid power, positive on import | `sensor.sunsynk_grid_power_ct` | 3,100 W |
| Cumulative import for Energy | `sensor.sunsynk_grid_import_total` | kWh counter |
| Cumulative solar production for Energy | `sensor.sunsynk_pv_production_total` | kWh counter |

If you also read the Seplos pack bus, its signed battery power is positive on charge.
Use the separate charge and discharge entities for a like-for-like comparison and allow for different reporting intervals.

## Example 2 — read a timer slot

This is one object from the six-entry `timer` array in `sunsynk/settings/state`.

```json
{
  "start": "01:00",
  "end": "04:00",
  "power_w": 2000,
  "soc": 80,
  "grid_charge": true,
  "gen_charge": false,
  "flags_raw": 1
}
```

Home Assistant exposes that array as the `slots` attribute of `sensor.sunsynk_timer`.
Paste this into **Developer Tools → Template** to list slots with grid charging enabled.

```jinja
{% set timer = 'sensor.sunsynk_timer' %}
{% set slots = state_attr(timer, 'slots') if has_value(timer) else none %}
{% if slots %}
  {% for slot in slots if slot.grid_charge %}
    {{ slot.start }}–{{ slot.end }} · {{ slot.power_w }} W · {{ slot.soc }}%
  {% else %}
    No grid charging slots
  {% endfor %}
{% else %}
  Timer data unavailable
{% endif %}
```

The example slot renders as **01:00–04:00 · 2000 W · 80%**.
It describes a configured interval.
Use the live power reading to tell whether charging actually occurred.

## When only part of it works

- **Service online, both streams offline.** Check that the logger resolves the intended hostnames to the Docker host and that the connection reaches the configured port.
- **Settings online, no live power.** Wait for a full measurement interval. If no new readings appear, check the local logs for a decode error or unexpected frame length.
- **Live power online, timer unavailable.** Check for a 647-byte settings report. A logger may support only part of the expected format.
- **Both streams online, values look wrong.** Compare the same report time with the inverter display. A plausible voltage alone cannot confirm a model’s register layout.

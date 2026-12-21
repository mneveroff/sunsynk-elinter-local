# Sunsynk controls

[Home Assistant setup](install/README.md#optional-controls) · [Python and Docker](standalone.md)

The single-phase Sunsynk profile supports 72 settings.
All are off by default.
Only enable settings you understand and can verify on your inverter.
The limits in the driver do not account for your battery model, wiring or export agreement.
Leave battery protection, BMS and grid settings alone unless you know the correct values for your installation.

[See a dashboard example for one timer slot](../examples/README.md#programme-4-controls).

## Daily clock sync

If the inverter clock drifts, the charging schedule can start early or late.
Check the time zone under **Settings → System → General** in Home Assistant.
Use one clock writer.
Turn off any other clock sync before enabling this option.

Open **Settings → Devices & services → E-Linter Direct**, select the gear and turn on **Sync inverter clock daily**.
This option is off by default and works on supported single-phase Sunsynk inverters.
It authorises clock changes only.
You can leave the manual clock control and all other controls off.

At noon local time, Direct checks the paired inverter and reads its clock.
If the difference exceeds 30 seconds in either direction, Direct sets the clock to Home Assistant local time and reads it back.
This includes changes to daylight saving time.
If Home Assistant is offline or the inverter is unavailable, the next check is at noon the following day.
Saving options or restarting Home Assistant never triggers a correction.

In the integration diagnostics, `last_clock_check` shows the date, outcome and duration of the latest check since setup.
If the outcome is `unconfirmed`, check the clock on the inverter.
Direct never resends the same write.

## What I tested

I used a SYNK-5K-SG04LP1 and an AEMT-0005-01 on Ethernet.

- With Direct I changed one inactive timer power limit by 1 W and confirmed the change and restoration over wired Modbus.
- With a [separate driver for the Sunsynk multi add-on](https://github.com/kellerza/sunsynk/pull/724) I verified timer start, power, target SOC, charge source and grid charge current on the same hardware.
- I tested all 72 settings and daily clock sync with a simulated logger.
  This checks the commands and readback behaviour, but cannot establish which settings your firmware accepts.

## How settings work

Direct reads the paired inverter identity, rated power, current value and any limits it depends on.
If the setting changed since the displayed reading, refresh before you try again.
The inverter clock advances independently, so Direct verifies it against elapsed time.
Direct sends each change once and checks it by reading the inverter.
A lost acknowledgement does not trigger a second write.
Use one writer at a time.

The driver uses the same names as the [KellerZA control definitions](https://github.com/mneveroff/sunsynk/tree/22f7f5f29ae59ca7165c2e69476eac6f8a7cc4dd).
The CLI also accepts `generator_input` for `aux_port_usage`.
Home Assistant shows one auxiliary port selector.
Unknown BMS protocol codes are unavailable.

## Control keys

Replace `N` with 1 to 6 for the corresponding programme.

| Key | Setting | Input |
| --- | --- | --- |
| `progN_time` | Programme N start | HH:MM |
| `progN_power` | Programme N power | W |
| `progN_capacity` | Programme N target SOC | % |
| `progN_charge` | Programme N charge source | No Grid or Gen, Allow Grid, Allow Gen, Allow Grid & Gen |
| `progN_mode` | Programme N mode | None, General, Backup, Charge |
| `progN_sell` | Programme N sell | true or false |
| `progN_voltage` | Programme N voltage | V |
| `date_time` | Inverter local clock | YYYY-MM-DD HH:MM:SS |
| `inverter_enabled` | Inverter enabled | true or false |
| `grid_charge_enabled` | Grid charge enabled | true or false |
| `priority_load` | Priority load | true or false |
| `solar_export` | Solar export | true or false |
| `use_timer` | Use timer | true or false |
| `peak_shaving` | Peak shaving | true or false |
| `gen_peak_shaving` | Gen peak shaving | true or false |
| `grid_peak_shaving` | Grid peak shaving | true or false |
| `grid_always_on` | Grid always on | true or false |
| `aux_port_usage` | Auxiliary port | Disable, Smartload, Generator |
| `load_limit` | Load limit | Allow Export, Essentials, Zero Export |
| `bms_protocol` | BMS protocol | PYLON CAN, SACRED SUN RS485, DYNESS CAN, GenixGreen RS485, PYLON RS485, VISION CAN, WATTSONIC RS485, UNIPOWER RS485, LD RS485 |
| `grid_trickle_feed_power` | Grid trickle feed power | W |
| `max_solar_power` | Max solar power | W |
| `max_sell_power` | Max sell power | W |
| `gen_peak_shaving_power` | Gen peak shaving power | W |
| `grid_peak_shaving_power` | Grid peak shaving power | W |
| `grid_charge_battery_current` | Grid charge battery current | A |
| `battery_max_charge_current` | Battery max charge current | A |
| `battery_max_discharge_current` | Battery max discharge current | A |
| `battery_shutdown_capacity` | Battery shutdown SOC | % |
| `battery_restart_capacity` | Battery restart SOC | % |
| `battery_low_capacity` | Battery low SOC | % |
| `battery_equalization_voltage` | Battery equalization voltage | V |
| `battery_absorption_voltage` | Battery absorption voltage | V |
| `battery_float_voltage` | Battery float voltage | V |
| `battery_shutdown_voltage` | Battery shutdown voltage | V |
| `battery_restart_voltage` | Battery restart voltage | V |
| `battery_low_voltage` | Battery low voltage | V |

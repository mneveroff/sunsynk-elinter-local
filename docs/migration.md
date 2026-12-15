# Switch from E-Linter Local to Direct

Direct creates a separate Home Assistant device.
It polls the logger over your LAN and leaves existing MQTT history in place.
It does not copy that history or change your automations.

If you use Docker, keep your [receiver checkout](https://github.com/mneveroff/sunsynk-elinter-local/tree/39c9bfef3c0ec43455da0758a8d6908f89b3bef3) on its current revision.
Pulling the new main branch removes the receiver and Compose files.

1. Back up Home Assistant and save the DNS and firewall rules used by the receiver.
   [Set up Direct](install/README.md) while the receiver is still running.
   The old receiver listens for reports and can run alongside one HTTP reader.
2. Check **Last report**, power direction and battery charge on the new device.
   Compare the six entries under **Timer → slots** with your settings.
   Direct reads the clock but does not answer the old receiver’s time requests.
   If the logger is offline, check the inverter clock after the switch.
3. Update your dashboard, alerts and monitoring.
   If you use the Energy dashboard, choose one source per counter.
   Keep any separate Modbus integration you use for controls.
4. Stop the old app or Docker container and disable automatic startup and its watchdog.
   Remove only the DNS overrides for `ukiot.sunsynk.net` and `iot.e-linter.com` that pointed to the receiver and the corresponding TCP 51100 allowance.
   If you want the logger to stay offline, keep a separate internet block in place before removing the overrides.
   Simultaneous use with Sunsynk Connect remains unverified.
5. Check that **Last report** keeps advancing.
   Old MQTT entities may remain unavailable.
   Keep the backup until you are happy with the readings.

## Common entity changes

Default names can differ if you renamed the device.

| Old MQTT sensor | Direct sensor |
| --- | --- |
| `sensor.sunsynk_battery_soc` | `sensor.sunsynk_e_linter_direct_battery_soc` |
| `sensor.sunsynk_grid_power_ct` | `sensor.sunsynk_e_linter_direct_grid_ct_power` |
| `sensor.sunsynk_last_report` (inverter clock) | `sensor.sunsynk_e_linter_direct_inverter_time` |
| `sensor.sunsynk_realtime_received_at` and `sensor.sunsynk_settings_received_at` | `sensor.sunsynk_e_linter_direct_last_report` (poll completed) |
| `sensor.sunsynk_timer` | `sensor.sunsynk_e_linter_direct_timer` |
| `sensor.sunsynk_battery_charge_total` | `sensor.sunsynk_e_linter_direct_total_battery_charge` |
| `sensor.sunsynk_battery_discharge_total` | `sensor.sunsynk_e_linter_direct_total_battery_discharge` |
| `sensor.sunsynk_pv_production_total` | `sensor.sunsynk_e_linter_direct_total_pv_energy` |
| `sensor.sunsynk_load_consumption_total` | `sensor.sunsynk_e_linter_direct_total_load_energy` |
| `sensor.sunsynk_grid_import_total` | `sensor.sunsynk_e_linter_direct_total_grid_import` |
| `sensor.sunsynk_grid_export_total` | `sensor.sunsynk_e_linter_direct_total_grid_export` |
| `binary_sensor.sunsynk_grid_connected` | `binary_sensor.sunsynk_e_linter_direct_grid_connected` |

For rollback, restore the saved network rules and start the [previous app](https://github.com/mneveroff/home-assistant-apps/blob/c6ae6c8f1db91258a002997537410cfa44d00a56/docs/installation/elinter.md) or [Docker receiver](https://github.com/mneveroff/sunsynk-elinter-local/tree/39c9bfef3c0ec43455da0758a8d6908f89b3bef3).
Wait for a fresh MQTT report before switching references back.

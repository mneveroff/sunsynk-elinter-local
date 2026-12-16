# Home Assistant dashboards

These examples use built-in cards and the default Sunsynk entity IDs.
Check your device names before saving.
Statistics charts need a few minutes of recorded data.

- Paste [direct.yaml](direct.yaml) into a **Manual** card on an existing dashboard.
- For a new dashboard, paste [dashboard.yaml](dashboard.yaml) into the raw configuration editor.
  It shows power, daily energy and faults.
- [unified.yaml](unified.yaml) adds a four-pack stack from [Seplos USB](https://github.com/mneveroff/seplos-v3-rs485) or [Seplos Bluetooth](https://github.com/mneveroff/seplos-v3-ble) in primary mode.

![Inverter dashboard](../docs/inverter.png)

## Timer card

Paste this into a manual card to read the Sunsynk timer without editing its settings.

```yaml
type: markdown
title: Inverter timer
content: |
  {% set slots = state_attr('sensor.sunsynk_e_linter_direct_timer', 'slots') %}
  {% if has_value('sensor.sunsynk_e_linter_direct_timer') and slots %}
  | Period | Target | Power | Grid charge |
  | --- | --- | --- | --- |
  {% for s in slots -%}
  | {{ s.start }} to {{ s.end }} | {{ s.soc }}% | {{ s.power_w }} W | {{ 'Yes' if s.grid_charge else 'No' }} |
  {% endfor %}
  {% else %}
  Waiting for timer data.
  {% endif %}
```

## Programme 4 controls

This built-in Entities card lets you change one timer slot on a supported Sunsynk inverter.
The screenshot uses simulated values.

<img src="../docs/programme-4.png" alt="Programme 4 with editable start time, power limit, target charge and charge source" width="564">

1. In [E-Linter settings](../docs/install/README.md#optional-controls), enable **Allow timer power changes**.
   Select **Programme 4 start**, **Programme 4 target SOC** and **Programme 4 charge source**.
2. Add a **Manual** card to your dashboard and paste the YAML below.
   Check the entity IDs against your device before saving.

Changing a value on the card sends a command to the inverter.
An active slot can change immediately.
Use only one controller for these settings.

```yaml
type: entities
title: Sunsynk · Programme 4
show_header_toggle: false
entities:
  - entity: time.sunsynk_e_linter_direct_programme_4_start
    name: Start time
    icon: mdi:clock-outline
  - entity: number.sunsynk_e_linter_direct_programme_4_power
    name: Power limit
    icon: mdi:flash
  - entity: number.sunsynk_e_linter_direct_programme_4_target_soc
    name: Target charge
    icon: mdi:battery-charging
  - entity: select.sunsynk_e_linter_direct_programme_4_charge_source
    name: Charge source
    icon: mdi:transmission-tower
```

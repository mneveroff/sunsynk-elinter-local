# Home Assistant dashboards

These examples use built-in cards and the default Sunsynk entity IDs.
Check the names on your device before saving.
Statistics charts need time to collect readings.

## Full dashboard

[Copy the dashboard YAML](https://raw.githubusercontent.com/mneveroff/sunsynk-elinter-local/main/examples/dashboard.yaml) and [install it on a new dashboard](https://github.com/mneveroff/home-assistant-apps/tree/main/examples#install-a-dashboard).
To include four battery packs, [choose a primary reader and the combined dashboard](../README.md#add-battery-packs).

![Inverter dashboard](../docs/inverter.png)

## Monitoring card

[Copy the card YAML](https://raw.githubusercontent.com/mneveroff/sunsynk-elinter-local/main/examples/direct.yaml).
On an editable dashboard, choose **Edit → Add card → Manual**.
Paste the card and check the preview before selecting **Save**.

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

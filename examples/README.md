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

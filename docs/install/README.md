# Install E-Linter Direct

Use Home Assistant Core 2026.12 or later.
[Check the inverter and logger models](../../README.md#compatibility).
If you use the old DNS receiver, read the [migration guide](../migration.md) first.

## Install from Marketplace

[![Open E-Linter Direct in Home Assistant Marketplace](https://my.home-assistant.io/badges/marketplace_repository.svg)](https://my.home-assistant.io/redirect/marketplace_repository/?owner=mneveroff&repository=sunsynk-elinter-local&category=integration)

1. Open **Settings → Marketplace** as an administrator and search for **E-Linter Direct**.
2. Select **Install**, check the version and confirm.
3. Restart Home Assistant, then [connect the logger](#connect-the-logger).

<details>
<summary>Marketplace screenshots</summary>

The version number in these examples may differ from the one you see.

![E-Linter Direct in Marketplace with the Install button](listing.png)

![Marketplace asks for confirmation before installing community code](confirmation.png)

</details>

<details>
<summary>Manual installation without Marketplace</summary>

1. Download the source archive from the [latest release](https://github.com/mneveroff/sunsynk-elinter-local/releases/latest) and extract it.
2. Copy the entire [elinter_direct](../../custom_components/elinter_direct) folder into `custom_components` next to `configuration.yaml`.
   Check that `custom_components/elinter_direct/manifest.json` exists.
3. Restart Home Assistant.

</details>

## Connect the logger

Set up one inverter per logger.

1. Find the logger in your router’s client list and reserve its IPv4 address.
   Allow Home Assistant to reach the logger on TCP 80.
   Keep this port off the public internet.
2. After Home Assistant restarts, use the button below and select **OK** to open the logger setup form.
   You can also open **Settings → Devices & services → Add integration** and search for **E-Linter Direct**.

   [![Set up E-Linter Direct in Home Assistant](https://my.home-assistant.io/badges/config_flow_start.svg)](https://my.home-assistant.io/redirect/config_flow_start/?domain=elinter_direct)

3. Enter the logger address, choose the exact inverter model and select **Submit**.
   The address in the screenshot is an example.
   The unit ID is usually 1.

![Connection form with an example address and Sunsynk selected](form.png)

## Check the readings

Open **E-Linter Direct** and select the device.
Check that **Last report** advances under **Diagnostic**.
Compare **Battery SOC** and **Grid voltage** with the inverter.

![E-Linter Direct with one Sunsynk device and 64 entities](entry.png)

[Add a dashboard or an individual card](../../README.md#home-assistant-dashboard).

## Adjust the interval

Select the gear next to the device under **Devices & services → E-Linter Direct**.
Choose a full reading interval between 15 and 300 seconds.
At the default 30 seconds, Sunsynk power, battery and grid connection readings refresh every 10 seconds.
[How the intervals work](../direct.md#recovery)

## Optional controls

For monitoring only, leave **Sync inverter clock daily** and **Allow timer power changes** off and **Additional inverter controls** empty.
Controls are experimental and available on the single-phase Sunsynk profile up to 5 kW.
Sol-Ark is read-only.

To correct clock drift only, follow [Daily clock sync](../controls.md#daily-clock-sync).
For manual controls, follow these steps.

1. Check that no other controller changes these settings.
   Changes to an active slot, charging limit or export setting can take effect immediately.
2. Open **Settings → Devices & services → E-Linter Direct** and select the gear.
3. For all six power limits, enable **Allow timer power changes**.
   Under **Additional inverter controls**, choose individual settings such as **Programme 4 start** or **Programme 4 target SOC**.
4. Save, open the device and look under **Configuration**.
   Check the **Timer** attributes to identify the active slot.
5. Check each change on the inverter.
   If the outcome is unknown, check the setting before trying again.

This example enables power limits for all six slots and three extra controls for Programme 4.
Selecting controls makes them available in Home Assistant.
Changing their values sends commands to the inverter.

<img src="options.png" alt="E-Linter settings with timer power enabled and Programme 4 start, target SOC and charge source selected" width="580">

[See the device page with and without controls](../../README.md#optional-controls) or [add the Programme 4 controls to your dashboard](../../examples/README.md#programme-4-controls).

Use whole watts from 1 W to the inverter rating.
A slot with a zero power limit has no power control until the inverter reports a supported value.
Use whole minutes for start times.
Keep all six starts distinct and in order, with the same first slot after midnight.

Clear the selections and turn off both switches to return to monitoring only.
The inverter retains the settings you applied.
See [all controls and test coverage](../controls.md).

## Troubleshooting

- **Cannot connect**. Check the logger address and firewall rule from the Home Assistant host.
  A working phone app only confirms cloud access.
- **Unexpected response**. Check the model and unit ID.
  Stop other HTTP readers before retrying.
- **Missing readings**. Download diagnostics from the integration menu.
  The file lists missing fields, unsupported register groups and retries.
  Review it before you share it.
- **New address**. Use **Reconfigure**.
  The integration checks the inverter identity before it reuses existing entities.
  Add a replacement inverter as a separate device.

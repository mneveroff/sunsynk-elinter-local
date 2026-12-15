# Install E-Linter Local for Sunsynk

You need a compatible E-Linter logger, a stable LAN address for Home Assistant and control of the logger’s DNS.
**Redirecting the logger interrupts updates to Sunsynk Connect.** Save the current DNS settings so you can switch back.

I tested the same AEMT-0005-01 over Ethernet and 2.4 GHz Wi-Fi. The Wi-Fi-only stick is still unverified.

Choose Ethernet or Wi-Fi on the logger. The app uses the same settings for both. If you switch, check the new connection’s MAC and IP addresses and update any DNS or firewall rules tied to the old ones.

## 1. Add the repository

Use **Home Assistant OS** with a running MQTT broker and the [MQTT integration](https://www.home-assistant.io/integrations/mqtt/).
If you need a broker, install **Mosquitto broker** from **Settings → Apps → Install app**, start it and confirm MQTT under **Settings → Devices & services**.

[![Add the app repository to Home Assistant](https://my.home-assistant.io/badges/supervisor_add_addon_repository.svg)](https://my.home-assistant.io/redirect/supervisor_add_addon_repository/?repository_url=https%3A%2F%2Fgithub.com%2Fmneveroff%2Fhome-assistant-apps)

1. Click the button and confirm **Add**. To add it manually, open **Settings → Apps → Install app → ⋮ → Repositories**, paste `https://github.com/mneveroff/home-assistant-apps` and select **Add**.
2. Return to **Settings → Apps → Install app** and search for **E-Linter Local for Sunsynk** under **Apps by @mneveroff**.

## 2. Install the app

Select **Install**. The screenshots show local test builds, so the names and version numbers may differ.

![Install E-Linter Local for Sunsynk](logger-1.png)

Wait for installation to finish. **Stopped** is expected at this point. Leave **Start on boot** off until you have checked the readings.

![Installed app ready for configuration](logger-2.png)

## 3. Configure E-Linter Local for Sunsynk

Leave **External MQTT broker** blank when using the Mosquitto app. For an external broker, enter its host, port and credentials.

In **Configuration**, set **Inverter time zone** to the inverter’s local zone, for example `Europe/London`. The app answers the logger’s clock requests.
Leave **Raw recording (days)** at zero. The model field only changes the display label. Save the settings.

![Configuration example for E-Linter Local for Sunsynk](logger-3.png)

## 4. Start and verify live readings

Select **Start** and open **Log**.

![Running app and controls](logger-4.png)

### Route the logger to Home Assistant

1. Check **Log** for an MQTT connection and a listener on TCP 51100. A waiting message is normal until the logger connects.
2. Stop any previous E-Linter receiver. Check the hostnames your logger uses. For the tested UK logger, create local DNS A records for both `ukiot.sunsynk.net` and `iot.e-linter.com` pointing to the **Home Assistant host’s LAN address**.
3. Apply the overrides only to the logger where possible. Allow the logger to reach TCP 51100 on that host over the trusted LAN. Keep this unencrypted port off the internet.
4. Once the logger reconnects, allow about five minutes for the first power report. Look for both settings and measurements in **Log**.

### Check the inverter readings

Open **Settings → Devices & services → MQTT** and find the Sunsynk device. Compare battery charge and power direction with the inverter display. Check that the real-time receipt timestamp advances on the next report.

If settings arrive alone, check both DNS records from the logger’s network. To return to cloud reporting, restore the previous DNS and firewall rules and let the logger reconnect. Stopping the app alone leaves the DNS overrides in place.

Once the checks pass, enable **Start on boot** and **Watchdog** if you want the app to keep running.

[Configuration reference](https://github.com/mneveroff/home-assistant-apps/blob/main/elinter/DOCS.md) · [Dashboard YAML](https://github.com/mneveroff/sunsynk-elinter-local/blob/main/examples/dashboard.yaml)

#!/usr/bin/env python3
"""Local stand-in for the Sunsynk E-Linter cloud -> MQTT (Home Assistant discovery).

The E-Linter logger (on the IoT VLAN, no internet) is pointed at this service via
local DNS records. It speaks a plain-TCP framed protocol (no TLS):

  a5 | dev(0e) | dir(01=from logger) | type | flag | seq(4) | len(2) | payload(len)
  reply from server: a5 | dev | a1 | type | flag | seq(4) | len(2) | payload   (see ack())

  type 0x09, 310 bytes: realtime measurements (see logger_wire.py and measurements.py).
  type 0x0a, 647 bytes: holding-register dump (regs 170..470), every ~40 s:
                        offset = 205 + 2 * (reg - 250).
  type 0x00, 11 bytes:  heartbeat.

Local mode replies to the logger, including time requests, without sending control commands.
Optional raw logs are kept in /data/frames/ for further decoding.
"""
import asyncio, datetime, json, os, signal, struct, time

from zoneinfo import ZoneInfo

import paho.mqtt.client as mqtt

from measurements import measurements

PORTS = [int(p) for p in os.environ.get("LISTEN_PORTS", "51100,6666").split(",")]
MQTT_HOST = os.environ.get("MQTT_HOST", "localhost")
MQTT_PORT = int(os.environ.get("MQTT_PORT", "1883"))
MQTT_USER = os.environ.get("MQTT_USER")
MQTT_PASS = os.environ.get("MQTT_PASS")
STALE = float(os.environ.get("STALE_AFTER", "900"))      # realtime frames come every ~5 min
DATA = os.environ.get("DATA_DIR", "/data")
KEEP_DAYS = int(os.environ.get("KEEP_DAYS", "14"))
BASE, DISC = "sunsynk", "homeassistant"
# RELAY=1: research mode. Forward the logger's sessions to the real Sunsynk/E-Linter servers
# (from the receiver host, the logger itself stays firewalled) and record both directions raw.
RELAY = os.environ.get("RELAY") == "1"
UP_DATA = os.environ.get("UPSTREAM_DATA", "13.42.117.179")   # ukiot.sunsynk.net (AWS eu-west-2)
UP_HB = os.environ.get("UPSTREAM_HB", "121.40.236.68")       # iot.e-linter.com (Alibaba)
TZ = os.environ.get("TIME_ZONE", "Europe/London")   # the inverter clock is set from this
MODEL = os.environ.get("INVERTER_MODEL", "Sunsynk hybrid (via elinter-local)")
# ukiot.sunsynk.net's reply payload to the logger's 0x0b (versions) frame, captured 2026-12-11.
BLOB_0B = bytes.fromhex(
    "312e350000000000000000000000000016000003000d01010003000f0100000300100201000300140201000300190e"
    "000003001901000003002301010003002801010003002b10030003003002020003003204000003003601000003003b"
    "4200000300963201000300c86400000300cc0100010300f401010003012c1000000301380801000301406401000301"
    "b13700010301eb01")

# ------------------------------------------------------------------ realtime (type 0x09, 310 B)
# Map physical measurements onto the existing MQTT contract. The two legacy
# load V/A IDs describe the inverter AC terminals on this model.
# MQTT key -> (measurement, label, kind)
SENSORS = {
    "battery_soc": ("battery_soc", "Battery SOC", "battery"),
    "battery_power": ("battery_power", "Battery power", "power"),
    "battery_voltage": ("battery_voltage", "Battery voltage", "voltage"),
    "battery_current": ("battery_current", "Battery current", "current"),
    "battery_temperature": ("battery_temperature", "Battery temperature", "temperature"),
    "battery_charge_total": ("total_battery_charge", "Battery charged total", "energy"),
    "battery_discharge_total": ("total_battery_discharge", "Battery discharged total", "energy"),
    "grid_power_ct": ("grid_ct_power", "Grid power", "power"),
    "grid_current": ("grid_current", "Grid current", "current"),
    "grid_voltage": ("grid_voltage", "Grid voltage", "voltage"),
    "grid_frequency": ("grid_frequency", "Grid frequency", "frequency"),
    "grid_import_total": ("total_grid_import", "Grid import total", "energy"),
    "grid_export_total": ("total_grid_export", "Grid export total", "energy"),
    "load_power": ("load_power", "Load power", "power"),
    "load_consumption_total": ("total_load_energy", "Load consumption total", "energy"),
    "load_frequency": ("load_frequency", "Load frequency", "frequency"),
    "load_voltage": ("inverter_voltage", "Inverter AC voltage", "voltage"),
    "load_current": ("inverter_current", "Inverter AC current", "current"),
    "inverter_power": ("inverter_power", "Inverter power", "power"),
    "inverter_temperature_dc": ("dc_transformer_temperature", "DC temperature", "temperature"),
    "inverter_temperature_ac": ("radiator_temperature", "AC temperature", "temperature"),
    "pv_production_total": ("total_pv_energy", "PV production total", "energy"),
}
for string in (1, 2):
    for quantity in ("power", "current", "voltage"):
        SENSORS[f"pv_{quantity}_{string}"] = (
            f"pv{string}_{quantity}", f"PV{string} {quantity}", quantity
        )


def decode_rt(packet):
    values = measurements(packet)
    state = {key: values[channel] for key, (channel, _, _) in SENSORS.items()}
    battery = state["battery_power"]  # positive on discharge
    grid = state["grid_power_ct"]     # positive on import
    state.update(
        inverter_time=values["device_time"].isoformat(sep=" "),
        grid_connected=values["grid_connected"],
        pv_power=values["pv1_power"] + values["pv2_power"],
        battery_charge_power=max(-battery, 0),
        battery_discharge_power=max(battery, 0),
        grid_import_power=max(grid, 0),
        grid_export_power=max(-grid, 0),
    )
    return state


# ------------------------------------------------------------------ settings (type 0x0a, 647 B)
def decode_settings(f):
    def reg(r):
        o = 205 + 2 * (r - 250)
        return struct.unpack(">H", f[o:o + 2])[0]

    slots = []
    for i in range(6):
        t = reg(250 + i)
        fl = reg(274 + i)
        slots.append({
            "start": f"{t // 100:02d}:{t % 100:02d}",
            "power_w": reg(256 + i), "soc": reg(268 + i),
            "grid_charge": bool(fl & 1), "gen_charge": bool(fl & 2), "flags_raw": fl,
        })
    for i in range(6):
        slots[i]["end"] = slots[(i + 1) % 6]["start"]
    summary = " | ".join(f"{s['start']} {s['soc']}%{' grid' if s['grid_charge'] else ''}" for s in slots)
    return {
        "timer_summary": summary, "timer": slots,
        "battery_capacity_ah": reg(204), "max_charge_a": reg(210), "max_discharge_a": reg(211),
        "shutdown_soc": reg(217), "restart_soc": reg(218), "low_battery_soc": reg(219),
        "use_timer_raw": reg(248),
    }


# ------------------------------------------------------------------ discovery
UNITS = {"energy": ("kWh", "energy", "total_increasing", 1), "power": ("W", "power", "measurement", 0),
         "voltage": ("V", "voltage", "measurement", 1), "current": ("A", "current", "measurement", 2),
         "frequency": ("Hz", "frequency", "measurement", 2), "temperature": ("°C", "temperature", "measurement", 1),
         "battery": ("%", "battery", "measurement", 0)}
EXTRA = [("pv_power", "PV power", "power"), ("battery_charge_power", "Battery charge power", "power"),
         ("battery_discharge_power", "Battery discharge power", "power"),
         ("grid_import_power", "Grid import power", "power"), ("grid_export_power", "Grid export power", "power")]
SETTINGS = [("battery_capacity_ah", "Battery capacity setting", "Ah"), ("max_charge_a", "Max charge current setting", "A"),
            ("max_discharge_a", "Max discharge current setting", "A"), ("shutdown_soc", "Shutdown SOC setting", "%"),
            ("restart_soc", "Restart SOC setting", "%"), ("low_battery_soc", "Low battery SOC setting", "%")]


def discovery(serial):
    dev = {"identifiers": [f"sunsynk_{serial}"], "name": "Sunsynk inverter", "manufacturer": "Sunsynk",
           "model": MODEL, "serial_number": serial}
    avail = [{"topic": f"{BASE}/status"}, {"topic": f"{BASE}/realtime/availability"}]
    st = f"{BASE}/realtime/state"
    out = []
    items = [(k, n, kind) for k, (_, n, kind) in SENSORS.items()] + EXTRA
    for key, name, kind in items:
        unit, dc, sc, prec = UNITS[kind]
        c = {"name": name, "unique_id": f"sunsynk_{key}", "default_entity_id": f"sensor.sunsynk_{key}",
             "state_topic": st, "value_template": "{{ value_json.%s }}" % key, "availability": avail,
             "availability_mode": "all", "device": dev, "unit_of_measurement": unit, "device_class": dc,
             "state_class": sc, "suggested_display_precision": prec}
        if key in ("pv_voltage_2", "pv_current_2", "pv_power_2", "load_voltage", "load_current", "load_frequency"):
            c["enabled_by_default"] = False
        if kind in ("temperature", "frequency") or key.endswith(("_voltage_1", "_current_1")):
            c["entity_category"] = "diagnostic"
        out.append((f"{DISC}/sensor/sunsynk/{key}/config", c))
    out.append((f"{DISC}/binary_sensor/sunsynk/grid_connected/config", {
        "name": "Grid connected", "unique_id": "sunsynk_grid_connected",
        "default_entity_id": "binary_sensor.sunsynk_grid_connected", "state_topic": st,
        "value_template": "{{ 'ON' if value_json.grid_connected == 1 else 'OFF' }}", "device_class": "connectivity",
        "availability": avail, "availability_mode": "all", "device": dev}))
    out.append((f"{DISC}/sensor/sunsynk/last_report/config", {
        "name": "Last report (inverter clock)", "unique_id": "sunsynk_last_report",
        "default_entity_id": "sensor.sunsynk_last_report", "state_topic": st,
        "value_template": "{{ value_json.inverter_time }}", "entity_category": "diagnostic", "icon": "mdi:clock-outline",
        "availability": [{"topic": f"{BASE}/status"}], "device": dev}))
    for stream in ("realtime", "settings"):
        key = f"{stream}_received_at"
        out.append((f"{DISC}/sensor/sunsynk/{key}/config", {
            "name": f"{stream.capitalize()} received at", "unique_id": f"sunsynk_{key}",
            "default_entity_id": f"sensor.sunsynk_{key}", "state_topic": f"{BASE}/{stream}/state",
            "device_class": "timestamp", "entity_category": "diagnostic",
            "value_template": "{{ value_json.received_at | default(none) }}",
            "availability": [{"topic": f"{BASE}/status"}], "device": dev}))
    sst = f"{BASE}/settings/state"
    savail = [{"topic": f"{BASE}/status"}, {"topic": f"{BASE}/settings/availability"}]
    out.append((f"{DISC}/sensor/sunsynk/timer/config", {
        "name": "Timer schedule", "unique_id": "sunsynk_timer", "default_entity_id": "sensor.sunsynk_timer",
        "state_topic": sst, "value_template": "{{ value_json.timer_summary[:250] }}", "icon": "mdi:timetable",
        "json_attributes_topic": sst, "json_attributes_template": "{{ {'slots': value_json.timer, 'use_timer_raw': value_json.use_timer_raw} | tojson }}",
        "availability": savail, "availability_mode": "all", "device": dev}))
    for key, name, unit in SETTINGS:
        out.append((f"{DISC}/sensor/sunsynk/{key}/config", {
            "name": name, "unique_id": f"sunsynk_{key}", "default_entity_id": f"sensor.sunsynk_{key}",
            "state_topic": sst, "value_template": "{{ value_json.%s }}" % key, "unit_of_measurement": unit,
            "entity_category": "diagnostic", "availability": savail, "availability_mode": "all", "device": dev}))
    return out


# ------------------------------------------------------------------ service
def log(*a):
    print(time.strftime("%Y-%m-%dT%H:%M:%S"), *a, flush=True)


class Service:
    def __init__(self):
        self.serial = None
        self.t_rt = self.t_set = 0.0
        self.disc_sent_for = None
        self.last_raw, self.last_note, self.seen = {}, {}, {}
        self.cli = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id="sunsynk-elinter-local")
        if MQTT_USER:
            self.cli.username_pw_set(MQTT_USER, MQTT_PASS)
        self.cli.will_set(f"{BASE}/status", "offline", qos=1, retain=True)
        self.cli.on_connect = self.on_connect
        self.cli.on_message = self.on_message
        self.cli.reconnect_delay_set(2, 60)
        self.cli.connect_async(MQTT_HOST, MQTT_PORT, keepalive=60)
        self.cli.loop_start()
        if KEEP_DAYS > 0:
            os.makedirs(f"{DATA}/frames", exist_ok=True)

    def on_connect(self, c, u, flags, rc, props=None):
        log("mqtt connected", rc)
        if not rc.is_failure:
            # Old retained readings cannot establish freshness on a new connection.
            self.t_rt = self.t_set = 0.0
            for stream in ("realtime", "settings"):
                c.publish(f"{BASE}/{stream}/availability", "offline", qos=1, retain=True)
            c.publish(f"{BASE}/status", "online", qos=1, retain=True)
            log("Waiting for the first logger reports. Settings and measurements arrive separately.")
            c.subscribe(f"{DISC}/status")
            self.disc_sent_for = None
            if self.serial:
                self.send_discovery()

    def on_message(self, c, u, msg):
        if msg.topic == f"{DISC}/status" and msg.payload == b"online" and self.serial:
            self.send_discovery()

    def send_discovery(self):
        for t, p in discovery(self.serial):
            self.cli.publish(t, json.dumps(p), qos=1, retain=True)
        self.disc_sent_for = self.serial
        log("Home Assistant discovery published")

    def raw_log(self, port, peer, frame):
        if KEEP_DAYS <= 0:
            return
        day = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%d")
        with open(f"{DATA}/frames/{day}.log", "a") as fh:
            fh.write(f"{time.time():.3f} {port} {peer} {frame.hex()}\n")

    def publish_report(self, stream, state, now):
        state["received_at"] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(now))
        result = self.cli.publish(f"{BASE}/{stream}/state", json.dumps(state), retain=True)
        if result.rc != mqtt.MQTT_ERR_SUCCESS:
            return 0.0
        self.cli.publish(f"{BASE}/{stream}/availability", "online", qos=1, retain=True)
        previous = self.t_rt if stream == "realtime" else self.t_set
        other = self.t_set if stream == "realtime" else self.t_rt
        if not previous or now - previous >= STALE:
            if other and now - other < STALE:
                log("Logger ready. Settings and measurements are both current.")
            elif stream == "realtime":
                log("Measurements received. Waiting for logger settings.")
            else:
                log("Settings received. Waiting for measurements (normally about five minutes).")
        return now

    def handle_frame(self, port, peer, f):
        typ = f[3]
        # 0x02 (device info) repeats every second. The expected reply is unknown, so
        # keep one raw copy per type every 10 min instead of ~86k/day.
        now = time.time()
        if RELAY or typ in (0x09, 0x0A) or now - self.last_raw.get(typ, 0) >= 600:
            self.raw_log(port, peer, f)
            self.last_raw[typ] = now
        if len(f) > 21 and f[11:21].isdigit():
            ser = f[11:21].decode()
            if ser != self.serial:
                self.serial = ser
            if self.disc_sent_for != self.serial and self.cli.is_connected():
                self.send_discovery()
        try:
            if typ == 0x09 and len(f) == 310:
                self.t_rt = self.publish_report("realtime", decode_rt(f), now)
            elif typ == 0x0A and len(f) == 647:
                self.t_set = self.publish_report("settings", decode_settings(f), now)
            elif typ not in (0x00, 0x09, 0x0A):
                self.seen[typ] = self.seen.get(typ, 0) + 1
                if now - self.last_note.get(typ, 0) >= 3600:
                    log(f"frame type {typ:#04x} len {len(f)} on :{port} (x{self.seen[typ]} so far)")
                    self.last_note[typ] = now
            elif typ in (0x09, 0x0A):
                log(f"unexpected length {len(f)} for type {typ:#04x}")
        except Exception as e:
            log("decode error", repr(e))

    @staticmethod
    def now_bytes():
        """Time as the cloud sends it: YY MM DD hh mm ss, local time (TIME_ZONE).
        Observed in December (GMT, so UTC == local); whether the cloud sends local time or UTC
        in summer time is not yet confirmed: compare sensor.sunsynk_last_report after a DST change."""
        t = datetime.datetime.now(ZoneInfo(TZ))
        return bytes([t.year - 2000, t.month, t.day, t.hour, t.minute, t.second])

    @classmethod
    def ack(cls, f):
        """Replies learned from a relayed session with ukiot.sunsynk.net on 2026-12-11."""
        dev, typ, flag, seq = f[1], f[3], f[4], f[5:9]
        hdr = lambda b4, payload=b"": bytes([0xA5, dev, 0xA1, typ, b4]) + seq + len(payload).to_bytes(2, "big") + payload
        if typ == 0x00 and len(f) == 11:
            return bytes([0xA5, 0x02, 0x02]) + bytes(8)           # Alibaba heartbeat answer
        if typ == 0x01:                                           # login -> server time + 0x001d
            return hdr(0x01, cls.now_bytes() + b"\x00\x1d")
        if typ == 0x05:                                           # time request
            return hdr(0x00, cls.now_bytes())
        if typ == 0x02 and flag == 0x02:                          # device info: cloud answers flag 03
            return hdr(0x03)
        if typ == 0x0B:                                           # versions -> fixed parameter list
            return hdr(0x01, BLOB_0B)
        return hdr(0x01)

    @staticmethod
    def split(buf):
        out = []
        while len(buf) >= 11 and buf[0] == 0xA5:
            ln = 11 + struct.unpack(">H", buf[9:11])[0]
            if len(buf) < ln:
                break
            out.append(bytes(buf[:ln]))
            del buf[:ln]
        if buf and buf[0] != 0xA5:
            i = buf.find(b"\xa5")
            del buf[: i if i > 0 else len(buf)]
        return out

    async def relay(self, reader, writer, port, peer):
        buf = bytearray()
        while not (frames := self.split(buf)):
            data = await asyncio.wait_for(reader.read(4096), timeout=120)
            if not data:
                return
            buf += data
        host = UP_HB if frames[0][3] == 0x00 else UP_DATA
        ur, uw = await asyncio.wait_for(asyncio.open_connection(host, 51100), timeout=15)
        log(f"RELAY {peer}:{port} -> {host}:51100 (first frame type {frames[0][3]:#04x})")

        async def up():
            pending = frames
            while True:
                for f in pending:
                    self.handle_frame(port, peer, f)
                    uw.write(f)
                await uw.drain()
                data = await reader.read(4096)
                if not data:
                    return
                buf.extend(data)
                pending = self.split(buf)

        async def down():
            while True:
                data = await ur.read(4096)
                if not data:
                    return
                self.raw_log(f"{port}<{host}", peer, data)
                writer.write(data)
                await writer.drain()

        try:
            done, rest = await asyncio.wait([asyncio.create_task(up()), asyncio.create_task(down())],
                                            return_when=asyncio.FIRST_COMPLETED)
            for t in rest:
                t.cancel()
        finally:
            uw.close()
            log(f"RELAY {peer} -> {host} closed")

    async def conn(self, reader, writer, port):
        peer = writer.get_extra_info("peername")[0]
        log(f"logger connected on :{port}")
        if RELAY:
            try:
                await self.relay(reader, writer, port, peer)
            except Exception as e:
                log(f"relay error {e!r}")
            finally:
                writer.close()
            return
        buf = bytearray()
        try:
            while True:
                data = await asyncio.wait_for(reader.read(4096), timeout=600)
                if not data:
                    break
                buf += data
                while buf:
                    if buf[0] != 0xA5:
                        i = buf.find(b"\xa5")
                        junk = bytes(buf[: i if i > 0 else len(buf)])
                        log(f"non-frame bytes on :{port} ({len(junk)} bytes)")
                        self.raw_log(port, peer, b"JUNK" + junk)
                        del buf[: i if i > 0 else len(buf)]
                        continue
                    if len(buf) < 11:
                        break
                    ln = 11 + struct.unpack(">H", buf[9:11])[0]
                    if len(buf) < ln:
                        break
                    f = bytes(buf[:ln])
                    del buf[:ln]
                    self.handle_frame(port, peer, f)
                    if f[2] == 0x01:
                        writer.write(self.ack(f))
                        await writer.drain()
        except (asyncio.TimeoutError, ConnectionError) as e:
            log(f"connection {peer}:{port} ended: {e!r}")
        finally:
            writer.close()
            log(f"logger disconnected on :{port}")

    async def housekeeping(self):
        while True:
            now = time.time()
            for name, t in (("realtime", self.t_rt), ("settings", self.t_set)):
                self.cli.publish(f"{BASE}/{name}/availability",
                                 "online" if now - t < STALE else "offline", qos=1, retain=True)
            if KEEP_DAYS > 0:
                cutoff = (datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(days=KEEP_DAYS)).strftime("%Y-%m-%d")
                for fn in os.listdir(f"{DATA}/frames"):
                    if fn.endswith(".log") and fn[:10] < cutoff:
                        os.remove(f"{DATA}/frames/{fn}")
            await asyncio.sleep(30)

    async def run(self):
        servers = []
        for p in PORTS:
            servers.append(await asyncio.start_server(lambda r, w, p=p: self.conn(r, w, p), "0.0.0.0", p))
            log("listening on", p)
        task = asyncio.current_task()
        asyncio.get_running_loop().add_signal_handler(signal.SIGTERM, task.cancel)
        try:
            await self.housekeeping()
        except asyncio.CancelledError:
            for server in servers:
                server.close()
            if self.cli.is_connected():
                info = self.cli.publish(f"{BASE}/status", "offline", qos=1, retain=True)
                if info.rc == mqtt.MQTT_ERR_SUCCESS:
                    info.wait_for_publish(timeout=2)
                    if info.is_published():
                        self.cli.disconnect()


if __name__ == "__main__":
    asyncio.run(Service().run())

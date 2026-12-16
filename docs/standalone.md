# Use E-Linter Direct without Home Assistant

Use Python 3.11 or later, or build the Docker image.
The CLI prints one JSON object per successful poll.
It uses the same driver and settings as the [Home Assistant integration](install/README.md).
Use one local HTTP reader per logger.
If Home Assistant already polls the logger, stop that reader before starting another.

Replace `192.0.2.10` with the private IPv4 address of your logger.
Use a trusted network and keep port 80 private.

## Python

From the root of a release checkout, run these commands in a virtual environment.

```sh
python -m pip install .
elinter --host 192.0.2.10 read
elinter --host 192.0.2.10 read --control prog4_power --interval 30
```

Omit `--interval` for a single snapshot.
With an interval, Direct waits that many seconds after each poll.
Errors go to standard error.
The reader stops if the inverter identity changes.
The default profile is `sunsynk_sg04lp1` and the default unit ID is 1.
For experimental Sol-Ark monitoring use `--model solark_18k_pv` before `read`.

To use the async Python client in an existing event loop, pass an aiohttp session.

```python
from elinter_direct.api import ElinterClient

async def readings(session, host):
    client = ElinterClient(session, host)
    identity, values = await client.snapshot()
    return values
```

Reuse the client and pass the first identity to subsequent calls as `await client.snapshot(identity)`.

## Docker

```sh
docker build -t elinter-direct .
docker run --rm elinter-direct --host 192.0.2.10 read --interval 30
```

The container uses an unprivileged account.
It needs outbound HTTP to the logger and no published ports.
To inspect individual settings, add `--control` once per [control key](controls.md).

## Pair and verify a change

A read does not enable writes.
For a supported Sunsynk inverter, check the device and save its identity once.
Keep the pairing file private.
Pairing never changes the inverter or overwrites an existing file.

```sh
elinter --host 192.0.2.10 --pairing-file inverter.pairing pair
elinter --host 192.0.2.10 --pairing-file inverter.pairing read --control prog4_power
```

A command has the form `elinter --host HOST --pairing-file FILE set KEY VALUE --expect CURRENT --apply`.
For Docker, mount the pairing file and use its path inside the container.
Check the current value, slot and installation limits before you make a change.
Use `true` or `false` for switches, quote selections with spaces and use `HH:MM` for timer starts.
The clock takes local time in `YYYY-MM-DD HH:MM:SS` and requires `--expect clock` because its current value changes each second.

Direct checks the saved identity and the current setting before writing.
A successful command prints the verified value.
A failure exits with a nonzero status.
If the outcome is unknown, check the inverter before trying again.
Do not put write commands in a retry loop.

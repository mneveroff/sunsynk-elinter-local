"""JSON snapshots and explicit single-setting commands."""

import argparse
import asyncio
import json
import os
import re
import sys
from pathlib import Path

from .api import CannotConnect, ElinterClient, WrongInverter
from .const import SUNSYNK
from .controls import CONTROLS, canonical
from .profiles import PROFILES
from .protocol import ProtocolError
from .transport import logger_session


def arguments(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--host", required=True, help="Private IPv4 address of the logger"
    )
    parser.add_argument("--unit", type=int, default=1)
    parser.add_argument("--model", choices=PROFILES, default=SUNSYNK)
    parser.add_argument(
        "--pairing-file",
        type=Path,
        help="Local inverter fingerprint, required for pair and set",
    )
    cmds = parser.add_subparsers(dest="action", required=True)
    read = cmds.add_parser("read", help="Print a JSON snapshot")
    read.add_argument(
        "--interval", type=int, help="Repeat every 15 to 300 seconds after each poll"
    )
    read.add_argument(
        "--control", action="append", default=[], type=canonical, choices=CONTROLS
    )
    cmds.add_parser(
        "pair", help="Save the identity of this inverter without changing its settings"
    )
    write = cmds.add_parser("set", help="Check and apply a single change")
    write.add_argument("key", type=canonical, choices=CONTROLS)
    write.add_argument("value")
    write.add_argument(
        "--expect",
        required=True,
        help="Expected present value or 'clock' for date_time",
    )
    write.add_argument("--apply", action="store_true", required=True)
    args = parser.parse_args(argv)
    if args.action != "read" and not args.pairing_file:
        parser.error("--pairing-file is required for pair and set")
    if (
        args.action == "read"
        and args.interval is not None
        and not 15 <= args.interval <= 300
    ):
        parser.error("Choose an interval between 15 and 300 seconds")
    if args.model != SUNSYNK and (
        args.action == "set" or getattr(args, "control", None)
    ):
        parser.error("This profile is monitoring only")
    return args


def typed_value(spec, value):
    if spec.platform == "switch":
        if value not in ("true", "false"):
            raise ValueError("Use true or false")
        return value == "true"
    if spec.platform == "number":
        return float(value)
    return value


def emit(data):
    print(json.dumps(data, default=str, allow_nan=False), flush=True)


def save_pairing(path, identity):
    with open(path, "x", opener=lambda file, flags: os.open(file, flags, 0o600)) as f:
        f.write(identity + "\n")


async def run(args):
    paired = None
    if args.pairing_file and args.action != "pair":
        paired = (await asyncio.to_thread(args.pairing_file.read_text)).strip()
        if not re.fullmatch("[a-f0-9]{64}", paired):
            raise ValueError("Invalid pairing file")
    keys = [args.key] if args.action == "set" else getattr(args, "control", [])
    async with logger_session() as session:
        client = ElinterClient(
            session, args.host, args.model, args.unit, controls=keys, grouped=True
        )
        if args.action == "pair":
            identity, _ = await client.snapshot()
            await asyncio.to_thread(save_pairing, args.pairing_file, identity)
            emit({"paired": True})
            return
        if args.action == "set":
            spec = CONTROLS[args.key]
            expected = typed_value(spec, args.expect)
            if spec.platform == "text" and expected != "clock":
                raise ValueError("Use --expect clock for a moving clock")
            value = (
                typed_value(spec, args.value)
                if spec.platform == "switch"
                else args.value
            )
            await client.set_control(paired, args.key, value, expected)
            emit({"control": args.key, "verified": client.control_value(args.key)})
            return
        while True:
            try:
                paired, values = await client.snapshot(paired)
                if keys:
                    values["settings"] = {
                        key: client.control_value(key) for key in keys
                    }
                emit(values)
            except (CannotConnect, ProtocolError, TimeoutError) as err:
                if args.interval is None:
                    raise
                print(str(err) or "Poll timed out", file=sys.stderr, flush=True)
            if args.interval is None:
                return
            await asyncio.sleep(args.interval)


def main():
    try:
        asyncio.run(run(arguments()))
    except (CannotConnect, ProtocolError, WrongInverter, ValueError, OSError) as err:
        sys.exit(str(err) or "Request timed out")
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()

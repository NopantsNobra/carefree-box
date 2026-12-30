"""Explicit, opt-in bench host; default has zero Windows side effects."""
from __future__ import annotations
import argparse
import json
import time
from pathlib import Path
from .agent import HostReceiver
from .orchestrator import HostOrchestrator
from .transport.serial import SerialTransport
from .transport.base import TransportError
from .capabilities.base import UnsupportedExecutor

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", required=True, help="Explicit COM port")
    parser.add_argument("--device-id", required=True, help="Exact device ID from diagnostic build")
    parser.add_argument("--execute-windows", action="store_true", help="Opt in to audio, display and projection; reboot still disabled")
    parser.add_argument("--restart-preview", action="store_true", help="Show cancellable five-second dry-run, never reboot")
    parser.add_argument("--state", type=Path, default=Path("local-state.json"))
    parser.add_argument("--log", type=Path, default=Path("local-events.jsonl"))
    args = parser.parse_args()
    executor = UnsupportedExecutor()
    if args.restart_preview and not args.execute_windows:
        parser.error("--restart-preview requires explicit --execute-windows")
    if args.execute_windows:
        from .capabilities.windows import WindowsExecutor
        if args.restart_preview:
            from .capabilities.restart_preview import open_restart_preview
            executor = WindowsExecutor(restart_preview=open_restart_preview)
        else:
            executor = WindowsExecutor()
    transport = SerialTransport(args.port)
    receiver = HostReceiver(transport, expected_device=args.device_id)
    orch = HostOrchestrator(transport, receiver=receiver, executor=executor)
    if args.state.exists():
        orch.load_state(args.state)
    last_attempt = 0.0
    def persist():
        tmp = args.state.with_suffix(".tmp")
        orch.save_state(tmp)
        tmp.replace(args.state)
    def log_record(record):
        # no audio data; record direction, identity and payload for bench diagnostics
        if args.log.exists() and args.log.stat().st_size >= 5*1024*1024:
            # Bounded bench log on a 48-hour run; keep five historical files.
            for n in range(5,0,-1):
                dst = args.log.with_name(args.log.name + f".{n}")
                src = args.log if n == 1 else args.log.with_name(args.log.name + f".{n-1}")
                if src.exists():
                    src.replace(dst)
        with args.log.open("a", encoding="utf-8") as f:
            f.write(json.dumps({"monotonic": time.monotonic(), **record}, ensure_ascii=False) + "\n")
    # Persist accepted request facts before any capability call; no replay on restart.
    def inbound(rec):
        log_record({"type":"inbound","outcome":rec.outcome,"reason":rec.reason,"message":rec.message})
        if rec.message is None or rec.message.get("kind") != "device.state.snapshot":
            persist()
    receiver.on_record(inbound)
    print("Safe bench mode: reboot disabled; physical boot snapshot must precede actions.")
    try:
        while True:
            if not transport.connected and time.monotonic() - last_attempt >= 1:
                last_attempt = time.monotonic()
                try:
                    transport.connect()
                except TransportError:
                    pass
            if transport.connected and receiver.last_valid_at is not None and time.monotonic() - receiver.last_valid_at > 3:
                # Three missed one-second snapshots: drop DTR and demand a fresh boot.
                transport.disconnect()
            for event in orch.pump():
                record = event.as_dict()
                log_record({"type":"event", **record})
                print(record, flush=True)
                persist()
            time.sleep(0.01)
    except KeyboardInterrupt:
        pass
    finally:
        transport.disconnect()
        persist()

if __name__ == "__main__":
    main()

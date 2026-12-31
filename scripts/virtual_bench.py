#!/usr/bin/env python3
"""Run the actual C firmware loop against the actual Python host in virtual time.
No device, Windows API, emulator, electrical measurement or physical evidence.
"""
from __future__ import annotations

import argparse
import itertools
import json
from pathlib import Path
import subprocess
import sys
import tempfile
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from host_agent.agent import HostReceiver
from host_agent.orchestrator import HostOrchestrator
from host_agent.simulator.executor import ScriptedExecutor
from host_agent.transport.virtual import VirtualTransport

DEVICE = "dbx-1122334455667788"
MID = "MMMMM"
NAMES = dict(U="up", M="mid", D="down", X="invalid")
MIC_OUTPUTS = (1 << 14) | (1 << 17)
LED_EN = 1 << 13


def pins(positions: str) -> int:
    # Independent test wiring derived from BENCH_BOM_WIRING.md.
    result = {"U": 1 << 2, "M": 1 << 16, "D": 1 << 3, "X": 0}[positions[0]]
    for i, p in enumerate(positions[1:], 1):
        a, b = {"U": (0, 1), "M": (1, 1), "D": (1, 0), "X": (0, 0)}[p]
        result |= (a << (2+2*i)) | (b << (3+2*i))
    return result


class Rig:
    def __init__(self, binary: Path, **script):
        self.process = subprocess.Popen([str(binary)], stdin=subprocess.PIPE,
                                        stdout=subprocess.PIPE, text=True, bufsize=1)
        self.transport = VirtualTransport()
        self.receiver = HostReceiver(self.transport, expected_device=DEVICE)
        self.executor = ScriptedExecutor(**script)
        self.host = HostOrchestrator(self.transport, receiver=self.receiver, executor=self.executor)
        self.now = 0
        self.pos = MID
        self.online = True
        self.last = {}
        self.messages = []

    def __enter__(self):
        return self

    def __exit__(self, *args):
        self.process.stdin.close()
        self.process.stdout.close()
        if self.process.wait(timeout=5) != 0:
            raise RuntimeError("virtual Pico process failed")

    def step(self, delta=1, pos=None, *, online=None, mounted=True, suspended=False,
             capacity=2048, ingress=None, fragment=False, fifo_busy=False):
        self.now += delta
        if pos is not None:
            self.pos = pos
        if online is not None:
            self.online = online
        with patch("time.monotonic", return_value=self.now/1000):
            if self.online and not self.transport.connected:
                self.transport.connect()
            elif not self.online and self.transport.connected:
                self.transport.disconnect()
                self.transport.clear_queues()
            data = self.transport.device_read() if ingress is None else ingress
            self.process.stdin.write(
                f"{self.now} {pins(self.pos)} {int(self.online)} {int(mounted)} "
                f"{int(suspended)} {capacity} {int(fifo_busy)} {data.hex() or '-'}\n"
            )
            self.process.stdin.flush()
            output = self.process.stdout.readline()
            if not output:
                raise RuntimeError("virtual Pico stopped before reporting output")
            self.last = json.loads(output)
            tx = bytes.fromhex(self.last["tx"])
            assert not self.last["outputs"] & MIC_OUTPUTS, "M2 microphone GPIO unexpectedly enabled"
            if fragment and tx:
                for i in range(0, len(tx), 17):
                    self.transport.device_send(tx[i:i+17])
                    self.host.pump()
            else:
                self.transport.device_send(tx)
                self.host.pump()
            self.messages.extend(json.loads(x) for x in tx.splitlines())
        return self.last

    def boot(self, pos=MID):
        self.step(0, pos)
        self.step(30, fragment=True)
        assert self.receiver.session_boot
        assert not self.executor.calls
        return self.last

    def move(self, pos, **kwargs):
        self.step(1, pos, **kwargs)
        return self.step(30, **kwargs)

    def kinds(self, kind):
        return [m for m in self.messages if m["kind"] == kind]

    def ack(self):
        self.step()
        assert self.kinds("device.result.applied")
        rid = self.kinds("device.task.submit")[-1]["request_id"]
        assert self.host.lifecycle.get(rid).applied
        assert not self.host.busy


def build(directory, led):
    path = directory / f"virtual-pico-{led}"
    mock = ROOT / "firmware/tests/virtual_pico"
    subprocess.run(["cc", "-std=c11", "-Wall", "-Wextra", "-Werror",
                    f"-DDBX_BENCH_LED_ENABLE={led}", f"-I{mock}",
                    f"-I{ROOT/'firmware/include'}", str(mock/"runner.c"),
                    str(ROOT/"firmware/src/dbx_core.c"), str(ROOT/"firmware/src/dbx_wire.c"),
                    "-o", str(path)], check=True)
    return path


def verify(safe, led):
    checks = []

    def passed(name, **evidence):
        checks.append({"scenario": name, **evidence})

    for positions in itertools.product("UMD", repeat=5):
        pos = "".join(positions)
        with Rig(safe) as rig:
            rig.boot(pos)
            assert not rig.kinds("device.task.submit")
            assert len(rig.kinds("device.boot")) == 1
            state = rig.kinds("device.state.snapshot")[-1]["payload"]
            assert state["switches"] == {str(i+1): NAMES[p] for i, p in enumerate(pos)}
            assert state["logical_on"] == (pos[4] != "D")
            assert not rig.last["outputs"] & LED_EN and not rig.last["pio"]
    passed("all_cold_boot_positions_no_host_action", combinations=3**5)

    actions = [
        ("UMMMM", "voice_control", "set_voice_enabled", {"enabled": False}),
        ("MMMMM", "voice_control", "set_voice_enabled", {"enabled": True}),
        ("DMMMM", "microphone_mute", "set_microphone_enabled", {"enabled": False}),
        ("DMUMM", "windows_audio", "set_mute", {"muted": True}),
        ("DMMMM", "windows_audio", "restore_audio", {}),
        ("DMDMM", "windows_display", "set_display_power", {"power": "off"}),
        ("DMMMM", "windows_display", "restore_session", {"power": "on"}),
        ("DMMUM", "windows_projection", "set_projection", {"mode": "extend"}),
        ("DMMMM", "windows_projection", "set_projection", {"mode": "internal"}),
        ("DMMDM", "windows_projection", "set_projection", {"mode": "clone"}),
        ("DMMDU", "windows_restart", "request_restart", {"mode": "confirmed_countdown"}),
    ]
    with Rig(safe) as rig:
        rig.boot()
        for index, (pos, cap, action, fields) in enumerate(actions, 1):
            rig.move(pos, fragment=True)
            assert len(rig.executor.calls) == index, (pos, rig.executor.calls)
            actual_cap, actual_action, payload = rig.executor.calls[-1]
            assert (actual_cap, actual_action) == (cap, action), (pos, payload)
            assert all(payload[k] == v for k, v in fields.items())
            rig.ack()
        assert not rig.receiver.rejected_reasons()
        passed("switch_to_real_host_to_firmware_five_stage_roundtrip", actions=len(actions),
               applied=len(rig.kinds("device.result.applied")))
        rig.step(1000)
        assert len(rig.executor.calls) == len(actions)  # Held restart never repeats.
        passed("held_restart_no_repeat")

    with Rig(safe) as rig:
        rig.boot()
        for _ in range(10):
            rig.step(2, "UMMMM")
            rig.step(2, MID)
        rig.step(30)
        assert not rig.executor.calls
        rig.move("UMMMM")
        assert len(rig.executor.calls) == 1
        wire = rig.transport.device_read()
        assert wire
        cut = len(wire)//2
        rig.step(ingress=b"not-json\n"+b"x"*2049+b"\n"+wire[:cut])
        assert not rig.kinds("device.result.applied")
        rig.step(ingress=wire[cut:])
        assert len(rig.kinds("device.result.applied")) == 1
        rig.step(ingress=wire)
        assert len(rig.kinds("device.result.applied")) == 1
        assert len(rig.executor.calls) == 1 and not rig.host.busy
        passed("contact_bounce_fragmented_oversized_and_duplicate_result")

    with Rig(safe) as rig:
        rig.boot("MMMMU")
        rig.move(MID)
        rig.move("MMMMU")
        rig.ack()
        rig.move("MMMMX")
        rig.move("MMMMU")
        assert len(rig.executor.calls) == 1
        rig.move("MMMMD")
        rig.move("MMMMU")
        assert len(rig.executor.calls) == 1
        passed("restart_invalid_or_off_does_not_arm_direct_restart")

    with Rig(safe) as rig:
        rig.boot()
        rig.move("UMMMM")
        stale = rig.transport.device_read()
        rig.step(online=False)
        rig.move("MMMMU", online=False)
        rig.step(online=True, fragment=True)
        assert len(rig.kinds("device.boot")) == 2
        assert not rig.host.busy and len(rig.executor.calls) == 1
        rig.move("DMMMU")
        fresh = rig.transport.device_read()
        assert fresh and len(rig.executor.calls) == 2
        rig.step(ingress=stale)
        assert not rig.kinds("device.result.applied")
        rig.step(ingress=fresh)
        assert len(rig.kinds("device.result.applied")) == 1
        assert rig.host.lifecycle.get(rig.kinds("device.task.submit")[-1]["request_id"]).applied
        assert not rig.host.busy
        passed("disconnect_reconnect_no_replay_and_stale_request_rejected")

    with Rig(safe, late=True) as rig:
        rig.boot()
        rig.move("UMMMM")
        rig.move("DMMMM")
        assert len(rig.executor.calls) == 1
        rig.step(6000)
        rig.executor.late = False
        rig.move(MID)
        rig.ack()
        assert len(rig.executor.calls) == 2
        passed("busy_rejection_and_missing_result_timeout_recovery")

    with Rig(safe) as rig:
        rig.step(0)
        rig.step(30, capacity=0)
        assert not rig.kinds("device.boot")
        rig.step(capacity=2048)
        assert len(rig.kinds("device.boot")) == 1
        rig.move("UMMMM", capacity=0)
        assert not rig.executor.calls
        rig.step()
        assert not rig.executor.calls
        rig.move(MID)
        rig.ack()
        passed("cdc_backpressure_no_unintended_replay")

    for status in ("partial", "unsupported_capability"):
        with Rig(led, status=status) as rig:
            rig.boot("MDMMM")
            rig.move("UDMMM")
            rig.ack()
            rig.step(20)
            assert rig.last["pio"] == [0x00990000]*8, (status, rig.last)
            passed("non_success_result_red_feedback", status=status)

    with Rig(led) as rig:
        rig.boot("MUMMM")
        assert rig.last["outputs"] & LED_EN
        assert not rig.last["pio"]
        rig.step(19)
        assert not rig.last["pio"]
        rig.step(1, fifo_busy=True)
        assert not rig.last["pio"]
        rig.step()
        assert rig.last["pio"] == [0x99999900]*8
        rig.step(suspended=True)
        assert not rig.last["outputs"] & LED_EN and not rig.last["pio"]
        rig.step(mounted=False)
        assert not rig.last["outputs"] & LED_EN
        rig.step()
        assert rig.last["outputs"] & LED_EN and not rig.last["pio"]
        rig.move("MMMMM")
        assert not rig.last["outputs"] & LED_EN
        rig.move("MUMMM")
        rig.move("MUMMD")
        assert not rig.last["outputs"] & LED_EN
        passed("led_power_gate_grb_limit_fifo_suspend_and_switch_off")

    return checks


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as temporary:
        directory = Path(temporary)
        report = {"evidence_level": "software_simulation",
                  "limitations": "native C loop, mocked Pico SDK/TinyUSB and scripted host capabilities; no electrical, USB enumeration or Windows evidence",
                  "checks": verify(build(directory, 0), build(directory, 1))}
    result = json.dumps(report, indent=2, ensure_ascii=False)
    if args.out:
        args.out.write_text(result+"\n", encoding="utf-8")
    print(result)


if __name__ == "__main__":
    main()

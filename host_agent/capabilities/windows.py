"""Windows capability adapters. Platform dependency is loaded lazily.

No user-supplied commands. No automatic reboot. Results report observed
endpoint state versus command acceptance separately. Mock backend is never
promoted to host_observed; real machine validation remains required.
"""
from __future__ import annotations
import sys
import ctypes
import subprocess
import time
from dataclasses import asdict
from pathlib import Path
import os
from .base import CapabilityResult, UnsupportedExecutor, is_whitelisted_action

class WindowsBackend:
    result_source = "host_observed"

    def __init__(self):
        if sys.platform != "win32":
            raise RuntimeError("Windows backend requires Windows")

    def audio_endpoint(self):
        from pycaw.pycaw import AudioUtilities
        device = AudioUtilities.GetSpeakers()
        if device is None:
            raise RuntimeError("default output endpoint unavailable")
        return str(device.id), device.EndpointVolume

    def display_power(self, power):
        # WM_SYSCOMMAND/SC_MONITORPOWER. SendMessageTimeout bounds the call.
        # OS message acceptance does not establish physical screen state.
        from ctypes import wintypes
        user = ctypes.WinDLL("user32", use_last_error=True)
        fn = user.SendMessageTimeoutW
        fn.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM,
                       wintypes.LPARAM, wintypes.UINT, wintypes.UINT,
                       ctypes.POINTER(ctypes.c_size_t)]
        fn.restype = wintypes.LPARAM
        result = ctypes.c_size_t()
        ok = fn(0xffff, 0x0112, 0xf170, 2 if power == "off" else -1,
                0x0002, 1000, ctypes.byref(result))
        return bool(ok)

    def topology(self):
        from .displayconfig import DisplayConfig
        return DisplayConfig().observe()

    def projection(self, mode):
        # DisplaySwitch exit is not sufficient to establish the physical topology.
        flag = {"extend": "/extend", "internal": "/internal", "clone": "/clone"}[mode]
        exe = Path(os.environ["SystemRoot"]) / "System32" / "DisplaySwitch.exe"
        proc = subprocess.run([str(exe), flag], timeout=3, capture_output=True, check=False)
        return proc.returncode

    # Query topology not assumed on heterogenous drivers; bench records
    # manual screen arrangement. A successful process is partial, not success.

class WindowsExecutor:
    def __init__(self, backend=None, *, restart_preview=None):
        self.backend = backend if backend is not None else WindowsBackend()
        self.source = "host_observed" if type(self.backend) is WindowsBackend else "software_simulation"
        self.saved: tuple[str, bool] | None = None
        self.display_requested = False
        self.restart_preview = restart_preview

    def _result(self, status, action, observed, *, definite=True):
        return CapabilityResult(status, action, observed, self.source if definite else "unknown")

    def _audio_mute(self, action, muted, save):
        endpoint, volume = self.backend.audio_endpoint()
        before = bool(volume.GetMute())
        if self.saved and self.saved[0] != endpoint:
            return self._result("failure", action, {"reason": "endpoint_changed", "endpoint": endpoint})
        if save and self.saved is None:
            self.saved = (endpoint, before)
        volume.SetMute(int(muted), None)
        after = bool(volume.GetMute())
        return self._result("success" if after == muted else "failure", action,
                            {"endpoint": endpoint, "before_muted": before, "muted": after})

    def _restore(self, action):
        if self.saved is None:
            return self._result("failure", action, {"reason": "no_saved_state"}, definite=False)
        endpoint, volume = self.backend.audio_endpoint()
        expected_endpoint, previous = self.saved
        if endpoint != expected_endpoint:
            return self._result("failure", action, {"reason": "endpoint_changed", "endpoint": endpoint})
        before = bool(volume.GetMute())
        if not before:  # user has already unmuted; do not overwrite
            self.saved = None
            return self._result("success", action, {"endpoint": endpoint, "muted": before,
                                                   "reason": "state_changed_externally_no_override"})
        volume.SetMute(int(previous), None)
        after = bool(volume.GetMute())
        if after == previous:
            self.saved = None
        return self._result("success" if after == previous else "failure", action,
                            {"endpoint": endpoint, "before_muted": before, "muted": after})

    def execute(self, capability, action, payload):
        if not is_whitelisted_action(capability, action):
            return UnsupportedExecutor().execute(capability, action, payload)
        try:
            if capability == "windows_audio" and action == "set_mute":
                muted = payload.get("muted")
                if type(muted) is not bool or muted is not True or payload.get("save_previous") is not True:
                    return self._result("failure", action, {"reason": "invalid_payload"}, definite=False)
                return self._audio_mute(action, muted, True)
            if capability == "windows_audio" and action == "restore_audio":
                return self._restore(action)
            if capability == "windows_display":
                if action == "set_display_power" and payload.get("power") == "off" and payload.get("mute") is True and payload.get("save_previous") is True:
                    audio = self._audio_mute(action, True, True)
                    if audio.status != "success":
                        return audio
                    self.display_requested = True
                    accepted = self.backend.display_power("off")
                    return self._result("partial", action, {**audio.observed, "screen_command_accepted": accepted,
                                                            "physical_screen_state": "unknown"})
                if action == "restore_session" and payload.get("power") == "on" and payload.get("restore_audio") is True:
                    audio = self._restore(action)
                    accepted = self.backend.display_power("on") if self.display_requested else False
                    if accepted:
                        self.display_requested = False
                    return self._result("partial" if accepted or audio.status == "success" else "failure", action,
                                        {"audio_status": audio.status, "audio": audio.observed,
                                         "screen_command_accepted": accepted, "physical_screen_state": "unknown"})
                return self._result("failure", action, {"reason": "invalid_payload"}, definite=False)
            if capability == "windows_projection":
                mode = payload.get("mode")
                if mode not in ("internal", "extend", "clone"):
                    return self._result("failure", action, {"reason": "invalid_payload"}, definite=False)
                observe = getattr(self.backend, "topology", None)
                observed = None
                if observe is not None:
                    try:
                        observed = observe()
                    except (OSError, RuntimeError):
                        pass
                if mode in ("extend", "clone") and observed is not None and observed.available_targets < 2:
                    return self._result("failure", action, {"reason": "no_external_display", **asdict(observed)})
                rc = self.backend.projection(mode)
                if rc != 0:
                    return self._result("failure", action, {"requested_mode": mode, "exit_code": rc, "observed_mode": "unknown"})
                if observe is not None:
                    deadline = time.monotonic() + 1.0
                    while True:
                        try:
                            observed = observe()
                            if observed.confirms(mode):
                                return self._result("success", action, {"requested_mode": mode, "exit_code": rc,
                                                                        **asdict(observed)})
                        except (OSError, RuntimeError):
                            observed = None
                        if time.monotonic() >= deadline:
                            break
                        time.sleep(0.1)
                return self._result("partial", action, {"requested_mode": mode, "exit_code": rc,
                                                        "observed_mode": "unknown",
                                                        **(asdict(observed) if observed else {})})
            if capability == "windows_restart":
                if self.restart_preview is not None and payload.get("mode") == "confirmed_countdown":
                    outcome = self.restart_preview()
                    if outcome not in ("dry_run_completed","cancelled"):
                        return None
                    return CapabilityResult("partial" if outcome == "dry_run_completed" else "failure", action,
                                            {"dry_run": True, "restart_executed": False, "outcome": outcome},
                                            "software_simulation")
                return self._result("unsupported_capability", action,
                                    {"reason": "restart_disabled_in_bench_build"}, definite=False)
            return UnsupportedExecutor().execute(capability, action, payload)
        except Exception as exc:
            # A system operation may have taken effect before raising. No invented state.
            return None  # orchestrator records timeout_result_unknown; operation may have run

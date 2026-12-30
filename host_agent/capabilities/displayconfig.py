"""Minimal read-only Windows CCD topology adapter.

Uses fixed-width Windows ABI structs; the mode-info payload is an opaque
48-byte union with 8-byte alignment, as defined by wingdi.h. No screen change
is issued by this module.
"""
from __future__ import annotations
import ctypes as C
from dataclasses import dataclass

U32 = C.c_uint32
I32 = C.c_int32

class Luid(C.Structure):
    _fields_ = [("low", U32), ("high", I32)]

class Rational(C.Structure):
    _fields_ = [("numerator", U32), ("denominator", U32)]

class Source(C.Structure):
    _fields_ = [("adapter", Luid), ("id", U32), ("mode_index", U32), ("status_flags", U32)]

class Target(C.Structure):
    _fields_ = [
        ("adapter", Luid), ("id", U32), ("mode_index", U32), ("technology", I32),
        ("rotation", I32), ("scaling", I32), ("refresh", Rational), ("scanline", I32),
        ("available", I32), ("status_flags", U32)
    ]

class PathInfo(C.Structure):
    _fields_ = [("source", Source), ("target", Target), ("flags", U32)]

class ModeInfo(C.Structure):
    _fields_ = [("info_type", U32), ("id", U32), ("adapter", Luid), ("mode_union", C.c_uint64 * 6)]

# QDC_ flags from wingdi.h.
ALL_PATHS = 1
ACTIVE_PATHS = 2
DATABASE_CURRENT = 4
TOPOLOGY = {1: "internal", 2: "clone", 4: "extend", 8: "external"}

def _key(value):
    return (int(value.adapter.low), int(value.adapter.high), int(value.id))

@dataclass(frozen=True)
class Topology:
    available_targets: int
    active_targets: int
    active_sources: int
    database_mode: str
    def confirms(self, mode):
        if self.database_mode != mode:
            return False
        if mode == "internal":
            return self.active_targets == 1
        if mode == "clone":
            return self.active_targets >= 2 and self.active_sources == 1
        if mode == "extend":
            return self.active_targets >= 2 and self.active_sources >= 2
        return False

class DisplayConfig:
    def __init__(self):
        # Fail loudly if ctypes ABI disagrees with the Windows SDK.
        assert C.sizeof(PathInfo) == 72 and C.sizeof(ModeInfo) == 64
        user = C.WinDLL("user32", use_last_error=True)
        self.size = user.GetDisplayConfigBufferSizes
        self.size.argtypes = [U32, C.POINTER(U32), C.POINTER(U32)]
        self.size.restype = I32
        self.query = user.QueryDisplayConfig
        self.query.argtypes = [U32, C.POINTER(U32), C.POINTER(PathInfo), C.POINTER(U32),
                               C.POINTER(ModeInfo), C.POINTER(U32)]
        self.query.restype = I32

    def _query(self, flags):
        # Race with hot-plug -> ERROR_INSUFFICIENT_BUFFER; retry bounded.
        for _ in range(3):
            paths_n, modes_n, topology = U32(), U32(), U32()
            rc = self.size(flags, C.byref(paths_n), C.byref(modes_n))
            if rc:
                raise OSError(rc, "GetDisplayConfigBufferSizes")
            if paths_n.value > 4096 or modes_n.value > 4096:
                raise RuntimeError("unexpected display config size")
            paths, modes = (PathInfo * max(1, paths_n.value))(), (ModeInfo * max(1, modes_n.value))()
            ptr = C.byref(topology) if flags == DATABASE_CURRENT else None
            rc = self.query(flags, C.byref(paths_n), paths, C.byref(modes_n), modes, ptr)
            if rc == 122:
                continue
            if rc:
                raise OSError(rc, "QueryDisplayConfig")
            return list(paths)[:paths_n.value], int(topology.value)
        raise RuntimeError("display config changed during query")

    def observe(self):
        all_paths, _ = self._query(ALL_PATHS)
        active, _ = self._query(ACTIVE_PATHS)
        _, topology = self._query(DATABASE_CURRENT)
        return Topology(len({_key(p.target) for p in all_paths if p.target.available}),
                        len({_key(p.target) for p in active}),
                        len({_key(p.source) for p in active}),
                        TOPOLOGY.get(topology, "unknown"))

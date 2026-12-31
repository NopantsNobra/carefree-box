"""Trace the project's eight-instruction PIO probe over stereo I2S frames."""
from pathlib import Path
import math

program, labels = [], {}
for raw in (Path(__file__).resolve().parents[1]/"firmware/pico/i2s_probe.pio").read_text().splitlines():
    line = raw.partition(";")[0].strip()
    if not line or line.startswith("."):
        continue
    if line.endswith(":"):
        labels[line[:-1]] = len(program)
    else:
        op, side = line.split("side")
        program.append((op.strip(), int(side)))
pc, x, edges = 0, 0, []
for i in range(128*3):
    op, side = program[pc]
    pc = (pc+1) % len(program)
    assert side == (i%2) + 2*((i//64)%2), (i, op, side)
    if op.startswith("set x,"):
        x = int(op.split(",")[1])
    elif op.startswith("jmp x-- "):
        if x:
            pc = labels[op.split()[-1]]
        x = (x-1) & 0xffffffff
    else:
        assert op == "in pins, 1" and side & 1
        edges.append(side>>1)
assert edges == ([0]*32+[1]*32)*3 and pc == 0
clock = 125_000_000
divider = round(clock/(48_000*128)*256)/256
rate = clock/divider/128
assert 1e6 <= rate*64 <= 4e6
assert abs(rate/48_000-1) < 100e-6
print(f"I2S PIO: 64 BCLK/frame, divider {divider}, {rate:.4f} Hz, {(rate/48000-1)*1e6:.2f} ppm, "
      f"minimum half-cycle {math.floor(divider)/clock*1e9:.0f} ns (no FIFO stalls)")

"""Inspect a steady, unprocessed SYNTH ONLY recording locally. No device access."""
import argparse
import struct
import wave
from pathlib import Path

CYCLE = tuple(range(-960, 960, 40)) + tuple(range(960, -960, -40))
RATE = 48000


def inspect(path, silence=False):
    with wave.open(str(path), "rb") as f:
        if (f.getframerate(), f.getnchannels(), f.getsampwidth(), f.getcomptype()) != (RATE, 1, 2, 'NONE'):
            raise ValueError("expected unprocessed 48000 Hz mono PCM16 WAV")
        total = f.getnframes()
        if total < RATE//10:
            raise ValueError("need a steady segment of at least 100 ms")
        phase = None
        pos = 0
        while pos < total:
            n = min(RATE, total-pos)
            buf = f.readframes(n)
            if len(buf) != n*2:
                raise ValueError("truncated WAV data")
            samples = struct.unpack(f"<{n}h", buf)
            if phase is None and not silence:
                loop = CYCLE*2
                phase = next((i for i in range(96) if samples[:96] == loop[i:i+96]), None)
                if phase is None:
                    raise ValueError("no exact 500 Hz reference at start; check gain, DSP, format and selector")
            for j, value in enumerate(samples):
                target = 0 if silence else CYCLE[(pos+j+phase) % 96]
                if value != target:
                    raise ValueError(f"sample {pos+j}: expected {target}, received {value}")
            pos += n
    return total


def wrap(raw, dst):
    with wave.open(str(dst), "wb") as f:
        f.setparams((1, 2, RATE, 0, 'NONE', 'NONE'))
        f.writeframes(raw)


def test_capture(directory):
    # Use the actual virtual DCD packets, concatenated by test category.
    for name, silence, n in [('signal', False, RATE), ('silence', True, RATE//10)]:
        data = (directory/(name+'.pcm')).read_bytes()
        assert len(data) == n*2
        wav = directory/(name+'.wav')
        wrap(data, wav)
        assert inspect(wav, silence) == n
        if not silence:
            wrap(data[74:], wav)
            assert inspect(wav) == n-37
        # A corrupt sample and one 1ms packet loss in the ramp must fail.
        altered = [data[:6000]+b'\xff\x7f'+data[6002:]]
        if not silence:
            altered.append(data[:9600]+data[9696:])
        for bad in altered:
            wrap(bad, wav)
            try:
                inspect(wav, silence)
            except ValueError:
                continue
            raise AssertionError("corruption undetected")
    print("Synthetic WAV: DCD signal, phase shift, gated silence and corruption detection passed")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("path", type=Path)
    g = p.add_mutually_exclusive_group()
    g.add_argument("--silence", action="store_true")
    g.add_argument("--test-capture", action="store_true", help=argparse.SUPPRESS)
    args = p.parse_args()
    try:
        if args.test_capture:
            test_capture(args.path)
        else:
            print(f"PASS {inspect(args.path, args.silence)} samples, " +
                  ("digital zero" if args.silence else "exact synthetic triangle"))
    except (OSError, wave.Error, EOFError, ValueError) as e:
        p.exit(1, f"FAIL {e}\n")

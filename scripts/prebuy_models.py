#!/usr/bin/env python3
"""Zero-purchase screening models, not production CAD or USB audio firmware.

All mechanical dimensions except D-07's outer envelope are replaceable
design envelopes, NOT manufacturer measurements. Audio rate is a candidate.
"""
import argparse
import json
import math
from pathlib import Path


def envelope(width=150, depth=90, height=60, wall=2, pitch=24,
             switch_width=20, switch_height=22, switch_depth=32,
             clearance=3, rear_access=24, floor_stack=14, top_stack=12,
             diffuser_diameter=48, led_module_diameter=12, led_radius=20):
    # Orthogonal screening allocations: front switch/nut/tool envelope;
    # rear connector/plug reserve; separate upper lighting and lower PCB zones.
    # They don't prove a real 3-D arrangement or define machining coordinates.
    w, d, h = (width-2*wall, depth-2*wall, height-2*wall)
    required = {"row_width": 4*pitch+switch_width+2*clearance,
                "adjacent_pitch": switch_width+clearance,
                "front_rear_depth": switch_depth+rear_access+clearance,
                "stack_height": switch_height+floor_stack+top_stack+2*clearance,
                "diffuser_width": diffuser_diameter+2*clearance,
                "led_center_chord": led_module_diameter+clearance,
                "led_radial_envelope": 2*led_radius+led_module_diameter}
    available = {"row_width": w, "adjacent_pitch": pitch, "front_rear_depth": d,
                 "stack_height": h, "diffuser_width": min(w,d),
                 "led_center_chord": 2*led_radius*math.sin(math.pi/8),
                 "led_radial_envelope": diffuser_diameter}
    margin = {key: round(available[key]-value, 2) for key, value in required.items()}
    return {"interior_mm": [w,d,h], "margin_mm": margin,
            "screen_pass": all(x >= 0 for x in margin.values())}


def audio_clock(ppm, adaptive, *, seconds=120):
    """Idealized queue model at 48k samples/s, 1ms USB frames.
    Deliberately test fixed packet drift versus a candidate 47..49 policy.
    No USB bus scheduling, DMA, UAC descriptor or physical clock is simulated.
    """
    capacity, target = 480, 240
    buffered, remainder = target, 0
    underrun = overrun = 0
    packet_min, packet_max = 49, 0
    minimum = maximum = buffered
    for _ in range(seconds*1000):
        remainder += 48*(1_000_000+ppm)
        produced, remainder = divmod(remainder, 1_000_000)
        buffered += produced
        if buffered > capacity:
            overrun += buffered-capacity
            buffered = capacity
        packet = 48
        if adaptive:
            packet += (buffered > target+48) - (buffered < target+48)
        packet_min = min(packet_min, packet)
        packet_max = max(packet_max, packet)
        if buffered < packet:
            underrun += packet-buffered
        buffered = max(0, buffered-packet)
        minimum, maximum = min(minimum, buffered), max(maximum, buffered)
    return {"clock_offset_ppm": ppm, "adaptive": adaptive,
            "underflow_samples": underrun, "overflow_samples": overrun,
            "buffer_range_samples": [minimum,maximum],
            "packet_samples": [packet_min,packet_max]}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    # Baseline 48mm diffuser intentionally exposes a radial fit mistake:
    # 40mm center diameter + 12mm module width => at least 52mm.
    tight = envelope()
    revised = envelope(diffuser_diameter=56)
    oversized_switch = envelope(diffuser_diameter=56, switch_width=24)
    assert not tight["screen_pass"] and tight["margin_mm"]["led_radial_envelope"] == -4
    assert revised["screen_pass"]
    assert not oversized_switch["screen_pass"] and oversized_switch["margin_mm"]["adjacent_pitch"] < 0
    clocks = [audio_clock(ppm, adaptive) for ppm in (-100,0,100) for adaptive in (False,True)]
    assert all(c["underflow_samples"] == c["overflow_samples"] == 0
               for c in clocks if c["adaptive"] or c["clock_offset_ppm"] == 0)
    assert any(c["overflow_samples"] for c in clocks if not c["adaptive"])
    assert any(c["underflow_samples"] for c in clocks if not c["adaptive"])
    report = {
        "evidence_level": "analytical_screening_not_hardware_evidence",
        "mechanical": {
            "assumptions_mm": {"case_outer": [150,90,60], "wall": 2, "pitch": 24,
                "switch_tool_envelope": [20,22,32], "minimum_clearance": 3,
                "rear_plug_reserve": 24, "floor_stack": 14, "top_stack": 12,
                "led_module_circumscribed_diameter": 12, "led_ring_radius": 20},
            "48mm_diffuser": tight, "56mm_diffuser_candidate": revised,
            "24mm_switch_tool_envelope_counterexample": oversized_switch,
            "unmodeled": ["exact parts", "swept lever/nut tools", "wire bend radii",
                          "PCB and connector positioning", "mounts", "mic sound path", "light uniformity"]},
        "audio": {"candidate_rate_hz": 48000, "channels": 1, "pcm_bits": 16,
            "payload_bytes_per_ms": 96, "candidate_max_packet_bytes": 98,
            "i2s_bclk_hz_for_two_32bit_slots": 3072000,
            "10ms_raw_stereo_buffer_bytes": 3840, "10ms_pcm_buffer_bytes": 960,
            "clock_drift_120s_model": clocks}}
    result = json.dumps(report, indent=2, ensure_ascii=False)
    if args.out:
        args.out.write_text(result+"\n", encoding="utf-8")
    print(result)


if __name__ == "__main__":
    main()

"""Fail closed; do not turn a design proposal or simulation into a pass."""
import json
from pathlib import Path
import sys
ROOT = Path(__file__).resolve().parents[1]
items = json.loads((ROOT / "hardware/gate.json").read_text(encoding="utf-8"))["items"]
blocked = []
for item in items:
    links = item.get("evidence", [])
    ready = (item["status"] == "pass" and item.get("evidence_level") == item["requires"]
             and bool(links) and all((ROOT / p).is_file() and (ROOT / p).resolve().is_relative_to(ROOT.resolve()) for p in links))
    print(f"{'PASS' if ready else 'BLOCKED'} {item['id']}: {item['requirement']}")
    if not ready:
        blocked.append(item["id"])
print("PCB READY" if not blocked else "PCB NOT READY: " + ", ".join(blocked))
sys.exit(bool(blocked))

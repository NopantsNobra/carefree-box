"""Reproduce current pre-PCB logic checks. No Windows API or GPIO is exercised."""
import datetime
import json
from pathlib import Path
import platform
import re
import subprocess
import sys
ROOT = Path(__file__).resolve().parents[1]
runs = []
for command in [[sys.executable, "-m", "unittest", "discover", "-s", ".", "-t", ".", "-p", "test_*.py", "-v"],
                ["sh", "scripts/test_firmware.sh"]]:
    proc = subprocess.run(command, cwd=ROOT, text=True, capture_output=True)
    output = proc.stdout + proc.stderr
    print(output, end="")
    runs.append({"command": command, "exit_code": proc.returncode,
                 "output": output, "test_count": int(m.group(1)) if (m:=re.search(r"Ran (\d+) tests", output)) else None})
passed = all(r["exit_code"] == 0 for r in runs)
evidence = {"observed_at": datetime.datetime.now(datetime.timezone.utc).isoformat(),
            "evidence_level": "software_simulation", "scope": "host unit tests, portable C core/wire, C-to-Python envelopes only",
            "status": "pass" if passed else "fail", "platform": platform.platform(), "runs": runs,
            "not_verified": ["RP2040 SDK target build", "Windows API", "USB physical connection", "LED electrical", "microphone hardware"]}
path = ROOT / "evidence/verification-pre-pcb-software.json"
path.write_text(json.dumps(evidence, ensure_ascii=False, indent=2)+"\n", encoding="utf-8")
sys.exit(not passed)

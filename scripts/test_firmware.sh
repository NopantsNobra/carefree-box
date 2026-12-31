#!/bin/sh
set -eu
cd "$(dirname "$0")/.."
out=$(mktemp)
trap 'rm -f "$out"' EXIT HUP INT TERM
${CC:-cc} -std=c11 -Wall -Wextra -Werror -pedantic -O2 -Ifirmware/include firmware/src/dbx_core.c firmware/tests/test_core.c -o "$out"
"$out"
${CC:-cc} -std=c11 -Wall -Wextra -Werror -pedantic -O2 -Ifirmware/include firmware/src/dbx_wire.c firmware/tests/test_wire.c -o "$out"
"$out"
"$out" --emit | python -c 'import sys; from host_agent.protocol.envelope import decode_line; msgs=[decode_line(line.strip()) for line in sys.stdin.buffer]; assert len(msgs)==11 and all(m.ok for m in msgs), msgs; print("11 C command envelopes accepted by Python schema")'
${CC:-cc} -std=c11 -Wall -Wextra -Werror -pedantic -O2 -Ifirmware/include firmware/src/dbx_pcm.c firmware/tests/test_pcm.c -o "$out"
"$out"
python scripts/check_i2s.py

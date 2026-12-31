#!/bin/sh
set -eu
cd "$(dirname "$0")/.."
src="${1:?provide path to TinyUSB directory from Pico SDK 2.1.1}/src"
tmp=$(mktemp -d)
out="$tmp/native"
trap 'rm -rf "$tmp"' EXIT HUP INT TERM
for synth in 0 1; do
    audio=""
    if [ "$synth" = 1 ]; then audio="firmware/pico/dbx_uac.c firmware/src/dbx_pcm.c"; fi
    ${CC:-cc} -std=c11 -O2 -Wall -Wextra -Werror -I"$src" -Ifirmware/include -Ifirmware/pico -Ifirmware/tests/usb \
        -DCFG_TUSB_CONFIG_FILE='"native_config.h"' -DDBX_UAC_SYNTH="$synth" -DDBX_BENCH_LED_ENABLE=0 \
        firmware/tests/usb/test_usb.c firmware/pico/usb_descriptors.c $audio \
        "$src/tusb.c" "$src/device/usbd.c" "$src/device/usbd_control.c" \
        "$src/common/tusb_fifo.c" "$src/class/cdc/cdc_device.c" -o "$out"
    "$out" "$tmp/signal.pcm" "$tmp/silence.pcm"
done
python3 scripts/check_synth_wav.py --test-capture "$tmp"

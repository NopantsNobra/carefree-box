/* Development-only synthetic microphone. No I2S pins or microphone power. */
#include "tusb.h"
#include "device/usbd_pvt.h"
#include "device/dcd.h"
#include "dbx_uac.h"
#include "dbx_pcm.h"
#include <string.h>

#if !DBX_UAC_SYNTH || DBX_BENCH_LED_ENABLE
#error Synthetic UAC must be built separately with LED power disabled
#endif

static dbx_pcm pcm;
static uint8_t alt, phase;
static bool activated;
static tusb_desc_endpoint_t const *endpoint;
static uint8_t packet[DBX_MAX_SAMPLES*2];
_Static_assert(DBX_UAC_BYTES == 2*DBX_FRAME_SAMPLES, "synchronous USB packet size");

static void discard(void) {
    dbx_pcm_gate(&pcm, false);
    phase = 0;
}
static void reset(uint8_t port) {
    (void)port;
    discard();
    alt = 0;
    endpoint = NULL;
    activated = false;
}
static void init(void) { reset(0); }
static bool deinit(void) { reset(0); return true; }

static uint16_t open_audio(uint8_t port, tusb_desc_interface_t const *itf, uint16_t available) {
    static const uint8_t descriptor[] = { DBX_UAC_DESCRIPTOR };
    _Static_assert(sizeof descriptor == DBX_UAC_LEN, "UAC descriptor length");
    /* TinyUSB already consumed the IAD and will bind both interfaces. */
    const uint16_t span = sizeof descriptor - 8;
    if (available < span || memcmp(itf, descriptor+8, span)) return 0;
    if (!usbd_edpt_iso_alloc(port, DBX_UAC_EP, DBX_UAC_BYTES)) return 0;
    endpoint = (tusb_desc_endpoint_t const *)((uint8_t const *)itf + span - 7 - 9);
    return span;
}

/* TinyUSB 0.18 otherwise ACKs unhandled standard SET_INTERFACE. */
static bool reject_interface(uint8_t port) {
    dcd_edpt_stall(port, 0);
    dcd_edpt_stall(port, 0x80);
    return true;
}
static bool control(uint8_t port, uint8_t stage, tusb_control_request_t const *r) {
    if (stage != CONTROL_STAGE_SETUP) return true;
    const bool stream = r->wIndex == DBX_AS;
    if (r->bmRequestType == 0x81 && r->bRequest == TUSB_REQ_GET_INTERFACE &&
        (stream || r->wIndex == DBX_AC) && !r->wValue && r->wLength == 1) {
        uint8_t current = stream ? alt : 0;
        return tud_control_xfer(port, r, &current, 1);
    }
    if (r->bmRequestType == 0x01 && r->bRequest == TUSB_REQ_SET_INTERFACE &&
        !r->wLength && ((stream && r->wValue <= 1) || (r->wIndex == DBX_AC && !r->wValue))) {
        if (stream) {
            discard();
            if (r->wValue && !activated) {
                if (!endpoint || !usbd_edpt_iso_activate(port, endpoint)) return reject_interface(port);
                activated = true;
            }
            alt = (uint8_t)r->wValue;
        }
        return tud_control_status(port, r);
    }
    /* TinyUSB 0.18 falls back to ACK for unhandled SET_INTERFACE. Reject
       nonexistent alternate settings explicitly, leaving the stream intact. */
    if ((r->bmRequestType & 0x60) == 0 &&
        (r->bRequest == TUSB_REQ_SET_INTERFACE || r->bRequest == TUSB_REQ_GET_INTERFACE)) {
        return reject_interface(port);
    }
    return false;
}
static bool complete(uint8_t port, uint8_t ep, xfer_result_t result, uint32_t n) {
    (void)port;
    if (ep != DBX_UAC_EP) return false;
    if (result != XFER_RESULT_SUCCESS || n != DBX_UAC_BYTES) discard();
    return true;
}
static const usbd_class_driver_t driver = {
    .name = "DBX UAC1 synth", .init = init, .deinit = deinit, .reset = reset,
    .open = open_audio, .control_xfer_cb = control, .xfer_cb = complete
};
usbd_class_driver_t const *usbd_app_driver_get_cb(uint8_t *count) {
    *count = 1;
    return &driver;
}

void dbx_uac_task(bool allow) {
    if (!activated || !alt || !tud_mounted() || tud_suspended()) { discard(); return; }
    if (!allow) discard();
    /* RP2040's ISO close is a no-op. A packet already submitted belongs to
       the controller until completion/reset. Never overwrite it on alt 0. */
    if (usbd_edpt_busy(0, DBX_UAC_EP)) return;
    if (allow) {
        dbx_pcm_gate(&pcm, true);
        for (unsigned i=0; i<DBX_FRAME_SAMPLES; ++i) {
            /* Low-level 500 Hz triangular test signal, generated on demand. */
            int v = ((phase < 48 ? phase : 96-phase) - 24) * 40;
            phase = (phase+1) % 96;
            dbx_pcm_push(&pcm, (uint32_t)(uint16_t)v << 15, 0, false);
        }
    }
    uint16_t n = (uint16_t)dbx_pcm_packet(&pcm, packet, false);
    if (!usbd_edpt_xfer(0, DBX_UAC_EP, packet, n)) discard();
}

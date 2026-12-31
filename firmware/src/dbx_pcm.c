#include "dbx_pcm.h"
#include <string.h>

void dbx_pcm_gate(dbx_pcm *q, bool allow) {
    if (!allow && q->authorized) memset(q, 0, sizeof *q);
    q->authorized = allow;
}

bool dbx_pcm_push(dbx_pcm *q, uint32_t left, uint32_t right, bool select_right) {
    if (!q->authorized || q->count == DBX_PCM_CAPACITY) return false;
    /* PIO shifts left, sampling 32 rising edges from each WS change.
       Bit 31 is the I2S delay bit. Bits 30..7 are 24-bit two's complement.
       Keep the top 16 including sign, ignoring high-Z padding. */
    uint32_t slot = select_right ? right : left;
    q->samples[(q->head + q->count) % DBX_PCM_CAPACITY] = (uint16_t)(slot >> 15);
    ++q->count;
    return true;
}

size_t dbx_pcm_packet(dbx_pcm *q, uint8_t out[DBX_MAX_SAMPLES*2], bool track_clock) {
    unsigned n = DBX_FRAME_SAMPLES;
    if (q->authorized && track_clock) {
        const unsigned target = DBX_PCM_CAPACITY / 2 + DBX_FRAME_SAMPLES;
        if (q->count > target) ++n;
        if (q->count < target) --n;
    }
    memset(out, 0, DBX_MAX_SAMPLES*2);
    for (unsigned i = 0; q->authorized && i < n && q->count; ++i) {
        uint16_t v = q->samples[q->head];
        q->head = (q->head + 1) % DBX_PCM_CAPACITY;
        --q->count;
        out[2*i] = (uint8_t)v;
        out[2*i+1] = (uint8_t)(v >> 8);
    }
    return n*2;
}

#ifndef DBX_PCM_H
#define DBX_PCM_H
#include <stdint.h>
#include <stdbool.h>
#include <stddef.h>

enum { DBX_FRAME_SAMPLES = 48, DBX_PCM_CAPACITY = 480, DBX_MAX_SAMPLES = 49 };
typedef struct {
    uint16_t samples[DBX_PCM_CAPACITY];
    unsigned head, count;
    bool authorized;
} dbx_pcm;

/* Single-owner queue. Invalidate before the next DMA batch or USB packet. */
void dbx_pcm_gate(dbx_pcm *q, bool allow);
bool dbx_pcm_push(dbx_pcm *q, uint32_t left, uint32_t right, bool select_right);
size_t dbx_pcm_packet(dbx_pcm *q, uint8_t out[DBX_MAX_SAMPLES*2], bool track_clock);
#endif

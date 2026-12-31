#include "dbx_pcm.h"
#include <assert.h>
#include <stdio.h>
#include <string.h>

static uint32_t slot(uint32_t sample24) {
    return 0x8000007fu | ((sample24 & 0xffffffu) << 7);
}

static void drift(int ppm) {
    dbx_pcm q={0};
    dbx_pcm_gate(&q, true);
    unsigned produced=0, consumed=0, residual=0;
    for (unsigned i=0; i<240; ++i) assert(dbx_pcm_push(&q,slot(produced++ << 8),0,false));
    for (unsigned ms=0; ms<120000; ++ms) {
        residual += 48*(1000000+ppm);
        unsigned incoming=residual/1000000;
        residual%=1000000;
        for(unsigned j=0; j<incoming; ++j) {
            assert(dbx_pcm_push(&q,slot(produced++ << 8),0,false));
        }
        uint8_t buf[98];
        size_t bytes=dbx_pcm_packet(&q,buf,true);
        assert(bytes==94 || bytes==96 || bytes==98);
        for (size_t i=0; i<bytes; i+=2) {
            assert((buf[i] | buf[i+1]<<8)==(uint16_t)consumed);
            ++consumed;
        }
        assert(q.count==240);
    }
    assert(produced==consumed+240);
}
int main(void) {
    dbx_pcm q={0};
    uint8_t buf[98];
    assert(!dbx_pcm_push(&q,slot(0x123456),0,false));
    for(unsigned i=0; i<100; ++i) {
        dbx_pcm_gate(&q,true);
        assert(dbx_pcm_push(&q,slot(0x800000),slot(0),false));
        assert(dbx_pcm_push(&q,slot(0),slot(0x7fffff),true));
        assert(dbx_pcm_push(&q,slot(0xffffff),slot(0),false));
        assert(dbx_pcm_packet(&q,buf,false)==96);
        assert(!memcmp(buf,(uint8_t[98]){0,128,255,127,255,255},98));
        for (unsigned j=0;j<480;++j) assert(dbx_pcm_push(&q,slot(0xcafe00),0,false));
        assert(!dbx_pcm_push(&q,0,0,false));
        dbx_pcm_gate(&q,false);
        assert(!q.count && !q.head && !q.authorized);
        assert(!memcmp(q.samples,(uint16_t[480]){0},sizeof q.samples));
        assert(dbx_pcm_packet(&q,buf,true)==96);
        assert(!memcmp(buf,(uint8_t[98]){0},98));
    }
    drift(-100); drift(0); drift(64); drift(100);
    puts("PCM: 24-bit slots, stereo selection, purge, silence, saturation and 4 x 120s queue drift passed");
}

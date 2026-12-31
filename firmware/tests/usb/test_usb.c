/* Real TinyUSB USBD + CDC + project descriptors/driver. Only the device
 * controller is simulated. No USB PHY, host OS, or timing evidence. */
#include "tusb.h"
#include "device/dcd.h"
#include "dbx_uac.h"
#include <assert.h>
#include <stdio.h>
#include <string.h>

typedef struct { bool pending; uint8_t *data; uint16_t size; } transfer;
static transfer ep[256];
static bool failed_activation, stalled, opened[256];
static unsigned allocations, activations;
static uint8_t response[256];

uint32_t tusb_time_millis_api(void) { return 0; }
bool dcd_init(uint8_t p, const tusb_rhport_init_t *init) { return !p && init->role == TUSB_ROLE_DEVICE; }
void dcd_int_enable(uint8_t p) { (void)p; }
void dcd_int_disable(uint8_t p) { (void)p; }
void dcd_int_handler(uint8_t p) { (void)p; }
void dcd_remote_wakeup(uint8_t p) { (void)p; }
void dcd_sof_enable(uint8_t p, bool en) { (void)p; (void)en; }
void dcd_edpt_stall(uint8_t p, uint8_t addr) { (void)p; assert(!(addr & 0x7f)); stalled=true; }
void dcd_edpt_clear_stall(uint8_t p, uint8_t addr) { (void)p; (void)addr; stalled=false; }
bool dcd_edpt_open(uint8_t p, const tusb_desc_endpoint_t *desc) {
    assert(!p && !opened[desc->bEndpointAddress]);
    opened[desc->bEndpointAddress]=true;
    return true;
}
void dcd_edpt_close_all(uint8_t p) {
    (void)p;
    memset(ep,0,sizeof ep);
    memset(opened,0,sizeof opened);
    allocations=activations=0;
}
bool dcd_edpt_iso_alloc(uint8_t p, uint8_t addr, uint16_t size) {
    assert(!p && addr==0x83 && size==96 && !allocations);
    ++allocations;
    return true;
}
bool dcd_edpt_iso_activate(uint8_t p, const tusb_desc_endpoint_t *desc) {
    assert(!p && allocations==1 && desc->bEndpointAddress==0x83 && desc->wMaxPacketSize==96);
    if (failed_activation) return false;
    ++activations;
    opened[0x83]=true;
    return true;
}
bool dcd_edpt_xfer(uint8_t p, uint8_t addr, uint8_t *buf, uint16_t n) {
    assert(!p && !ep[addr].pending && (opened[addr] || !(addr & 0x7f)));
    ep[addr]=(transfer){true,buf,n};
    return true;
}
void dcd_set_address(uint8_t p, uint8_t addr) { (void)addr; dcd_edpt_xfer(p,0x80,NULL,0); }

static void finish(uint8_t addr, unsigned n) {
    assert(ep[addr].pending && n<=ep[addr].size);
    ep[addr].pending=false;
    dcd_event_xfer_complete(0,addr,n,XFER_RESULT_SUCCESS,false);
    tud_task();
}
static int setup(uint8_t type, uint8_t request, uint16_t value, uint16_t index, uint16_t length) {
    uint8_t buf[8]={type,request,value&255,value>>8,index&255,index>>8,length&255,length>>8};
    stalled=false;
    dcd_event_setup_received(0,buf,false);
    tud_task();
    if(stalled) return -1;
    size_t total=0;
    while(ep[0x80].pending) {
        unsigned n=ep[0x80].size;
        assert(total+n<=sizeof response);
        if(n) memcpy(response+total,ep[0x80].data,n);
        total+=n;
        finish(0x80,n);
    }
    if(type & 0x80) finish(0,0);
    else assert(!ep[0].pending);
    return (int)total;
}
static void enumerate(void) {
    dcd_edpt_close_all(0);
    dcd_event_bus_reset(0,TUSB_SPEED_FULL,false);
    tud_task();
    assert(setup(0x80,6,0x100,0,18)==18);
    assert(response[10]==(DBX_UAC_SYNTH ? 0x41 : 1) && response[11]==0x40);
    assert(setup(0,5,4,0,0)==0);
    int len=setup(0x80,6,0x200,0,255);
    assert(len==75+99*DBX_UAC_SYNTH && response[2]==len && !response[3]);
    assert(response[4]==2+2*DBX_UAC_SYNTH);
    unsigned endpoints=0, alts=0;
    for(int i=0;i<len;i+=response[i]) {
        const uint8_t *d=response+i;
        assert(d[0]>=2 && i+d[0]<=len);
        if(d[1]==4 && d[2]==3) {
            assert(d[3]==alts && d[4]==alts && d[5]==1 && d[6]==2);
            ++alts;
        }
        if(d[1]==5) {
            ++endpoints;
            if(d[2]==0x83) assert(d[0]==9 && d[3]==13 && d[4]==96 && !d[5] && d[6]==1);
        }
    }
    assert(alts==2*DBX_UAC_SYNTH && endpoints==3+DBX_UAC_SYNTH);
    assert(setup(0,9,1,0,0)==0 && tud_mounted());
    assert(allocations==DBX_UAC_SYNTH && !activations);
    assert(opened[0x81] && opened[0x02] && opened[0x82]);
    assert(setup(0x21,0x22,1,0,0)==0 && tud_cdc_connected());
}
static void cdc_roundtrip(void) {
    uint8_t bytes[4];
    assert(ep[2].pending);
    memcpy(ep[2].data,"ping",4);
    finish(2,4);
    assert(tud_cdc_read(bytes,sizeof bytes)==4 && !memcmp(bytes,"ping",4));
    assert(tud_cdc_write("pong",4)==4 && tud_cdc_write_flush()==4);
    assert(ep[0x82].size==4 && !memcmp(ep[0x82].data,"pong",4));
    finish(0x82,4);
}
int main(int argc, char **argv) {
    (void)argc; (void)argv;
    assert(tud_init(0));
    enumerate();
    cdc_roundtrip();
#if DBX_UAC_SYNTH
    assert(setup(0x81,10,0,3,1)==1 && !response[0]);
    assert(setup(1,11,2,3,0)==-1);
    assert(setup(1,11,1,2,0)==-1);
    assert(setup(0xa1,0x81,0x100,2,2)==-1);
    failed_activation=true;
    assert(setup(1,11,1,3,0)==-1);
    assert(setup(0x81,10,0,3,1)==1 && !response[0]);
    dbx_uac_task(true);
    assert(!ep[0x83].pending && !activations);
    failed_activation=false;
    FILE *signal=NULL, *silence=NULL;
    if (argc==3) {
        signal=fopen(argv[1],"wb");
        silence=fopen(argv[2],"wb");
        assert(signal && silence);
    }
    for(unsigned cycle=0;cycle<100;++cycle) {
        dbx_uac_task(true);
        assert(!ep[0x83].pending);
        assert(setup(1,11,1,3,0)==0);
        assert(setup(0x81,10,0,3,1)==1 && response[0]==1);
        for(unsigned frame=0;frame<10;++frame) {
            dbx_uac_task(true);
            assert(ep[0x83].pending && ep[0x83].size==96);
            for(unsigned j=0;j<48;++j) {
                int v=((frame%2) ? 24-(int)j : (int)j-24)*40;
                uint8_t *d=ep[0x83].data+2*j;
                assert((d[0] | d[1]<<8)==(uint16_t)v);
            }
            if(signal) assert(fwrite(ep[0x83].data,1,96,signal)==96);
            if(!frame) cdc_roundtrip();
            finish(0x83,96);
        }
        dbx_uac_task(false);
        assert(ep[0x83].size==96 && !memcmp(ep[0x83].data,(uint8_t[96]){0},96));
        if(silence) assert(fwrite(ep[0x83].data,1,96,silence)==96);
        finish(0x83,96);
        dcd_event_bus_signal(0,DCD_EVENT_SUSPEND,false);
        tud_task();
        dbx_uac_task(true);
        assert(tud_suspended() && !ep[0x83].pending);
        dcd_event_bus_signal(0,DCD_EVENT_RESUME,false);
        tud_task();
        dbx_uac_task(true);
        assert(ep[0x83].pending);
        assert(setup(1,11,0,3,0)==0);
        finish(0x83,96); /* Late completion must not resubmit. */
        assert(!ep[0x83].pending && allocations==1 && activations==1);
    }
    assert(setup(1,11,1,3,0)==0);
    dbx_uac_task(true);
    assert(ep[0x83].pending);
    enumerate();
    dbx_uac_task(true);
    assert(!ep[0x83].pending);
    cdc_roundtrip();
    if(signal) { assert(!fclose(signal)); assert(!fclose(silence)); }
    puts("TinyUSB + simulated DCD: CDC/UAC1, 100 alternate/suspend cycles, 1000 signal packets, silence, reset passed");
#else
    puts("TinyUSB + simulated DCD: default CDC only, no audio endpoint passed");
#endif
    return 0;
}

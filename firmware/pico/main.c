#include <stdio.h>
#include <string.h>
#include "pico/stdlib.h"
#include "pico/unique_id.h"
#include "pico/rand.h"
#include "hardware/pio.h"
#include "hardware/clocks.h"
#include "tusb.h"
#include "dbx_core.h"
#include "dbx_wire.h"
#include "ws2812.pio.h"
#if DBX_UAC_SYNTH
#include "dbx_uac.h"
#endif
#define SW1_UP 2u
#define SW1_DOWN 3u
#define SW1_MID 16u
#define MIC_HEARTBEAT 17u
#define LED_DATA 12u
#define LED_EN 13u
#define MIC_OK 14u
#define MIC_SENSE 15u
#define BOARD_LED 25u
static dbx_core core;
static char device[32],boot_id[19],request[40],rx[DBX_MAX_FRAME+1];
static const char *pending_capability;
static dbx_action pending_action;
static unsigned seq,rxlen;
static uint32_t sent_at,last_snapshot,last_frame;
static bool dropping,reported,rail_on;
static PIO pio=pio0;
static unsigned sm;

static uint32_t ms(void){return to_ms_since_boot(get_absolute_time());}
static void pin_out(unsigned pin){gpio_init(pin);gpio_put(pin,0);gpio_set_dir(pin,GPIO_OUT);}
static void read_inputs(dbx_pos raw[5]){
    raw[0]=dbx_decode_onehot(gpio_get(SW1_UP),gpio_get(SW1_MID),gpio_get(SW1_DOWN));
    for(unsigned i=1;i<5;i++)raw[i]=dbx_decode(gpio_get(2+2*i),gpio_get(3+2*i));
}
static void led_init(void){
    pin_out(LED_EN);pin_out(MIC_OK);pin_out(MIC_HEARTBEAT);pin_out(BOARD_LED);
    gpio_init(MIC_SENSE);gpio_set_dir(MIC_SENSE,GPIO_IN);gpio_pull_down(MIC_SENSE);
    const unsigned sw1[]={SW1_UP,SW1_MID,SW1_DOWN};
    for(unsigned i=0;i<3;i++){gpio_init(sw1[i]);gpio_set_dir(sw1[i],GPIO_IN);gpio_pull_down(sw1[i]);}
    for(unsigned i=4;i<=11;i++){gpio_init(i);gpio_set_dir(i,GPIO_IN);gpio_pull_up(i);}
    unsigned offset=pio_add_program(pio,&ws2812_program);
    sm=pio_claim_unused_sm(pio,true);
    pio_gpio_init(pio,LED_DATA);pio_sm_set_consecutive_pindirs(pio,sm,LED_DATA,1,true);
    pio_sm_config conf=ws2812_program_get_default_config(offset);
    sm_config_set_sideset_pins(&conf,LED_DATA);
    sm_config_set_out_shift(&conf,false,true,24);
    sm_config_set_fifo_join(&conf,PIO_FIFO_JOIN_TX);
    sm_config_set_clkdiv(&conf,(float)clock_get_hz(clk_sys)/16000000.0f);
    pio_sm_init(pio,sm,offset,&conf);pio_sm_set_enabled(pio,sm,true);
}
static void light_tick(uint32_t now){
    dbx_rgb rgb=dbx_light(&core,now);
    /* Never energize the LED rail until this particular bench is reviewed.
       Gate polarity assumes noninverting load-switch enable (NOT bare PMOS). */
    bool enable=DBX_BENCH_LED_ENABLE && tud_mounted() && !tud_suspended()
                && core.initialized && core.logical_on && core.effect!=DBX_OFF;
    if(!enable){gpio_put(LED_EN,0);rail_on=false;return;}
    if(!rail_on){gpio_put(LED_EN,1);rail_on=true;last_frame=now;return;}
    if(now-last_frame<20u || pio_sm_get_tx_fifo_level(pio,sm)!=0)return;
    last_frame=now;
    rgb=dbx_clamp(rgb);
    uint32_t grb=((uint32_t)rgb.g<<24)|((uint32_t)rgb.r<<16)|((uint32_t)rgb.b<<8);
    /* Joined TX FIFO has capacity for the eight pixels; never busy-wait. */
    for(unsigned i=0;i<DBX_LED_COUNT;i++)pio_sm_put(pio,sm,grb);
}
static bool send_frame(const char *rid,unsigned rev,const char *kind,const char *capability,const char *payload,uint32_t now){
    char msg[DBX_MAX_FRAME+2],event[24];
    snprintf(event,sizeof event,"e-%lu",(unsigned long)++seq);
    int n=dbx_encode(msg,sizeof msg,device,boot_id,event,rid,rev,kind,capability,payload,now);
    if(n<0||!tud_cdc_connected()||tud_cdc_write_available()<(uint32_t)n)return false;
    if(tud_cdc_write(msg,(uint32_t)n)!=(uint32_t)n)return false;
    tud_cdc_write_flush();return true;
}
static bool snapshot(uint32_t now){
    char payload[384],rid[40];
    snprintf(rid,sizeof rid,"%s-s%lu",boot_id,(unsigned long)(seq+1));
    snprintf(payload,sizeof payload,"{\"switches\":{\"1\":\"%s\",\"2\":\"%s\",\"3\":\"%s\",\"4\":\"%s\",\"5\":\"%s\"},\"logical_on\":%s,\"mic_en_sense\":%s,\"mic_ok\":false,\"mic_link\":\"disabled_m2\",\"sync\":\"wait_user_sync\"}",
        dbx_pos_name(core.input[0].stable),dbx_pos_name(core.input[1].stable),dbx_pos_name(core.input[2].stable),
        dbx_pos_name(core.input[3].stable),dbx_pos_name(core.input[4].stable),core.logical_on?"true":"false",gpio_get(MIC_SENSE)?"true":"false");
    return send_frame(rid,1,"device.state.snapshot","device_power",payload,now);
}
static void clear_pending(bool error){
    pending_capability=NULL;pending_action=DBX_NONE;dbx_task_state(&core,false,error);
}
static void receive(uint32_t now){
    while(tud_cdc_available()){
        uint8_t b;
        if(tud_cdc_read(&b,1)!=1)break;
        if(b=='\n'){
            if(!dropping && rxlen && pending_capability){
                rx[rxlen]=0;bool success;
                if(dbx_result_matches(rx,boot_id,request,pending_capability,&success)){
                    bool ack=send_frame(request,5,"device.result.applied",pending_capability,"{\"feedback\":\"consumed\"}",now);
                    if(pending_action==DBX_RESTORE_SESSION && success)core.screen_requested=false;
                    clear_pending(!success||!ack);
                }
            }
            dropping=false;rxlen=0;
        }else if(!dropping){
            if(b==0||rxlen>=DBX_MAX_FRAME){dropping=true;rxlen=0;}
            else rx[rxlen++]=(char)b;
        }
    }
}
int main(void){
    dbx_init(&core);led_init();tusb_init();
    char uid[2*PICO_UNIQUE_BOARD_ID_SIZE_BYTES+1];pico_get_unique_board_id_string(uid,sizeof uid);
    snprintf(device,sizeof device,"dbx-%s",uid);
    uint64_t random=get_rand_64();snprintf(boot_id,sizeof boot_id,"b-%016llx",(unsigned long long)random);
    bool connected=false;
    for(;;){
        tud_task();
        uint32_t now=ms();
        bool online=tud_cdc_connected();
        if(!online){
            reported=false;rxlen=0;dropping=false;
            if(pending_capability)clear_pending(true);
        }
        if(!connected&&online){reported=false;last_snapshot=now-1000u;}
        connected=online;
        dbx_pos raw[5];read_inputs(raw);
        dbx_event ev=dbx_sample(&core,raw,now,online&&reported&&!pending_capability);
        /* M2 build leaves microphone/audio capture physically disabled; M4
           must verify VDD and clock gates before enabling MIC_OK. */
        gpio_put(MIC_OK,0);gpio_put(MIC_HEARTBEAT,0);
        gpio_put(BOARD_LED,core.initialized && online);
        if(core.initialized&&online&&!reported){
            char rid[40];snprintf(rid,sizeof rid,"%s-b%lu",boot_id,(unsigned long)(seq+1));
            reported=send_frame(rid,1,"device.boot","device_power","{\"firmware\":\"3.1-d14-bench\",\"board\":\"pico-rp2040\"}",now);
        }
        if(reported&&(ev.changed||now-last_snapshot>=1000u)){
            if(snapshot(now))last_snapshot=now;
        }
        if(pending_capability && now-sent_at>=(pending_action==DBX_RESTART?10000u:6000u))clear_pending(true);
        receive(now);
        if(ev.invalid||ev.busy)core.task_error=true;
        if(!core.logical_on&&pending_capability)clear_pending(true);
        if(ev.action!=DBX_NONE&&reported&&!pending_capability&&core.logical_on){
            dbx_command cmd=dbx_command_for(ev.action);
            snprintf(request,sizeof request,"%s-r%lu",boot_id,(unsigned long)(seq+1));
            if(send_frame(request,1,"device.task.submit",cmd.capability,cmd.payload,now)){
                pending_capability=cmd.capability;pending_action=ev.action;sent_at=now;
                dbx_task_state(&core,true,false);
            }else dbx_task_state(&core,false,true);
        }
        light_tick(now);
#if DBX_UAC_SYNTH
        dbx_uac_task(core.mic_ok);
        sleep_us(100);
#else
        sleep_ms(1);
#endif
    }
}

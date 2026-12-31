/* Each input line is one firmware-loop iteration. No real GPIO, USB or I/O
 * side effects: time, pin levels, bus state and bytes are supplied by Python. */
#include "virtual_sdk.h"
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
static uint32_t tick,inputs,outputs,capacity;
static unsigned connected,mounted,suspended,fifo_busy;
static unsigned char input_bytes[8192],output_bytes[8192];
static size_t rx_count,rx_pos,tx_count,n_words;
static uint32_t words[16];
absolute_time_t get_absolute_time(void){return tick;}
bool gpio_get(unsigned p){return ((inputs>>p)&1u)!=0;}
void gpio_put(unsigned p,bool v){if(v)outputs|=1u<<p;else outputs&=~(1u<<p);}
bool tud_cdc_connected(void){return connected!=0;}
bool tud_mounted(void){return mounted!=0;}
bool tud_suspended(void){return suspended!=0;}
uint32_t tud_cdc_available(void){return (uint32_t)(rx_count-rx_pos);}
uint32_t tud_cdc_read(void *buf,uint32_t n){
    if(n>tud_cdc_available())n=tud_cdc_available();
    memcpy(buf,input_bytes+rx_pos,n);rx_pos+=n;return n;
}
uint32_t tud_cdc_write_available(void){return capacity>(uint32_t)tx_count?capacity-(uint32_t)tx_count:0;}
uint32_t tud_cdc_write(const void *buf,uint32_t n){
    if(n>tud_cdc_write_available() || n>sizeof output_bytes-tx_count)abort();
    memcpy(output_bytes+tx_count,buf,n);tx_count+=n;return n;
}
unsigned pio_sm_get_tx_fifo_level(PIO p,unsigned s){(void)p;(void)s;return fifo_busy;}
void pio_sm_put(PIO p,unsigned s,uint32_t v){
    (void)p;(void)s;if(n_words>=sizeof words/sizeof *words)abort();words[n_words++]=v;
}
void pico_get_unique_board_id_string(char *buf,size_t n){snprintf(buf,n,"1122334455667788");}
uint64_t get_rand_64(void){return UINT64_C(0x76543210);}
static unsigned hex_digit(char c){
    if(c>='0'&&c<='9')return (unsigned)(c-'0');
    if(c>='a'&&c<='f')return (unsigned)(c-'a'+10);
    abort();
}
void tud_task(void){
    char line[17000],hex[16385];
    if(!fgets(line,sizeof line,stdin))exit(0);
    if(sscanf(line,"%u %u %u %u %u %u %u %16384s",
        &tick,&inputs,&connected,&mounted,&suspended,&capacity,&fifo_busy,hex)!=8)abort();
    if(capacity>sizeof output_bytes)abort();
    rx_pos=rx_count=tx_count=n_words=0;
    if(strcmp(hex,"-")!=0){
        size_t len=strlen(hex);
        if(len%2 || len/2>sizeof input_bytes)abort();
        for(size_t i=0;i<len;i+=2)input_bytes[rx_count++]=(unsigned char)(16*hex_digit(hex[i])+hex_digit(hex[i+1]));
    }
}
void sleep_ms(uint32_t ignored){
    (void)ignored;
    printf("{\"outputs\":%u,\"tx\":\"",outputs);
    for(size_t i=0;i<tx_count;i++)printf("%02x",(unsigned)output_bytes[i]);
    printf("\",\"pio\":[");
    for(size_t i=0;i<n_words;i++)printf("%s%u",i?",":"",words[i]);
    puts("]}");fflush(stdout);
}
/* Compile the actual application, not a rewritten model of its behavior. */
#define main dbx_firmware_main
#include "../../pico/main.c"
#undef main
int main(void){return dbx_firmware_main();}

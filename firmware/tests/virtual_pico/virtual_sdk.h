#ifndef VIRTUAL_SDK_H
#define VIRTUAL_SDK_H
/* Host-only HAL. The real Pico SDK build remains a separate CI check. */
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>
typedef uint64_t absolute_time_t;
typedef int PIO;
typedef int pio_sm_config;
typedef int clock_handle_t;
#define pio0 0
#define clk_sys 0
#define GPIO_OUT true
#define GPIO_IN false
#define PIO_FIFO_JOIN_TX 1
#define PICO_UNIQUE_BOARD_ID_SIZE_BYTES 8
static const int ws2812_program=0;
absolute_time_t get_absolute_time(void);
static inline uint32_t to_ms_since_boot(absolute_time_t t){return (uint32_t)t;}
void sleep_ms(uint32_t t);
bool gpio_get(unsigned pin);
void gpio_put(unsigned pin,bool value);
static inline void gpio_init(unsigned p){(void)p;}
static inline void gpio_set_dir(unsigned p,bool d){(void)p;(void)d;}
static inline void gpio_pull_down(unsigned p){(void)p;}
static inline void gpio_pull_up(unsigned p){(void)p;}
static inline unsigned pio_add_program(PIO p,const int *x){(void)p;(void)x;return 0;}
static inline unsigned pio_claim_unused_sm(PIO p,bool r){(void)p;(void)r;return 0;}
static inline void pio_gpio_init(PIO p,unsigned n){(void)p;(void)n;}
static inline void pio_sm_set_consecutive_pindirs(PIO p,unsigned s,unsigned n,unsigned c,bool b){(void)p;(void)s;(void)n;(void)c;(void)b;}
static inline pio_sm_config ws2812_program_get_default_config(unsigned o){(void)o;return 0;}
static inline void sm_config_set_sideset_pins(pio_sm_config *c,unsigned p){(void)c;(void)p;}
static inline void sm_config_set_out_shift(pio_sm_config *c,bool r,bool a,unsigned n){(void)c;(void)r;(void)a;(void)n;}
static inline void sm_config_set_fifo_join(pio_sm_config *c,int j){(void)c;(void)j;}
static inline void sm_config_set_clkdiv(pio_sm_config *c,float v){(void)c;(void)v;}
static inline uint32_t clock_get_hz(clock_handle_t h){(void)h;return 125000000;}
static inline void pio_sm_init(PIO p,unsigned s,unsigned o,const pio_sm_config *c){(void)p;(void)s;(void)o;(void)c;}
static inline void pio_sm_set_enabled(PIO p,unsigned s,bool b){(void)p;(void)s;(void)b;}
unsigned pio_sm_get_tx_fifo_level(PIO p,unsigned sm);
void pio_sm_put(PIO p,unsigned sm,uint32_t value);
static inline void tusb_init(void){}
void tud_task(void);
bool tud_cdc_connected(void);
bool tud_mounted(void);
bool tud_suspended(void);
uint32_t tud_cdc_available(void);
uint32_t tud_cdc_read(void *buf,uint32_t n);
uint32_t tud_cdc_write_available(void);
uint32_t tud_cdc_write(const void *buf,uint32_t n);
static inline void tud_cdc_write_flush(void){}
void pico_get_unique_board_id_string(char *buf,size_t n);
uint64_t get_rand_64(void);
#endif

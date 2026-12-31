#include "tusb.h"
#include <string.h>
#include "pico/unique_id.h"

#if DBX_UAC_SYNTH
#include "dbx_uac.h"
#define DBX_PID 0x4041
#define DBX_PRODUCT "Carefree Box SYNTH ONLY"
#define DBX_ITFS 4
#else
#define DBX_PID 0x4001
#define DBX_PRODUCT "Carefree Box bench"
#define DBX_ITFS 2
#define DBX_UAC_LEN 0
#endif

/* DEVELOPMENT ONLY: TinyUSB example VID/PID. Obtain authorized identifiers
 * and verify descriptors/power/suspend before distributing product hardware. */
static tusb_desc_device_t const device_desc={
    .bLength=sizeof(tusb_desc_device_t),.bDescriptorType=TUSB_DESC_DEVICE,
    .bcdUSB=0x0200,.bDeviceClass=TUSB_CLASS_MISC,.bDeviceSubClass=MISC_SUBCLASS_COMMON,
    .bDeviceProtocol=MISC_PROTOCOL_IAD,.bMaxPacketSize0=CFG_TUD_ENDPOINT0_SIZE,
    .idVendor=0xcafe,.idProduct=DBX_PID,.bcdDevice=0x0310,
    .iManufacturer=1,.iProduct=2,.iSerialNumber=3,.bNumConfigurations=1
};
uint8_t const *tud_descriptor_device_cb(void){return (uint8_t const*)&device_desc;}
#define CONFIG_TOTAL_LEN (TUD_CONFIG_DESC_LEN+TUD_CDC_DESC_LEN+DBX_UAC_LEN)
static uint8_t const config_desc[]={
    TUD_CONFIG_DESCRIPTOR(1,DBX_ITFS,0,CONFIG_TOTAL_LEN,0,500),
    TUD_CDC_DESCRIPTOR(0,4,0x81,8,0x02,0x82,64),
#if DBX_UAC_SYNTH
    DBX_UAC_DESCRIPTOR
#endif
};
_Static_assert(sizeof config_desc == CONFIG_TOTAL_LEN, "USB configuration length");
uint8_t const *tud_descriptor_configuration_cb(uint8_t index){(void)index;return config_desc;}
uint16_t const *tud_descriptor_string_cb(uint8_t index,uint16_t langid){
    (void)langid;
    static uint16_t desc[32];
    static char serial[2*PICO_UNIQUE_BOARD_ID_SIZE_BYTES+1];
    pico_get_unique_board_id_string(serial,sizeof serial);
    const char *strings[]={NULL,"Carefree Box development",DBX_PRODUCT,serial,"DBX CDC",
#if DBX_UAC_SYNTH
        "DBX synthetic audio"
#endif
    };
    unsigned n;
    if(index==0){desc[1]=0x0409;n=1;}
    else{
        if(index>=sizeof strings/sizeof strings[0])return NULL;
        const char *s=strings[index];n=(unsigned)strlen(s);if(n>31)n=31;
        for(unsigned i=0;i<n;i++)desc[i+1]=(uint16_t)(unsigned char)s[i];
    }
    desc[0]=(TUSB_DESC_STRING<<8)|(2*n+2);return desc;
}

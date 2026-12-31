#ifndef DBX_UAC_H
#define DBX_UAC_H
#include <stdbool.h>

/* UAC 1.0 fixed-rate synchronous source. CDC keeps interfaces 0/1.
   AudioControl header + microphone input + USB streaming output = 30. */
#define DBX_AC 2
#define DBX_AS 3
#define DBX_UAC_EP 0x83
#define DBX_UAC_BYTES 96
#define DBX_UAC_LEN (8+91)
#define DBX_UAC_DESCRIPTOR \
    8,11,DBX_AC,2,1,0,0,5, \
    9,4,DBX_AC,0,0,1,1,0,5, \
    9,0x24,1,0,1,30,0,1,DBX_AS, \
    12,0x24,2,1,1,2,0,1,0,0,0,0, \
    9,0x24,3,2,1,1,0,1,0, \
    9,4,DBX_AS,0,0,1,2,0,0, \
    9,4,DBX_AS,1,1,1,2,0,0, \
    7,0x24,1,2,1,1,0, \
    11,0x24,2,1,1,2,16,1,0x80,0xbb,0, \
    9,5,DBX_UAC_EP,0x0d,DBX_UAC_BYTES,0,1,0,0, \
    7,0x25,1,0,0,0,0

void dbx_uac_task(bool test_signal_allowed);
#endif

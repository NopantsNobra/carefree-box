#pragma once
#include <string.h>
#define PICO_UNIQUE_BOARD_ID_SIZE_BYTES 8
static inline void pico_get_unique_board_id_string(char *buf, size_t n) {
    if (n >= 17) memcpy(buf, "1122334455667788", 17);
}

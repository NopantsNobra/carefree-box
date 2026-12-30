#ifndef DBX_CORE_H
#define DBX_CORE_H
#include <stdbool.h>
#include <stdint.h>

#define DBX_SWITCHES 5
#define DBX_LED_COUNT 8
#define DBX_LED_LIMIT 153u
#define DBX_DEBOUNCE_MS 30u

typedef enum { DBX_UNKNOWN, DBX_UP, DBX_MID, DBX_DOWN, DBX_INVALID } dbx_pos;
typedef enum { DBX_OFF, DBX_WHITE, DBX_RED_FAST, DBX_BLUE, DBX_PURPLE,
               DBX_RED_SOLID, DBX_RED_BLINK } dbx_effect;
typedef enum { DBX_NONE, DBX_VOICE_OFF, DBX_VOICE_ON, DBX_MIC_BLOCK,
               DBX_MUTE, DBX_RESTORE_AUDIO, DBX_SCREEN_OFF, DBX_RESTORE_SESSION,
               DBX_EXTEND, DBX_INTERNAL, DBX_CLONE, DBX_RESTART } dbx_action;
typedef struct { dbx_pos stable, candidate; uint32_t since; } dbx_input;
typedef struct { uint8_t r,g,b; } dbx_rgb;
typedef struct {
    dbx_input input[DBX_SWITCHES];
    bool initialized, logical_on, restart_armed, mic_ok, mic_blocked, screen_requested;
    bool task_working, task_error, sync_required;
    dbx_pos light_target;
    bool alert_active;
    uint32_t alert_since;
    dbx_effect effect;
    uint32_t effect_since;
} dbx_core;
typedef struct {
    dbx_action action;    /* at most one host request per tick; concurrent actions are rejected */
    bool ready, changed, invalid, busy, power_changed;
} dbx_event;

dbx_pos dbx_decode(bool a_high, bool b_high);
/* SW1: dedicated active-high contacts; only one asserted is valid. */
dbx_pos dbx_decode_onehot(bool up, bool mid, bool down);
void dbx_init(dbx_core *c);
dbx_event dbx_sample(dbx_core *c, const dbx_pos raw[DBX_SWITCHES], uint32_t now,
                     bool host_ready);
void dbx_task_state(dbx_core *c, bool working, bool error);
dbx_effect dbx_choose_effect(const dbx_core *c, uint32_t now);
dbx_rgb dbx_light(dbx_core *c, uint32_t now);
dbx_rgb dbx_clamp(dbx_rgb rgb);
const char *dbx_pos_name(dbx_pos p);
#endif

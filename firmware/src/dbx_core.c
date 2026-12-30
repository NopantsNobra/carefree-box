#include "dbx_core.h"
#include <string.h>

dbx_pos dbx_decode(bool a, bool b) {
    return a ? (b ? DBX_MID : DBX_DOWN) : (b ? DBX_UP : DBX_INVALID);
}
dbx_pos dbx_decode_onehot(bool up, bool mid, bool down) {
    if ((unsigned)up+(unsigned)mid+(unsigned)down != 1u) return DBX_INVALID;
    return up ? DBX_UP : mid ? DBX_MID : DBX_DOWN;
}
void dbx_init(dbx_core *c) { memset(c, 0, sizeof(*c)); }
const char *dbx_pos_name(dbx_pos p) {
    switch(p) {
        case DBX_UP: return "up"; case DBX_MID: return "mid";
        case DBX_DOWN: return "down"; case DBX_INVALID: return "invalid";
        default: return "unknown";
    }
}
static bool update(dbx_input *s, dbx_pos raw, uint32_t now) {
    if (raw != s->candidate) { s->candidate=raw; s->since=now; }
    if (raw != s->stable && (uint32_t)(now-s->since)>=DBX_DEBOUNCE_MS) {
        s->stable=raw; return true;
    }
    return false;
}
static bool good(dbx_pos p) { return p==DBX_UP || p==DBX_MID || p==DBX_DOWN; }
static void offer(dbx_core *c, dbx_event *e, dbx_action a, bool ready) {
    if (!ready || c->task_working || e->action != DBX_NONE) {
        e->busy=true; return;  /* never queue or replay explicitly rejected actions */
    }
    e->action=a;
}
dbx_event dbx_sample(dbx_core *c, const dbx_pos r[DBX_SWITCHES], uint32_t now, bool host_ready) {
    dbx_event e={0};
    bool changed[DBX_SWITCHES];
    bool was_blocked=c->mic_blocked;
    dbx_pos old_light=c->light_target;
    bool old_power=c->logical_on;
    for (unsigned i=0;i<DBX_SWITCHES;i++) {
        changed[i]=update(&c->input[i],r[i],now);
        e.changed |= changed[i];
        e.invalid |= c->input[i].stable==DBX_INVALID;
    }
    dbx_pos p1=c->input[0].stable,p2=c->input[1].stable,p5=c->input[4].stable;
    /* Invalid or unqualified power input is fail-off; raw disable of mic is
       also immediate, although the real disconnection MUST be electrical. */
    c->logical_on=(p5==DBX_MID || p5==DBX_UP);
    c->mic_ok=c->initialized && c->logical_on && p1==DBX_MID && r[0]==DBX_MID && good(r[4]) && r[4]!=DBX_DOWN;
    c->mic_blocked=(p1!=DBX_MID || !c->mic_ok);
    c->light_target=good(p2)?p2:DBX_MID;
    if (!c->initialized) {
        for (unsigned i=0;i<DBX_SWITCHES;i++) if (c->input[i].stable==DBX_UNKNOWN) return e;
        c->initialized=true; c->sync_required=true; e.ready=true;
        c->restart_armed=good(p5) && p5!=DBX_UP;
        c->mic_ok=c->logical_on && p1==DBX_MID && r[0]==DBX_MID && good(r[4]) && r[4]!=DBX_DOWN;
        c->mic_blocked=!c->mic_ok;
        e.power_changed=c->logical_on;
        return e;  /* no host action on boot; D-02 and restart disarmed */
    }
    e.power_changed=(old_power!=c->logical_on);
    if (!c->logical_on || !good(r[4])) { c->mic_ok=false; c->mic_blocked=true; }
    if (c->logical_on && c->light_target==DBX_UP && c->mic_blocked &&
        (!was_blocked || old_light!=DBX_UP)) {
        c->alert_active=true; c->alert_since=now;
    }
    if (!c->mic_blocked || c->light_target!=DBX_UP || !c->logical_on ||
        (uint32_t)(now-c->alert_since)>=3000u) c->alert_active=false;
    /* A stable non-upper position arms; INVALID never arms, and clears any
       existing arm. Upper position consumes arm even while offline/busy. */
    if (changed[4]) {
        if (!good(p5)) c->restart_armed=false;
        else if (p5!=DBX_UP) c->restart_armed=true;
        else {
            bool armed=c->restart_armed; c->restart_armed=false;
            if (armed && old_power && c->logical_on) offer(c,&e,DBX_RESTART,host_ready);
        }
    }
    if (!c->logical_on || !old_power) return e;
    if (changed[0] && good(p1)) offer(c,&e,p1==DBX_UP?DBX_VOICE_OFF:p1==DBX_MID?DBX_VOICE_ON:DBX_MIC_BLOCK,host_ready);
    dbx_pos p3=c->input[2].stable;
    if (changed[2] && good(p3)) {
        dbx_action a=p3==DBX_UP?DBX_MUTE:p3==DBX_DOWN?DBX_SCREEN_OFF:
            c->screen_requested?DBX_RESTORE_SESSION:DBX_RESTORE_AUDIO;
        offer(c,&e,a,host_ready);
        if (e.action==DBX_SCREEN_OFF) c->screen_requested=true;
    }
    dbx_pos p4=c->input[3].stable;
    if (changed[3] && good(p4)) offer(c,&e,p4==DBX_UP?DBX_EXTEND:p4==DBX_MID?DBX_INTERNAL:DBX_CLONE,host_ready);
    return e;
}
void dbx_task_state(dbx_core *c,bool w,bool e) { c->task_working=w;c->task_error=e; }
dbx_effect dbx_choose_effect(const dbx_core *c,uint32_t now) {
    if (!c->initialized || !c->logical_on || c->light_target==DBX_MID) return DBX_OFF;
    if (c->light_target==DBX_UP)
        return c->alert_active && (uint32_t)(now-c->alert_since)<3000u ? DBX_RED_FAST : DBX_WHITE;
    /* Manual §5.4: error precedes working even if both are asserted. */
    if (c->task_error) return DBX_RED_BLINK;
    if (c->task_working) return DBX_PURPLE;
    if (c->mic_blocked) return DBX_RED_SOLID;
    return DBX_BLUE;
}
static uint8_t limit(uint8_t x) { return x>DBX_LED_LIMIT?DBX_LED_LIMIT:x; }
dbx_rgb dbx_clamp(dbx_rgb x) { return (dbx_rgb){limit(x.r),limit(x.g),limit(x.b)}; }
dbx_rgb dbx_light(dbx_core *c,uint32_t now) {
    dbx_effect effect=dbx_choose_effect(c,now);
    if (effect!=c->effect) { c->effect=effect;c->effect_since=now; }
    uint32_t elapsed=now-c->effect_since;
    dbx_rgb rgb={0};
    switch(effect) {
        case DBX_WHITE: rgb=(dbx_rgb){255,255,255};break;
        case DBX_RED_FAST: if (((now-c->alert_since)/300u)%2u==0) rgb.r=255;break;
        case DBX_RED_BLINK: if (elapsed%1000u<500u) rgb.r=255;break;
        case DBX_RED_SOLID: rgb.r=255;break;
        case DBX_PURPLE: if (elapsed%1000u<200u || (elapsed%1000u>=300u && elapsed%1000u<500u)) rgb=(dbx_rgb){160,0,255};break;
        case DBX_BLUE: {uint32_t phase=elapsed%1000u;rgb.b=(uint8_t)((phase<=500u?phase:1000u-phase)*255u/500u);break;}
        default: break;
    }
    return dbx_clamp(rgb);
}

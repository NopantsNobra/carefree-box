#include "dbx_core.h"
#include <assert.h>
#include <stdio.h>
#include <string.h>
static dbx_pos raw[5];
static void mids(void){for(unsigned i=0;i<5;i++)raw[i]=DBX_MID;}
static dbx_event stable(dbx_core *c,uint32_t t,bool online){dbx_sample(c,raw,t,online);return dbx_sample(c,raw,t+30u,online);}
static void boot(dbx_core *c){dbx_init(c);mids();assert(stable(c,0,true).ready);}
int main(void) {
    assert(dbx_decode(0,1)==DBX_UP); assert(dbx_decode(1,1)==DBX_MID);
    assert(dbx_decode(1,0)==DBX_DOWN);assert(dbx_decode(0,0)==DBX_INVALID);
    const dbx_pos decoded[8]={DBX_INVALID,DBX_DOWN,DBX_MID,DBX_INVALID,DBX_UP,DBX_INVALID,DBX_INVALID,DBX_INVALID};
    for(unsigned bits=0;bits<8;bits++)
        assert(dbx_decode_onehot((bits&4)!=0,(bits&2)!=0,(bits&1)!=0)==decoded[bits]);
    dbx_core c;
    for(unsigned bits=0;bits<8;bits++){
        boot(&c);raw[0]=decoded[bits];dbx_sample(&c,raw,50,true);
        assert(c.mic_ok==(bits==2));
        stable(&c,100,true);assert(c.mic_ok==(bits==2));
        dbx_init(&c);mids();raw[0]=decoded[bits];stable(&c,0,true);
        assert(c.mic_ok==(bits==2));
    }
    mids(); raw[4]=DBX_UP;raw[2]=DBX_DOWN;
    for (unsigned i=0;i<100;i++) {dbx_init(&c);dbx_event e=stable(&c,0,true);assert(e.ready && e.action==DBX_NONE && !c.restart_armed);}
    raw[4]=DBX_MID;assert(stable(&c,100,true).action==DBX_NONE && c.restart_armed);
    raw[4]=DBX_UP;assert(stable(&c,200,true).action==DBX_RESTART);
    assert(stable(&c,300,true).action==DBX_NONE);
    raw[4]=DBX_INVALID;stable(&c,400,true);raw[4]=DBX_UP;assert(stable(&c,500,true).action==DBX_NONE);
    boot(&c);raw[2]=DBX_UP;dbx_sample(&c,raw,50,true);raw[2]=DBX_MID;dbx_sample(&c,raw,60,true);
    assert(dbx_sample(&c,raw,100,true).action==DBX_NONE && c.input[2].stable==DBX_MID);
    for (unsigned sw=0;sw<5;sw++)for(dbx_pos p=DBX_UP;p<=DBX_INVALID;p++){
        boot(&c);raw[sw]=p;stable(&c,100,true);assert(c.input[sw].stable==p);
    }
    boot(&c); raw[4]=DBX_UP;assert(stable(&c,100,false).action==DBX_NONE);assert(stable(&c,200,true).action==DBX_NONE);
    raw[4]=DBX_DOWN;assert(stable(&c,300,true).action==DBX_NONE&&!c.logical_on&&!c.mic_ok);
    raw[2]=DBX_UP;assert(stable(&c,400,true).action==DBX_NONE);raw[4]=DBX_MID;assert(stable(&c,500,true).action==DBX_NONE&&c.logical_on);
    boot(&c);raw[2]=DBX_DOWN;assert(stable(&c,50,true).action==DBX_SCREEN_OFF);raw[2]=DBX_MID;assert(stable(&c,100,true).action==DBX_RESTORE_SESSION);
    boot(&c);raw[1]=DBX_DOWN;stable(&c,50,true);assert(dbx_choose_effect(&c,80)==DBX_BLUE);
    raw[0]=DBX_DOWN;stable(&c,100,true);assert(dbx_choose_effect(&c,130)==DBX_RED_SOLID&&!c.mic_ok);
    dbx_task_state(&c,true,true);assert(dbx_choose_effect(&c,131)==DBX_RED_BLINK);
    dbx_rgb color=dbx_light(&c,131);assert(color.r==153);assert(dbx_light(&c,631).r==0);assert(dbx_light(&c,1131).r==153);
    dbx_task_state(&c,true,false);assert(dbx_choose_effect(&c,1132)==DBX_PURPLE);
    raw[1]=DBX_UP;stable(&c,1300,true);assert(dbx_choose_effect(&c,1330)==DBX_RED_FAST);assert(dbx_choose_effect(&c,4330)==DBX_WHITE);
    raw[4]=DBX_DOWN;stable(&c,4400,true);assert(dbx_choose_effect(&c,4430)==DBX_OFF);
    color=dbx_clamp((dbx_rgb){255,200,154});assert(color.r==153&&color.g==153&&color.b==153);
    /* Wrap-around of uint32 monotonic clock. */
    boot(&c);raw[3]=DBX_UP;dbx_sample(&c,raw,UINT32_MAX-10,true);assert(dbx_sample(&c,raw,19,true).action==DBX_EXTEND);
    puts("dbx_core: all assertions passed (portable software simulation)");return 0;
}

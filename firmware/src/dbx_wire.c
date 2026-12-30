#include "dbx_wire.h"
#include <stdio.h>
#include <string.h>
#include <ctype.h>

dbx_command dbx_command_for(dbx_action a) {
    switch (a) {
    case DBX_VOICE_OFF:return (dbx_command){"voice_control","{\"action\":\"set_voice_enabled\",\"enabled\":false}"};
    case DBX_VOICE_ON:return (dbx_command){"voice_control","{\"action\":\"set_voice_enabled\",\"enabled\":true}"};
    case DBX_MIC_BLOCK:return (dbx_command){"microphone_mute","{\"action\":\"set_microphone_enabled\",\"enabled\":false,\"mode\":\"hardware\"}"};
    case DBX_MUTE:return (dbx_command){"windows_audio","{\"action\":\"set_mute\",\"muted\":true,\"save_previous\":true}"};
    case DBX_RESTORE_AUDIO:return (dbx_command){"windows_audio","{\"action\":\"restore_audio\"}"};
    case DBX_SCREEN_OFF:return (dbx_command){"windows_display","{\"action\":\"set_display_power\",\"power\":\"off\",\"mute\":true,\"save_previous\":true}"};
    case DBX_RESTORE_SESSION:return (dbx_command){"windows_display","{\"action\":\"restore_session\",\"power\":\"on\",\"restore_audio\":true}"};
    case DBX_EXTEND:return (dbx_command){"windows_projection","{\"action\":\"set_projection\",\"mode\":\"extend\"}"};
    case DBX_INTERNAL:return (dbx_command){"windows_projection","{\"action\":\"set_projection\",\"mode\":\"internal\"}"};
    case DBX_CLONE:return (dbx_command){"windows_projection","{\"action\":\"set_projection\",\"mode\":\"clone\"}"};
    case DBX_RESTART:return (dbx_command){"windows_restart","{\"action\":\"request_restart\",\"mode\":\"confirmed_countdown\"}"};
    default:return (dbx_command){NULL,NULL};
    }
}
static bool safe_id(const char *id) {
    if(!id || !*id || strlen(id)>64) return false;
    for (;*id;id++) if (!(isalnum((unsigned char)*id) || *id=='-' || *id=='_' || *id=='.')) return false;
    return true;
}
int dbx_encode(char *out,size_t size,const char *device,const char *boot,const char *event,
               const char *request,unsigned revision,const char *kind,const char *capability,
               const char *payload,uint32_t uptime) {
    if(!safe_id(device)||!safe_id(boot)||!safe_id(event)||!safe_id(request)||!safe_id(kind)||!safe_id(capability)||!payload) return -1;
    int n=snprintf(out,size,"{\"protocol_version\":\"1.0\",\"project_id\":\"desk-box-pro-v30\",\"device_id\":\"%s\","
        "\"boot_id\":\"%s\",\"event_id\":\"%s\",\"request_id\":\"%s\",\"revision\":%u,\"kind\":\"%s\","
        "\"capability\":\"%s\",\"payload\":%s,\"result_source\":\"unknown\",\"sent_at\":null,\"uptime_ms\":%lu}\n",
        device,boot,event,request,revision,kind,capability,payload,(unsigned long)uptime);
    return n>0 && (size_t)n<size && n<=DBX_MAX_FRAME+1?n:-1;
}
/* Bounded JSON reader: only result feedback is consumed, never arbitrary commands.
   Exact top-level keys are matched, nested values are syntactically skipped.
   Duplicates of required keys, malformed/trailing data and deep nesting reject. */
typedef struct {const char *start,*end;} span;
static void ws(const char **p){while(**p && isspace((unsigned char)**p))++*p;}
static bool string(const char **p,span *s){
    if(**p!='"')return false;
    s->start=++*p;
    while(**p && **p!='"'){
        unsigned char c=(unsigned char)*(*p)++;
        if(c<32)return false;
        if(c=='\\'){
            char e=*(*p)++;if(!e)return false;
            if(e=='u'){for(int i=0;i<4;i++){if(!isxdigit((unsigned char)**p))return false;++*p;}}
            else if(!strchr("\"\\/bfnrt",e))return false;
        }
    }
    if(**p!='"')return false;
    s->end=(*p)++;return true;
}
static bool eq(span s,const char *v){return s.start && strlen(v)==(size_t)(s.end-s.start)&&memcmp(s.start,v,(size_t)(s.end-s.start))==0;}
static bool value(const char **p,unsigned d);
static bool composite(const char **p,unsigned d,char close){
    char open=*(*p)++;ws(p);if(**p==close){++*p;return true;}
    if(d>12)return false;
    for(;;){
        span ignored;
        if(open=='{'){if(!string(p,&ignored))return false;ws(p);if(**p!=':')return false;++*p;}
        if(!value(p,d+1))return false;
        ws(p);if(**p==close){++*p;return true;}
        if(**p!=',')return false;
        ++*p;ws(p);
    }
}
static bool value(const char **p,unsigned d){
    ws(p);span ignored;
    if(**p=='"')return string(p,&ignored);
    if(**p=='{')return composite(p,d,'}');
    if(**p=='[')return composite(p,d,']');
    if(strncmp(*p,"true",4)==0){*p+=4;return true;}
    if(strncmp(*p,"false",5)==0){*p+=5;return true;}
    if(strncmp(*p,"null",4)==0){*p+=4;return true;}
    if(**p=='-')++*p;
    if(**p=='0')++*p;
    else {if(**p<'1'||**p>'9')return false;while(isdigit((unsigned char)**p))++*p;}
    if(**p=='.'){++*p;if(!isdigit((unsigned char)**p))return false;while(isdigit((unsigned char)**p))++*p;}
    if(**p=='e'||**p=='E'){++*p;if(**p=='+'||**p=='-')++*p;if(!isdigit((unsigned char)**p))return false;while(isdigit((unsigned char)**p))++*p;}
    return true;
}
/* Extract top-level object fields; strings are retained without quote, other
   values retain exact bytes. Reject duplicate required fields. */
static bool fields(const char **p,const char *const *keys,span *out,bool *quoted,size_t count){
    ws(p);if(**p!='{')return false;++*p;ws(p);
    if(**p=='}'){++*p;return true;}
    for(;;){
        span key,v={0};if(!string(p,&key))return false;ws(p);if(**p!=':')return false;++*p;ws(p);
        bool q=**p=='"';if(q){if(!string(p,&v))return false;}
        else {v.start=*p;if(!value(p,0))return false;v.end=*p;}
        for(size_t i=0;i<count;i++)if(eq(key,keys[i])){if(out[i].start)return false;out[i]=v;quoted[i]=q;}
        ws(p);if(**p=='}'){++*p;return true;}if(**p!=',')return false;++*p;ws(p);
    }
}
bool dbx_result_matches(const char *line,const char *boot,const char *request,const char *capability,bool *success){
    const char *keys[]={"protocol_version","project_id","device_id","boot_id","request_id","kind","capability","revision","payload","event_id","result_source","sent_at"};
    span out[12]={0};bool q[12]={0};
    if(!line||strlen(line)>DBX_MAX_FRAME||!success)return false;
    const char *p=line;if(!fields(&p,keys,out,q,12))return false;ws(&p);if(*p)return false;
    for(size_t i=0;i<12;i++)if(!out[i].start)return false;
    for(size_t i=0;i<7;i++)if(!q[i])return false;
    if(!eq(out[0],"1.0")||!eq(out[1],"desk-box-pro-v30")||!eq(out[2],"host-agent")||!eq(out[3],boot)
       ||!eq(out[4],request)||!eq(out[5],"host.result.deliver")||!eq(out[6],capability)||q[7]||!eq(out[7],"4")||q[8]
       ||!q[9]||out[9].start==out[9].end||!q[10]||
       !(eq(out[10],"unknown")||eq(out[10],"host_observed")||eq(out[10],"software_simulation"))||
       (!q[11]&&!eq(out[11],"null")))return false;
    const char *pk[]={"status"};span po[1]={0};bool pq[1]={0};p=out[8].start;
    if(!fields(&p,pk,po,pq,1)||p!=out[8].end||!pq[0])return false;
    if(!eq(po[0],"success")&&!eq(po[0],"partial")&&!eq(po[0],"failure")&&!eq(po[0],"unsupported_capability"))return false;
    *success=eq(po[0],"success");return true;
}

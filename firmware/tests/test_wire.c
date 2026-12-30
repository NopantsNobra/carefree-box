#include "dbx_wire.h"
#include <assert.h>
#include <stdio.h>
#include <string.h>
int main(int argc,char **argv) {
    char msg[2049];bool success=false;
    for(dbx_action a=DBX_VOICE_OFF;a<=DBX_RESTART;a++){
        dbx_command c=dbx_command_for(a);
        assert(c.capability && c.payload);
        assert(dbx_encode(msg,sizeof msg,"deskbox-01","boot-1","evt-1","req-1",1,"device.task.submit",c.capability,c.payload,123)>0);
        assert(strstr(msg,"\"revision\":1"));
        if(argc==2 && strcmp(argv[1],"--emit")==0) fputs(msg,stdout);
    }
    assert(dbx_encode(msg,sizeof msg,"bad\"id","b","e","r",1,"device.task.submit","windows_audio","{}",0)<0);
    const char *good="{\"protocol_version\":\"1.0\",\"project_id\":\"desk-box-pro-v30\",\"device_id\":\"host-agent\",\"boot_id\":\"b\",\"request_id\":\"r\",\"kind\":\"host.result.deliver\",\"capability\":\"windows_audio\",\"revision\":4,\"payload\":{\"status\":\"success\",\"observed\":{\"muted\":true}},\"event_id\":\"evt\",\"result_source\":\"host_observed\",\"sent_at\":null}";
    assert(dbx_result_matches(good,"b","r","windows_audio",&success)&&success);
    assert(!dbx_result_matches(good,"old","r","windows_audio",&success));
    assert(!dbx_result_matches(good,"b","other","windows_audio",&success));
    strcpy(msg,good);strcat(msg,"garbage");assert(!dbx_result_matches(msg,"b","r","windows_audio",&success));
    strcpy(msg,good);strstr(msg,"\"revision\":4")[11]='3';assert(!dbx_result_matches(msg,"b","r","windows_audio",&success));
    strcpy(msg,good);msg[strlen(msg)-1]=0;strcat(msg,",\"revision\":4}");assert(!dbx_result_matches(msg,"b","r","windows_audio",&success));
    strcpy(msg,good);strstr(msg,"\"status\":\"success\"")[10]='x';assert(!dbx_result_matches(msg,"b","r","windows_audio",&success));
    if(argc!=2) puts("dbx_wire: assertions passed");
    return 0;
}

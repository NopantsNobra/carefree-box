#ifndef DBX_WIRE_H
#define DBX_WIRE_H
#include "dbx_core.h"
#include <stddef.h>
#define DBX_MAX_FRAME 2048
typedef struct {const char *capability,*payload;} dbx_command;
dbx_command dbx_command_for(dbx_action action);
bool dbx_result_matches(const char *line,const char *boot,const char *request,
                        const char *capability,bool *success);
int dbx_encode(char *out,size_t size,const char *device,const char *boot,const char *event,
               const char *request,unsigned revision,const char *kind,const char *capability,
               const char *payload,uint32_t uptime);
#endif

#include <assert.h>
#include <stdint.h>
#include <string.h>
#include "../3ds/source/ir_session_policy.h"
typedef struct {unsigned ring,queued,discarded,calls;int failure;char trace[64];} Mock;
static void trace(Mock *m,char c){m->trace[m->calls++]=c;}
static int32_t stop(void *p){Mock *m=p;trace(m,'S');m->queued+=m->ring;m->ring=0;return m->failure?-1:0;}
static void discard(void *p){Mock *m=p;trace(m,'D');m->discarded+=m->queued;m->queued=0;}
int main(void){
 Mock m={.ring=15};FmIRSession state={0};FmIRSessionOps ops={&m,stop,discard};
 assert(fm_ir_session_boundary(&state,&ops,1)==0);
 assert(!strcmp(m.trace,"SD"));assert(m.discarded==15);assert(!m.queued && !m.ring);
 /* Duplicate notifications must preserve partially received current data. */
 m.ring=7;m.queued=3;unsigned calls=m.calls;
 assert(fm_ir_session_boundary(&state,&ops,1)==0);assert(m.calls==calls);
 assert(m.ring==7 && m.queued==3);
 assert(fm_ir_session_boundary(&state,&ops,0)==0);
 assert(!strcmp(m.trace,"SDSD"));assert(m.discarded==25);assert(!m.queued && !m.ring);
 assert(fm_ir_session_boundary(&state,&ops,1)==0);assert(m.discarded==25);
 assert(fm_ir_session_boundary(&state,&ops,0)==0);
 memset(&m,0,sizeof m);state=(FmIRSession){0};m.ring=15;m.failure=1;
 assert(fm_ir_session_boundary(&state,&ops,1)<0);assert(m.discarded==15);
 m.failure=0;assert(fm_ir_session_boundary(&state,&ops,0)==0);
 assert(fm_ir_session_boundary(&state,&ops,1)==0);
 return 0;
}

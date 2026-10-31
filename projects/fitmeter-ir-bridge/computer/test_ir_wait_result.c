#include <assert.h>
#include <stdint.h>
#include "../3ds/source/ir_wait_result.h"
int main(void){
 /* Upper IPC bytes remain stale after the service's STRB reply. */
 assert(fm_ir_status_byte(0x00000100)==0);
 assert(fm_ir_status_byte(0xffffff02)==2);
 assert(fm_ir_service_busy(0xc8a10ff0));
 assert(!fm_ir_service_busy(0xe0210cca));
 assert(!fm_ir_service_busy(0));
 int32_t timeout=(int32_t)FM_WAIT_TIMEOUT;
 assert(timeout>=0); /* The previous R_SUCCEEDED test called this completion. */
 assert(!fm_wait_signaled(timeout));assert(fm_wait_timed_out(timeout));
 assert(fm_wait_signaled(0));assert(!fm_wait_timed_out(0));
 assert(!fm_wait_signaled((int32_t)UINT32_C(0xd8e007f7)));
 assert(!fm_wait_signaled(1));
 unsigned false_old=0,completed=0;
 for(unsigned i=0;i<6554;i++){false_old+=timeout>=0;completed+=fm_wait_signaled(timeout);}
 assert(false_old==6554);assert(completed==0);
 completed+=fm_wait_signaled(0);assert(completed==1);
 /* The same zero-only rule guards both RX polling and TX completion. */
 assert(!fm_wait_signaled(timeout));
 return 0;
}

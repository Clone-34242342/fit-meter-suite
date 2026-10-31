#ifndef FITMETER_IR_SESSION_POLICY_H
#define FITMETER_IR_SESSION_POLICY_H
#include <stdint.h>
/* Boundaries only: never discard bytes between packets of the same session.
 * Retain the IR service's default transceiver wake/sleep behavior. */
typedef struct {
 void *context;
 int32_t (*stop)(void *);
 void (*discard)(void *);
} FmIRSessionOps;
typedef struct {int active;int32_t result;} FmIRSession;
static inline int32_t fm_ir_session_boundary(FmIRSession *state,const FmIRSessionOps *ops,int enabled){
 enabled=!!enabled;
 if(state->active==enabled)return state->result;
 int32_t result=ops->stop(ops->context);
 ops->discard(ops->context);
 state->active=enabled;state->result=result;return result;
}
#endif

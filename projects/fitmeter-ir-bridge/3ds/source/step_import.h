/* One-shot import policy; callers serialize with the runtime lock. */
#ifndef FM_STEP_IMPORT_H
#define FM_STEP_IMPORT_H
 typedef struct { unsigned requested,hours; } FmStepImport;
static inline void fm_import_clear(FmStepImport *s){s->requested=s->hours=0;}
static inline int fm_import_request(FmStepImport *s,int active,int game,int ir){
 if(!active || game || ir)return 0;
 s->requested=1;return 1;
}
static inline int fm_import_take(FmStepImport *s,int game){
 if(game){fm_import_clear(s);return 0;}unsigned pending=s->requested;s->requested=0;return pending!=0;
}
static inline int fm_import_take_hours(FmStepImport *s,int game){
 if(game){fm_import_clear(s);return 0;}unsigned pending=s->hours;s->hours=0;return pending!=0;
}
#endif

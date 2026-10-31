#ifndef SM64_FITMETER_H
#define SM64_FITMETER_H
#include <stdint.h>
#include "types.h"
struct MarioState;
struct GraphNode;
struct Camera;
struct GraphNodeCamera;
#ifdef __cplusplus
extern "C" {
#endif
struct DjuiBase;
void fm_settings_create(struct DjuiBase *caller);
void fm_game_tick(void);
void fm_filter_pad(OSContPad *pad);
int fm_mouse_press(int x,int y,int width,int height);
int fm_meter_active(void);
float fm_camera_fov(float normal);
void fm_camera_graph(struct GraphNodeCamera *node);
void fm_mix_audio(int16_t *out,const int16_t *input,size_t stereo_frames);
void fm_camera_input(struct Camera *camera);
void fm_camera_apply(struct Camera *camera);
int fm_presentation_active(void);
void fm_pose_joint(unsigned part,Vec3s rotation);
void fm_footstep(struct MarioState *m);
void fm_render_hud(void);
int fm_is_lcd_texture(const uint8_t *address);
Gfx *geo_fitmeter(s32 context, struct GraphNode *node, Mat4 *matrix);
#ifdef __cplusplus
}
#endif
#endif

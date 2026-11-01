/* Native game adapter. Original firmware runs in the companion local process. */
#include "fitmeter.h"
#include "meter_controls.h"
#include "meter_audio.h"
#include "pc/configfile.h"
#include "game/camera.h"
#include "engine/math_util.h"
#include "pc/controller/controller_mouse.h"
#include "pc/djui/djui.h"
#include "pc/djui/djui_panel_menu.h"
#include "pc/djui/djui_panel.h"
#include "pc/djui/djui_selectionbox.h"
#include "pc/djui/djui_text.h"
#include "gfx_dimensions.h"
#include <math.h>

#include "sm64.h"
#include "game/area.h"
#include "game/mario.h"
#include "game/memory.h"
#include "game/hud.h"
#include "game/print.h"
#include "game/game_init.h"
#include "game/level_update.h"
#include "game/rendering_graph_node.h"
#include "engine/graph_node.h"
#include "pc/gfx/gfx_screen_config.h"
#include <SDL2/SDL.h>
#include <sys/socket.h>
#include <netinet/in.h>
#include <unistd.h>
#include <fcntl.h>
#include <math.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
static SDL_SpinLock fm_audio_lock;
static int16_t fm_audio_ring[32768];static unsigned fm_audio_read,fm_audio_write,fm_audio_count,fm_audio_sequence;
static float fm_audio_left,fm_audio_right;
static u8 fm_lcd_tex[3][32*64*2];
static FmMeterControls fm_controls;
static int fm_camera_active,fm_camera_valid;static s16 fm_camera_roll;
static unsigned fm_camera_frame;
static Vec3f fm_camera_point,fm_camera_normal,fm_camera_forward,fm_camera_up,fm_camera_mario;
static unsigned fm_steps,fm_frame,fm_last_step_frame=~0u,fm_generation;
static int fm_socket=-1,fm_initialized,fm_ignore_mouse;
static struct sockaddr_in fm_address;
static char fm_lcd_path[1024],fm_appearance_path[1024];
static unsigned fm_appearance;
static unsigned fm_sleep_mode=1,fm_update_timing,fm_temperature_unit,fm_height_unit;
static char fm_options_path[1024];
/* SM64 overrides atan2f with its game-axis convention; use the C library here. */
static float fm_atan2(float y,float x){return (float)atan2((double)y,(double)x);}
static u32 fm_u32(const u8 *p){return p[0]|((u32)p[1]<<8)|((u32)p[2]<<16)|((u32)p[3]<<24);}
static void fm_init(void){
    if(fm_initialized)return;
    fm_initialized=1;
    const char *dir=getenv("FM_STATE_DIR"),*home=getenv("HOME");
    if(dir)snprintf(fm_lcd_path,sizeof fm_lcd_path,"%s/lcd.bin",dir);
    else snprintf(fm_lcd_path,sizeof fm_lcd_path,"%s/.local/share/sm64-fitmeter/lcd.bin",home?home:".");
    const char *slash=strrchr(fm_lcd_path,'/');
    if(slash){snprintf(fm_appearance_path,sizeof fm_appearance_path,"%.*s/appearance.txt",(int)(slash-fm_lcd_path),fm_lcd_path);FILE *appearance=fopen(fm_appearance_path,"r");unsigned value=0;if(appearance){if(fscanf(appearance,"%u",&value)==1 && value<2)fm_appearance=value;fclose(appearance);}}
    if(slash){snprintf(fm_options_path,sizeof fm_options_path,"%.*s/meter-options.txt",(int)(slash-fm_lcd_path),fm_lcd_path);FILE *options=fopen(fm_options_path,"r");unsigned sleep=1,timing=0,temp=0,height=0;if(options){int fields=fscanf(options,"%u %u %u %u",&sleep,&timing,&temp,&height);if(fields>=2 && sleep<2 && timing<2){fm_sleep_mode=sleep;fm_update_timing=timing;if(fields==4 && temp<2 && height<2){fm_temperature_unit=temp;fm_height_unit=height;}}fclose(options);}}
    fm_socket=socket(AF_INET,SOCK_DGRAM|SOCK_NONBLOCK,0);
    fm_address.sin_family=AF_INET;fm_address.sin_addr.s_addr=htonl(INADDR_LOOPBACK);
    const char *port=getenv("FM_PORT");fm_address.sin_port=htons(port?atoi(port):33338);
    static const u8 background[3]={178,190,156};
    for(int t=0;t<3;t++)for(int i=0;i<32*64;i++){
        unsigned q=((background[0]>>3)<<11)|((background[1]>>3)<<6)|((background[2]>>3)<<1)|1;
        fm_lcd_tex[t][i*2]=q>>8;fm_lcd_tex[t][i*2+1]=q;
    }
}
static void fm_appearance_changed(struct DjuiBase *caller){
    (void)caller;if(fm_appearance>1)fm_appearance=0;
    FILE *file=fopen(fm_appearance_path,"w");if(file){fprintf(file,"%u\n",fm_appearance);fclose(file);}
    fprintf(stderr,"FitMeter appearance: %s\n",fm_appearance?"black":"white");
}
static void fm_options_changed(struct DjuiBase *caller){
    (void)caller;char temp[1060];snprintf(temp,sizeof temp,"%s.tmp",fm_options_path);
    FILE *file=fopen(temp,"w");if(file){fprintf(file,"%u %u %u %u\n",fm_sleep_mode,fm_update_timing,fm_temperature_unit,fm_height_unit);if(fclose(file)==0)rename(temp,fm_options_path);}
    fprintf(stderr,"FitMeter options: sleep=%s timing=%s\n",fm_sleep_mode?"on":"off",fm_update_timing?"fast":"accurate");
}
static struct DjuiText *fm_transfer_text;
static unsigned fm_transfer_id,fm_transfer_pending,fm_transfer_started;
static char fm_transfer_message[768]="Manual transfer only. Open Fit Meter Bridge on your 3DS. The destination save is replaced; a backup is kept.";
static void fm_transfer_status(const char *message){
    snprintf(fm_transfer_message,sizeof fm_transfer_message,"%s",message);
    if(fm_transfer_text)djui_text_set_text(fm_transfer_text,fm_transfer_message);
}
static void fm_transfer_request(const char *action){
    if(fm_transfer_pending)return;
    fm_init();fm_transfer_id++;if(!fm_transfer_id)fm_transfer_id++;
    char packet[64];int n=snprintf(packet,sizeof packet,"FMT1 %u %s",fm_transfer_id,action);
    if(fm_socket<0 || sendto(fm_socket,packet,n,MSG_DONTWAIT,(struct sockaddr*)&fm_address,sizeof fm_address)!=n){fm_transfer_status("Could not contact the local Fit Meter companion.");return;}
    fm_transfer_pending=1;fm_transfer_started=SDL_GetTicks();
    fm_transfer_status("Transferring save. Keep Fit Meter Bridge open on the 3DS...");
}
static void fm_transfer_send(struct DjuiBase *caller){(void)caller;fm_transfer_request("send");}
static void fm_transfer_receive(struct DjuiBase *caller){(void)caller;fm_transfer_request("receive");}
static void fm_transfer_destroy(struct DjuiBase *caller){(void)caller;fm_transfer_text=NULL;}
static void fm_transfer_menu(struct DjuiBase *caller){
    struct DjuiThreePanel *panel=djui_panel_menu_create("3DS save transfer",false);
    struct DjuiBase *body=djui_three_panel_get_body(panel);
    fm_transfer_text=djui_text_create(body,fm_transfer_message);
    djui_base_set_size_type(&fm_transfer_text->base,DJUI_SVT_RELATIVE,DJUI_SVT_ABSOLUTE);
    djui_base_set_size(&fm_transfer_text->base,1.0f,240);
    djui_button_create(body,"Send PC meter save to 3DS",DJUI_BUTTON_STYLE_NORMAL,fm_transfer_send);
    djui_button_create(body,"Receive 3DS meter save on PC",DJUI_BUTTON_STYLE_NORMAL,fm_transfer_receive);
    djui_button_create(body,DLANG(MENU,BACK),DJUI_BUTTON_STYLE_BACK,djui_panel_menu_back);
    struct DjuiPanel *p=djui_panel_add(caller,panel,NULL);
    if(p)p->on_panel_destroy=fm_transfer_destroy;
}
void fm_settings_create(struct DjuiBase *caller){
    fm_init();struct DjuiThreePanel *panel=djui_panel_menu_create("Fit Meter",false);
    struct DjuiBase *body=djui_three_panel_get_body(panel);
    static char *choices[]={"White","Black"};
    djui_selectionbox_create(body,"Casing color",choices,2,&fm_appearance,fm_appearance_changed);
    static char *sleep_choices[]={"Off","On"};
    static char *timing_choices[]={"Accurate","Fast"};
    djui_selectionbox_create(body,"Sleep mode",sleep_choices,2,&fm_sleep_mode,fm_options_changed);
    djui_selectionbox_create(body,"Update timing",timing_choices,2,&fm_update_timing,fm_options_changed);
    static char *temperature_choices[]={"Celsius","Fahrenheit"};
    static char *height_choices[]={"Metres","Feet"};
    djui_selectionbox_create(body,"Temperature units",temperature_choices,2,&fm_temperature_unit,fm_options_changed);
    djui_selectionbox_create(body,"Height units",height_choices,2,&fm_height_unit,fm_options_changed);
    djui_button_create(body,"3DS save transfer",DJUI_BUTTON_STYLE_NORMAL,fm_transfer_menu);
    djui_button_create(body,DLANG(MENU,BACK),DJUI_BUTTON_STYLE_BACK,djui_panel_menu_back);
    djui_panel_add(caller,panel,NULL);
}
int fm_presentation_active(void){return fm_camera_active && gCamera && !gCamera->cutscene && gMarioStates[0].marioObj && gCurGraphNodeObject==&gMarioStates[0].marioObj->header.gfx && !gCurGraphNodeHeldObject;}
void fm_camera_graph(struct GraphNodeCamera *node){
    static struct GraphNodeCamera *saved;static s16 previous;static int overridden;
    if(fm_camera_active && gCamera && !gCamera->cutscene){
        if(!overridden || saved!=node){previous=node->roll;saved=node;overridden=1;}
        node->roll=fm_camera_roll;node->rollScreen=0;
    }else if(overridden){if(saved==node)node->roll=previous;overridden=0;}
}
float fm_camera_fov(float normal){return fm_camera_active && gCamera && !gCamera->cutscene?9.f:normal;}
void fm_mix_audio(int16_t *out,const int16_t *input,size_t frames){
    SDL_AtomicLock(&fm_audio_lock);float left=fm_audio_left,right=fm_audio_right;
    for(size_t i=0;i<frames;i++){
        int sample=0;if(fm_audio_count){sample=fm_audio_ring[fm_audio_read];fm_audio_read=(fm_audio_read+1)%32768;fm_audio_count--;}
        out[i*2]=fm_meter_mix_sample(input[i*2],sample*left);out[i*2+1]=fm_meter_mix_sample(input[i*2+1],sample*right);
    }
    SDL_AtomicUnlock(&fm_audio_lock);
}
int fm_meter_active(void){return fm_controls.active;}
int fm_mouse_press(int x,int y,int width,int height){
    if(gDjuiInMainMenu || !gMarioStates[0].marioObj)return 0;
    if(!fm_meter_hit(x,y,width,height,GFX_DIMENSIONS_ASPECT_RATIO))return 0;
    fm_controls.pending_toggle=1;fm_ignore_mouse=1;return 1;
}
void fm_filter_pad(OSContPad *pad){
    if(!pad)return;
    const u8 *keys=SDL_GetKeyboardState(NULL);
    unsigned keyboard=(keys[SDL_SCANCODE_LEFT]||keys[SDL_SCANCODE_F6]?1:0)|(keys[SDL_SCANCODE_DOWN]||keys[SDL_SCANCODE_F7]?2:0)|(keys[SDL_SCANCODE_RIGHT]||keys[SDL_SCANCODE_F8]?4:0);
    unsigned old=fm_controls.active;
    int consume=fm_meter_control_step(&fm_controls,pad->button,L_TRIG,L_JPAD,D_JPAD,R_JPAD,keyboard,SDL_GetKeyboardFocus()!=NULL && !gDjuiInMainMenu && gMarioStates[0].marioObj!=NULL);
    if(old!=fm_controls.active)fprintf(stderr,"FitMeter controls: %s\n",fm_controls.active?"meter":"Mario");
    if(!(SDL_GetMouseState(NULL,NULL)&SDL_BUTTON(SDL_BUTTON_LEFT)))fm_ignore_mouse=0;
    if(consume || fm_ignore_mouse){pad->button&=R_TRIG;pad->stick_x=pad->stick_y=pad->ext_stick_x=pad->ext_stick_y=0;}
    if(fm_controls.active){controller_mouse_leave_relative();SDL_ShowCursor(SDL_ENABLE);}
}
void fm_camera_input(struct Camera *c){
    if(!c || c->cutscene || sCurrPlayMode==PLAY_MODE_PAUSED || gDjuiInMainMenu)return;
    if(!(gPlayer1Controller->buttonPressed&R_TRIG))return;
    if(fm_camera_active){fm_camera_active=0;set_cam_angle(CAM_ANGLE_LAKITU);gCameraMovementFlags|=CAM_MOVE_INIT_CAMERA;}
    else if(set_cam_angle(0)==CAM_ANGLE_MARIO || c->mode==CAMERA_MODE_NEWCAM || cam_select_alt_mode(0)==CAM_SELECTION_FIXED){fm_camera_active=1;}
    else return; /* First R still selects the existing Mario camera. */
    gPlayer1Controller->buttonPressed&=~R_TRIG; /* Keep held state so one press cycles only once. */
    fprintf(stderr,"FitMeter camera: %s\n",fm_camera_active?"hip close-up":"normal");
}
void fm_camera_apply(struct Camera *c){
    if(!fm_camera_active || !fm_camera_valid || !c || c->cutscene || !gMarioStates[0].marioObj || gGlobalTimer-fm_camera_frame>8)return;
    struct MarioState *m=&gMarioStates[0];
    for(int i=0;i<3;i++){
        float target=fm_camera_point[i]+m->pos[i]-fm_camera_mario[i];
        float position=target+fm_camera_normal[i]*180;
        if(i==1 && m->floor && m->floorHeight > -10000)position=fmaxf(position,m->floorHeight+15);
        c->focus[i]=gLakituState.focus[i]=gLakituState.curFocus[i]=gLakituState.goalFocus[i]=target;
        c->pos[i]=gLakituState.pos[i]=gLakituState.curPos[i]=gLakituState.goalPos[i]=position;
    }
    c->yaw=c->nextYaw=calculate_yaw(c->focus,c->pos);gLakituState.yaw=c->yaw;
    Mat4 look;mtxf_lookat(look,c->pos,c->focus,0);float upx=0,upy=0;
    for(int i=0;i<3;i++){upx+=fm_camera_up[i]*look[i][0];upy+=fm_camera_up[i]*look[i][1];}
    fm_camera_roll=(s16)lroundf(fm_atan2(upx,upy)*32768.f/3.141592654f);

}
void fm_footstep(struct MarioState *m){
    if(m!=&gMarioStates[0] || sCurrPlayMode!=PLAY_MODE_NORMAL || fm_last_step_frame==gGlobalTimer)return;
    /* Only animation footfalls while grounded; never remote players/cutscenes. */
    if((m->action & (ACT_FLAG_AIR|ACT_FLAG_SWIMMING)) || fabsf(m->forwardVel)<.1f)return;
    fm_last_step_frame=gGlobalTimer;fm_steps++;
}
void fm_game_tick(void){
    fm_init();fm_frame++;
    if(fm_transfer_pending && SDL_GetTicks()-fm_transfer_started>90000){
        fm_transfer_pending=0;fm_transfer_status("No transfer result received. Check the companion log before retrying.");
    }
    if(SDL_GetKeyboardFocus() && !SDL_GetRelativeMouseMode())SDL_ShowCursor(SDL_ENABLE);
    struct MarioState *m=&gMarioStates[0];
    if(fm_socket>=0 && m->marioObj && gCurrLevelNum>0){
        unsigned buttons=fm_controls.buttons;
        int burning=m->action==ACT_BURNING_GROUND || m->action==ACT_BURNING_JUMP || m->action==ACT_BURNING_FALL;
        char packet[512];int n=snprintf(packet,sizeof packet,"FM1 %u %u %u %d %d %u %u %d %.4f %.4f %.4f %.4f %d %d %u",(unsigned)getpid(),fm_frame,fm_steps,gCurrLevelNum,gCurrAreaIndex,m->action,m->flags,m->marioObj->header.gfx.animInfo.animID,fabsf(m->forwardVel),m->pos[0],m->pos[1],m->pos[2],sCurrPlayMode!=PLAY_MODE_NORMAL,burning,buttons);
        if(n>0 && n<(int)sizeof packet)sendto(fm_socket,packet,n,MSG_DONTWAIT,(struct sockaddr*)&fm_address,sizeof fm_address);
    }
    if(fm_socket>=0){
        static u8 packet[65536];int n;
        while((n=recv(fm_socket,packet,sizeof packet,MSG_DONTWAIT))>0){
            if(n>5 && !memcmp(packet,"FMS1 ",5)){
                unsigned ident=0;char phase[16];int used=0;
                packet[n<65536?n:65535]=0;
                if(sscanf((char*)packet,"FMS1 %u %15s %n",&ident,phase,&used)==2 && used>0 && ident==fm_transfer_id){
                    fm_transfer_status((char*)packet+used);
                    if(strcmp(phase,"busy"))fm_transfer_pending=0;
                }
                continue;
            }
            if(n<12 || memcmp(packet,"FMA1",4))continue;
            unsigned sequence=fm_u32(packet+4),count=fm_u32(packet+8);
            if(count>16000 || (unsigned)n!=12+count*2 || (fm_audio_sequence && (int32_t)(sequence-fm_audio_sequence)<=0))continue;
            fm_audio_sequence=sequence;SDL_AtomicLock(&fm_audio_lock);
            for(unsigned i=0;i<count;i++){
                if(fm_audio_count==32768){fm_audio_read=(fm_audio_read+1)%32768;fm_audio_count--;}
                fm_audio_ring[fm_audio_write]=(int16_t)(packet[12+i*2]|((unsigned)packet[13+i*2]<<8));
                fm_audio_write=(fm_audio_write+1)%32768;fm_audio_count++;
            }
            SDL_AtomicUnlock(&fm_audio_lock);
        }
    }
    if(m->marioObj){
        float left,right;const float *source=fm_camera_valid?fm_camera_point:m->pos;
        fm_meter_audio_gains(source,gLakituState.pos,gLakituState.focus,(configMasterVolume/127.f)*(configSfxVolume/127.f),&left,&right);
        SDL_AtomicLock(&fm_audio_lock);fm_audio_left=left;fm_audio_right=right;SDL_AtomicUnlock(&fm_audio_lock);
    }
    /* Atomic companion replacement: complete snapshots only, one shared image for both displays. */
    {
        u8 bytes[16+96*64];FILE *f=fopen(fm_lcd_path,"rb");
        if(f){size_t n=fread(bytes,1,sizeof bytes,f);fclose(f);
            if(n==sizeof bytes && !memcmp(bytes,"FML1",4) && fm_u32(bytes+4)!=fm_generation){
                fm_generation=fm_u32(bytes+4);
                static const u8 palette[4][3]={{178,190,156},{125,140,109},{68,83,58},{22,34,21}};
                for(int y=0;y<64;y++)for(int x=0;x<96;x++){
                    const u8 *c=palette[bytes[16+y*96+x]&3];unsigned q=((c[0]>>3)<<11)|((c[1]>>3)<<6)|((c[2]>>3)<<1)|1;
                    int i=(y*32+(x%32))*2;fm_lcd_tex[x/32][i]=q>>8;fm_lcd_tex[x/32][i+1]=q;
                }
            }
        }
    }
}
int fm_is_lcd_texture(const uint8_t *p){uintptr_t a=(uintptr_t)p,b=(uintptr_t)fm_lcd_tex;return a>=b && a<b+sizeof fm_lcd_tex;}
void fm_render_hud(void){
    if(!gMarioStates[0].marioObj || !fm_initialized)return;
    int x=GFX_DIMENSIONS_RECT_FROM_RIGHT_EDGE(56);
    if(fm_controls.active){
        static const u8 green[]={0x37,0xc9,0x37,0xc9,0x37,0xc9,0x37,0xc9,0x37,0xc9,0x37,0xc9,0x37,0xc9,0x37,0xc9,0x37,0xc9,0x37,0xc9,0x37,0xc9,0x37,0xc9,0x37,0xc9,0x37,0xc9,0x37,0xc9,0x37,0xc9,0x37,0xc9,0x37,0xc9,0x37,0xc9,0x37,0xc9,0x37,0xc9,0x37,0xc9,0x37,0xc9,0x37,0xc9,0x37,0xc9,0x37,0xc9,0x37,0xc9,0x37,0xc9,0x37,0xc9,0x37,0xc9,0x37,0xc9,0x37,0xc9,0x37,0xc9,0x37,0xc9,0x37,0xc9,0x37,0xc9,0x37,0xc9,0x37,0xc9,0x37,0xc9,0x37,0xc9,0x37,0xc9,0x37,0xc9,0x37,0xc9,0x37,0xc9,0x37,0xc9,0x37,0xc9,0x37,0xc9,0x37,0xc9,0x37,0xc9,0x37,0xc9,0x37,0xc9,0x37,0xc9,0x37,0xc9,0x37,0xc9,0x37,0xc9,0x37,0xc9,0x37,0xc9,0x37,0xc9,0x37,0xc9,0x37,0xc9,0x37,0xc9,0x37,0xc9,0x37,0xc9,0x37,0xc9};
        render_hud_icon(NULL,green,G_IM_FMT_RGBA,G_IM_SIZ_16b,8,8,x-1,45,50,1,0,0,8,8);
        render_hud_icon(NULL,green,G_IM_FMT_RGBA,G_IM_SIZ_16b,8,8,x-1,12,50,1,0,0,8,8);
        render_hud_icon(NULL,green,G_IM_FMT_RGBA,G_IM_SIZ_16b,8,8,x-1,44,1,32,0,0,8,8);
        render_hud_icon(NULL,green,G_IM_FMT_RGBA,G_IM_SIZ_16b,8,8,x+48,44,1,32,0,0,8,8);
        print_text(x-4,48,"METER");
    }

    for(int t=0;t<3;t++)render_hud_icon(NULL,fm_lcd_tex[t],G_IM_FMT_RGBA,G_IM_SIZ_16b,32,64,x+t*16,44,16,32,0,0,32,64);
}
#include "fitmeter_model.inc.h"
static s16 fm_angle(float radians){return (s16)lroundf(radians*32768.f/3.141592654f);}
static void fm_bone_direction(Vec3s rotation,const Vec3f direction){
    rotation[0]=0;rotation[1]=fm_angle(-asinf(fmaxf(-1,fminf(1,direction[2]))));rotation[2]=fm_angle(fm_atan2(direction[1],direction[0]));
}
void fm_pose_joint(unsigned part,Vec3s rotation){
    if(!fm_presentation_active())return;
    static int ready;static Vec3s shoulder_rotation,elbow_rotation,wrist_rotation;
    if(!ready){
        /* Two-link arm: 65-unit upper arm and 60-unit forearm. Root X is up.
         * Palm is horizontal above the casing, not across the LCD. */
        Vec3f shoulder={68,-10,-79},wrist={55+.19188f*FM_MODEL_SCALE+88-68,-70,-115};
        Vec3f direction,pole={-.25f,-1,-.15f},bend,elbow,upper_dir,fore_dir;
        for(int i=0;i<3;i++)direction[i]=wrist[i]-shoulder[i];
        float distance=sqrtf(vec3f_dot(direction,direction));vec3f_normalize(direction);
        float along=(65*65-60*60+distance*distance)/(2*distance),height=sqrtf(fmaxf(0,65*65-along*along));
        float dot=vec3f_dot(pole,direction);
        for(int i=0;i<3;i++)bend[i]=pole[i]-dot*direction[i];
        vec3f_normalize(bend);
        for(int i=0;i<3;i++){elbow[i]=shoulder[i]+direction[i]*along+bend[i]*height;upper_dir[i]=(elbow[i]-shoulder[i])/65;fore_dir[i]=(wrist[i]-elbow[i])/60;}
        fm_bone_direction(shoulder_rotation,upper_dir);Mat4 upper,fore,combined;Vec3f zero={0,0,0},local;
        mtxf_rotate_xyz_and_translate(upper,zero,shoulder_rotation);
        for(int i=0;i<3;i++){local[i]=0;for(int j=0;j<3;j++)local[i]+=fore_dir[j]*upper[i][j];}
        fm_bone_direction(elbow_rotation,local);mtxf_rotate_xyz_and_translate(fore,zero,elbow_rotation);mtxf_mul(combined,fore,upper);
        const float palm[3][3]={{0,1,0},{-1,0,0},{0,0,1}};float relative[3][3];
        for(int i=0;i<3;i++)for(int j=0;j<3;j++){relative[i][j]=0;for(int k=0;k<3;k++)relative[i][j]+=palm[i][k]*combined[j][k];}
        wrist_rotation[0]=fm_angle(fm_atan2(relative[1][2],relative[2][2]));wrist_rotation[1]=fm_angle(-asinf(fmaxf(-1,fminf(1,relative[0][2]))));wrist_rotation[2]=fm_angle(fm_atan2(relative[0][1],relative[0][0]));ready=1;
    }
    switch(part){
        case MARIO_ANIM_PART_TORSO:case MARIO_ANIM_PART_UPPER_RIGHT:vec3s_copy(rotation,gVec3sZero);break;
        case MARIO_ANIM_PART_RIGHT_ARM:vec3s_copy(rotation,shoulder_rotation);break;
        case MARIO_ANIM_PART_RIGHT_FOREARM:vec3s_copy(rotation,elbow_rotation);break;
        case MARIO_ANIM_PART_RIGHT_HAND:vec3s_copy(rotation,wrist_rotation);break;
    }
}
Gfx *geo_fitmeter(s32 context, struct GraphNode *node, Mat4 *matrix){
    (void)matrix;
    static unsigned calls; if(context==GEO_CONTEXT_RENDER && calls++<3)fprintf(stderr,"FitMeter geo: object=%p local=%p processing=%p\n",(void*)gCurGraphNodeObject,(void*)&gMarioStates[0].marioObj->header.gfx,(void*)gCurGraphNodeProcessingObject);
    if(context!=GEO_CONTEXT_RENDER || gCurGraphNodeObject != &gMarioStates[0].marioObj->header.gfx)return NULL;
    if(matrix && gCurGraphNodeCamera && gCurGraphNodeCamera->matrixPtr){
        Mat4 *view=gCurGraphNodeCamera->matrixPtr;
        const float local[3]={55+.01725f*FM_MODEL_SCALE,-4,-103-.031f*FM_MODEL_SCALE-.5f};
        float point[3],normal[3],forward[3],up[3];
        for(int i=0;i<3;i++){
            point[i]=(*matrix)[3][i]-(*view)[3][i];
            for(int j=0;j<3;j++)point[i]+=local[j]*(*matrix)[j][i];
            normal[i]=-(*matrix)[2][i];forward[i]=(*matrix)[1][i];up[i]=(*matrix)[0][i];
        }
        for(int i=0;i<3;i++){
            fm_camera_point[i]=fm_camera_normal[i]=fm_camera_forward[i]=fm_camera_up[i]=0;
            for(int j=0;j<3;j++){fm_camera_point[i]+=point[j]*(*view)[i][j];fm_camera_normal[i]+=normal[j]*(*view)[i][j];fm_camera_forward[i]+=forward[j]*(*view)[i][j];fm_camera_up[i]+=up[j]*(*view)[i][j];}
            fm_camera_mario[i]=gMarioStates[0].pos[i];
        }
        vec3f_normalize(fm_camera_normal);vec3f_normalize(fm_camera_forward);vec3f_normalize(fm_camera_up);
        fm_camera_valid=1;fm_camera_frame=gGlobalTimer;
    }
    node->flags=(node->flags&0xff)|(LAYER_OPAQUE<<8);
    Gfx *list=alloc_display_list(sizeof(Gfx)*70),*p=list;
    Vtx *v=alloc_display_list(sizeof(Vtx)*12);if(!list||!v)return NULL;
    gSPDisplayList(p++,fm_appearance?fm_body_black_dl:fm_body_dl);
    gDPPipeSync(p++);gSPClearGeometryMode(p++,G_LIGHTING|G_CULL_BACK);
    gDPSetCombineMode(p++,G_CC_DECALRGBA,G_CC_DECALRGBA);
    gDPSetTextureFilter(p++,G_TF_POINT);gSPTexture(p++,65535,65535,0,G_TX_RENDERTILE,G_ON);
    for(int t=0;t<3;t++){
        int y0=(int)lroundf(-4+FM_MODEL_SCALE*(-.12976f+t*.25952f/3)),y1=(int)lroundf(-4+FM_MODEL_SCALE*(-.12976f+(t+1)*.25952f/3));
        int bottom=(int)lroundf(55-.0726f*FM_MODEL_SCALE),top=(int)lroundf(55+.1071f*FM_MODEL_SCALE),front=(int)lroundf(-103-.031f*FM_MODEL_SCALE-.5f);
        v[t*4+0]=(Vtx){{{bottom,y0,front},0,{0,64<<5},{255,255,255,255}}};
        v[t*4+1]=(Vtx){{{bottom,y1,front},0,{32<<5,64<<5},{255,255,255,255}}};
        v[t*4+2]=(Vtx){{{top,y1,front},0,{32<<5,0},{255,255,255,255}}};
        v[t*4+3]=(Vtx){{{top,y0,front},0,{0,0},{255,255,255,255}}};
        gDPLoadTextureBlock(p++,fm_lcd_tex[t],G_IM_FMT_RGBA,G_IM_SIZ_16b,32,64,0,G_TX_CLAMP,G_TX_CLAMP,5,6,0,0);
        gSPVertex(p++,&v[t*4],4,0);gSP2Triangles(p++,0,1,2,0,0,2,3,0);
    }
    gSPTexture(p++,0,0,0,G_TX_RENDERTILE,G_OFF);gSPSetGeometryMode(p++,G_LIGHTING|G_CULL_BACK);
    gDPSetCombineMode(p++,G_CC_SHADE,G_CC_SHADE);gSPEndDisplayList(p++);return list;
}

#!/usr/bin/env python3
"""Render the user's SM64 head assets into eight native meter portrait banks.
Original mesh, eye/mustache textures and blink states; custom mouth/eyelid poses.
No change to Mario's in-game model or the firmware's animation sequencer.
"""
from pathlib import Path
import re,struct,json,sys
import numpy as np
from PIL import Image,ImageDraw
ROOT=Path(__file__).resolve().parent
WORK=ROOT.parents[1]/'work';REPO=WORK/'sm64coopdx';OUT=ROOT/'assets/mario-portrait';OUT.mkdir(exist_ok=True)
s=(REPO/'actors/mario/model.inc.c').read_text();rom=(REPO/'baserom.us.z64').read_bytes()
def mio0(data):
 size,cp,rp=struct.unpack_from('>III',data,4);o=bytearray();mp=16;mask=0;bits=0
 while len(o)<size:
  if not bits:mask=data[mp];mp+=1;bits=8
  if mask&128:o.append(data[rp]);rp+=1
  else:
   pair=int.from_bytes(data[cp:cp+2],'big');cp+=2
   for _ in range((pair>>12)+3):o.append(o[-(pair&4095)-1])
  mask=(mask<<1)&255;bits-=1
 return bytes(o)
b=mio0(rom[0x114750:]);assert len(b)>=0x11c00
verts={}
for name,a,n in re.findall(r'ROM_ASSET_LOAD_VTX\((\w+), 0x00114750, 78432, (0x[0-9a-fA-F]+), (\d+)\)',s):
 verts[name]=[struct.unpack_from('>hhhHhhbbbB',b,int(a,16)+i*16) for i in range(int(n)//16)]
dls=dict(re.findall(r'(?:const|static const) Gfx (\w+)\[\] = \{(.*?)\n\};',s,re.S))
def triangles(name):
 vs=None
 for op,args in re.findall(r'(gsSPVertex|gsSP[12]Triangles?)\((.*?)\)',dls[name]):
  if op=='gsSPVertex':vs=verts[args.split(',')[0].strip()]
  else:
   v=[int(i.strip(),0) for i in args.split(',')]
   for k in range(0,len(v),4):yield [vs[v[k+j]] for j in range(3)]
def tex(a):
 v=np.array(struct.unpack('>1024H',b[a:a+2048]),dtype=np.uint16).reshape(32,32)
 return np.stack([((v>>11)&31)*255/31,((v>>6)&31)*255/31,((v>>1)&31)*255/31,(v&1)*255],axis=2)
N=320;scale=N/300;cx=N/2;top=290
skin=np.array([254,193,121.]);red=np.array([195,20,15.]);hair=np.array([70,20,5.]);light=np.array([.4,.85,-.25]);light/=np.linalg.norm(light)
# The cap logo uses the engine's mask textures. Bake its two color layers here.
logo=np.array(Image.open(REPO/'actors/mario/custom_mario_logo_blend.rgba16.png').convert('RGBA'),dtype=float)
logo[:,:,3]=np.array(Image.open(REPO/'actors/mario/custom_mario_logo.rgba16.png').convert('RGBA'))[:,:,3]
def render(eye):
 canvas=np.full((N,N,3),255.);depth=np.full((N,N),-1e10)
 def draw(name,color,texture=None):
  for tri in triangles(name):
   v=np.array(tri,dtype=float);p=np.stack([cx-v[:,2]*scale,(top-v[:,0])*scale],axis=1)
   x0=max(0,int(np.floor(p[:,0].min())));x1=min(N-1,int(np.ceil(p[:,0].max())))
   y0=max(0,int(np.floor(p[:,1].min())));y1=min(N-1,int(np.ceil(p[:,1].max())))
   if x0>x1 or y0>y1:continue
   xx,yy=np.meshgrid(np.arange(x0,x1+1)+.5,np.arange(y0,y1+1)+.5);a,c,d=p
   den=(c[1]-d[1])*(a[0]-d[0])+(d[0]-c[0])*(a[1]-d[1])
   if abs(den)<1e-6:continue
   w0=((c[1]-d[1])*(xx-d[0])+(d[0]-c[0])*(yy-d[1]))/den
   w1=((d[1]-a[1])*(xx-d[0])+(a[0]-d[0])*(yy-d[1]))/den;w2=1-w0-w1
   w=np.stack([w0,w1,w2],axis=2);z=w@v[:,1]
   mask=(w0>=0)&(w1>=0)&(w2>=0)&(z>=depth[y0:y1+1,x0:x1+1]-.02)
   rgb=np.broadcast_to(color,(*xx.shape,3)).copy()
   if texture is not None:
    uv=w@v[:,4:6]/32;ti=np.clip(np.floor(uv+.5).astype(int),0,31);t=texture[ti[:,:,1],ti[:,:,0]]
    rgb=t[:,:,:3]*(t[:,:,3:4]/255)+rgb*(1-t[:,:,3:4]/255)
   normals=w@v[:,6:9]/127;shade=np.clip(.65+.35*(normals@light),.5,1)
   rgb*=shade[:,:,None]
   canvas[y0:y1+1,x0:x1+1][mask]=rgb[mask];depth[y0:y1+1,x0:x1+1][mask]=z[mask]
 draw('mario_face_back_hair_cap_on_dl',hair)
 draw('mario_face_cap_dl',red)
 draw('mario_face_part_cap_on_dl',skin)
 draw('mario_eyes_cap_on_dl',skin,tex(eye))
 draw('mario_mustache_cap_on_dl',skin,tex(0x2890))
 draw('mario_m_logo_dl',red,logo)
 return Image.fromarray(canvas.clip(0,255).astype('uint8')).convert('L')
expressions=['open / closed mouth','fully closed blink / closed mouth','happy closed / closed mouth','happy closed / O mouth','open / O mouth','open happy / wide mouth','flat closed / closed mouth','flat closed / O mouth']
for i,eye in enumerate([0x3090,0x4090,0x4090,0x4090,0x3090,0x3090,0x4090,0x4090]):
 im=render(eye);im.save(OUT/f'render-{i}.png')
 # Native-scale mouth and happy eyelid poses use the captured bank order.
 # Mouth is below the mustache; the same face alignment is used in every bank.
 draw=ImageDraw.Draw(im)
 def box(x0,y0,x1,y1):return tuple(v*(N/40) for v in (x0,y0,x1,y1))
 # Keep the M readable at native LCD resolution, using the game's hat badge.
 draw.ellipse(box(15.5,5.0,24.5,13.5),fill=245)
 # Sloping outer stems and a low central notch match the supplied Mario badge.
 badge_m=[(16.2,11.7),(18.1,6.6),(19.3,6.6),(20.0,8.0),(20.7,6.6),(21.9,6.6),(23.8,11.7),(22.0,11.7),(21.0,8.9),(20.5,10.2),(19.5,10.2),(19.0,8.9),(18.0,11.7)]
 draw.polygon([(x*N/40,y*N/40) for x,y in badge_m],fill=15)
 if i in (3,4,5,7):
  draw.ellipse(box(17.8 if i!=5 else 16.8,33.0,22.2 if i!=5 else 23.2,37.0),fill=15)
  if i==5:draw.rectangle(box(18,33.2,22,34),fill=230)
 if i in (2,3):
  # Lift the native closed eyelids into the happy-arc expression.
  for x in (14.6,24.2):
   draw.ellipse(box(x-2.4,22.2,x+2.4,25.7),fill=175)
   draw.arc(box(x-2.3,22.6,x+2.3,26.1),180,350,fill=15,width=10)
 small=im.resize((40,40),Image.Resampling.LANCZOS)
 small=small.point(lambda v:round(v/85)*85)
 small.save(OUT/f'frame-{i}.png')
sys.path.insert(0,str(ROOT.parents[0]/'fitmeter-rl78-lab'))
from custom_data import portrait
for i in range(8):(OUT/f'83_{i:02d}.bin').write_bytes(portrait(OUT/f'frame-{i}.png'))
(OUT/'import.json').write_text(json.dumps({'format':'fitmeter-custom-v1','mii_frames':[f'frame-{i}.png' for i in range(8)]},indent=2)+'\n')
sheet=Image.new('L',(160,80),255)
for i in range(8):sheet.paste(Image.open(OUT/f'frame-{i}.png'),((i%4)*40,(i//4)*40))
sheet.resize((800,400),Image.Resampling.NEAREST).save(OUT/'contact-sheet.png')
(OUT/'provenance.json').write_text(json.dumps({'source':'Personal US SM64 ROM head mesh and textures','expression_reference':'Captured Little Mac 83_00..83_07 portrait banks','banks':dict(enumerate(expressions)),'format':'40x40 two bitplanes, 400 bytes per bank'},indent=2)+'\n')
print(OUT/'contact-sheet.png')

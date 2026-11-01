"""Fast-mode altitude preview, drawn only over the normal altitude graph page.
The samples are native compensated altitude. The original minute history and
clock are not accelerated or rewritten. Accurate mode uses the untouched LCD.
"""
FONT={
 '-':('000','000','111','000','000'),
 '6':('111','100','111','101','111'),'0':('111','101','101','101','111'),
 'S':('111','100','111','001','111'),'N':('101','111','111','111','101'),
 'O':('111','101','101','101','111'),'W':('101','101','111','111','101'),
}
def preview(pixels,samples,now_ms):
 out=bytearray(pixels)
 for y in range(16,52):out[y*96+16:y*96+80]=bytes(64)
 for y in range(55,64):out[y*96:(y+1)*96]=bytes(96)
 def text(x,y,value):
  for c in value:
   for j,row in enumerate(FONT[c]):
    for i,b in enumerate(row):
     if b=='1':out[(y+j)*96+x+i]=3
   x+=4
 text(1,57,'-60S');text(83,57,'NOW')
 points=[(t,h) for t,h in samples if now_ms-60000<=t<=now_ms]
 if not points:return out
 lo=min(h for t,h in points);hi=max(h for t,h in points)
 if hi-lo<10:mid=(lo+hi)/2;lo=mid-5;hi=mid+5
 coords=[(max(16,min(79,round(79+(t-now_ms)*63/60000))),max(16,min(51,round(51-(h-lo)*35/(hi-lo))))) for t,h in points]
 for i,(x,y) in enumerate(coords):
  px,py=coords[max(0,i-1)];n=max(abs(x-px),abs(y-py),1)
  for k in range(n+1):out[round(py+(y-py)*k/n)*96+round(px+(x-px)*k/n)]=3
 return out

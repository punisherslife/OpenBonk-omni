"""Six-slot mobile lobby reference-space validation and illustrative preview."""
from PIL import Image,ImageDraw,ImageFont
from pathlib import Path
W,H,B,X=1200,940,88,285
checks=0
def check(pred,desc):
 global checks
 assert pred,desc;checks+=1

def box(x,y,w,h):return x-w/2,y,x+w/2,y+h
def verify(items):
 for name,r in items:
  x1,y1,x2,y2=r;check(-W/2<=x1<x2<=W/2 and 0<=y1<y2<=H,(name,r,'bounds'))
 for i,(a,ar) in enumerate(items):
  for b,br in items[i+1:]:
   overlap=max(ar[0],br[0])<min(ar[2],br[2]) and max(ar[1],br[1])<min(ar[3],br[3]);check(not overlap,(a,b,ar,br))
def vertical(n):
 total=B*n+26*(n-1);check(total<=585,'right column');return [box(X,158+(585-total)/2+i*(B+26),500,B)for i in range(n)]
header=[('title',box(0,24,1080,50)),('subtitle',box(0,79,1080,35)),('header rule',box(0,126,1090,2))]
footer=[('footer rule',box(0,772,1090,2)),('status',box(0,785,1080,87))]
rows=[(f'row {i+1}',box(-X,168+i*48,500,42))for i in range(6)]
check(6*42+5*6+2*10==302,'six member rows fit exact well')
for _,r in rows:check(-545<=r[0] and r[2]<=-25 and 158<=r[1]<r[3]<=460,'member row within native well')
lan_wan=[('LAN availability',box(-X,472,510,30)),('Copy LAN Code',box(-X,512,500,B)),('Internet availability',box(-X,618,510,30)),('Copy Internet Code',box(-X,658,500,B))]
right=list(zip(['Ready','Start','Options','Leave Lobby'],vertical(4)))
verify(header+rows+lan_wan+right+footer)
for n in [2,3]:verify(header+rows+[('Guest hint',box(-X,505,490,100))]+list(zip(['Ready','Options','Leave Lobby'][-n:],vertical(n)))+footer)
for width,height,cutleft,cutright,cuttop,cutbottom in [(1920,1080,0,0,0,0),(1920,1200,0,0,0,0),(2400,1080,120,0,0,0),(2400,1080,0,120,0,0),(1600,720,70,0,0,0),(1080,2340,0,0,96,60),(1280,800,0,0,0,0),(1440,1080,0,0,0,0),(854,480,40,0,0,0),(2732,2048,0,0,40,20)]:
 scale=height/1080;sw,sh=(width-cutleft-cutright)/scale,(height-cuttop-cutbottom)/scale
 factor=min(1.,sw/(W+32),sh/(H+32));target=B*factor*scale
 check(W*factor*scale<=width-cutleft-cutright,'width clip');check(H*factor*scale<=height-cuttop-cutbottom,'height clip');check(target>=32,'control target too small')
print(f'{checks} six-player geometry checks passed at 10 aspect ratio/inset combinations.')
# Approximate 1600x720 game render, showing the widened card with six real rows.
sc=2/3;pw,ph=int(W*sc),int(H*sc);im=Image.new('RGB',(1600,720),'#33312f');draw=ImageDraw.Draw(im);x=(1600-pw)//2;y=(720-ph)//2
# This preview intentionally uses a neutral backdrop rather than pretending to be the game.
draw.rectangle((x,y,x+pw,y+ph),fill='#0a0908',outline='#5a4a34',width=2);draw.rectangle((x+3,y+3,x+pw-3,y+ph-3),fill='#1b1714')
font_path='/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf';bold_path='/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf'
def f(size,b=False):return ImageFont.truetype(bold_path if b else font_path,max(1,int(size*sc)))
def t(px,py,text,size=28,c='#f2dfa6',b=False,anchor='mm'):draw.text((x+(px+W/2)*sc,y+py*sc),text,font=f(size,b),fill=c,anchor=anchor)
def r(rect,fill,outline=None,round=0):
 x1,y1,x2,y2=rect;xy=(x+(x1+W/2)*sc,y+y1*sc,x+(x2+W/2)*sc,y+y2*sc)
 if round:draw.rounded_rectangle(xy,radius=round,fill=fill,outline=outline,width=1)
 else:draw.rectangle(xy,fill=fill,outline=outline,width=1)
def button(rect,label,dim=False):
 x1,y1,x2,y2=rect;mid=(x1+x2)/2;intrinsic=(draw.textlength(label,font=f(36,True))/sc)+44;bw=max(304,min(484,intrinsic));r(box(mid,y1,bw,B),'#38291d' if not dim else '#29241d','#947144',4);t(mid,(y1+y2)/2,label,36,'#b3a68a' if dim else '#f2dfa6',True)
t(0,49,'Your Lobby',44,b=True);t(0,97,'Players 6 / 6',26,'#a99c86');r(box(0,126,1090,2),'#5a4a34');r(box(-X,158,520,302),'#0e0c0a')
for i,(name,ready) in enumerate([('Player (host) (you)',True),('Friend A',True),('Friend B',True),('Friend C',False),('Friend D',True),('Friend E',True)]):
 row=168+i*48;r(box(-X,row,500,42),'#2e2721');t(-X-236,row+21,name,24,'#fff099' if i==0 else '#ffffff',anchor='lm');t(-X+236,row+21,'READY' if ready else 'NOT READY',20,'#90ef90' if ready else '#a99c86',anchor='rm')
t(-X,487,'LAN code ready',26);t(-X,633,'Internet code ready',26)
for name,rect in lan_wan+right:
 if name in ['Copy LAN Code','Copy Internet Code','Ready','Start','Options','Leave Lobby']:button(rect,'Not Ready' if name=='Ready' else name,name=='Start')
r(box(0,772,1090,2),'#5a4a34');t(0,828,'Waiting for all connected players to ready up.',28,'#e8b94f')
draw.text((800,695),'Static layout preview (actual game font/background not shown)',font=f(20),fill='#bdb8ae',anchor='mm')
im.save(Path(__file__).with_name('OB36-six-lobby-preview.png'))

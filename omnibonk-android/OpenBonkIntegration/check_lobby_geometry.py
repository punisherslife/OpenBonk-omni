"""Deterministic reference-space geometry checks, not a Unity/device screenshot."""
from PIL import Image,ImageDraw,ImageFont
from pathlib import Path
W,H,B,G,X=1200,940,88,26,285
checks=0
def check(pred,desc):
 global checks
 assert pred,desc;checks+=1

def box(x,y,w,h):return (x-w/2,y,x+w/2,y+h)
def verify(items):
 for name,r in items:
  x1,y1,x2,y2=r
  check(-W/2<=x1<x2<=W/2 and 0<=y1<y2<=H,(name,r,'bounds'))
 for i,(a,ar) in enumerate(items):
  for b,br in items[i+1:]:
   overlap=max(ar[0],br[0])<min(ar[2],br[2]) and max(ar[1],br[1])<min(ar[3],br[3])
   check(not overlap,(a,b,ar,br))
def vertical(x,y,height,n,width=500):
 total=B*n+G*(n-1);check(total<=height,(y,height,n,'column'));return [box(x,y+(height-total)/2+i*(B+G),width,B)for i in range(n)]
head=[('title',box(0,24,1080,50)),('subtitle',box(0,79,1080,35)),('header rule',box(0,126,1090,2))]
back=('Back',box(0,824,500,B))
landing=head+[('Play together',box(-X,185,500,45)),('Preferences',box(X,185,500,45)),('Host',box(-X,264,500,B)),('Join',box(-X,394,500,B)),('Options',box(X,264,500,B)),('SafeMenu',box(X,394,500,B)),('Host UDP port label',box(-X,535,500,38)),('Port field',box(-X,585,290,80)),('status',box(0,712,1080,76)),back]
join=head+[('Join hint',box(0,220,1030,60)),('Invitation code',box(0,310,1000,96)),('Paste & Join',box(-X,485,500,B)),('Join',box(X,485,500,B)),('status',box(0,625,1080,92)),back]
waiting_common=head+[('Members',box(-X,158,520,210)),('footer rule',box(0,772,1090,2)),('status',box(0,785,1080,87))]
waiting_left=[('share heading',box(-X,390,510,44)),('LAN availability',box(-X,450,510,38)),('Copy LAN Code',box(-X,498,500,B)),('Internet availability',box(-X,612,510,38)),('Copy Internet Code',box(-X,660,500,B))]
waiting_rows=[('Ready',vertical(X,158,585,4)[0]),('Start',vertical(X,158,585,4)[1]),('Options',vertical(X,158,585,4)[2]),('Leave Lobby',vertical(X,158,585,4)[3])]
waiting=waiting_common+waiting_left+waiting_rows
options=head+list(zip(['Saves: OFF','Shared XP: ON','No Proj. Cap: OFF','No Enemy Cap: OFF'],vertical(-X,155,545,4)))+list(zip(['Skip Chest Anim: OFF','Duo Shrines: ON','Endless: OFF'],vertical(X,155,545,3)))+[back]
options_revoke=options+[('New Code',box(X,708,500,B))]
safe=head+[('Multiplayer only / Solo unchanged',box(0,158,1050,42)),('SafeMenu: ON',box(-X,242,500,B)),('Hide reward FX: ON',box(-X,365,500,B)),('Layout: Rewards',box(-X,488,500,B)),('Reset layout',box(-X,611,500,B)),('Horizontal offset',box(X,248,500,40)),('X slider',box(X,300,470,72)),('Vertical offset',box(X,410,500,40)),('Y slider',box(X,462,470,72)),('Popup scale',box(X,572,500,40)),('Scale slider',box(X,624,470,72)),back]
fallback=head+[('Manual hint',box(0,205,1010,104)),('Public IPv4',box(0,338,830,96)),('Apply',box(-X,505,500,B)),('Back',box(X,505,500,B)),('status',box(0,644,1080,92))]
for page in [landing,join,waiting,options,options_revoke,safe,fallback]:verify(page)
verify(waiting_common+[('Guest connection hint',box(-X,430,490,100))]+list(zip(['Ready','Options','Leave Lobby'],vertical(X,158,585,3))))
verify(waiting_common+[('Guest connection hint',box(-X,430,490,100))]+list(zip(['Options','Leave Lobby'],vertical(X,158,585,2))))
check(2*78+14+32<=210,'member rows fit')
for width,height,cutleft,cutright,cuttop,cutbottom in [(1920,1080,0,0,0,0),(1920,1200,0,0,0,0),(2400,1080,120,0,0,0),(2400,1080,0,120,0,0),(1600,720,70,0,0,0),(1080,2340,0,0,96,60),(1280,800,0,0,0,0),(1440,1080,0,0,0,0),(854,480,40,0,0,0),(2732,2048,0,0,40,20)]:
 scale=height/1080;sw,sh=(width-cutleft-cutright)/scale,(height-cuttop-cutbottom)/scale
 factor=min(1.,sw/(W+32),sh/(H+32));actual=(W*factor*scale,H*factor*scale);target=B*factor*scale
 check(actual[0]<=width-cutleft-cutright,'width clip');check(actual[1]<=height-cuttop-cutbottom,'height clip')
 check(target>=32,'control target too small')
 print(f'{width}x{height}, insets={cutleft}/{cutright}/{cuttop}/{cutbottom}: card {actual[0]:.0f}x{actual[1]:.0f}, button height {target:.1f}px')
print(f'{checks} geometry checks passed (including 10 aspect ratio/inset combinations).')
# Approximate layout images; actual game font & sprite come from native Megabonk button clones.
font_path='/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf';bold_path='/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf'
sc=.60;pw,ph=int(W*sc),int(H*sc);outer=28;gap=24
img=Image.new('RGB',(outer*2+2*pw+gap,outer*2+2*ph+gap+65),'#000');d=ImageDraw.Draw(img)
def f(size,b=False):return ImageFont.truetype(bold_path if b else font_path,max(1,int(size*sc)))
def draw_card(x,y,title,subtitle):
 d.rectangle((x,y,x+pw,y+ph),fill='#0a0908',outline='#5a4a34',width=2);d.rectangle((x+3,y+3,x+pw-3,y+ph-3),fill='#1b1714');
 def t(px,py,text,size=28,c='#f2dfa6',b=False,anchor='mm'):d.text((x+(px+W/2)*sc,y+py*sc),text,font=f(size,b),fill=c,anchor=anchor)
 def r(rect,fill,outline=None,round=0):
  x1,y1,x2,y2=rect;xy=(x+(x1+W/2)*sc,y+y1*sc,x+(x2+W/2)*sc,y+y2*sc)
  if round:d.rounded_rectangle(xy,radius=round,fill=fill,outline=outline,width=1)
  else:d.rectangle(xy,fill=fill,outline=outline,width=1)
 def button(rect,label,dim=False):
  x1,y1,x2,y2=rect;mid=(x1+x2)/2;intrinsic=(d.textlength(label,font=f(36,True))/sc)+44;bw=max(304,min(484,intrinsic));r(box(mid,y1,bw,B),'#38291d' if not dim else '#29241d','#947144',4);t(mid,(y1+y2)/2,label,36,'#b3a68a' if dim else '#f2dfa6',True)
 t(0,49,title,44,b=True);t(0,97,subtitle,26,'#a99c86');r(box(0,126,1090,2),'#5a4a34');return t,r,button
x,y=outer,outer;t,r,button=draw_card(x,y,'OmniBonk','Multiplayer');t(-X,207,'Play together');t(X,207,'Preferences');
for name,rect in landing:
 if name in ['Host','Join','Options','SafeMenu','Back']:button(rect,name)
t(-X,554,'Host UDP port',26,'#a99c86');r(box(-X,585,290,80),'#2e2721','#5a4a34');t(-X,625,'27015',34)
x,y=outer+pw+gap,outer;t,r,button=draw_card(x,y,'Join Lobby','OmniBonk');t(0,250,'Paste the invitation from your friend',32);r(box(0,310,1000,96),'#2e2721','#5a4a34');t(-474,358,'Invitation code',34,'#a99c86',anchor='lm')
for name,rect in join:
 if name in ['Paste & Join','Join','Back']:button(rect,name)
x,y=outer,outer+ph+gap;t,r,button=draw_card(x,y,'Your Lobby','OmniBonk');r(box(-X,158,520,210),'#0e0c0a')
for i,(name,ready) in enumerate([('Player (host) (you)','READY'),('Friend','READY')]):
 row=158+(210-170)/2+i*92;r(box(-X,row,488,78),'#2e2721');t(-X-226,row+39,name,28,'#fff099' if i==0 else '#ffffff',anchor='lm');t(-X+226,row+39,ready,24,'#90ef90',anchor='rm')
t(-X,412,'Share a code with your friend',28,'#a99c86');t(-X,469,'LAN code ready',26);t(-X,631,'Internet code ready',26)
for name,rect in waiting_left+waiting_rows:
 if name in ['Copy LAN Code','Copy Internet Code','Ready','Start','Options','Leave Lobby']:button(rect,'Not Ready' if name=='Ready' else name)
r(box(0,772,1090,2),'#5a4a34');t(0,828,'Everyone is ready.',28,'#e8b94f')
x,y=outer+pw+gap,outer+ph+gap;t,r,button=draw_card(x,y,'Netplay Options','');
for name,rect in options:
 if name in ['title','subtitle','header rule']:continue
 button(rect,name)
d.text((img.width/2,img.height-34),'Static 1200×940 reference-space preview • native Megabonk font and button sprites appear in the APK',font=f(26),fill='#a99c86',anchor='mm')
img.save(Path(__file__).with_name('OB35-native-layout-preview.png'))

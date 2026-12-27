"""Check the exact reference-space keyboard/menu bounds and render a static preview.
Actual glyphs and button sprites are taken from the game at runtime, unavailable here.
"""
from PIL import Image,ImageDraw,ImageFont
from pathlib import Path
CARD_W,CARD_H=500,785
button_h,gap=52,10
checks=0
def check(pred,desc):
 global checks
 assert pred,desc;checks+=1

def box(y,h):return y,y+h
def no_overlap(rows):
 rows=sorted(rows)
 for i in range(len(rows)-1):check(rows[i][1]<=rows[i+1][0],f'overlap {rows[i]} {rows[i+1]}')
 for y1,y2 in rows:check(0<=y1<=y2<=CARD_H,f'out of bounds {y1},{y2}')
def button_rows(y,height,count):
 total=button_h*count+gap*(count-1)
 check(total<=height,f'{count} buttons overflow {height}')
 return [(y+(height-total)/2+i*(button_h+gap), y+(height-total)/2+i*(button_h+gap)+button_h) for i in range(count)]
header=[box(16,34),box(54,22),box(82,2)]
no_overlap(header+button_rows(170,390,4)+[box(580,24),box(608,48),box(660,38),box(710,52)])
no_overlap(header+[box(138,52),box(208,54)]+button_rows(290,142,2)+[box(470,74),box(700,52)])
for n in range(3,8):no_overlap(header+[box(90,195),box(292,30),box(323,2)]+button_rows(333,430,n))
no_overlap(header+button_rows(100,650,8))
no_overlap(header+[box(140,94),box(250,54)]+button_rows(330,142,2)+[box(500,74)])
check(6*28+5*3+12==195,'original members well')
for width,height,cutleft,cutright,cuttop,cutbottom in [(1920,1080,0,0,0,0),(1920,1200,0,0,0,0),(2400,1080,120,0,0,0),(2400,1080,0,120,0,0),(1600,720,60,0,0,0),(1080,2340,0,0,96,60),(1280,800,0,0,0,0),(854,480,40,0,0,0)]:
 scale=height/1080
 sw,sh=(width-cutleft-cutright)/scale,(height-cuttop-cutbottom)/scale
 factor=min(1.,sw/510,sh/795)
 check(CARD_W*factor*scale<=width-cutleft-cutright,'width clip')
 check(CARD_H*factor*scale<=height-cuttop-cutbottom,'height clip')
print(f'{checks} geometry checks passed: original lobby (3–7 buttons), options, landing, join and fallback; 8 resolutions/cutouts.')
# Approximate preview retaining source geometry/palette. Native font/button appearance differs.
sc=.70;panel_px=int(CARD_W*sc);h=int(CARD_H*sc);outer=40;gap_px=26
im=Image.new('RGB',(outer*2+4*panel_px+3*gap_px, h+120),'#0a0908');draw=ImageDraw.Draw(im)
def font(size,bold=False): return ImageFont.truetype('/usr/share/fonts/truetype/dejavu/DejaVuSans'+('-Bold' if bold else '')+'.ttf',int(size*sc))
def txt(x,y,t,size,color='#F2DFA6',bold=False,anchor='mm'):
 draw.text((x,y),t,font=font(size,bold),fill=color,anchor=anchor)
def panel(x,title,subtitle):
 draw.rectangle((x,42,x+panel_px,42+h),fill='#0a0908',outline='#5a4a34',width=2)
 draw.rectangle((x+3,45,x+panel_px-3,42+h-3),fill='#1b1714')
 txt(x+panel_px/2,42+(16+17)*sc,title,30, bold=True)
 txt(x+panel_px/2,42+(54+11)*sc,subtitle,18,'#a99c86')
 rule(x,82)
def rule(x,y): draw.line((int(x+35*sc),int(42+y*sc),int(x+465*sc),int(42+y*sc)),fill='#5a4a34',width=1)
def buttons(x,rows,labels):
 for (y1,y2),t in zip(rows,labels):
  center=x+panel_px/2; width=max(145,draw.textlength(t,font=font(30,True))+36)*1.0; top=42+y1*sc;bot=42+y2*sc
  draw.rounded_rectangle((center-width/2,top,center+width/2,bot),radius=4,fill='#38291d',outline='#947144',width=1)
  txt(center,(top+bot)/2,t,30,bold=True)
def inputbox(x,y,h,t,w=430):
 x1=x+(CARD_W-w)*sc/2;x2=x1+w*sc; y1=42+y*sc;y2=y1+h*sc
 draw.rectangle((x1,y1,x2,y2),fill='#2e2721',outline='#5a4a34')
 txt(x+panel_px/2,(y1+y2)/2,t,20,'#a99c86')
xs=[outer+i*(panel_px+gap_px) for i in range(4)]
panel(xs[0],'OmniBonk','Multiplayer');buttons(xs[0],button_rows(170,390,4),['Host','Join','Options','SafeMenu']);txt(xs[0]+panel_px/2,42+592*sc,'UDP port',18,'#a99c86');inputbox(xs[0],608,48,'27015',190);buttons(xs[0],[box(710,52)],['Back'])
panel(xs[1],'Join Lobby','OmniBonk');txt(xs[1]+panel_px/2,42+164*sc,'Enter host IP or invitation code',19);inputbox(xs[1],208,54,'LAN IP / invitation code');buttons(xs[1],button_rows(290,142,2),['Paste','Join']);buttons(xs[1],[box(700,52)],['Back'])
panel(xs[2],'Your Lobby','OmniBonk');x=xs[2];draw.rectangle((x+27*sc,42+90*sc,x+473*sc,42+285*sc),fill='#0e0c0a')
for row,name,ready in [(0,'Player (host) (you)','READY'),(1,'Friend','READY')]:
 top=42+(96+row*31)*sc;bottom=top+28*sc
 draw.rectangle((x+33*sc,top,x+467*sc,bottom),fill='#2e2721')
 txt(x+45*sc,(top+bottom)/2,name,19,'#fff099' if row==0 else '#ffffff',anchor='lm')
 txt(x+453*sc,(top+bottom)/2,ready,17,'#90ef90',anchor='rm')
for i,t in enumerate(['Share with your friend','LAN: 192.168.1.25','Internet: 203.0.113.8:27015'],2):txt(x+panel_px/2,42+(96+i*31+14)*sc,t,18,'#a99c86' if i==2 else '#f2dfa6')
txt(x+panel_px/2,42+307*sc,'Everyone is ready.',18,'#e8b94f');rule(x,323);buttons(x,button_rows(333,430,6),['Copy LAN','Copy Code','Not Ready','Start','Options','Leave Lobby'])
panel(xs[3],'Netplay Options','');buttons(xs[3],button_rows(100,650,8),['Saves: OFF','Shared XP: ON','No Proj. Cap: OFF','No Enemy Cap: OFF','Skip Chest Anim: OFF','Duo Shrines: ON','Endless: OFF','Back'])
txt(im.width/2,h+84,'Static reference-space preview • actual Megabonk button sprites and game font are cloned at runtime',22,'#a99c86')
im.save(Path(__file__).with_name('native-lobby-layout-preview.png'))

"""Battery fields and shared volume overlay drawing. No IPC or UI startup."""
import os
from pathlib import Path

def charge_values(op,payload):
    i={96:1,97:2}.get(op)
    if i is None or len(payload)<=i+5:return None
    return tuple(v if 1<=v<=100 else None for v in (payload[i],payload[i+1],payload[i+5]))

def with_case(cells,previous,now):
    if cells[2] is None and previous and 0<=now-previous[1]<43200:
        return (cells[0],cells[1],previous[0]),True
    return cells,False

def meter_image(style,volume,cells,scale=1,stale=False):
    def percent(i):
        value=cells[i]
        if value is None:return "—"
        return ("~" if i==2 and stale else "")+str(value)+"%"
    from PIL import Image,ImageDraw,ImageFont
    W,H=[(216,54),(274,38),(210,58),(224,55),(188,62),(206,49),(252,42),(190,58),(224,49),(210,52),(252,46)][style-1]
    k=4*scale
    p=lambda v:round(v*k)
    im=Image.new('RGBA',(p(W),p(H)))
    g=ImageDraw.Draw(im)
    fg='#F7FAFF'; dim='#a2b3d2';blue='#6da8ff';pink='#ff93bd';bg='#0a0e1a';rail='#273450'
    def box(x,y,w,h,r,c):
        g.rounded_rectangle(tuple(map(p,(x,y,x+w,y+h))),p(r),fill=c)
    fonts={}
    def txt(x,y,s,size=12,c=fg,bold=False,anchor='mm'):
        key=size,bold
        if key not in fonts:fonts[key]=ImageFont.truetype(str(Path(os.environ['SystemRoot'])/'Fonts')+'/' +('segoeuib' if bold else 'seguisb')+'.ttf',p(size))
        g.text((p(x),p(y-.7)),s,font=fonts[key],anchor=anchor,fill=c)
    def dot(x,y,r,c):g.ellipse(tuple(map(p,(x-r,y-r,x+r,y+r))),fill=c)
    def target(x,y,r):
        for a,c in [(1,blue),(.82,bg),(.62,fg),(.45,bg),(.24,pink)]:dot(x,y,r*a,c)
    def case(x,y,c):
        box(x-7,y-5,14,10,3,c);box(x-5.8,y-3.8,11.6,7.6,2,bg)
        box(x-6,y-1.6,12,1.1,0,c);dot(x,y+1.5,.9,c)
    def power(x,y,i,sz=12):
        v=cells[i]
        col=pink if v is not None and v<=20 else fg
        if i==2:case(x,y,dim)
        else:txt(x,y,'ЛП'[i],sz-1,blue,True)
        txt(x+10,y,percent(i),sz-1 if i==2 and stale else sz,col,False,'lm')
    if style==11:
        bg='#080a13';rail='#253356';pink='#ff8ebe';fg='#ffffff'
        box(0,0,W-.2,H-.2,12,'#416fff')
        box(1,1,W-2.2,H-2.2,11,bg)
        def blocks(x,y,n,pitch,width,h):
            num=round(volume*n/100)
            for j in range(n):
                col=rail if j>=num else pink if j==num-1 else '#589aff'
                box(x+j*pitch,y,width,h,1.25,col)
        target(19,15,9.5)
        txt(35,15,str(volume)+'%',14,fg,True,'lm')
        for j in range(3):
            box(77+j*55,8,1,14,0,rail)
            power(88+j*55,15,j,10)
        blocks(11.5,28,21,11,9,9)
        return im.resize((round(W*scale),round(H*scale)),Image.Resampling.LANCZOS)
    def line(x,y,w,h):
        box(x,y,w,h,h/2,rail)
        if volume:box(x,y,max(h,w*volume/100),h,h/2,blue)
    def bars(x,y,w,h,n):
        for i in range(n):
            pos=round(volume*n/100)
            box(x+i*w/n,y,w/n-2.2,h,1.5,rail if i>=pos else pink if i==pos-1 else blue)
    if style==6:
        bg='#edf3ff';fg='#111c33';blue='#205cdc';dim='#324c79';pink='#b31755';rail='#cbd7ec'
    if style==8:
        bg='#0c191c';blue='#60e3c2';rail='#224141';dim='#90c4ba'
    if style==10:
        blue='#b7a3ff';rail='#393152';bg='#17132a';dim='#c7b9fa'
    box(0,0,W-.3,H-.3,14 if style!=2 else 19,'#40537a')
    box(1,1,W-2.3,H-2.3,13 if style!=2 else 18,bg)
    pct=str(volume)+'%'
    if style==1:
        bars(14,12,143,9,15);txt(202,16,pct,14,fg,True,'rm')
        for i in range(3):power(20+63*i,38,i)
    if style==2:
        txt(15,19,pct,13,fg,True,'lm');line(54,17,45,4)
        for i in range(3):power(112+53*i,19,i,11)
    if style==3:
        target(23,18,9);txt(195,18,pct,14,fg,True,'rm')
        for j in range(27):
            h=(5,8,13,9,6,12,16,10,6)[j%9]
            box(41+j*4,18-h/2,2.4,h,1,blue if j<round(volume*.27) else rail)
        for i in range(3):power(19+61*i,41,i)
    if style==4:
        txt(14,16,pct,14,fg,True,'lm');line(58,14,151,4)
        for i in range(3):
            box(11+i*69,28,63,20,7,'#19233a')
            power(23+i*69,38,i,11)
    if style==5:
        g.arc(tuple(map(p,(10,10,52,52))),0,360,fill=rail,width=p(3))
        if volume:g.arc(tuple(map(p,(10,10,52,52))),-90,-90+volume*3.6,fill=blue,width=p(3))
        txt(31,31,pct,11,fg,True)
        for i in range(3):power(70,14+17*i,i,11)
        for i,v in enumerate(cells):
            box(121,12+17*i,53,4,2,rail)
            if v:box(121,12+17*i,max(4,53*v/100),4,2,pink if v<=20 else blue)
    if style==6:
        txt(13,17,pct,18,fg,True,'lm');line(61,14,131,5)
        for i in range(3):power(18+60*i,35,i,11)
    if style==7:
        target(19,21,10);txt(36,21,pct,14,fg,True,'lm')
        for i in range(3):
            box(77+i*55,12,1,18,0,rail)
            power(88+i*55,21,i,10)
        box(14,36,224,1.5,.7,rail)
        if volume:box(14,36,224*volume/100,1.5,.7,pink)
    if style==8:
        for i in range(3):
            cx=74+i*45
            box(cx-19,9,38,40,9,'#12292b')
            if i==2:case(cx,19,dim)
            else:txt(cx,19,'ЛП'[i],10,dim,True)
            txt(cx,35,percent(i),9 if i==2 and stale else 11,pink if cells[i] and cells[i]<=20 else fg)
        txt(29,25,pct,15,fg,True)
        for i in range(6):
            height=3+i*1.5
            box(13+5.5*i,43-height,3.8,height,1.2,blue if i<round(volume*.06) else rail)
    if style==9:
        txt(32,23,pct,15,fg,True)
        for i in range(3):
            cx=82+52*i
            g.arc(tuple(map(p,(cx-18,6,cx+18,42))),125,415,fill=rail,width=p(2))
            if cells[i]:g.arc(tuple(map(p,(cx-18,6,cx+18,42))),125,125+290*cells[i]/100,fill=pink if cells[i]<=20 else blue,width=p(2))
            txt(cx,23,percent(i),8 if i==2 and stale else 10,fg,True)
            if i==2:case(cx,39,dim)
            else:txt(cx,39,'ЛП'[i],9,dim,True)
        line(14,35,36,2)
    if style==10:
        for i in range(23):
            h=4+(i%4)*2
            box(14+6.3*i,16-h/2,3.6,h,1.5,blue if i<round(volume*.23) else rail)
        txt(197,16,pct,14,fg,True,'rm')
        for i in range(3):power(20+61*i,36,i,12)
    return im.resize((round(W*scale),round(H*scale)),Image.Resampling.LANCZOS)

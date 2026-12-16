"""Perceptual palette, diversity-aware assignment and preview."""
from PIL import Image, ImageDraw, ImageOps
import io, math, colorsys


def _hex(c): return '#%02x%02x%02x' % tuple(c)

def _lab(c):
    r,g,b = [(v/255/12.92 if v/255 <= .04045 else ((v/255+.055)/1.055)**2.4) for v in c]
    l=(.4122214708*r+.5363325363*g+.0514459929*b)**(1/3)
    m=(.2119034982*r+.6806995451*g+.1073969566*b)**(1/3)
    s=(.0883024619*r+.2817188376*g+.6299787005*b)**(1/3)
    return (.2104542553*l+.793617785*m-.0040720468*s,1.9779984951*l-2.428592205*m+.4505937099*s,.0259040371*l+.7827717662*m-.808675766*s)

def _dist(a,b): return math.dist(a,b)

def _bins(im, n=64):
    q=im.quantize(colors=n,method=Image.Quantize.FASTOCTREE); p=q.getpalette()
    return [(tuple(p[i*3:i*3+3]),k) for k,i in sorted(q.getcolors(),reverse=True)]

def _groups(im):
    total=im.width*im.height; groups=[]
    for c,n in _bins(im):
        lab=_lab(c)
        near=min(groups,key=lambda g:_dist(lab,g['lab']),default=None)
        if near and _dist(lab,near['lab'])<.085:
            near['n']+=n
        else: groups.append(dict(rgb=c,lab=lab,n=n))
    for g in groups:
        g['share']=g['n']/total
        L,a,b=g['lab']; g['score']=math.sqrt(g['share'])*(.5+min(1,math.hypot(a,b)*5))*(.5+.5*L)
    eligible=[g for g in groups if g['share']>=.003] or groups
    chosen=[max(eligible,key=lambda g:g['score'])]
    while len(chosen)<6:
        rest=[g for g in eligible if g not in chosen and min(_dist(g['lab'],p['lab']) for p in chosen)>=.095]
        if not rest: break
        chosen.append(max(rest,key=lambda g:g['score']*min(_dist(g['lab'],p['lab']) for p in chosen)))
    return chosen

# Weight guide: 100 local only; 80 mostly local; 60 balanced with
# reserved accents; 40 strong family diversity; 20 global priority;
# 0 maximum global diversity. At <=60 reserve all eligible families
# if enough lamps exist. Above 60 progressively reduce reservations.
def _family(c):
    L,a,b=_lab(c)
    if math.hypot(a,b)<.025: return 'neutral'
    hue=colorsys.rgb_to_hsv(*(v/255 for v in c))[0]*360
    for end,name in [(15,'red'),(45,'orange'),(70,'yellow'),(165,'green'),(200,'cyan'),(260,'blue'),(290,'purple'),(345,'magenta')]:
        if hue<end: return name
    return 'red'


def _spatial_costs(im, groups, rows):
    # Use actual pixel locations, not just the color at the lamp position.
    small=im.copy(); small.thumbnail((160,160),Image.Resampling.BOX)
    w,h=small.size
    families={g['family'] for g in groups}
    points={f:[] for f in families}
    for i,c in enumerate(small.getdata()):
        f=_family(c)
        if f in points: points[f].append((i%w/max(1,w-1),i//w/max(1,h-1)))
    return [{f:min((math.hypot(x/100-u,y/100-v) for u,v in pts),default=1.5) for f,pts in points.items()} for _,x,y,*_ in rows]


def calculate(path, lamps, position_weight=60):
    weight=max(0,min(100,float(position_weight)))/100
    with Image.open(path) as src:
        src.load(); im=ImageOps.exif_transpose(src).convert('RGB')
    im.thumbnail((640,640),Image.Resampling.LANCZOS); w,h=im.size
    groups=_groups(im); rows=[]
    for i,lamp in enumerate(lamps,1):
        x,y=float(lamp['x']),float(lamp['y'])
        if not (0<=x<=100 and 0<=y<=100): raise ValueError('Invalid lamp coordinates')
        px,py=round(x*(w-1)/100),round(y*(h-1)/100)
        rx,ry=max(1,round(w*.06)),max(1,round(h*.06))
        region=im.crop((max(0,px-rx),max(0,py-ry),min(w,px+rx+1),min(h,py+ry+1)))
        def score(item):
            c,n=item; _,s,v=colorsys.rgb_to_hsv(*(k/255 for k in c)); return n*(.35+.65*s)*(.25+.75*v)
        local=max(_bins(region,16),key=score)[0]
        rows.append((lamp,x,y,px,py,local,_lab(local)))
    for g in groups: g['family']=_family(g['rgb'])
    families={}
    for j,g in enumerate(groups): families.setdefault(g['family'],[]).append(j)
    order=sorted(families,key=lambda f:sum(groups[j]['share'] for j in families[f]),reverse=True)
    spatial=_spatial_costs(im,groups,rows) if rows and weight<1 else []
    assigned=[min(range(len(groups)),key=lambda j:_dist(r[6],groups[j]['lab'])) for r in rows]
    capacity=min(len(rows),len(order))
    quota=capacity if weight<=.6 else max(1, round(capacity*(1-weight)/.4))
    if weight==1: quota=0
    reserved=set()
    # Reserve distinct families before any additional shades. Assign rare
    # accents first so dominant red cannot consume their nearest lamp.
    for family in reversed(order[:quota]):
        candidates=[i for i in range(len(rows)) if i not in reserved]
        i=min(candidates,key=lambda i:(spatial[i][family],min(_dist(rows[i][6],groups[j]['lab']) for j in families[family])))
        assigned[i]=min(families[family],key=lambda j:weight*_dist(rows[i][6],groups[j]['lab'])-(1-weight)*groups[j]['score'])
        reserved.add(i)
    # Remaining lamps favor local matches at high weights and unused shades
    # at low weights, without displacing any reserved family.
    used={assigned[i] for i in reserved}
    for i in range(len(rows)):
        if i in reserved: continue
        assigned[i]=min(range(len(groups)),key=lambda j:weight*_dist(rows[i][6],groups[j]['lab'])+(1-weight)*(.10*(j in used)-.08*groups[j]['score']))
        used.add(assigned[i])
    colors={}; preview=Image.new('RGB',(w,h+46),'#202020'); preview.paste(im,(0,0)); draw=ImageDraw.Draw(preview)
    for i,(lamp,x,y,px,py,local,lab) in enumerate(rows,1):
        anchor=groups[assigned[i-1]]['rgb']; ah,asat,av=colorsys.rgb_to_hsv(*(k/255 for k in anchor)); lh,ls,lv=colorsys.rgb_to_hsv(*(k/255 for k in local))
        if weight==1: result=local
        else:
            # Keep assigned hue; adapt value and saturation only for nearby colors.
            blend=weight*.5 if _family(local)==_family(anchor) and _dist(lab,_lab(anchor))<.12 else 0
            result=tuple(round(k*255) for k in colorsys.hsv_to_rgb(ah,asat*(1-blend)+ls*blend,av*(1-blend)+lv*blend))
        colors[lamp['entity_id']]={'x':x,'y':y,'rgb_color':list(result),'hex':_hex(result),'local_rgb':list(local),'global_rgb':list(anchor),'index':i,'color_family':_family(result),'reserved_family':i-1 in reserved}
        draw.ellipse((px-9,py-9,px+9,py+9),fill=result,outline='white',width=2)
        draw.text((min(max(px+10,0),max(0,w-18)),min(max(py-7,0),max(0,h-12))),str(i),fill='white',stroke_width=2,stroke_fill='black')
    for j,g in enumerate(groups):
        a=j*w//len(groups); b=(j+1)*w//len(groups); draw.rectangle((a,h+4,b-1,h+25),fill=g['rgb']); draw.text((a+2,h+28),_hex(g['rgb']),fill='white')
    buf=io.BytesIO(); preview.save(buf,format='PNG')
    return colors,[{'rgb_color':list(g['rgb']),'hex':_hex(g['rgb']),'share':round(g['share'],4),'color_family':g['family']} for g in groups],buf.getvalue()

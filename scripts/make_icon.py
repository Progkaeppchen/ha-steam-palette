"""Generate the original Steam Palette mechanical RGB mark as transparent PNGs."""
from pathlib import Path
import math
from PIL import Image, ImageDraw

SIZE = 1536
OUT = Path(__file__).resolve().parents[1] / "custom_components/steam_palette/brand"
OUT.mkdir(parents=True, exist_ok=True)
S = SIZE / 512
def pt(x, y):
    return int(x*S), int(y*S)
def bounds(x, y, r):
    return (*pt(x-r,y-r), *pt(x+r,y+r))

# Dark, neutral disc with a bright spectrum ring, legible at 32 px.
canvas = Image.new("RGBA", (SIZE, SIZE), (0,0,0,0))
d = ImageDraw.Draw(canvas)
d.ellipse(bounds(256,256,247), fill="#101825")
d.ellipse(bounds(256,256,235), fill="#162233")
d.ellipse(bounds(256,256,217), fill="#101825")
ring = Image.new("L", canvas.size)
rd = ImageDraw.Draw(ring)
rd.ellipse(bounds(256,256,244), fill=255)
rd.ellipse(bounds(256,256,228), fill=0)

# Deliberately distinct tricolour mechanical linkage rather than Valve's mark.
# The topology has three RGB joints and a large open colour-wheel joint.
link = Image.new("L", canvas.size)
ld = ImageDraw.Draw(link)
for a,b in [((128,344),(248,300)), ((248,300),(348,168))]:
    ld.line([pt(*a),pt(*b)],fill=255,width=int(58*S))
for x,y,r in [(128,344,41),(248,300,58),(348,168,91)]:
    ld.ellipse(bounds(x,y,r),fill=255)
for x,y,r in [(128,344,22),(248,300,32),(348,168,62)]:
    ld.ellipse(bounds(x,y,r),fill=0)
# The spectrum is continuous across the linked elements and outer ring.
stops = [(0.00,(255,53,102)),(.17,(255,107,48)),(.34,(255,211,62)),(.49,(81,226,123)),(.66,(22,205,251)),(.82,(80,120,255)),(1.0,(202,72,251))]
def color(v):
    v=max(0,min(1,v))
    for (a,c),(b,e) in zip(stops,stops[1:]):
        if v<=b:
            t=(v-a)/(b-a)
            return tuple(round(x+(y-x)*t) for x,y in zip(c,e))
    return stops[-1][1]
# Use a small gradient then upscale for compact, smooth rendering.
g=Image.new("RGB",(512,512))
g.putdata([color((x+511-y)/1022) for y in range(512) for x in range(512)])
g=g.resize(canvas.size,Image.Resampling.BICUBIC)
# Ring runs through the whole RGB spectrum.
r=Image.new("RGB",(512,512))
r.putdata([color(((math.atan2(y-255.5,x-255.5)+math.pi)/(2*math.pi))) for y in range(512) for x in range(512)])
r=r.resize(canvas.size,Image.Resampling.BICUBIC)
canvas.paste(r,(0,0),ring)
canvas.paste(g,(0,0),link)
# A tiny three-color palette inside the wheel makes the function recognizable.
d=ImageDraw.Draw(canvas)
for x,y,c in [(348,137,"#35d9f9"),(321,185,"#fa568d"),(375,185,"#ffd34d")]:
    d.ellipse(bounds(x,y,15),fill=c)
for dim, name in [(256,"icon.png"),(512,"icon@2x.png")]:
    canvas.resize((dim,dim),Image.Resampling.LANCZOS).save(OUT/name,optimize=True)

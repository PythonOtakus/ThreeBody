"""Bake a one-channel distance field in metres from the actual UE route table."""
from pathlib import Path
import re
import numpy as np
from PIL import Image

root = Path(__file__).resolve().parents[4]
source = (root/'Source/ThreeBody/Generated/ThreeBodyWorldData.cpp').read_text(encoding='utf8')
def rows(name):
    return source.split(' '+name+'[',1)[1].split('};',1)[0].splitlines()[1:]

# Same palace entry corrections as ThreeBodyPalaceLayout::Point.
anchors = {(662,-154):(659,-142), (598,-193):(585,-156)}
points = []
for row in rows('RoutePoints'):
    if '{' in row:
        p = tuple(map(float,re.findall(r'(-?\d+(?:\.\d+)?)f',row)[:2]))
        points.append(anchors.get(p,p))

step = 1536 / 4096
field = np.zeros((2048,4096),dtype='uint8')
def stamp(a,b,width):
    x,y=a
    dx,dy=b[0]-x,b[1]-y
    left,top=np.floor((np.minimum(a,b)+[760,376])/step).astype(int).clip(min=0)
    right,bottom=np.ceil((np.maximum(a,b)+[776,392])/step).astype(int)
    tile=field[top:bottom,left:right]
    v,u=np.ogrid[:tile.shape[0],:tile.shape[1]]
    u=(u+left+.5)*step-768-x
    v=(v+top+.5)*step-384-y
    t=np.clip((u*dx+v*dy)/max(.001,dx*dx+dy*dy),0,1)
    dist=np.hypot(u-t*dx,v-t*dy)
    np.maximum(tile,np.rint(255*np.clip(1-dist/width,0,1)).astype('uint8'),out=tile)

# A cubic arc joins the incident tangents. Bound the displacement at hard
# bends so the worn strip still reaches the authored clearance and markers.
def round_bends(segment,width):
    pts = np.asarray(segment,float)
    yield pts[0]
    for a,b,c in zip(pts,pts[1:],pts[2:]):
        u,v = b-a,c-b
        la,lb = np.linalg.norm(u),np.linalg.norm(v)
        if min(la,lb)<1e-4:
            yield b
            continue
        u,v = u/la,v/lb
        turn = np.linalg.norm(v-u)
        if turn<.06 or turn>1.97 or tuple(b)==(-157,109):
            yield b
            continue
        # Shared junctions and story anchors get a tighter radius.
        fixed = points.count(tuple(b))>1 or tuple(b) in [(-496,92),(-284,156),(452,-54),(659,-142)]
        reach = min(19.,.41*la,.41*lb)
        limit = min(1.05 if fixed else 3.25,width*.55)
        # A 0.42 handle ratio distributes curvature across the bend instead
        # of concentrating the heading change right at the waypoint.
        reach = min(reach,limit/(.2825*turn))
        spread = .42*reach
        start,end = b-u*reach,b+v*reach
        ctl1,ctl2 = b-u*spread,b+v*spread
        for t in np.linspace(0,1,max(9,int(2*reach)+1)):
            r = 1-t
            yield r**3*start+3*r*r*t*ctl1+3*r*t*t*ctl2+t**3*end
    yield pts[-1]

ridge_curve = None
for i,row in enumerate(rows('Routes')):
    if '{' not in row: continue
    first,count=map(int,row.rstrip(' ,').split(',')[-3:-1])
    segment=points[first:first+count]
    assert len(segment)==count
    width = 6.0 if i==0 else 4.0 if i<4 else 2.6
    curve = list(round_bends(segment,width))
    if '"altRidge"' in row:
        ridge_curve = np.array(curve)
    if '"unlockRidge"' in row:
        # The return path ends short of the ridge. Follow the existing
        # approach tangent through the gap without changing its unlock point.
        tip = np.array(segment[0],float)
        inward = tip - segment[1]
        inward /= np.linalg.norm(inward)
        offsets = ridge_curve - tip
        along = offsets @ inward
        cross = np.linalg.norm(offsets-along[:,None]*inward,axis=1)
        target = ridge_curve[np.argmin(cross + .16*np.abs(along-6) + 10*(along<0))]
        assert np.linalg.norm(target-tip)<10
        curve.insert(0,target)
    for a,b in zip(curve,curve[1:]):
        stamp(a,b,width)
    for x,y in segment:
        assert field[int((y+384)/step),int((x+768)/step)]>96, (x,y)
assert 0.007 < np.count_nonzero(field)/field.size < .09
out=root/'Stage/World/SurfaceNext/Trail/T_ChaogeTrailDistance.png'
out.parent.mkdir(exist_ok=True)
Image.fromarray(field).save(out)
print(len(points),np.count_nonzero(field),out)


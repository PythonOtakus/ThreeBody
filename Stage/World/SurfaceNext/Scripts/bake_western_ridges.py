"""Offline western ridge pass. Preserve the exported routes, props and water basins."""
import hashlib, re
from pathlib import Path
import numpy as np

root = Path(__file__).resolve().parents[4]
src = root/'Stage/World/SurfaceNext/Trail/chaoge-terrain-base.bin'
dest = root/'Content/Data/chaoge-terrain.bin'
assert hashlib.sha256(src.read_bytes()).hexdigest() == '1f8d6f12c618144f33f30cb35ff2db94068bff17ebfc543abe62f49e187f287a'
grid = np.fromfile(src,'<f4').reshape(257,513)
y,x = np.mgrid[-384:385:3,-768:769:3]
data = (root/'Source/ThreeBody/Generated/ThreeBodyWorldData.cpp').read_text('utf8')
def rows(k):
    return [line for line in data.split(' '+k+'[',1)[1].split('};',1)[0].splitlines()[1:] if '{' in line]
def points(k):
    return [tuple(map(float,re.findall(r'(-?\d+(?:\.\d+)?)f',r)[:2])) for r in rows(k)]
def ramp(v):
    a = np.clip(v,0,1)
    return a*a*(3-2*a)
def smooth(a,n):
    for _ in range(n):
        for axis in [0,1]:
            a = (np.roll(a,1,axis)+2*a+np.roll(a,-1,axis))*.25
    return a
weight = ramp((x+700)/75)*ramp((-290-x)/70)*ramp((y+240)/85)*ramp((115-y)/56)
trail = np.full(x.shape,1e4)
pts = points('RoutePoints')
for row in rows('Routes'):
    i,n = map(int,row.rstrip(' ,').split(',')[-3:-1])
    for (a,b),(c,d) in zip(pts[i:i+n-1],pts[i+1:i+n]):
        u,v = c-a,d-b
        t = np.clip(((x-a)*u+(y-b)*v)/max(.001,u*u+v*v),0,1)
        trail = np.minimum(trail,np.hypot(x-a-u*t,y-b-v*t))
weight *= ramp((trail-16)/16)
for key in ['Fires','WoodPickups','Trees','Boulders','Poles','StarSites','ScrollPickups']:
    for a,b in points(key):
        if -720<a<-270 and -260<b<135:
            weight *= ramp((np.hypot(x-a,y-b)-7)/9)
# Round terrace breaks and introduce two scales of wind-cut stone along the bedding.
rng = np.random.default_rng(12791)
def field(n):
    a=smooth(rng.standard_normal(grid.shape),n)
    return a/a.std()
bed = field(16)
fold = 1.0-np.abs(field(4))
mass = smooth(grid.astype(float),5)
slope = np.hypot(*np.gradient(mass,3))
relief = (.66*bed + .83*fold + .19*field(1))*ramp((slope+.04)/.36)
new = (grid+weight*np.clip(.90*(mass-grid)+relief,-4.,4.)).astype('<f4')
assert np.isfinite(new).all() and np.array_equal(grid[trail<=16],new[trail<=16])
# Fixed 144 m by 114 m comparison window above the torch bend.
for h in (grid,new):
    slope_window = h[100:139,83:132]
    print('B edges above 3 m',sum(np.count_nonzero(np.abs(np.diff(slope_window,axis=i))>3) for i in (0,1)))
print('modified',np.count_nonzero(new!=grid),'min trail distance',trail[new!=grid].min())
# Apply the opening saddle after the original western ridge sculpt.
import subprocess
ridges = new.tobytes()
payload = subprocess.run(['node',str(root/'Tools/frost_plain.cjs')],input=ridges,stdout=subprocess.PIPE,check=True).stdout
new = np.frombuffer(payload,'<f4').reshape(grid.shape)
assert np.isfinite(new).all() and np.array_equal(grid[trail<=8],new[trail<=8])
if dest.read_bytes() not in (src.read_bytes(),ridges,new.tobytes()):
    raise RuntimeError('Terrain changed independently. Compare before rebaking.')
dest.write_bytes(new.tobytes())


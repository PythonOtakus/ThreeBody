import pathlib,json,math
from mathutils import Vector,Quaternion
path=pathlib.Path('E:/Projects/ThreeBody/Saved/Stride')
raw=json.loads((path/'haulraw.json').read_text())
def V(f,b):return Vector(f[b][1][0])
def Q(f,b):
 x,y,z,w=f[b][1][1]
 return Quaternion((w,x,y,z))
def save(b,q):
 q.normalize()
 if baked and sum(i*j for i,j in zip(q,baked[-1][b][1][3:]+baked[-1][b][1][:3]))<0:q.negate()
 out[b]=[out[b][0],[q.x,q.y,q.z,q.w]]
baked=[]
ranges=[]
for i,f in enumerate(raw):
 out={b:x[0] for b,x in f.items()}
 root=V(f,'spine_01')
 twist=Quaternion((0,0,1),math.radians(24))
 save('spine_01',Q(f,'pelvis').inverted()@twist@Q(f,'spine_01'))
 save('neck_01',(twist@Q(f,'spine_05')).inverted()@Quaternion((0,0,1),math.radians(9))@Q(f,'neck_01'))
 travel=V(f,'head').y
 front=40+.62*travel
 for s in ['l','r']:
  a,b,c,d=['%s_%s'%(n,s) for n in ('upperarm','lowerarm','hand','clavicle')]
  ref=raw[0 if s=='l' else 34]
  for n in out:
   if n.endswith('_'+s) and n.startswith(('middle','index','pinky','ring','thumb')):out[n]=ref[n][0]
  axis=(V(ref,'index_01_'+s)-V(ref,'pinky_01_'+s)).normalized()
  turn=axis.rotation_difference(Vector((0,1,-.11)).normalized())
  palm=(V(ref,'middle_01_'+s)+V(ref,'middle_03_'+s))*.5
  offset=turn@(palm-V(ref,c))
  shoulder=root+twist@(V(f,a)-root)
  upper=(V(f,b)-V(f,a)).length
  lower=(V(f,c)-V(f,b)).length
  y=front if s=='l' else front-28
  target=Vector((-32,y,117-.11*y+.16*(V(f,'head').z-161)))-offset
  delta=target-shoulder
  maxY=math.sqrt(max(0,(upper+lower-1.8)**2-delta.x**2-delta.z**2))
  delta.y=max(-maxY,min(maxY,delta.y))
  wrist=shoulder+delta
  if s=='l':front=(wrist+offset).y
  ranges.append((s,front,delta.length-upper-lower))
  direction=delta.normalized()
  pole=Vector((.82 if s=='l' else -1,-.45,-.9))
  pole=(pole-direction*pole.dot(direction)).normalized()
  h=(upper**2-lower**2+delta.length**2)/(2*delta.length)
  elbow=shoulder+h*direction+math.sqrt(max(0,upper**2-h*h))*pole
  uq=(twist@(V(f,b)-V(f,a))).rotation_difference(elbow-shoulder)@twist@Q(f,a)
  lq=(twist@(V(f,c)-V(f,b))).rotation_difference(wrist-elbow)@twist@Q(f,b)
  save(a,(twist@Q(f,d)).inverted()@uq)
  save(b,uq.inverted()@lq)
  save(c,lq.inverted()@turn@Q(ref,c))
 baked.append(out)
print(min(x[1] for x in ranges),max(x[1] for x in ranges),max(x[2] for x in ranges))
(path/'haulkeys.json').write_text(json.dumps({'A_Guard_HaulGrip':baked+[baked[0]]}))


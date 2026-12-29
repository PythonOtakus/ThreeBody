import struct,json,pathlib,math
from mathutils import Vector,Matrix,Quaternion
path=pathlib.Path(__file__).resolve().parents[4]/'Saved'/'Stride'
f=(path/'UAL1.glb').read_bytes()
n=struct.unpack_from('<I',f,12)[0]
d=json.loads(f[20:20+n])
bones=d['nodes']
def access(i):
 a=d['accessors'][i]; v=d['bufferViews'][a['bufferView']]
 s={'VEC3':3,'VEC4':4,'SCALAR':1}[a['type']]
 return [struct.unpack_from('<'+'f'*s,f,28+n+v.get('byteOffset',0)+a.get('byteOffset',0)+k*v.get('byteStride',s*4)) for k in range(a['count'])]
def Q(r):return Quaternion((r[3],*r[:3])).normalized()
def sample(a=None,k=0):
 pose=[dict(x) for x in bones]
 if a:
  for c in a['channels']:
   t=c['target'];s=a['samplers'][c['sampler']]
   vals=access(s['output']); times=access(s['input'])
   t0=k/30
   j=max((j for j,i in enumerate(times) if i[0]<=t0+1.e-6),default=0)
   val=vals[j]
   if j+1<len(vals):
    b=min(1,max(0,(t0-times[j][0])/(times[j+1][0]-times[j][0])))
    if t['path']=='rotation':
     q=Q(val).slerp(Q(vals[j+1]),b)
     val=[q.x,q.y,q.z,q.w]
    else:val=Vector(val).lerp(Vector(vals[j+1]),b)
   pose[t['node']][t['path']]=val
 out={}
 def scan(i,m):
  b=pose[i];t=m@Matrix.Translation(Vector(b.get('translation',(0,0,0))))@Q(b.get('rotation',[0,0,0,1])).to_matrix().to_4x4()
  out[b['name'].lower()]=t
  for j in b.get('children',[]):scan(j,t)
 scan(len(bones)-1,Matrix.Identity(4))
 return out
ref=sample()
clips=[a for a in d['animations'] if 'Swim' in a['name']]
g=json.loads((path/'guardref.json').read_text())
parents={}
def chain(*ns):
 for parent,n in zip(ns,ns[1:]):parents[n]=parent
chain('root','pelvis','spine_01','spine_02','spine_03','spine_04','spine_05','neck_01','neck_02','head')
aim={}
for side in ('_l','_r'):
 chain('spine_05',*[n+side for n in ('clavicle','upperarm','lowerarm','hand')])
 chain('pelvis',*[n+side for n in ('thigh','calf','foot','ball')])
 for b,c in [('upperarm','lowerarm'),('lowerarm','hand'),('thigh','calf'),('calf','foot'),('foot','ball')]:aim[b+side]=c+side
axes=Matrix(((1,0,0),(0,0,1),(0,1,0)))
G={k:Vector(v[0]) for k,v in g.items()}
def p(s,n):return (axes@s[n].translation)*100
def rot(s,n):return (axes@s[n].to_3x3()@ref[n].to_3x3().transposed()@axes).to_quaternion()
aliases={'spine_01':'spine_01','spine_02':'spine_01','spine_03':'spine_02','spine_04':'spine_02','spine_05':'spine_03','neck_02':'neck_01'}
anims={}
for clip in clips:
 swim='Fwd' in clip['name']
 frames=[]
 for k in range(41 if swim else 101):
  src=sample(clip,k)
  world={'root':Quaternion()};points={'root':Vector()};out={}
  for b,parent in parents.items():
   q=rot(src,aliases.get(b,b))
   if b in aim:
    v=aim[b]
    align=(G[v]-G[b]).rotation_difference(p(ref,v)-p(ref,b))
    q=q@align
   elif b.startswith('hand'):
    q=q@(G[b]-G[parent]).rotation_difference(p(ref,b)-p(ref,parent))
   world[b]=q@Q(g[b][1])
   local=world[parent].inverted()@world[b]
   if frames and Q(frames[-1][b][1]).dot(local)<0:local.negate()
   pos=Q(g[parent][1]).inverted()@(G[b]-G[parent])
   if b=='pelvis':
    pos=p(src,b)
    pos.z+=133 if swim else 118
   points[b]=points[parent]+world[parent]@pos
   out[b]=[list(pos),[local.x,local.y,local.z,local.w]]
  if k%20==0:print('frame',k,[(n,tuple(round(i) for i in points[n])) for n in ['pelvis','head','hand_l','foot_r']])
  frames.append(out)
 frames[-1]=frames[0]
 anims['A_Guard_Swim' if swim else 'A_Guard_Tread']=frames
(path/'swimtracks.json').write_text(json.dumps(anims))





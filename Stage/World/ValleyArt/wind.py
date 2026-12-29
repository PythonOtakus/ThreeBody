from pathlib import Path
import numpy as np
from PIL import Image
# Periodic short wind-wave slope spectrum, integrated to a tangent-space normal tile.
n=1024
x,y=np.meshgrid(np.fft.fftfreq(n)*n,np.fft.fftfreq(n)*n)
k=np.maximum(np.hypot(x,y),.01)
spectral=np.exp(-((9/k)**2)-(k/188)**2)*(0.055+((x*.34+y*.94)/k)**4)/k**4.1
h=np.fft.fft2(np.random.default_rng(5126).normal(size=(n,n)))*np.sqrt(spectral)
s=np.stack([np.fft.ifft2(1j*a*h).real for a in (x,y)],axis=-1)
s*=.145/s.std()
v=np.dstack([s,np.ones_like(k)])
v/=np.linalg.norm(v,axis=-1)[:,:,None]
Image.fromarray(np.uint8(np.clip(v*127.5+127.5,0,255))).save(Path(__file__).with_name('T_LakeRipples_N.png'))

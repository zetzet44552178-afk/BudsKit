import sys,subprocess as sp,hashlib,json
from pathlib import Path

import numpy as np
import os,sys
ff=os.environ.get('FFMPEG','ffmpeg')
files=[Path(x) for x in sys.argv[1:]]
def run(*a):
 return sp.run([ff,'-v','error','-xerror','-nostdin',*a],stdout=sp.PIPE,check=True).stdout
N=2048
w=np.hanning(N).astype('f')
def analyze(raw):
 x=np.frombuffer(raw,'<i2').reshape(-1,2)
 x=x[:len(x)//N*N].reshape(-1,N,2)
 powers=[]
 for i in range(0,len(x),256):
  s=np.fft.rfft(x[i:i+256]*w[None,:,None]/32768,axis=1)
  powers.append((abs(s[:,:1024])**2).reshape(len(s),256,4,2).sum((2,3))/(N*w.dot(w)))
 p=np.concatenate(powers)
 rms=p.sum(1)
 p=p[rms>max(1e-7,np.percentile(rms,90)*.001)]
 db=lambda t:10*np.log10(1e-16+t)
 q=db(np.percentile(p,95,axis=0))
 return q.round(1).tolist(),db(np.array([a.mean(0) for a in np.array_split(p,300)])).clip(-115,0).round().astype(int).tolist()
for i,f in enumerate(files):
 h=f.open('rb').read(42)
 if len(h)<42 or h[:4]!=b'fLaC':raise ValueError('Expected FLAC')
 n=int.from_bytes(h[18:26],'big')
 if n>>44!=44100 or (n>>36)&31!=15 or (n>>41)&7!=1 or n%(1<<36)<93*44100:raise ValueError('Expected stereo 16-bit 44.1 kHz FLAC >=93s')
 d=dict(name="Трек "+str(i+1),sec=round((n%(1<<36))/44100),data=[])
 for k in (0,160,320):
  src=f
  if k:
   src=Path('work')/('control'+str(k)+'.mp3')
   run('-y','-i',f,'-map','0:a:0','-map_metadata','-1','-c:a','libmp3lame','-b:a',str(k)+'k',src)
  raw=run('-i',src,'-map','0:a:0','-f','s16le','-')
  if not k:
   d['md5']=hashlib.md5(raw).digest()==h[26:42]
   d['length']=len(raw)==4*(n%(1<<36))
  q,img=analyze(raw)
  del raw
  d['data'].append([q,img])
  print(i,k,d['md5'],d['length'],flush=True)
 Path('work/spec%d.json'%i).write_text(json.dumps(d))

import sys,subprocess as sp,base64,json,re
from pathlib import Path

import numpy as np
import os,sys
ff=os.environ.get('FFMPEG','ffmpeg')
files=[Path(x) for x in sys.argv[1:]]
def run(*a,raw=None):
 return sp.run([ff,'-hide_banner','-nostats','-y',*a],input=raw,stdout=sp.PIPE,stderr=sp.PIPE,check=True)
def decode(f):return np.frombuffer(run('-i',f,'-map','0:a:0','-f','f32le','-').stdout,'<f4').reshape(-1,2)
def pcm(x,*a):return run('-f','f32le','-ar','44100','-ac','2','-i','-',*a,raw=x.astype('<f4').tobytes())
def loud(x):return float(re.findall(r'I:\s+(-?[\d.]+) LUFS',pcm(x,'-af','ebur128','-f','null','-').stderr.decode(errors='replace'))[-1])
tracks=[]
for i,f in enumerate(files):
 title='Трек '+str(i+1)
 x=decode(f);R=44100
 # Select a busy three-second passage containing both upper treble and transients.
 scores=[]
 for t in range(12,len(x)//R-10):
  chunk=x[t*R:(t+3)*R:3]
  z=x[t*R:t*R+128*1024].reshape(128,1024,2)
  power=(abs(np.fft.rfft(z*np.hanning(1024)[None,:,None],axis=1))**2).mean(2)
  h=power[:,215:440].sum(1)
  score=np.percentile(h,85)*(1+np.mean(abs(np.diff(h)))/(h.mean()+1e-8))/(power.sum(1).mean()+1)**.55
  scores.append((score,t))
 t=max(scores)[1];buf=x[(t-2)*R:(t+5)*R];clips=[]
 for k in [0,64,96,128,160,320]:
  if k:
   p='work/ladder.mp3'
   pcm(buf,'-c:a','libmp3lame','-b:a',str(k)+'k','-ar','44100',p)
   y=decode(p);assert y.shape==buf.shape
  else:y=buf
  y=y[2*R:5*R].copy()
  y[:441]*=np.linspace(0,1,441)[:,None];y[-441:]*=np.linspace(1,0,441)[:,None]
  y*=10**((-19-loud(y))/20)
  if not np.isfinite(y).all() or abs(y).max()>=1:raise ValueError("Choose a different recording (silent or high peak)")
  q=np.round(y*32767).astype('<i2')
  print(i,t,k,loud(q/32768),flush=True)
  clips.append(base64.b64encode(q.tobytes()).decode())
 tracks.append(dict(title=title,time='%d:%02d'%(t//60,t%60),clips=clips))
Path('work/ladder.json').write_text(json.dumps(tracks))

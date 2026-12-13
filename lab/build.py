from pathlib import Path
import subprocess as sp,re,base64,json,array,math
import os,sys
ff=os.environ.get('FFMPEG','ffmpeg')
files=[Path(x) for x in sys.argv[1:]]
def run(*a):
 p=sp.run([ff,'-hide_banner','-nostats','-y',*a],capture_output=True,check=True)
 return p.stderr.decode(errors='replace')

f=files[0]
run('-ss','60','-i',f,'-t','32','-c:a','pcm_s16le','work/ref.wav')
data=[];levels=[];peaks=[]
for k in [0,160,320]:
 src='work/ref.wav'
 if k:
  src='work/%s.mp3'%k
  run('-i','work/ref.wav','-c:a','libmp3lame','-b:a',str(k)+'k',src)
  print(k,Path(src).stat().st_size/4000)
 log=run('-i',src,'-af','ebur128=peak=true','-f','null','-')
 levels.append(float(re.findall(r'I: +(-?[0-9.]+) LUFS',log)[-1]))
 peaks.append(float(re.findall(r'Peak: +(-?[0-9.]+) dBFS',log)[-1]))
 run('-i',src,'-f','f32le','work/tmp.raw')
 s=array.array('f',Path('work/tmp.raw').read_bytes());assert len(s)==44100*64
 if not k:ref=s
 else:
  def corr(d):return sum(ref[i]*s[i+d*2] for i in range(50000,250000,26))
  print('offset',max(range(-100,101),key=corr))
 data.append(src)
print(levels,peaks)
target=min(-16,min(l-p-1.5 for l,p in zip(levels,peaks)))
out=[]
for i,src in enumerate(data):
 dest='work/ab%d.wav'%i
 run('-i',src,'-af',f'volume={target-levels[i]}dB','-map_metadata','-1','-c:a','pcm_s16le',dest)
 print(run('-i',dest,'-af','ebur128=peak=true','-f','null','-').split('Summary:')[-1][-300:])
 out.append(base64.b64encode(Path(dest).read_bytes()[-44100*32*4:]).decode())
Path('work/audio.json').write_text(json.dumps(out))

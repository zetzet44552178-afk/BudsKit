import ast,sys,subprocess,os,json
from pathlib import Path
src=Path(__file__).with_name('BudsVoice.pyw').read_text(encoding="utf-8")
import runpy
if not __debug__:raise SystemExit("Run tests without -O")
ADDRESS="TEST-BUDS"
_meter=runpy.run_path(str(Path(__file__).with_name("meter.py")))
meter_image,charge_values,with_case=(_meter[k] for k in ("meter_image","charge_values","with_case"))
tree=ast.parse(src)
for node in tree.body:
 if getattr(node,"name","") in ("media_event","should_pause","AutoConnect","play_delay","meter_image","charge_values","with_case") or (isinstance(node,ast.Assign) and getattr(node.targets[0],"id","") in ("PROFILE","STAGE","MEDIA_COMMAND")):
  exec(ast.get_source_segment(src,node))
s=dict(active_profile=PROFILE,profiles=[dict(name=PROFILE,device_address=ADDRESS)],adapter=dict(adapters=[dict(vid=3034,pid=42792,driver='winusb')]),settings=dict(auto_reconnect=True,setup_done=True))
ready=dict(state='idle',message=dict(key='status.ready'))
live=dict(state='streaming',profile=PROFILE,volume=100)
def observed(a,pid,st,now):
    s["stream"]=st
    a.observe(pid,st,now)
    return a.request(s,now)
a=AutoConnect()
assert not observed(a,1,live,0)
assert not observed(a,1,ready,10)
assert not observed(a,1,ready,90) # manual disconnect
assert not observed(a,2,ready,91)
assert not observed(a,2,ready,95)
assert not observed(a,2,ready,102)
lost=dict(state="idle",message=dict(key="status.device_unreachable"))
assert not observed(a,2,lost,120)
assert not observed(a,2,lost,159)
assert not observed(a,2,live,200)
assert not observed(a,2,lost,201)
assert not observed(a,2,live,216)
assert not observed(a,2,live,600)
assert not observed(a,3,ready,700)
s["settings"]["auto_reconnect"]=False
assert not observed(a,3,ready,705)
s["settings"]["auto_reconnect"]=True
s["active_profile"]="other"
assert not observed(a,4,ready,800)
assert not observed(a,4,ready,810)
print("OK: 16 assertions, no stream writes")
for name in [PROFILE,STAGE]:
    s["active_profile"]=name
    if name==STAGE:s["profiles"].append(dict(name=STAGE,app_exe="BudsStage.exe",device_address=ADDRESS))
    a=AutoConnect()
    wake=dict(state="connecting",profile=name,message=dict(key="status.reconnect_attempt",args=["1","3"]))
    assert not observed(a,1,wake,0)
    assert not observed(a,1,wake,9)
    assert observed(a,1,wake,11) and a.target==name
    assert not observed(a,1,wake,12)
    assert not observed(a,1,wake,45)
    assert not observed(a,1,live,46)
    assert not observed(a,1,wake,50)
    assert not observed(a,1,live,59)
    assert not observed(a,1,live,62)
    assert not observed(a,1,ready,90)
print("20 additional checks passed")
s["active_profile"]=PROFILE
case=dict(state="idle",message=dict(key="status.device_off"))
for mode in (PROFILE,STAGE):
 s["active_profile"]=mode
 a=AutoConnect()
 assert not observed(a,1,live,0)
 assert not observed(a,1,case,1)
 assert not observed(a,1,case,6.99)
 assert not observed(a,1,case,7) and a.due is None
 assert not observed(a,1,case,62)
 assert not observed(a,1,ready,64)
 assert not observed(a,1,ready,100)
 assert not observed(a,1,case,101)
 assert not observed(a,1,live,108)
 assert not observed(a,1,live,240)
for f in ("scanning","le_scanning","v1_running"):
 a=AutoConnect()
 s[f]=True
 observed(a,1,case,1)
 assert not observed(a,1,case,25)
 s[f]=False
assert should_pause(live,case,{PROFILE})
assert not should_pause(live,ready,{PROFILE})
assert not should_pause(live,case,{"other"})
for key in ("play","pause","next","previous","stop"):
 e=dict(button=key,pressed=True)
 assert media_event(e,live,{PROFILE},False)==key
 assert not media_event(e,live,{PROFILE},True)
 assert not media_event(e,live,{"other"},False)
 assert not media_event(e,case,{PROFILE},False)
 assert not media_event(dict(button=key,pressed=False),live,{PROFILE},False)
print("51 additional checks OK")
mock="""
$session=[pscustomobject]@{}
$session|Add-Member ScriptMethod GetPlaybackInfo {[pscustomobject]@{PlaybackStatus=$env:BUDS_MOCK;Controls=[pscustomobject]@{IsPauseEnabled=$true;IsPlayEnabled=$true;IsNextEnabled=$true;IsPreviousEnabled=$true;IsStopEnabled=$true}}}
$session|Add-Member ScriptMethod TryPauseAsync {$global:method='pause';$true}
$session|Add-Member ScriptMethod TryPlayAsync {$global:method='play';$true}
$session|Add-Member ScriptMethod TrySkipNextAsync {$global:method='next';$true}
$session|Add-Member ScriptMethod TrySkipPreviousAsync {$global:method='previous';$true}
$session|Add-Member ScriptMethod TryStopAsync {$global:method='stop';$true}
$m=[pscustomobject]@{Current=$session}
$m|Add-Member ScriptMethod GetCurrentSession {$this.Current}
$m|Add-Member ScriptMethod GetSessions {$this.Current}
function Read-BudsOperation($op,$type){$op}
& {
"""+MEDIA_COMMAND[MEDIA_COMMAND.index('$action='):]+"""
}
'method='+$global:method
"""
for action,state,want in [('pause','Playing','pause'),('pause','Paused',''),('case','Playing','pause'),('case','Paused',''),('play','Playing',''),('play','Paused','play'),('stop','Playing','stop'),('next','Playing','next'),('previous','Playing','previous')]:
 p=subprocess.run([str(Path(os.environ['SystemRoot'])/'System32/WindowsPowerShell/v1.0/powershell.exe'),'-NoProfile','-NonInteractive','-Command',mock],capture_output=True,timeout=15,env=dict(os.environ,BUDS_MOCK=state,BUDS_MEDIA_ACTION=action))
 assert p.returncode==0 and not p.stderr and p.stdout.strip().endswith(('method='+want).encode()),(p.stdout,p.stderr)
 print(state,action,'->',want or 'no-op')

a=AutoConnect()
a.observe(1,case,0)
assert a.due is None
assert not a.link_arrived('unrelated',2)
assert not a.link_arrived('HCI ACL connection established to another device',3)
assert a.link_arrived('HCI ACL connection established to '+ADDRESS,4)
assert a.due==5.5
assert not observed(a,1,live,5)
assert not a.link_arrived('HCI ACL connection established to '+ADDRESS,6)
assert not observed(a,1,ready,7)
assert not a.link_arrived('HCI ACL connection established to '+ADDRESS,9)
assert not observed(a,1,ready,40)
print('10 link event checks passed')


s['active_profile']=PROFILE
a=AutoConnect()
assert not observed(a,1,case,0)
assert not observed(a,1,case,5.45)
assert a.link_arrived('HCI ACL connection established to '+ADDRESS,5.5)
assert not observed(a,1,dict(state='connecting',profile=PROFILE,message=dict(key='status.device_back')),6.03)
assert a.due is None
assert not observed(a,1,live,22)
assert not observed(a,1,case,30)
assert not a.request(s,91,queued=True)
assert a.due is None
assert not observed(a,1,live,91.1)
assert a.due is None
print('11 race checks OK')


retry=dict(state='connecting',profile=PROFILE,message=dict(key='status.connecting_retry'))
for key in ('hid_host','shared_radio_enabled','plain'):
 a=AutoConnect()
 s['settings'][key]=True
 assert not observed(a,1,live,0)
 assert not observed(a,1,retry,10)
 assert a.due is None
 a.link_arrived('connection attempt 1/3 failed (LinkLost), trying again',30)
 assert not observed(a,1,retry,30)
 assert not observed(a,1,retry,34)
 assert observed(a,1,retry,36)==(key=='plain')
 assert a.restart==(key=='plain')
 assert not observed(a,1,retry,37)
 s['settings'][key]=False
assert not observed(a,1,retry,44)
assert not observed(a,1,live,48)
wake['profile']=PROFILE
assert not observed(a,1,wake,60)
assert not observed(a,1,wake,72)
print('28 recovery checks OK')


for name in (PROFILE,STAGE):
 s['active_profile']=name
 wake['profile']=name
 for event in ('authentication complete','encryption on','signaling connection established','codec configured',None):
  a=AutoConnect()
  assert not observed(a,1,wake,0)
  a.link_arrived('reconnecting to '+ADDRESS,3.05)
  assert not observed(a,1,wake,4.5)
  if event:
   a.link_arrived(event+' (test)',4.52)
   assert not observed(a,1,wake,5)
   assert not observed(a,1,live,6)
  else:
   assert observed(a,1,wake,4.6) and a.restart
   assert not observed(a,1,wake,10)
 a=AutoConnect()
 err=dict(state='error',profile=name,message=dict(key='error.codec_configure'))
 assert not observed(a,1,err,0)
 assert observed(a,1,err,3) and not a.restart and a.target==name
 assert not observed(a,1,err,4)
 assert not observed(a,1,err,30)
 assert not observed(a,1,live,31)
 assert not observed(a,1,err,32)
 assert not observed(a,1,ready,34)
 assert not observed(a,1,ready,45)
print("Handshake and codec recovery OK")

for name in (PROFILE,STAGE):
 s['active_profile']=name
 a=AutoConnect()
 assert not observed(a,1,case,0)
 assert a.link_arrived('HCI ACL connection established to '+ADDRESS,5.98)
 assert not observed(a,1,case,6.01)
 assert not observed(a,1,live,6.75)
 assert a.due is None
 a=AutoConnect()
 assert not observed(a,1,case,0)
 assert not observed(a,1,case,6) and a.due is None
 assert not observed(a,1,case,7)
 assert not observed(a,1,case,65)
 assert a.due is None
print('Case fallback checks passed')

# Two sessions, Chrome is current. No actual player operations.
dual=mock.replace('$session=[pscustomobject]@{}', '$session=[pscustomobject]@{SourceAppUserModelId="Chrome"}').replace('$m=[pscustomobject]',"""
$music=[pscustomobject]@{SourceAppUserModelId=$env:TEST_APP}
$music|Add-Member ScriptMethod GetPlaybackInfo {[pscustomobject]@{PlaybackStatus=$env:TEST_STATE;Controls=[pscustomobject]@{IsPlayEnabled=($env:TEST_ENABLED -eq 'yes');IsPauseEnabled=$true}}}
$music|Add-Member ScriptMethod TryPlayAsync {$global:method='spotify';$true}
$music|Add-Member ScriptMethod TryPauseAsync {$global:method='pause-music';$true}
$m=[pscustomobject]""").replace('GetSessions {$this.Current}', 'GetSessions {$this.Current;$music}')
for act,chrome,app,music,enabled,want in [
 ('play','Paused','Spotify.exe','Paused','yes','spotify'),
 ('play','Paused','SpotifyAB.SpotifyMusic_test!Spotify','Stopped','yes','spotify'),
 ('play','Playing','Spotify.exe','Paused','yes',''),
 ('play','Paused','Spotify.exe','Playing','yes',''),
 ('play','Paused','Spotify.exe','Paused','no',''),
 ('play','Paused','Other','Paused','yes','play'),
 ('case','Paused','Spotify.exe','Paused','yes',''),
 ('case','Paused','Spotify.exe','Playing','yes','pause-music'),
 ('pause','Paused','Spotify.exe','Paused','yes','')]:
 p=subprocess.run([str(Path(os.environ['SystemRoot'])/'System32/WindowsPowerShell/v1.0/powershell.exe'),'-NoProfile','-NonInteractive','-Command',dual],capture_output=True,timeout=15,env=dict(os.environ,BUDS_MOCK=chrome,BUDS_MEDIA_ACTION=act,TEST_APP=app,TEST_STATE=music,TEST_ENABLED=enabled))
 assert p.returncode==0 and not p.stderr and p.stdout.strip().endswith(('method='+want).encode()),(p.stdout,p.stderr)
print('Multi-session checks OK')

assert play_delay(True)==0
assert play_delay(None)==120
assert play_delay(False)==120

for name in (PROFILE,STAGE):
 s['active_profile']=name
 for state in (case,lost,dict(state='error',message=dict(key='error.connect_no_answer')),dict(state='error',message=dict(key='error.reconnect_failed'))):
  a=AutoConnect()
  link='HCI ACL connection established to '+ADDRESS
  for t in (0,6,9,15,35,80,150,3600,86400):
   assert not observed(a,1,state,t) and a.due is None
  assert a.link_arrived(link,86401)
  a.link_arrived('HCI disconnection (handle 1)',86402)
  assert not observed(a,1,state,86403)
  assert a.link_arrived(link,86404)
  assert observed(a,1,state,86407) and a.target==name
  assert not observed(a,1,state,86410)
  assert a.link_arrived(link,86411)
  assert not observed(a,1,state,86420)
  assert a.link_arrived(link,86421)
  assert not a.request(s,86423,queued=True)
  assert not observed(a,1,state,86425)
print('Phone handoff checks passed')

assert charge_values(97,bytes([0,0,85,91,0,0,0,45]))==(85,91,45)
assert charge_values(96,bytes([0,1,100,0,0,0,101]))==(1,100,None)
assert charge_values(97,bytes(7)) is None
assert charge_values(96,bytes([0,0,255,0,0,0,0]))==(None,None,None)
assert charge_values(100,bytes(10)) is None
for style in range(1,12):
 for vol,cells in ((0,(None,None,None)),(99,(1,99,20)),(100,(100,100,100))):
  im=meter_image(style,vol,cells,1.25)
  assert im.width<350 and im.height<80 and im.getpixel((0,0))[3]<10
print('Battery display OK')

assert with_case((2,3,None),None,10)==((2,3,None),False)
assert with_case((2,3,None),(89,1),10)==((2,3,89),True)
assert with_case((2,3,90),(89,1),10)==((2,3,90),False)
assert with_case((2,3,None),(89,1),43201)==((2,3,None),False)
for i in range(1,12):
 assert meter_image(i,100,(100,100,100),1,True).width<=274

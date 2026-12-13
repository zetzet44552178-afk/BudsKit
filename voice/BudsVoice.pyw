"""Keep Samsung's management channel open while BlueCaster streams to these Buds.
No microphone, audio processing, network connections or simulated key presses.
Run with Python 3 on Windows. Use --stop to close the helper for this session.
"""
import base64
import binascii
import ctypes as c
import json
import os
from pathlib import Path
import re
import struct
import subprocess
import sys
import time
import queue
import threading

ADDRESS = os.environ.get("BUDS_ADDRESS","").strip().upper()
if "--stop" not in sys.argv and not re.fullmatch(r"(?:[0-9A-F]{2}:){5}[0-9A-F]{2}",ADDRESS):
    raise SystemExit("Set BUDS_ADDRESS as described in README")
SERVICE = "2e73a4ad-332d-41fc-90e2-16bef06523f2"
root = Path(os.environ["SystemRoot"]) / "System32"
user = subprocess.check_output([str(root/"whoami.exe"), "/user", "/fo", "csv", "/nh"],
                               creationflags=subprocess.CREATE_NO_WINDOW)
sid = re.search(rb"S-1-[0-9-]+", user).group().decode()
pipe = r"\\.\pipe\bluecaster-" + sid
kernel = c.WinDLL("kernel32", use_last_error=True)
kernel.CreateEventW.restype = c.c_void_p
event = c.c_void_p(kernel.CreateEventW(None, True, False, "Local\\BudsVoice-" + sid))
duplicate = c.get_last_error() == 183
if not event.value:
    raise c.WinError()
opt = c.c_void_p(kernel.CreateEventW(None,False,False,"Local\\BudsVoiceDynamic-"+sid))
if not opt.value:
    raise c.WinError()
if "--stop" in sys.argv:
    kernel.SetEvent(event)
    sys.exit()
if "--dynamic" in sys.argv:
    kernel.SetEvent(opt)
if duplicate:
    sys.exit()

folder = Path(os.environ["LOCALAPPDATA"])/"BudsVoice"
folder.mkdir(exist_ok=True)
def status(**fields):
    # Keep only the latest diagnostic status, never audio or raw device packets.
    try:
        (folder/"status.json").write_text(json.dumps(dict(time=time.strftime("%F %T"), **fields)),encoding="utf-8")
    except OSError:
        pass

def frames(buf):
    while len(buf)>=7:
        if buf[0]!=253:
            del buf[0]
            continue
        n=4+(int.from_bytes(buf[1:3],"little")&1023)
        if n>len(buf): return
        pkt=bytes(buf[:n])
        del buf[:n]
        if n>=7 and pkt[-1]==221 and binascii.crc_hqx(pkt[3:-3],0)==int.from_bytes(pkt[-3:-1],"little"):
            yield pkt[3],pkt[4:-3]

def dynamic_packet():
    # Samsung EQUALIZER (134), preset 3. Never writes the custom bands.
    body=bytes([134,3])
    return base64.b64encode(bytes([253,4,0])+body+struct.pack("<H",binascii.crc_hqx(body,0))+bytes([221])).decode()

def stopped(ms=0):
    return kernel.WaitForSingleObject(event, ms) == 0

def send(f, **msg):
    raw = json.dumps(msg).encode()
    packet = struct.pack("<I", len(raw)) + raw
    if f.write(packet) != len(packet):
        raise OSError("Incomplete write")

def read(f, n):
    data = bytearray()
    deadline = time.monotonic() + 10
    while len(data) < n:
        part = f.read(n-len(data))
        if not part or time.monotonic() > deadline:
            raise OSError("Disconnected")
        data.extend(part)
    return data

PROFILE = "Galaxy Buds4 Pro | SSC"
STAGE = "BudsStage | Buds4 SSC 96"
levels = queue.SimpleQueue()

import runpy
_meter = runpy.run_path(str(Path(__file__).with_name("meter.py")))
meter_image = _meter["meter_image"]
charge_values = _meter["charge_values"]
with_case = _meter["with_case"]

last_case=None
battery_cells=(None,None,None)

def display():
    """Topmost non-activating volume readout. Never sets a volume or reads keys."""
    import tkinter as tk
    from ctypes import wintypes as wt
    user32 = c.WinDLL("user32")
    user32.SetThreadDpiAwarenessContext(c.c_void_p(-4))
    user32.GetAncestor.restype = wt.HWND
    root = tk.Tk()
    root.withdraw()
    win = tk.Toplevel(root)
    win.title("BudsVoice · Громкость")
    win.overrideredirect(True)
    win.attributes("-transparentcolor","#ff00ff")
    win.configure(bg="#ff00ff")
    dpi = max(1,win.winfo_fpixels("1i")/96)
    def px(x):return round(dpi*x)
    from PIL import ImageTk
    label=tk.Label(win,bg="#ff00ff",bd=0,highlightthickness=0,padx=0,pady=0)
    label.pack()
    win.geometry("1x1+0+0")
    def draw(value):
        try:style=int((folder/"meter-style.txt").read_text("ascii"))
        except (OSError,ValueError):style=11
        if not 1<=style<=11:style=11
        cells,stale=with_case(battery_cells,last_case,time.monotonic())
        im=meter_image(style,round(value*100/127),cells,dpi,stale)
        im.putalpha(im.getchannel("A").point(lambda a:255 if a>=128 else 0))
        label.photo=ImageTk.PhotoImage(im,master=win)
        label.configure(image=label.photo)
        win.geometry(f"{im.width}x{im.height}")
        return im.size
    win.attributes("-alpha",0.0)
    win.update_idletasks()
    handle=wt.HWND(user32.GetAncestor(wt.HWND(win.winfo_id()),2))
    if not handle: raise OSError("no overlay handle")
    user32.ShowWindow(handle,0)
    win.attributes("-alpha",1.0)
    user32.SetWindowLongW(handle,-20,user32.GetWindowLongW(handle,-20)|0x080800A0)
    hide=0
    shown=None
    last_cells=None
    def tick():
        nonlocal hide,shown,last_cells
        if stopped():
            root.destroy()
            return
        value=None
        while not levels.empty():value=levels.get()
        if value is not None or (hide and last_cells!=battery_cells):
            if value is not None:
                shown=value
                hide=time.monotonic()+1.6
            last_cells=battery_cells
            w,h=draw(shown)
            area=wt.RECT()
            user32.SystemParametersInfoW(48,0,c.byref(area),0)
            x=(area.left+area.right-w)//2
            y=area.bottom-h-px(10)
            win.update_idletasks()
            user32.SetWindowPos(handle,wt.HWND(-1),x,y,w,h,0x0050)
        elif hide and time.monotonic()>hide:
            user32.ShowWindow(handle,0)
            hide=0
        win.after(40 if hide else 100,tick)
    tick()
    win.mainloop()

class AutoConnect:
    """Only request a stream on a fresh snapshot from an idle core."""
    def __init__(self):
        self.pid=None
        self.codec_retry=False
        self.progress=False
        self.link_loss=False
        self.restart=False
        self.last_restart=-1000
        self.due=None
        self.reason=""
        self.recovered=False
        self.target=PROFILE
    def observe(self,pid,stream,now):
        fresh=self.pid!=pid
        self.pid=pid
        state=stream.get("state")
        key=(stream.get("message") or {}).get("key")
        if fresh or state=="streaming":
            self.codec_retry=False
            self.link_loss=False
            self.recovered=False
        # A phone handoff and a closed case both look like device_off.
        # Wait for the Buds to contact this adapter. Never poll for them.
        if (state,key)==("idle","status.device_off"):
            reason="case"
            delay=None
        elif state=="connecting" and key=="status.connecting_retry" and self.link_loss and not self.recovered and stream.get("profile") in (PROFILE,STAGE):
            reason="lost"
            delay=5
        elif state in ("connecting","reconnecting") and key=="status.reconnect_attempt" and not self.recovered and stream.get("profile") in (PROFILE,STAGE):
            reason="stalled"
            delay=10
        elif (state,key)==("error","error.codec_configure") and not self.codec_retry and stream.get("profile") in (PROFILE,STAGE):
            reason="codec"
            delay=3
        elif (state,key) in {("idle","status.device_unreachable"),("error","error.connect_no_answer"),("error","error.reconnect_failed")}:
            reason="retry"
            delay=None
        else:
            # Includes manual Stop, BlueCaster waiting for a powered-off device,
            # pairing, ongoing reconnections and every active stream.
            self.due=None
            self.reason=""
            return
        if self.reason!=reason or fresh:
            self.progress=False
            self.reason=reason
            self.due=None if delay is None else now+delay
    def link_arrived(self,message,now):
        if self.reason=="stalled" and self.due is not None:
            # Native reconnect waits 3 s. Shorten only a silent handshake.
            if message.startswith(("authentication complete","encryption on","signaling connection established","codec configured")):
                self.progress=True
                self.due=max(self.due,now+6)
            elif not self.progress and message.strip().upper()==("reconnecting to "+ADDRESS).upper():
                self.due=min(self.due,now+1.5)
        if self.reason in ("case","retry") and message.startswith("HCI disconnection"):
            self.due=None
        if "connection attempt " in message.lower() and "failed (LinkLost)" in message:
            self.link_loss=True
        if self.reason in ("case","retry") and message.strip().upper()==("HCI ACL connection established to "+ADDRESS).upper():
            self.due=now+1.5  # allow native reconnect even immediately before fallback
            return True
        return False

    def request(self,s,now,queued=False):
        if queued and self.due is not None and now>=self.due:
            # A newer stream event may already supersede the snapshot.
            self.due=None if self.reason in ("case","retry") else now+0.8
            return False
        if self.due is None or now<self.due:return False
        reason,due=self.reason,self.due
        if reason not in ("case","retry"):self.reason=""
        self.due=None
        settings=s.get("settings") or {}
        if not settings.get("auto_reconnect") or not settings.get("setup_done"):return False
        if s.get("active_profile") not in (None,PROFILE,STAGE):return False
        if s["stream"].get("profile") not in (None,PROFILE,STAGE):return False
        self.target=PROFILE
        if reason in ("case","retry") and now>due+3:return False
        if reason=="codec":
            if self.codec_retry or s["stream"].get("state")!="error" or (s["stream"].get("message") or {}).get("key")!="error.codec_configure":return False
            self.target=s["stream"].get("profile")
            if self.target not in (PROFILE,STAGE) or s.get("active_profile")!=self.target:return False
        if reason in ("case","retry") and s.get("active_profile")==STAGE:
            self.target=STAGE
        self.restart=False
        if reason in ("stalled","lost"):
            if self.recovered or s["stream"].get("state") not in ("connecting","reconnecting"):return False
            if (s["stream"].get("message") or {}).get("key")!=("status.connecting_retry" if reason=="lost" else "status.reconnect_attempt"):return False
            self.target=s["stream"].get("profile")
            if self.target not in (PROFILE,STAGE) or s.get("active_profile")!=self.target:return False
        elif s["stream"].get("state") not in ("idle","error"):return False
        profiles={p.get("name"):p for p in s.get("profiles",[])}
        if profiles.get(self.target,{}).get("device_address","").upper()!=ADDRESS:return False
        if self.target==STAGE and profiles[STAGE].get("app_exe")!="BudsStage.exe":return False
        if s.get("scanning") or s.get("le_scanning") or s.get("v1_running"):
            self.due=None if reason in ("case","retry") else now+30
            self.reason=reason
            return False
        adapters=(s.get("adapter") or {}).get("adapters",[])
        if not any((d.get("vid"),d.get("pid"),d.get("driver"))==(0x0bda,0xa728,"winusb") for d in adapters):return False
        if reason=="codec":self.codec_retry=True
        if reason in ("stalled","lost"):
            if settings.get("hid_host") or settings.get("shared_radio_enabled") or s.get("hid_devices") or s.get("service_mode") or now-self.last_restart<120:
                return False
            if len(adapters)!=1 and sum(d.get("driver")=="winusb" for d in adapters)!=1:return False
            self.recovered=True
            self.restart=True
            self.last_restart=now
        return True

# BlueCaster closes RFCOMM before sending status.device_off. Keep tracking
# the audio session independently, even when the Samsung channel is down.
MEDIA_COMMAND = r"""$ErrorActionPreference='Stop'
Add-Type -AssemblyName System.Runtime.WindowsRuntime
$manager=[Windows.Media.Control.GlobalSystemMediaTransportControlsSessionManager,Windows.Media.Control,ContentType=WindowsRuntime]
$async=[System.WindowsRuntimeSystemExtensions].GetMethods() | Where-Object {$_.Name -eq 'AsTask' -and $_.IsGenericMethod -and $_.GetParameters().Length -eq 1 -and $_.GetParameters()[0].ParameterType.Name -eq 'IAsyncOperation' + [char]96 + '1'}|Select-Object -First 1
function Read-BudsOperation($op,$type) {
 $task=$async.MakeGenericMethod($type).Invoke($null,@($op))
 if(!$task.Wait(2000)){throw 'Media session timeout'}
 $task.Result
}
$m=Read-BudsOperation ($manager::RequestAsync()) $manager
$action=$env:BUDS_MEDIA_ACTION
$now=$m.GetCurrentSession()
if($action -eq 'pause' -or $action -eq 'case'){
 $changed=0
 foreach($session in $m.GetSessions()){
  try{
   $info=$session.GetPlaybackInfo()
   if($info.PlaybackStatus.ToString() -eq 'Playing' -and $info.Controls.IsPauseEnabled){
    if(Read-BudsOperation ($session.TryPauseAsync()) ([bool])){$changed++}
   }
  }catch{}
 }
 if($changed){'paused'}else{'no-playing-session'}
 return
}
if($action -in @('play','probe')){
 $spotify=$null
 foreach($s in $m.GetSessions()){
  $si=$s.GetPlaybackInfo()
  if($si.PlaybackStatus.ToString() -eq 'Playing'){'already-playing';return}
  if($s.SourceAppUserModelId -match '^(Spotify(\.exe)?|SpotifyAB\.SpotifyMusic_.+)$'){
   if(!$spotify -or $si.Controls.IsPlayEnabled){$spotify=$s}
  }
 }
 if($spotify){$now=$spotify}
 if($action -eq 'probe'){if($spotify){'spotify'}elseif($now){'current'}else{'no-session'};return}
}
if(!$now){'no-session';return}
$info=$now.GetPlaybackInfo()
$state=$info.PlaybackStatus.ToString()
$controls=$info.Controls
if($action -eq 'play'){
 if($state -notin @('Paused','Stopped') -or !$controls.IsPlayEnabled){'not-playable';return}

 $op=$now.TryPlayAsync()
}elseif($action -eq 'next' -and $controls.IsNextEnabled){$op=$now.TrySkipNextAsync()}
elseif($action -eq 'previous' -and $controls.IsPreviousEnabled){$op=$now.TrySkipPreviousAsync()}
elseif($action -eq 'stop' -and $state -eq 'Playing' -and $controls.IsStopEnabled){$op=$now.TryStopAsync()}
else{'unsupported';return}
if(Read-BudsOperation $op ([bool])){
 if($action -eq 'play' -and $spotify){'accepted-spotify'}else{'accepted'}
}else{'declined'}
"""

wearing=None
commands=queue.Queue()
def media_event(value,stream,names,keys):
    if keys is not False or not value.get("pressed") or stream.get("state")!="streaming" or stream.get("profile") not in names:
        return
    action=value.get("button")
    if action in ("play","pause","next","previous","stop"):
        return action

def media_log(action,result):
    try:
        log=folder/"media.log"
        with log.open("w" if log.exists() and log.stat().st_size>32768 else "a",encoding="utf8") as f:
            f.write(time.strftime("%F %T ")+action+" "+result+"\n")
    except OSError:pass

# Fixed commands only. No shell evaluation of pipe data.
init,body=MEDIA_COMMAND.split("$action=$env:BUDS_MEDIA_ACTION",1)
MEDIA_LOOP=init+"""
function Invoke-BudsMedia([string]$action) {
"""+body+"""
}
[Console]::WriteLine('ready')
while($null -ne ($line=[Console]::ReadLine())){
 try {
  if($line -notin @('play','pause','case','next','previous','stop','probe')){throw 'invalid'}
  $reply=Invoke-BudsMedia $line
  [Console]::WriteLine([string]$reply)
 }catch{[Console]::WriteLine('error');break}
}
"""
class MediaBridge:
    def __init__(self):
        self.p=None
    def close(self):
        p,self.p=self.p,None
        if p:
            try:p.stdin.close()
            except OSError:pass
            try:p.wait(timeout=.4)
            except subprocess.TimeoutExpired:
                p.kill()
                p.wait()
    def start(self):
        if self.p and self.p.poll() is None:return
        self.close()
        self.p=p=subprocess.Popen([str(root/"WindowsPowerShell"/"v1.0"/"powershell.exe"),
                    "-NoLogo","-NoProfile","-NonInteractive","-Command",MEDIA_LOOP],
                    stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,
                    creationflags=subprocess.CREATE_NO_WINDOW)
        self.answers=q=queue.Queue()
        def receive():
            try:
                for line in p.stdout:q.put(line.decode("ascii","ignore").strip()[:40])
            finally:q.put("closed")
        threading.Thread(target=receive,daemon=True).start()
        if q.get(timeout=5)!="ready":raise OSError("bridge startup")
    def call(self,action):
        self.p.stdin.write((action+"\n").encode("ascii"))
        self.p.stdin.flush()
        result=self.answers.get(timeout=4)
        if result in ("error","closed"):self.close()
        return result

stream_live=threading.Event()
def play_delay(worn):
    return 0 if worn is True else 120

def media_worker():
    bridge=MediaBridge()
    try:
        while not stopped():
            try:action,when=commands.get(timeout=.5)
            except queue.Empty:continue
            try:
                if action=="warm":
                    bridge.start()
                    bridge.call("probe")
                    continue
                if time.monotonic()-when>3:
                    media_log(action,"expired")
                    continue
                bridge.start()
                if action=="play":
                    if stopped(play_delay(wearing)):return
                    if wearing is False or not stream_live.is_set() or not commands.empty() or time.monotonic()-when>3:
                        media_log(action,"suppressed")
                        continue
                result=bridge.call(action)
                media_log(action,result+" %dms"%((time.monotonic()-when)*1000))
            except (OSError,queue.Empty,ValueError):
                bridge.close()
                media_log(action,"failed")
    finally:bridge.close()

threading.Thread(target=media_worker,daemon=True).start()

def track_stream(st,names):
    if st.get("state")=="streaming" and st.get("profile") in names:
        if not stream_live.is_set():
            stream_live.set()
            commands.put(("warm",time.monotonic()))
    else:stream_live.clear()

def should_pause(previous, current, names):
    return (previous.get("profile") in names
            and previous.get("state") in ("streaming","reconnecting")
            and current.get("state")=="idle"
            and (current.get("message") or {}).get("key")=="status.device_off")

def pause_on_case():
    while not stopped():
        try:
            with open(pipe, "r+b", buffering=0) as f:
                send(f, type="hello", protocol=1, client="BudsVoice-Pause/1")
                names=set()
                previous={}
                keys=True
                media_log("ipc","connected")
                while not stopped():
                    # A dedicated daemon waits for the next event without polling.
                    # Idle sessions can be silent longer than the frame timeout.
                    header=f.read(4)
                    if not header or stopped():break
                    if len(header)<4:header+=read(f,4-len(header))
                    size,=struct.unpack("<I",header)
                    if not 0<size<=4194304:break
                    message=json.loads(read(f,size))
                    ev=message.get("event") or {}
                    if message.get("type")=="snapshot":
                        state=message["state"]
                        keys=state["settings"].get("media_keys",True)
                        media_log("mode","native" if keys else "separate")
                        names={p["name"] for p in state["profiles"] if p.get("device_address","").upper()==ADDRESS}
                        previous=state.get("stream") or {}
                        track_stream(previous,names)
                    elif ev.get("kind")=="settings":
                        keys=ev["value"].get("media_keys",True)
                        media_log("mode","native" if keys else "separate")
                    elif ev.get("kind")=="media_button":
                        action=media_event(ev["value"],previous,names,keys)
                        if action:commands.put((action,time.monotonic()))
                    elif ev.get("kind")=="profiles":
                        names={p["name"] for p in ev["value"]["profiles"] if p.get("device_address","").upper()==ADDRESS}
                    elif ev.get("kind")=="stream":
                        current=ev.get("value") or {}
                        pause=should_pause(previous,current,names)
                        previous=current
                        track_stream(current,names)
                        if pause:
                            commands.put(("case",time.monotonic()))
        except (OSError,ValueError,TypeError,KeyError,subprocess.TimeoutExpired):
            pass
        stream_live.clear()
        stopped(2000)

threading.Thread(target=pause_on_case,daemon=True).start()


auto=AutoConnect()
def session(f):
    global dynamic,wearing,battery_cells,last_case
    battery_cells=(None,None,None)
    wearing=None
    import msvcrt
    handle = c.c_void_p(msvcrt.get_osfhandle(f.fileno()))
    proc=c.c_ulong()
    kernel.GetNamedPipeServerProcessId(handle,c.byref(proc))
    previous=None
    watching=False
    candidate=None
    send(f, type="hello", protocol=1, client="BudsVoice/2")
    pending = active = False
    profile = None
    names = set()
    buf=bytearray()
    channel=None
    verify_at=None
    last={}
    deadline = time.monotonic()+12
    while not stopped():
        if kernel.WaitForSingleObject(opt,0)==0:
            dynamic=time.monotonic()+25
            if active or pending:
                return
        if verify_at and time.monotonic()>verify_at:
            return
        if deadline and time.monotonic() > deadline:
            return
        available = c.c_ulong()
        if not kernel.PeekNamedPipe(handle, None, 0, None, c.byref(available), None):
            raise OSError("Pipe closed")
        if candidate is not None and time.monotonic()>=candidate[0]:
            state=candidate[1]
            candidate=None
            if auto.request(state,time.monotonic(),available.value>0):
                if auto.restart:
                    send(f,type="request",id=17,method="adapter.restart")
                    media_log("reconnect","stack-restart")
                else:
                    send(f,type="request",id=17,method="stream.start",params={"profile":auto.target})
                    media_log("reconnect","requested")
                status(connected=False,auto_connect=True)
        if candidate is None and deadline is None and auto.due is not None and time.monotonic()>=auto.due and not available.value:
            return
        if available.value < 4:
            if stopped(40 if deadline is not None or candidate is not None else 90 if active else 250):
                return
            continue
        n, = struct.unpack("<I", read(f, 4))
        if not 0 < n <= 4194304:
            return
        msg = json.loads(read(f, n))
        if msg.get("type") == "welcome":
            if msg.get("protocol") != 1:
                return
        if msg.get("id")==17:
            if msg.get("error"):media_log("reconnect","request-declined")
            continue
        if msg.get("id")==19:
            if msg.get("error"):media_log("watch","unavailable")
            continue
        if msg.get("id") == 7:
            if msg.get("error") or not (msg.get("result") or {}).get("channel_id"):
                return
            active, pending, deadline = True, False, None
            channel=msg["result"]["channel_id"]
            status(connected=True)
            continue
        ev = msg.get("event") or {}
        if ev.get("kind")=="log":
            if auto.link_arrived(ev["value"].get("message",""),time.monotonic()):
                media_log("link","returned")
            continue
        if ev.get("kind")=="rfcomm_data" and active and ev["value"]["channel_id"]==channel:
            buf.extend(base64.b64decode(ev["value"]["data"]))
            for op,payload in frames(buf):
                values=charge_values(op,payload)
                if values is not None:
                    if values[2] is not None:last_case=(values[2],time.monotonic())
                    battery_cells=values
                    if op==96 and last:status(**last,battery=values)
                if op in (96,97) and len(payload)>=7:
                    pos=payload[5 if op==96 else 6]
                    sides=(pos>>4,pos&15)
                    if max(sides)<=4:
                        worn=1 in sides
                        if wearing is True and not worn and any(x in (3,4) for x in sides):
                            commands.put(("case",time.monotonic()))
                        wearing=worn
                if op==97 and len(payload)>=57:
                    last=dict(connected=True,eq=payload[9],voice=payload[47],language=payload[48],adaptive=payload[49])
                    status(**last,battery=battery_cells)
                    if dynamic>time.monotonic() and payload[0]==4:
                        dynamic=0
                        if payload[9]!=3:
                            send(f,type="request",id=8,method="rfcomm.send",
                                 params={"channel_id":channel,"data":dynamic_packet()})
                            verify_at=time.monotonic()+1
                elif op==100 and len(payload)==4 and payload[0]==3:
                    status(**last,voice_event=True,battery=battery_cells)
            continue
        if ev.get("kind") == "rfcomm_closed":
            return
        if msg.get("type") == "snapshot":
            state = msg["state"]
            names = {p["name"] for p in state["profiles"] if p.get("device_address","").upper()==ADDRESS}
            profile = state.get("stream")
            deadline = None
            auto.observe(proc.value,profile or {},time.monotonic())
            if auto.reason in ("case","retry") and auto.due is None:media_log("idle","waiting-for-buds")
            if auto.due is not None and time.monotonic()>=auto.due:
                candidate=(time.monotonic()+0.8,state)
        elif ev.get("kind") in ("scanning","le_scanning","settings","adapter") and candidate is not None:
            return
        elif ev.get("kind") == "stream":
            candidate=None
            profile = ev.get("value")
            auto.observe(proc.value,profile or {},time.monotonic())
        elif ev.get("kind") == "profiles":
            return
        else:
            continue
        listen=auto.reason in ("case","retry") or ((profile or {}).get("state") in ("connecting","reconnecting") and (profile or {}).get("profile") in names)
        if listen!=watching:
            send(f,type="request",id=19,method="diag.subscribe",params={"logs":"info" if listen else None,"link":False})
            watching=listen
        streaming = profile and profile.get("state")=="streaming" and profile.get("profile") in names
        if not streaming:
            previous=None
            if pending or active:
                return
            continue
        level=profile.get("volume")
        if isinstance(level,int) and 0<=level<=127:
            if previous!=level:levels.put(level)
            previous=level
        if not (active or pending):
            send(f, type="request", id=7, method="rfcomm.open",
                 params={"address": ADDRESS, "uuid": SERVICE})
            pending, deadline = True, time.monotonic()+12

dynamic=0
def overlay():
    try:display()
    except Exception as exc:
        (folder/"display-error.txt").write_text(str(exc),encoding="utf-8")
ui=threading.Thread(target=overlay,daemon=True)
ui.start()
while not stopped():
    status(connected=False)
    try:
        with open(pipe, "r+b", buffering=0) as f:
            session(f)
    except (OSError, ValueError, KeyError, TypeError):
        pass
    stopped(400 if auto.due is not None else 1200 if dynamic>time.monotonic() else 2000)
status(connected=False)
ui.join(timeout=1)

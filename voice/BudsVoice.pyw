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
if not re.fullmatch(r"(?:[0-9A-F]{2}:){5}[0-9A-F]{2}",ADDRESS):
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
    w,h=px(212),px(40)
    canvas=tk.Canvas(win,width=w,height=h,highlightthickness=0,bg="#ff00ff")
    canvas.pack()
    def rect(x,y,r,b,rad,color):
        coords=[x+rad,y,r-rad,y,r,y,r,y+rad,r,b-rad,r,b,r-rad,b,x+rad,b,x,b,x,b-rad,x,y+rad,x,y]
        canvas.create_polygon(*map(px,coords),smooth=True,splinesteps=12,fill=color)
    rect(0,0,212,40,14,"#416fff")
    rect(1,1,211,39,13,"#080a13")
    number=canvas.create_text(px(198),px(20),anchor="e",fill="#ffffff",font=("Segoe UI",-px(14),"bold"))
    bars=[]
    for i in range(15):
        rect(14+9.5*i,15,21+9.5*i,25,2,"#253356")
        bars.append(canvas.find_all()[-1])
    win.geometry(f"{w}x{h}+0+0")
    win.attributes("-alpha",0.0)
    win.update_idletasks()
    handle=wt.HWND(user32.GetAncestor(wt.HWND(win.winfo_id()),2))
    if not handle: raise OSError("no overlay handle")
    user32.ShowWindow(handle,0)
    win.attributes("-alpha",1.0)
    user32.SetWindowLongW(handle,-20,user32.GetWindowLongW(handle,-20)|0x080800A0)
    hide=0
    def tick():
        nonlocal hide
        if stopped():
            root.destroy()
            return
        value=None
        while not levels.empty():value=levels.get()
        if value is not None:
            area=wt.RECT()
            user32.SystemParametersInfoW(48,0,c.byref(area),0)
            x=(area.left+area.right-w)//2
            y=area.bottom-h-px(10)
            canvas.itemconfigure(number,text=f"{round(value*100/127)}%")
            for i,bar in enumerate(bars):
                canvas.itemconfigure(bar,fill=("#ff8ebe" if i==round(value*15/127)-1 else "#589aff") if i<round(value*15/127) else "#253356")
            if not hide:
                win.update_idletasks()
                user32.SetWindowPos(handle,wt.HWND(-1),x,y,w,h,0x0050)
            hide=time.monotonic()+1.35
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
        self.due=None
        self.failures=0
        self.reason=""
        self.recovered=False
        self.target=PROFILE
    def observe(self,pid,stream,now):
        fresh=self.pid!=pid
        self.pid=pid
        state=stream.get("state")
        key=(stream.get("message") or {}).get("key")
        if fresh or state=="streaming":
            self.failures=0
            self.recovered=False
        if (state,key)==("idle","status.ready") and (fresh or self.reason=="login"):
            reason="login"
            delay=3
        elif state in ("connecting","reconnecting") and key=="status.reconnect_attempt" and not self.recovered and stream.get("profile") in (PROFILE,STAGE):
            reason="stalled"
            delay=10
        elif (state,key) in {("idle","status.device_unreachable"),("error","error.connect_no_answer"),("error","error.reconnect_failed")}:
            reason="retry"
            delay=(12,35,75,150)[min(self.failures,3)]
        else:
            # Includes manual Stop, BlueCaster waiting for a powered-off device,
            # pairing, ongoing reconnections and every active stream.
            self.due=None
            self.reason=""
            return
        if self.reason!=reason or fresh:
            self.reason=reason
            self.due=now+delay
    def request(self,s,now):
        if self.due is None or now<self.due:return False
        reason=self.reason
        self.reason=""
        self.due=None
        settings=s.get("settings") or {}
        if not settings.get("auto_reconnect") or not settings.get("setup_done"):return False
        if s.get("active_profile") not in (None,PROFILE,STAGE):return False
        if s["stream"].get("profile") not in (None,PROFILE,STAGE):return False
        self.target=PROFILE
        if reason=="stalled":
            if self.recovered or s["stream"].get("state") not in ("connecting","reconnecting"):return False
            if (s["stream"].get("message") or {}).get("key")!="status.reconnect_attempt":return False
            self.target=s["stream"].get("profile")
            if self.target not in (PROFILE,STAGE) or s.get("active_profile")!=self.target:return False
        elif s["stream"].get("state") not in ("idle","error"):return False
        profiles={p.get("name"):p for p in s.get("profiles",[])}
        if profiles.get(self.target,{}).get("device_address","").upper()!=ADDRESS:return False
        if self.target==STAGE and profiles[STAGE].get("app_exe")!="BudsStage.exe":return False
        if s.get("scanning") or s.get("le_scanning") or s.get("v1_running"):
            self.due=now+30
            self.reason=reason
            return False
        adapters=(s.get("adapter") or {}).get("adapters",[])
        if not any((d.get("vid"),d.get("pid"),d.get("driver"))==(0x0bda,0xa728,"winusb") for d in adapters):return False
        self.failures+=1
        if reason=="stalled":self.recovered=True
        return True

# BlueCaster closes RFCOMM before sending status.device_off. Keep tracking
# the audio session independently, even when the Samsung channel is down.
PAUSE_COMMAND = r"""$ErrorActionPreference='Stop'
Add-Type -AssemblyName System.Runtime.WindowsRuntime
$manager=[Windows.Media.Control.GlobalSystemMediaTransportControlsSessionManager,Windows.Media.Control,ContentType=WindowsRuntime]
$async=[System.WindowsRuntimeSystemExtensions].GetMethods() | Where-Object {$_.Name -eq 'AsTask' -and $_.IsGenericMethod -and $_.GetParameters().Length -eq 1 -and $_.GetParameters()[0].ParameterType.Name -eq 'IAsyncOperation' + [char]96 + '1'}|Select-Object -First 1
function Read-BudsOperation($op,$type) {
 $task=$async.MakeGenericMethod($type).Invoke($null,@($op))
 if(!$task.Wait(2000)){throw 'Media session timeout'}
 $task.Result
}
$m=Read-BudsOperation ($manager::RequestAsync()) $manager
foreach($session in $m.GetSessions()){
 $info=$session.GetPlaybackInfo()
 if($info.PlaybackStatus.ToString() -eq 'Playing' -and $info.Controls.IsPauseEnabled){
   try { [void](Read-BudsOperation ($session.TryPauseAsync()) ([bool])) } catch {}
 }
}"""

def should_pause(previous, current, names):
    return (previous.get("profile") in names
            and previous.get("state") in ("streaming","reconnecting")
            and current.get("state")=="idle"
            and (current.get("message") or {}).get("key")=="status.device_off")

def pause_on_case():
    import msvcrt
    while not stopped():
        try:
            with open(pipe, "r+b", buffering=0) as f:
                handle=c.c_void_p(msvcrt.get_osfhandle(f.fileno()))
                send(f, type="hello", protocol=1, client="BudsVoice-Pause/1")
                names=set()
                previous={}
                while not stopped():
                    count=c.c_ulong()
                    if not kernel.PeekNamedPipe(handle,None,0,None,c.byref(count),None):
                        break
                    if count.value<4:
                        if stopped(140):return
                        continue
                    size,=struct.unpack("<I",read(f,4))
                    if not 0<size<=4194304:break
                    message=json.loads(read(f,size))
                    ev=message.get("event") or {}
                    if message.get("type")=="snapshot":
                        state=message["state"]
                        names={p["name"] for p in state["profiles"] if p.get("device_address","").upper()==ADDRESS}
                        previous=state.get("stream") or {}
                    elif ev.get("kind")=="profiles":
                        names={p["name"] for p in ev["value"]["profiles"] if p.get("device_address","").upper()==ADDRESS}
                    elif ev.get("kind")=="stream":
                        current=ev.get("value") or {}
                        pause=should_pause(previous,current,names)
                        previous=current
                        if pause:
                            subprocess.run([str(root/"WindowsPowerShell"/"v1.0"/"powershell.exe"),
                                            "-NoProfile","-NonInteractive","-Command",PAUSE_COMMAND],
                                           creationflags=subprocess.CREATE_NO_WINDOW,timeout=6,
                                           stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
        except (OSError,ValueError,TypeError,KeyError,subprocess.TimeoutExpired):
            pass
        stopped(2000)

threading.Thread(target=pause_on_case,daemon=True).start()


auto=AutoConnect()
def session(f):
    global dynamic
    import msvcrt
    handle = c.c_void_p(msvcrt.get_osfhandle(f.fileno()))
    proc=c.c_ulong()
    kernel.GetNamedPipeServerProcessId(handle,c.byref(proc))
    previous=None
    send(f, type="hello", protocol=1, client="BudsVoice/1")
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
        if available.value < 4:
            if deadline is None and auto.due is not None and time.monotonic()>=auto.due:
                return
            if stopped(90 if active else 350):
                return
            continue
        n, = struct.unpack("<I", read(f, 4))
        if not 0 < n <= 4194304:
            return
        msg = json.loads(read(f, n))
        if msg.get("type") == "welcome":
            if msg.get("protocol") != 1:
                return
        if msg.get("id") == 7:
            if msg.get("error") or not (msg.get("result") or {}).get("channel_id"):
                return
            active, pending, deadline = True, False, None
            channel=msg["result"]["channel_id"]
            status(connected=True)
            continue
        ev = msg.get("event") or {}
        if ev.get("kind")=="rfcomm_data" and active and ev["value"]["channel_id"]==channel:
            buf.extend(base64.b64decode(ev["value"]["data"]))
            for op,payload in frames(buf):
                if op==97 and len(payload)>=57:
                    last=dict(connected=True,eq=payload[9],voice=payload[47],language=payload[48],adaptive=payload[49])
                    status(**last)
                    if dynamic>time.monotonic() and payload[0]==4:
                        dynamic=0
                        if payload[9]!=3:
                            send(f,type="request",id=8,method="rfcomm.send",
                                 params={"channel_id":channel,"data":dynamic_packet()})
                            verify_at=time.monotonic()+1
                elif op==100 and len(payload)==4 and payload[0]==3:
                    status(**last,voice_event=True)
            continue
        if ev.get("kind") == "rfcomm_closed":
            return
        if msg.get("type") == "snapshot":
            state = msg["state"]
            names = {p["name"] for p in state["profiles"] if p.get("device_address","").upper()==ADDRESS}
            profile = state.get("stream")
            deadline = None
            auto.observe(proc.value,profile or {},time.monotonic())
            if auto.request(state,time.monotonic()):
                send(f,type="request",id=17,method="stream.start",params={"profile":auto.target})
                status(connected=False,auto_connect=True)
        elif ev.get("kind") == "stream":
            profile = ev.get("value")
            auto.observe(proc.value,profile or {},time.monotonic())
        elif ev.get("kind") == "profiles":
            return
        else:
            continue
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
    stopped(400 if auto.due is not None and time.monotonic()>=auto.due else 1500 if dynamic>time.monotonic() else 6000)
status(connected=False)
ui.join(timeout=1)

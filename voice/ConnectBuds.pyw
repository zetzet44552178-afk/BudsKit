"""Connect the saved BlueCaster Buds4 Pro profile, without resetting a live stream."""
import ctypes as c,os,sys,subprocess,re,json,time,struct,queue,threading
import tkinter as tk
from pathlib import Path

home=Path(__file__).resolve().parent
profile='Galaxy Buds4 Pro | SSC'
addr=os.environ.get("BUDS_ADDRESS","").strip().upper()
if not re.fullmatch(r"(?:[0-9A-F]{2}:){5}[0-9A-F]{2}",addr):
    raise SystemExit("Set BUDS_ADDRESS as described in README")
kernel=c.WinDLL('kernel32',use_last_error=True)
kernel.CreateMutexW.restype=c.c_void_p
guard=kernel.CreateMutexW(None,False,'Local\\BudsVoiceConnect4Pro')
if c.get_last_error()==183:sys.exit()
c.windll.user32.SetProcessDPIAware()
ui=tk.Tk()
ui.title('Подключить Buds4 Pro')

def banner(window,title,tag):
    art=tk.Canvas(window,height=102,width=424,highlightthickness=0,bg="#163dd6")
    art.pack(fill="x")
    try:art.pic=tk.PhotoImage(file=str(home/"Reference.png"))
    except tk.TclError:art.pic=None
    def draw(e):
        w=e.width
        art.delete("all")
        if art.pic:art.create_image(w-501,-200,image=art.pic,anchor="nw")
        def slash(off,col):
            art.create_polygon(0,0,w-184+off,0,w-234+off,102,0,102,fill=col)
        slash(16,"#ff80bb");slash(13,"#080a13");slash(8,"#3774ff");slash(0,"#080a13")
        for i in range(5):
            art.create_line(0,i*6,105-i*10,i*6,fill="#183175",width=2)
        for radius,col in [(20,"#407cff"),(13,"#ffffff"),(6,"#ff87bd")]:
            art.create_oval(41-radius,51-radius,41+radius,51+radius,outline=col,width=3)
        art.create_text(74,42,text=title,fill="#ffffff",font=("Impact",-28,"italic"),anchor="w")
        art.create_text(76,72,text=tag,fill="#8ec6ff",font=("Consolas",-12,"bold"),anchor="w")
        art.create_rectangle(0,99,w,102,fill="#396eff",outline="")
    art.bind("<Configure>",draw)

ui.configure(background="#080a13")
banner(ui,"BUDSLINK","02  /  CONNECT")
box=tk.Frame(ui,bg="#080a13",padx=20,pady=12)
box.pack(fill="x")
ui.resizable(False,False)
if (home/'Buds.ico').exists():ui.iconbitmap(str(home/'Buds.ico'))
def label(t,size,color):
    a=tk.Label(box,text=t,fg=color,bg='#080a13',font=('Segoe UI',size),wraplength=385,justify='left')
    a.pack(anchor='w',pady=3)
    return a

label('Galaxy Buds4 Pro',19,'white')
info=label('Проверяю подключение…',12,'#b9caed')
events=queue.Queue()
def get(f,n):
    if not 0<n<=4194304:raise ValueError()
    b=bytearray()
    while len(b)<n:
        x=f.read(n-len(b))
        if not x:raise EOFError()
        b.extend(x)
    return json.loads(b)
def frame(f):
    return get(f,struct.unpack('<I',f.read(4))[0])
def send(f,**m):
    d=json.dumps(m).encode()
    f.write(struct.pack('<I',len(d))+d)
def work():
    sid=re.search(rb'S-1-[0-9-]+',subprocess.check_output([str(Path(os.environ['SystemRoot'])/'System32/whoami.exe'),'/user','/fo','csv','/nh'],creationflags=subprocess.CREATE_NO_WINDOW)).group().decode()
    pipe=r'\\.\pipe\bluecaster-'+sid
    if (home/'BudsVoice.pyw').exists():
        subprocess.Popen([sys.executable,'-I',home/'BudsVoice.pyw'])
    for i in range(60):
        try:f=open(pipe,'r+b',buffering=0);break
        except OSError:
            if i==1:events.put(("wait","Открой BlueCaster…"))
            time.sleep(.45)
    else:raise RuntimeError('BlueCaster не отвечает. Проверь значок в трее.')
    with f:
        send(f,type='hello',protocol=1,client='BudsConnect/1')
        sent=False
        while True:
            m=frame(f)
            if m.get('error'):raise RuntimeError('BlueCaster отклонил запрос. Проверь состояние адаптера.')
            if m.get('type')=='snapshot':
                state=m['state']
                profiles={p['name']:p.get('device_address','').upper() for p in state['profiles']}
                if profiles.get(profile)!=addr:raise RuntimeError('В BlueCaster отсутствует профиль Galaxy Buds4 Pro | SSC.')
                s=state['stream']
            elif (m.get('event') or {}).get('kind')=='stream':s=m['event']['value']
            else:continue
            mode=s.get('state')
            if mode in ('streaming','connecting','reconnecting') and profiles.get(s.get('profile'))!=addr:
                raise RuntimeError('Уже используется другое устройство. Его соединение сохранено.')
            if mode=='streaming':
                z=s.get('info') or {}
                events.put(('ok','Подключено   •   '+str(z.get('codec',''))+'   '+str(z.get('bitrate_kbps',''))+' кбит/с\n'+str(z.get('bits',''))+' бит  /  '+str((z.get('sample_rate') or 0)//1000)+' кГц'))
                return
            if mode in ('connecting','reconnecting'):
                events.put(('wait','Подключаю… Держи наушники рядом с ПК.'))
            elif not sent:
                send(f,type='request',method='stream.start',id=7,params={'profile':profile})
                sent=True
                events.put(('wait','Подключаю наушники…'))
            elif mode in ('idle','error'):
                raise RuntimeError('Buds не ответили. Закрой кейс с наушниками на 5 секунд, открой и повтори запуск.')
def worker():
    try:work()
    except RuntimeError as err:events.put(('err',str(err)))
    except Exception:events.put(('err','Связь с BlueCaster прервалась. Повтори запуск.'))
start=time.monotonic()
def update():
    if time.monotonic()-start>110:events.put(('err','Нет ответа. Открой кейс и повтори запуск.'))
    while not events.empty():
        mode,text=events.get()
        info.configure(text=text)
        if mode=='ok':
            info.configure(fg='#8ec6ff');ui.after(3400,ui.destroy);return
        if mode=='err':
            info.configure(fg='#ff95bd');return
    ui.after(120,update)
threading.Thread(target=worker,daemon=True).start()
update()
ui.mainloop()

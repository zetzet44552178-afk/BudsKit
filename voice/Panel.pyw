"""Local, read-only status view for BudsVoice. No microphone access."""
import ctypes, json, os, struct, subprocess, sys, threading
from pathlib import Path
import tkinter as tk
from tkinter import messagebox
import re
import queue

home = Path(__file__).resolve().parent
flags = subprocess.CREATE_NO_WINDOW
who = Path(os.environ["SystemRoot"])/"System32"/"whoami.exe"
sid = re.search(rb"S-1-[0-9-]+",subprocess.check_output([str(who),"/user","/fo","csv","/nh"],creationflags=flags)).group().decode()
pipe = r"\\.\pipe\bluecaster-"+sid
ctypes.windll.user32.SetProcessDPIAware()
root=tk.Tk()
root.title("BudsVoice · Galaxy Buds4 Pro")
bg,card,fg,dim,mint="#080a13","#111a35","#ffffff","#b9caed","#8ec6ff"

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

root.configure(bg=bg)
if (home/"Buds.ico").exists():root.iconbitmap(str(home/"Buds.ico"))
banner(root,"BUDSVOICE","02  /  CONTROL")
root.resizable(False,False)
def label(parent,text,size=11,color=fg,bold=False,**kw):
    return tk.Label(parent,text=text,font=("Segoe UI",size,"bold" if bold else "normal"),
                    bg=parent.cget("bg"),fg=color,anchor="w",**kw)
def line(parent,bg):
    f=tk.Frame(parent,bg=bg)
    f.pack(fill="x")
    return f
box=tk.Frame(root,bg=bg,padx=25,pady=14)
box.pack(fill="both")
head=line(box,bg)
label(head,"Galaxy Buds4 Pro",17,fg,True).pack(side="left")
indicator=label(head,"Проверяю…",10,dim)
indicator.pack(side="right")

label(box,"BlueCaster    /    BudsKit",10,dim).pack(anchor="w",pady=(0,16))
stats=tk.Frame(box,bg=card,padx=16,pady=10)
stats.pack(fill="x")
values=[]
for name in ["Голосовые команды","Пресет Samsung","Адаптивный EQ","Кодек и битрейт","Формат потока","Автозагрузка помощника"]:
    row=line(stats,card)
    label(row,name,11,dim).pack(side="left",pady=4)
    v=label(row,"…",11,fg,True)
    v.pack(side="right",padx=(28,0))
    values.append(v)
label(box,"Скажи без касания",12,"#ff95bf",True).pack(anchor="w",pady=(16,5))
for cmd,ru in [("Play music   /   Stop music","Запуск и пауза"),("Volume up   /   Volume down","Громкость")]:
    row=line(box,bg)
    label(row,cmd,11,mint).pack(side="left")
    label(row,ru,10,dim).pack(side="right",padx=(30,0))
note=label(box,"",10,dim)
note.pack(anchor="w",pady=(12,10))
actions=line(box,bg)
def run(*args):
    subprocess.Popen([sys.executable,"-I",str(home/"BudsVoice.pyw"),*args],creationflags=flags)
def dynamic():
    if values[1].cget("text")=="Динамичный":
        messagebox.showinfo("Samsung","Наушники уже используют заводской пресет «Динамичный».")
    elif messagebox.askyesno("Samsung","Включить заводской пресет «Динамичный» на наушниках?"):
        run("--dynamic")
def button(text,cmd,primary=False):
    b=tk.Button(actions,text=text,font=("Segoe UI",11,"bold"),relief="flat",bd=0,padx=14,pady=9,
                fg=fg,bg="#204ee4" if primary else card,activebackground="#ff90c2",activeforeground=bg,
                cursor="hand2",command=cmd)
    b.pack(side="left",expand=True,fill="x",padx=(0,7) if primary else (0,0))
    return b
primary=button("Динамичный",dynamic,True)
button("Индикатор",lambda: subprocess.Popen([sys.executable,"-I",str(home/"BudsMeter.pyw")],creationflags=flags))
button("Папка",lambda: os.startfile(home))
label(box,"Закрытие окна не останавливает помощника.",10,dim).pack(anchor="w",pady=(14,0))
back=Path(os.environ["APPDATA"])/"Microsoft/Windows/Start Menu/Programs/Startup/BudsVoice.lnk"
def read(f,n):
    if n>4194304: raise ValueError()
    b=bytearray()
    while len(b)<n:
        part=f.read(n-len(b))
        if not part: raise EOFError()
        b.extend(part)
    return b
results=queue.Queue()
def monitor():
    try:
        with open(pipe,"r+b",buffering=0) as f:
            msg=b'{"type":"hello","protocol":1,"client":"BudsVoicePanel/1"}'
            f.write(struct.pack("<I",len(msg))+msg)
            while True:
                data=json.loads(read(f,struct.unpack("<I",read(f,4))[0]))
                if data.get("type")=="snapshot": results.put(data["state"]["stream"])
                ev=data.get("event") or {}
                if ev.get("kind")=="stream": results.put(ev.get("value") or {})
    except Exception: results.put({})
thread=None
stream={}
def refresh():
    global thread,stream
    while not results.empty():stream=results.get()
    if not thread or not thread.is_alive():
        thread=threading.Thread(target=monitor,daemon=True)
        thread.start()
    k=ctypes.windll.kernel32
    k.OpenEventW.restype=ctypes.c_void_p
    h=k.OpenEventW(0x100000,False,"Local\\BudsVoice-"+sid)
    if h:k.CloseHandle(ctypes.c_void_p(h))
    try: data=json.loads((Path(os.environ["LOCALAPPDATA"])/"BudsVoice"/"status.json").read_text(encoding="utf-8"))
    except Exception: data={}
    info=stream.get("info") or {}
    ok=bool(h and data.get("connected") and stream.get("state")=="streaming")
    indicator.config(text="●  Канал открыт" if ok else "Ожидание Buds" if h else "Остановлен",fg=mint if ok else dim)
    if not ok:data={}
    yes={1:"Включён",0:"Выключен"}
    fields=[{0:"Выключены",1:"Включены"}.get(data.get("voice"),"—"),
            {0:"Обычный",3:"Динамичный",7:"Пользовательский"}.get(data.get("eq"),"№ "+str(data["eq"]) if "eq" in data else "—"),
            yes.get(data.get("adaptive"),"—"),
            "{}  ·  {} кбит/с".format(info["codec"],info["bitrate_kbps"]) if info.get("bitrate_kbps") else "—",
            "{} бит  /  {:g} кГц".format(info.get("bits","—"),info["sample_rate"]/1000) if info.get("sample_rate") else "—",
            "Включена" if back.exists() else "Выключена"]
    for v,text in zip(values,fields):v.config(text=text)
    primary.config(state="normal" if ok or not h else "disabled",text="Динамичный" if h else "Запустить",command=dynamic if h else run)
    note.config(text="Голос распознают наушники." if ok else "Подключи профиль Buds в BlueCaster." if h else "Помощник не запущен.")
    root.after(1500,refresh)
refresh()
root.mainloop()

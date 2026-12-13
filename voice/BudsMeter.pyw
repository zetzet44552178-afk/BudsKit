import tkinter as tk
from PIL import ImageTk
import os,ctypes,shutil
from pathlib import Path
import runpy
_meter = runpy.run_path(str(Path(__file__).with_name("meter.py")))
meter_image = _meter["meter_image"]
home=Path(os.environ['LOCALAPPDATA'])/'BudsVoice'
home.mkdir(parents=True,exist_ok=True)
setting=home/'meter-style.txt'
def save(i):
    if setting.exists():shutil.copy2(setting,home/'meter-style.previous.txt')
    tmp=home/'meter-style.pending'
    tmp.write_text(str(i),'ascii')
    tmp.replace(setting)
    update(i)
def update(i):
    for j,b in enumerate(buttons,1):
        b.config(bg='#29446c' if j==i else '#141c2c')
    note.config(text='Выбран вариант '+str(i)+'   ·   Измени громкость для проверки')
ctypes.windll.user32.SetThreadDpiAwarenessContext(ctypes.c_void_p(-4))
root=tk.Tk()
root.title('BudsVoice  ·  Индикатор')
root.configure(bg='#090f1d')
root.resizable(False,False)
if (home/'Buds.ico').exists():root.iconbitmap(str(home/'Buds.ico'))
dpi=max(1,root.winfo_fpixels('1i')/96)
tk.Label(root,text='Громкость и заряд',bg='#090f1d',fg='white',font=('Segoe UI',15,'bold')).pack(pady=(15,4))
note=tk.Label(root,bg='#090f1d',fg='#95bdff',font=('Segoe UI',10))
note.pack(pady=(0,8))
group=tk.Frame(root,bg='#090f1d')
group.pack(padx=10)
buttons=[]
for i,name in enumerate(('Деления','Одна строка','Мишень','Капсулы','Кольцо','Лёд','Прицел','Мята','Орбиты','Ритм','C + 07   ·   Прицел'),1):
    im=ImageTk.PhotoImage(meter_image(i,74,(82,78,56),dpi))
    b=tk.Button(group,text=f'{i:02}  {name}',image=im,compound='top',width=int(294*dpi),height=int(84*dpi),font=('Segoe UI',10),fg='#e8f1ff',activebackground='#34588a',activeforeground='white',relief='flat',bd=0,cursor='hand2',command=lambda i=i:save(i))
    b.image=im
    if i==11:b.grid(row=5,column=0,columnspan=2,sticky="ew",padx=3,pady=3)
    else:b.grid(row=(i-1)%5,column=(i-1)//5,padx=3,pady=3)
    buttons.append(b)
tk.Label(root,text='Значения для примера     ·     ~ последний заряд кейса     ·     — нет данных',bg='#090f1d',fg='#bdcbe0',font=('Segoe UI',9)).pack(pady=12)
try:choice=int(setting.read_text('ascii'))
except (OSError,ValueError):choice=11
update(choice if 1<=choice<=11 else 11)
root.mainloop()

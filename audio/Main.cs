using System.Diagnostics;

internal static class Program {
 [STAThread] static void Main(string[] args){
  if(!System.Text.RegularExpressions.Regex.IsMatch(Environment.GetEnvironmentVariable("BUDS_ADDRESS")?.Trim()??"", @"^(?:[0-9A-Fa-f]{2}:){5}[0-9A-Fa-f]{2}$")){MessageBox.Show("Укажи BUDS_ADDRESS по инструкции README.");return;}
  if(args.Contains("--watch")){
   try{Process.GetProcessById(int.Parse(args[1])).WaitForExit();}catch{}
   if(File.Exists(Path.Combine(AppContext.BaseDirectory,"active.flag"))){
    try{Route.Restore().GetAwaiter().GetResult();}catch(Exception e){Route.Log(e.Message);}
   }return;
  }
  using var single=new Mutex(true,@"Local\BudsStageAudio",out bool first);
  if(!first){MessageBox.Show("BudsStage уже запущен. Открой окно на панели задач.");return;}
  ApplicationConfiguration.Initialize();
  Application.Run(new Stage(args.Contains("--test")));
 }
}
sealed class Stage:Form {
 readonly Audio audio=new();
 readonly CancellationTokenSource cancel=new();
 readonly Color mint=Color.FromArgb(139,201,255),fg=Color.White,card=Color.FromArgb(23,36,74),blue=Color.FromArgb(35,79,222);
 readonly Button dry,wet,exit;
 readonly Label status,level;
 readonly string flag=Path.Combine(AppContext.BaseDirectory,"active.flag");
 bool done,closing,created;
 readonly bool test;
 readonly System.Windows.Forms.Timer clock=new(){Interval=200};
 Label Line(string text,int x,int y,int w,int h,float font,bool bold=false){
  var l=new Label{Text=text,Bounds=new(x,y,w,h),ForeColor=fg,TextAlign=ContentAlignment.MiddleLeft,Font=new Font("Segoe UI",font,bold?FontStyle.Bold:FontStyle.Regular)};
  Controls.Add(l);return l;
 }
 Button Btn(string t,int x,int y,int w,Action action){
  var b=new Button{Bounds=new(x,y,w,42),Text=t,FlatStyle=FlatStyle.Flat,ForeColor=fg,BackColor=card,Font=new Font("Segoe UI",10,FontStyle.Bold),Cursor=Cursors.Hand};
  b.FlatAppearance.BorderSize=0;b.Click+=(_,_)=>action();Controls.Add(b);return b;
 }
 void Mode(bool fx){
  audio.fx.wet=fx;
  wet.BackColor=fx?blue:card;wet.ForeColor=fg;
  dry.BackColor=fx?card:blue;dry.ForeColor=fg;
 }
 TrackBar Slider(string name,int y,int min,int max,int val,Func<int,string> fmt,Action<int> change){
  Line(name,24,y,310,25,11,true);
  var number=Line("",342,y,126,25,11,true);number.ForeColor=mint;number.TextAlign=ContentAlignment.MiddleRight;
  var s=new TrackBar{Minimum=min,Maximum=max,Value=val,TickStyle=TickStyle.None,Bounds=new(15,y+29,465,36),AutoSize=false,SmallChange=1,LargeChange=5};
  void Set(){number.Text=fmt(s.Value);change(s.Value);}
  s.ValueChanged+=(_,_)=>{Set();Mode(true);};Set();Controls.Add(s);return s;
 }
 public Stage(bool testRun){
  test=testRun;
  Text="BudsStage  ·  Galaxy Buds4 Pro";StartPosition=FormStartPosition.CenterScreen;
  FormBorderStyle=FormBorderStyle.FixedSingle;MaximizeBox=false;
  BackColor=Color.FromArgb(8,10,19);ClientSize=new(494,613);
  status=Line("Подключаю звук Windows…",24,58,453,36,11);
  dry=Btn("А   Без эффектов",24,106,217,()=>Mode(false));
  wet=Btn("Б   Обработка",251,106,217,()=>Mode(true));
  var w=Slider("Ширина сцены",168,100,180,138,v=>v+" %",v=>audio.fx.width=v/100f);
  var r=Slider("Пространство",240,0,50,21,v=>v+" %",v=>audio.fx.room=v/100f);
  var b=Slider("Бас",312,-30,50,22,v=>((float)v/10).ToString("+0.0;-0.0;0.0")+" дБ",v=>audio.fx.bass=v/10f);
  Btn("Мягко",24,384,138,()=>{w.Value=114;r.Value=8;b.Value=10;Mode(true);});
  Btn("Шире",174,384,144,()=>{w.Value=138;r.Value=21;b.Value=22;Mode(true);});
  Btn("Просторно",330,384,138,()=>{w.Value=155;r.Value=32;b.Value=15;Mode(true);});
  level=Line("",24,433,452,28,10);
  Line("Выключи звук на самом внешнем устройстве.",24,460,456,24,10).ForeColor=Color.LightSteelBlue;
  exit=Btn("Закрыть и вернуть обычный SSC",24,498,444,Close);
  foreach(Control item in Controls)item.Top+=46;
  var mast=new Panel{Bounds=new(0,0,494,102),BackColor=BackColor};
  Controls.Add(mast);
  var picture=Path.Combine(AppContext.BaseDirectory,"Reference.png");
  if(File.Exists(picture)){
    using var img=Image.FromFile(picture);
    mast.BackgroundImage=new Bitmap(img);mast.BackgroundImageLayout=ImageLayout.None;
    mast.Disposed+=(_,_)=>mast.BackgroundImage?.Dispose();
  }
  mast.Paint+=(_,e)=>{
   var g=e.Graphics;
   g.Clear(BackColor);
   if(mast.BackgroundImage!=null)g.DrawImage(mast.BackgroundImage,new Rectangle(235,0,259,102),new Rectangle(242,200,259,102),GraphicsUnit.Pixel);
   g.SmoothingMode=System.Drawing.Drawing2D.SmoothingMode.AntiAlias;
   using var black=new SolidBrush(BackColor);using var pink=new SolidBrush(Color.FromArgb(255,135,189));
   using var cobalt=new SolidBrush(Color.FromArgb(55,116,255));using var ice=new SolidBrush(mint);
   void Slash(int n,Brush br)=>g.FillPolygon(br,new Point[]{new(0,0),new(310+n,0),new(260+n,102),new(0,102)});
   Slash(16,pink);Slash(13,black);Slash(8,cobalt);Slash(0,black);
   void Ring(int r,Brush br){using var p=new Pen(br,3);g.DrawEllipse(p,41-r,51-r,2*r,2*r);}
   Ring(20,cobalt);Ring(13,Brushes.White);Ring(6,pink);
   using var title=new Font("Impact",29,FontStyle.Italic,GraphicsUnit.Pixel);
   using var tag=new Font("Consolas",12,FontStyle.Bold,GraphicsUnit.Pixel);
   g.DrawString("BUDSSTAGE",title,Brushes.White,71,22);
   g.DrawString("03  /  GALAXY BUDS4 PRO",tag,ice,75,64);
   g.FillRectangle(cobalt,0,99,494,3);
  };
  foreach(Control item in Controls)if(item is TrackBar)item.BackColor=BackColor;
  level.ForeColor=mint;
  Mode(true);
  KeyPreview=true;
  KeyDown+=(_,e)=>{if(e.KeyCode==Keys.A||e.KeyCode==Keys.B){Mode(e.KeyCode==Keys.B);e.SuppressKeyPress=true;}};
  FormClosing+=(_,e)=>{if(!done){e.Cancel=true;if(!closing){closing=true;audio.enabled=false;cancel.Cancel();exit.Enabled=false;status.Text="Возвращаю исходный профиль…";}}};
  clock.Tick+=(_,_)=>{
    if(audio.error.Length>0){cancel.Cancel();return;}
    level.Text=(audio.peak>.0001f?"Есть сигнал":"Ожидание музыки")+"    ·    "+(audio.fx.lastGain<.999f?"Лимитер работает":"Защита пиков включена");
  };
  Shown+=async(_,_)=>await Run();
 }
 async Task Run(){
  if(test)Hide();
  string reason="";
  var t=new Thread(audio.Run){IsBackground=true,Priority=ThreadPriority.AboveNormal};
  try{
   if(File.Exists(flag)){await Route.Restore();File.Delete(flag);}
   using(var initial=new Route()){
    await initial.Connect();
    await initial.WaitForBuds(s=>status.Text=s,cancel.Token);
   }
   cancel.Token.ThrowIfCancellationRequested();
   status.Text="Подключаю звук Windows…";
   t.Start();clock.Start();
   for(int i=0;i<80&&!audio.ready&&audio.error.Length==0;i++)await Task.Delay(100);
   if(!audio.ready)throw new IOException(audio.error.Length>0?audio.error:"Нет аудиовыхода");
   cancel.Token.ThrowIfCancellationRequested();
   using var bc=new Route();await bc.Connect();
   var dot=Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.ProgramFiles),"dotnet","dotnet.exe");
   var watch=new ProcessStartInfo(dot){UseShellExecute=false,CreateNoWindow=true};
   watch.ArgumentList.Add(typeof(Program).Assembly.Location);watch.ArgumentList.Add("--watch");watch.ArgumentList.Add(Environment.ProcessId.ToString());
   Process.Start(watch);
   await bc.Prepare(()=>{File.WriteAllText(flag,"temporary");created=true;});
   using var monitor=new Route();await monitor.Connect();
   if(test)cancel.CancelAfter(17000);
   await monitor.Listen(audio,s=>{status.Text=s;},cancel.Token);
  }catch(OperationCanceledException){if(!closing&&!test)reason="Не удалось открыть поток за отведённое время.";}
  catch(Exception e){reason=e.Message;}
  finally{
   clock.Stop();audio.enabled=false;audio.stop=true;if(t.IsAlive)t.Join(1800);
   if(audio.error.Length>0)reason=audio.error;
   Route.Log($"Capture frames={audio.frames} skips={audio.skips} gaps={audio.gaps} error={reason}");
   if(created)try{await Route.Restore();File.Delete(flag);}catch(Exception e){reason+=" Проверь профиль SSC в BlueCaster. "+e.Message;Route.Log(reason);}
   if(!test&&reason.Length>0)MessageBox.Show(reason,"BudsStage");
   done=true;Close();
  }
 }
}

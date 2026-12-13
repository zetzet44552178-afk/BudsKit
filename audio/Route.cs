using System.IO.Pipes;
using System.Security.Principal;
using System.Text.Json.Nodes;
using System.Text;
using System.Diagnostics;

sealed class Route:IDisposable {
 static readonly string Address=Environment.GetEnvironmentVariable("BUDS_ADDRESS")?.Trim().ToUpperInvariant();
 public const string Original="Galaxy Buds4 Pro | SSC",Effect="BudsStage | Buds4 SSC 96";
 readonly NamedPipeClientStream pipe=new(".","bluecaster-"+WindowsIdentity.GetCurrent().User.Value,PipeDirection.InOut,PipeOptions.Asynchronous);
 JsonNode state;
 int id;
 public static string LogPath=>Path.Combine(AppContext.BaseDirectory,"Session.log");
 public static void Log(string s){try{File.AppendAllText(LogPath,$"{DateTime.Now:HH:mm:ss} {s}\n");}catch{}}
 public void Dispose()=>pipe.Dispose();
 void Send(object msg){
  var d=System.Text.Json.JsonSerializer.SerializeToUtf8Bytes(msg);
  pipe.Write(BitConverter.GetBytes(d.Length));pipe.Write(d);pipe.Flush();
 }
 async Task<JsonNode> Next(CancellationToken token){
  byte[] h=new byte[4];await pipe.ReadExactlyAsync(h,token);
  int n=BitConverter.ToInt32(h);
  if(n<=0||n>4194304)throw new IOException("IPC");
  byte[] b=new byte[n];await pipe.ReadExactlyAsync(b,token);
  return JsonNode.Parse(b);
 }
 public async Task Connect(){
  await pipe.ConnectAsync(3000);
  Send(new {type="hello",protocol=1,client="BudsStage/1"});
  using var t=new CancellationTokenSource(5000);
  while(true){var m=await Next(t.Token);if(m["type"]?.ToString()=="snapshot"){state=m["state"];return;}}
 }
 public async Task Request(string method,object args){
  Send(new {type="request",id=++id,method,@params=args});
  using var t=new CancellationTokenSource(9000);
  while(true){
   var m=await Next(t.Token);
   if(m["id"]?.GetValue<int>()!=id)continue;
   if(m["error"]!=null)throw new IOException(method+" "+m["error"]?["code"]);
   return;
  }
 }
 JsonNode Profile(string name)=>state["profiles"].AsArray().FirstOrDefault(p=>p["name"].ToString()==name);
 public bool Ours=>Profile(Effect)?["app_exe"]?.ToString()=="BudsStage.exe" && Profile(Effect)?["device_address"]?.ToString()==Address;
 public string Current=>state["stream"]?["profile"]?.ToString();
 public async Task WaitForBuds(Action<string> report,CancellationToken cancel){
  if(state["active_profile"]?.ToString()!=Original)return;
  JsonNode st=state["stream"];
  bool waiting=false;
  while(true){
   if(st!=null){
    string mode=st["state"]?.ToString(),name=st["profile"]?.ToString();
    if(mode=="streaming" || (name!=null && name!=Original))return;
    if(!waiting){
     waiting=true;report("Жду подключения Buds…");
     Log("Waiting for the original SSC profile");
    }
   }
   var m=await Next(cancel);
   st=m["event"]?["kind"]?.ToString()=="stream"?m["event"]["value"]:null;
  }
 }
 public async Task Prepare(Action begin){
  var p=Profile(Original)?.DeepClone();
  if(p==null||p["device_address"]?.ToString()!=Address||Current!=Original||state["stream"]["state"].ToString()!="streaming")
    throw new Exception("Сначала подключи Galaxy Buds4 Pro через профиль SSC в BlueCaster.");
  if(Profile(Effect)!=null)throw new Exception("Временный профиль уже есть. Сначала верни исходный профиль.");
  string folder=Path.Combine(AppContext.BaseDirectory,"Rollback",DateTime.Now.ToString("yyyyMMdd-HHmmss"));
  Directory.CreateDirectory(folder);
  foreach(var name in new[]{"profiles.json","settings.json"}){
   File.Copy(Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.ApplicationData),"BlueCaster",name),Path.Combine(folder,name));
  }
  p["name"]=Effect;p["capture_mode"]="app";p["app_exe"]="BudsStage.exe";p["app_name"]="BudsStage";
  begin();
  await Request("profile.save",new {profile=p});
  Log("Temporary profile saved");
  await Request("stream.start",new {profile=Effect});
 }
 public async Task Listen(Audio a,Action<string> report,CancellationToken cancel){
  using var expiry=CancellationTokenSource.CreateLinkedTokenSource(cancel);
  expiry.CancelAfter(33000);
  bool seen=false, waiting=false;
  JsonNode st=state["stream"];
  try{
   while(true){
    if(st!=null){
     var info=st["info"];string name=st["profile"]?.ToString();
     string kind=info?["source"]?["kind"]?.ToString();
     bool valid=name==Effect && st["state"]?.ToString()=="streaming" && kind=="app" &&
        info?["source"]?["name"]?.ToString().Equals("BudsStage.exe",StringComparison.OrdinalIgnoreCase)==true;
     a.enabled=valid;
     string mode=st["state"]?.ToString();
     string key=st["message"]?["key"]?.ToString();
     if(waiting && mode=="idle" && key=="status.ready"){
      // When a reconnect times out, stream.start briefly publishes Idle.
      // Confirm a manual stop before disposing the temporary profile.
      await Task.Delay(750,cancel);
      using var confirm=new Route();await confirm.Connect();
      if(confirm.Current!=Effect)return;
      st=confirm.state["stream"];continue;
     }
     bool paused=seen && !valid && (name==null||name==Effect) &&
       ((mode=="idle" && key=="status.device_off") || mode=="connecting" || mode=="reconnecting" ||
        (mode=="streaming" && info==null));
     if(paused&&!waiting){
       waiting=true;
       Log("Waiting for BlueCaster to resume the Buds session");
       report("Жду подключения Buds…");
     }
     if(valid&&(!seen||waiting)){
      seen=true;waiting=false;expiry.CancelAfter(Timeout.Infinite);
      string fmt=$"{info["codec"]}  ·  {info["bitrate_kbps"]} кбит/с  ·  {info["bits"]} бит  ·  {info["sample_rate"].GetValue<int>()/1000} кГц";
      Log("Active: "+fmt);report(fmt);
     }
     if(seen && !valid && !paused)return;
     if(name==Effect&&st["state"]?.ToString()=="error")throw new IOException("BlueCaster не смог подключить наушники.");
    }
    var m=await Next(expiry.Token);
    st=m["event"]?["kind"]?.ToString()=="stream"?m["event"]["value"]:null;
   }
  }finally{a.enabled=false;}
 }
 public static async Task Restore(){
  using var bc=new Route();await bc.Connect();
  if(!bc.Ours)return;
  var stream=bc.state["stream"];
  bool manual=stream?["state"]?.ToString()=="idle" && stream?["message"]?["key"]?.ToString()=="status.ready";
  if(!manual && (bc.Current==Effect || (bc.Current==null&&bc.state["active_profile"]?.ToString()==Effect))){
    await bc.Request("stream.start",new {profile=Original});
    await Task.Delay(1700);
  }
  using var fresh=new Route();await fresh.Connect();
  if(fresh.Current==Effect)throw new IOException("BlueCaster не переключился на исходный профиль.");
  if(fresh.Ours)await fresh.Request("profile.delete",new {name=Effect});
  Log("Temporary profile removed");
 }
}

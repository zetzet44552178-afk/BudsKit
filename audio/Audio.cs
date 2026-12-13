using System.Runtime.InteropServices;
using System.Diagnostics;

[ComImport,Guid("72A22D78-CDE4-431D-B8CC-843A71199B6D"),InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
public interface IOperation {
 [PreserveSig] int GetActivateResult(out int hr,out IntPtr activated);
}
[ComVisible(true),Guid("41D949AB-9862-444A-80F6-C261334DA5EB"),InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
public interface ICompletion {
 [PreserveSig] int ActivateCompleted(IOperation op);
}
[ComVisible(true),ClassInterface(ClassInterfaceType.None)]
public class Completion:ICompletion {
 public ManualResetEventSlim done=new(); public IntPtr ptr;public int result;
 public int ActivateCompleted(IOperation op){
  try {int r=op.GetActivateResult(out result,out ptr);if(r<0)result=r;}
  catch(Exception e){result=e.HResult;}finally{done.Set();}return 0;
 }
}
unsafe class Audio {
 [DllImport("Mmdevapi.dll",CharSet=CharSet.Unicode,ExactSpelling=true)]
 static extern int ActivateAudioInterfaceAsync(string path,ref Guid iid,IntPtr args,ICompletion callback,out IOperation op);
 [DllImport("ole32.dll")] static extern int CoCreateInstance(ref Guid cls,IntPtr u,int ctx,ref Guid iid,out IntPtr p);
 [DllImport("winmm.dll")]static extern int timeBeginPeriod(int p);
 [DllImport("winmm.dll")]static extern int timeEndPeriod(int p);
 static readonly string Endpoint=Environment.GetEnvironmentVariable("BUDS_OUTPUT_ID");
 static void Check(int hr){if(hr<0)Marshal.ThrowExceptionForHR(hr);}
 static IntPtr Fn(IntPtr p,int i)=>Marshal.ReadIntPtr(Marshal.ReadIntPtr(p),i*IntPtr.Size);
 static void Drop(IntPtr p){if(p!=0)Marshal.Release(p);}
 static IntPtr Output(){
  Guid cls=new("BCDE0395-E52F-467C-8E3D-C4579291692E"),iid=new("A95664D2-9614-4F35-A746-DE8DB63617E6");
  Check(CoCreateInstance(ref cls,0,1,ref iid,out var en));
  IntPtr dev=0,id=0;
  try{
   Check(((delegate* unmanaged<IntPtr,int,int,IntPtr*,int>)Fn(en,4))(en,0,1,&dev));
   Check(((delegate* unmanaged<IntPtr,IntPtr*,int>)Fn(dev,5))(dev,&id));
   if(string.IsNullOrWhiteSpace(Endpoint)||!Endpoint.Equals(Marshal.PtrToStringUni(id),StringComparison.OrdinalIgnoreCase))throw new Exception("Проверь BUDS_OUTPUT_ID и выход Windows.");
   return dev;
  }catch{Drop(dev);throw;} finally{Marshal.FreeCoTaskMem(id);Drop(en);}
 }
 static IntPtr Capture(Guid iid) {
  // Windows process loopback: exclude our own process tree.
  int* args=stackalloc int[]{1,Environment.ProcessId,1};
  long* pv=stackalloc long[]{65,12,(long)args};
  Completion cb=new();
  Check(ActivateAudioInterfaceAsync(@"VAD\Process_Loopback",ref iid,(IntPtr)pv,cb,out var op));
  if(!cb.done.Wait(5000))throw new TimeoutException("WASAPI не ответил");
  GC.KeepAlive(op);Check(cb.result);
  Check(Marshal.QueryInterface(cb.ptr,in iid,out var cap));Drop(cb.ptr);return cap;
 }
 static IntPtr Service(IntPtr p,string guid){
  Guid g=new(guid);IntPtr v=0;
  Check(((delegate* unmanaged<IntPtr,Guid*,IntPtr*,int>)Fn(p,14))(p,&g,&v));return v;
 }
 static void Start(IntPtr p)=>Check(((delegate* unmanaged<IntPtr,int>)Fn(p,10))(p));
 static void End(IntPtr p){if(p!=0)((delegate* unmanaged<IntPtr,int>)Fn(p,11))(p);}
 static uint Count(IntPtr p,int method){
  uint n=0;Check(((delegate* unmanaged<IntPtr,uint*,int>)Fn(p,method))(p,&n));return n;
 }
 static void Init(IntPtr p,bool cap,EventWaitHandle ev){
  // stereo, 96 kHz, IEEE float
  ushort* f=stackalloc ushort[]{0xfffe,2,30464,1,47104,11,8,32,22,32,3,0,3,0,0,16,128,0xaa00,0x3800,0x719b};
  *(uint*)(f+4)=96000*8;
  *(Guid*)(f+12)=new Guid("00000003-0000-0010-8000-00aa00389b71");
  Check(((delegate* unmanaged<IntPtr,int,uint,long,long,ushort*,IntPtr,int>)Fn(p,3))(p,0,cap?0x80060000u:0x80000000u,800000,0,f,0));
  if(cap)Check(((delegate* unmanaged<IntPtr,IntPtr,int>)Fn(p,13))(p,ev.SafeWaitHandle.DangerousGetHandle()));
 }
 public volatile bool stop,ready,enabled;
 public volatile string error="";
 public int gaps,skips; public long frames; public volatile float peak;
 public readonly Dsp fx=new();
 public void Run(){
  IntPtr dev=0,rc=0,cc=0,read=0,write=0;
  using var ev=new AutoResetEvent(false);
  timeBeginPeriod(1);
  try {
   Guid iid=new("1CB9AD4C-DBFA-4c32-B178-C2F568A703B2");
   dev=Output();
   Check(((delegate* unmanaged<IntPtr,Guid*,int,IntPtr,IntPtr*,int>)Fn(dev,3))(dev,&iid,23,0,&rc));
   cc=Capture(iid);
   Init(cc,true,ev);Init(rc,false,ev);
   read=Service(cc,"C8ADBD64-E71E-48a0-A4DE-185C395CD317");
   write=Service(rc,"F294ACFC-3146-4483-A7BF-ADDCA7C260E2");
   uint max=Count(rc,4);
   var ring=new float[65536];int head=0,tail=0; const int mask=65535;
   Start(cc);Start(rc);ready=true;
   long last=Environment.TickCount64;
   bool filling=true;
   while(!stop){
    ev.WaitOne(4);
    if(Environment.TickCount64-last>1500){Drop(Output());last=Environment.TickCount64;}
    while(Count(read,5)>0){
     uint size=0,flags=0;float* b=null;
     Check(((delegate* unmanaged<IntPtr,float**,uint*,uint*,IntPtr,IntPtr,int>)Fn(read,3))(read,&b,&size,&flags,0,0));
     if((flags&1)!=0)gaps++;
     for(int i=0;i<2*size;i++)ring[tail++&mask]=(flags&2)!=0?0:b[i];
     frames+=size;
     Check(((delegate* unmanaged<IntPtr,uint,int>)Fn(read,4))(read,size));
    }
    if(tail-head>15360){head=tail-7680;skips++;}
    int pad=(int)Count(rc,6),n=Math.Min((int)max,2880)-pad;
    if(n<=0)continue;
    if(filling && tail-head>=7680)filling=false;
    if(!filling&&tail-head<2*n){n=Math.Min(n,(tail-head)/2);if(n==0){if(pad>0)continue;filling=true;n=960;}}
    float* dest=null;
    Check(((delegate* unmanaged<IntPtr,int,float**,int>)Fn(write,3))(write,n,&dest));
    float pk=0;
    for(int j=0;j<n;j++){
     float l=filling?0:ring[head++&mask],r=filling?0:ring[head++&mask];
     fx.Tick(ref l,ref r);
     pk=Math.Max(pk,Math.Max(Math.Abs(l),Math.Abs(r)));
     dest[2*j]=enabled?l:0;dest[2*j+1]=enabled?r:0;
    }
    peak=Math.Max(pk,peak*.93f);
    Check(((delegate* unmanaged<IntPtr,int,int,int>)Fn(write,4))(write,n,0));
    if(head>100000000){tail-=65536*1024;head-=65536*1024;}
   }
  }catch(Exception e){error=$"{e.Message} ({e.HResult:X})";}
  finally{End(cc);End(rc);Drop(read);Drop(write);Drop(cc);Drop(rc);Drop(dev);timeEndPeriod(1);}
 }
}

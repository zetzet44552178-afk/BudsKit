var fx=new Dsp(){room=.5f,width=1.8f,bass=5};
var rand=new Random(40);float peak=0;double diff=0,baseError=0;
for(int i=0;i<960000;i++){
 float x=rand.NextSingle()*2-1,y=rand.NextSingle()*2-1;
 if(i>300000){x=.32f*MathF.Sin(i*.021f);y=.2f*MathF.Sin(i*.029f);}
 if(i==620000)fx.wet=false;
 fx.Tick(ref x,ref y);peak=Math.Max(peak,Math.Max(Math.Abs(x),Math.Abs(y)));
 if(i>400000&&i<610000)diff+=Math.Abs(x-.32f*.82f*MathF.Sin((i-512)*.021f));
 if(i>800000)baseError+=Math.Abs(x-.32f*.82f*MathF.Sin((i-512)*.021f));
}
Console.WriteLine($"peak {peak}, processed deviation {diff}, bypass error {baseError}");
if(!(peak<=.88f&&diff>10&&baseError<.02))throw new Exception("Test failed");

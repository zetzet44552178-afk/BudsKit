sealed class Dsp {
 public volatile float width=1.38f, room=.21f, bass=2.2f;
 public volatile bool wet=true;
 public volatile float lastGain=1;
 float w=1,send,lo,midLow,sideLow,air,band,blend,level=1;
 double limit=1;
 double dryPower=.001,wetPower=.001;
 readonly float[] history=new float[4096],delay=new float[1024];
 int at,hold;
 public void Tick(ref float l,ref float r){
  if(!float.IsFinite(l)||!float.IsFinite(r)){l=0;r=0;}
  if((at&31)==0){
   w+=.018f*(width-w);send+=.018f*(room-send);
   lo+=.018f*(MathF.Pow(10,bass/20)-1-lo);
   float match=(float)Math.Clamp(Math.Sqrt((dryPower+1e-8)/(wetPower+1e-8)),.54,1);
   level+=.001f*(match-level);
  }
  float goal=wet?1:0;
  blend+=.0006f*(goal-blend);
  if(Math.Abs(goal-blend)<.00006f)blend=goal;
  float m=(l+r)*.5f,s=(l-r)*.5f;
  midLow+=.00685f*(m-midLow);
  sideLow+=.014f*(s-sideLow);
  air+=.31f*(m-air);band+=.026f*(air-band);
  history[at&4095]=air-band;
  float early=.58f*history[(at-1091)&4095]-.44f*history[(at-1631)&4095]+.29f*history[(at-2311)&4095]-.18f*history[(at-3097)&4095];
  float a=m+lo*midLow,b=s+(w-1)*(s-sideLow)+send*early;
  dryPower+=.000022*(m*m+s*s-dryPower);
  wetPower+=.000022*(a*a+b*b-wetPower);
  float left=.82f*(l+blend*(level*(a+b)-l));
  float right=.82f*(r+blend*(level*(a-b)-r));
  // 5.3 ms of look-ahead; one gain envelope for both channels.
  float target=.88f/Math.Max(.88f,Math.Max(Math.Abs(left),Math.Abs(right)));
  if(target<=limit){limit=target;hold=600;}
  else if(hold>0)hold--;
  else limit+=(1-limit)*.00009f;
  int z=2*(at&511);at=(at+1)&8191;
  l=Math.Clamp(delay[z]*(float)limit,-.88f,.88f);r=Math.Clamp(delay[z+1]*(float)limit,-.88f,.88f);
  delay[z]=left;delay[z+1]=right;lastGain=(float)limit;
 }
}

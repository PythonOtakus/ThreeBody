using System.Diagnostics;
using System.Runtime.InteropServices;

// Run from project root. The DLL is built from the two source functions by build_native.py.
var h = MemoryMarshal.Cast<byte,float>(File.ReadAllBytes("Content/Data/chaoge-terrain.bin")).ToArray();
if (h.Length != 513*257) throw new InvalidDataException("Unexpected grid");
var library = NativeLibrary.Load(Path.GetFullPath("Saved/Migration/RuleBench/kernel.dll"));
var native = Marshal.GetDelegateForFunctionPointer<Batch>(NativeLibrary.GetExport(library, "Batch"));
const int count = 131072;
float[] x = new float[count], z = new float[count], cpp = new float[count], cs = new float[count];
var random = new Random(731);
for (int i=0; i<count; i++) {
    x[i] = random.NextSingle()*1600-800;
    z[i] = random.NextSingle()*800-400;
}
foreach (int mode in new[]{0,1}) {
    void Managed() {
        if (mode == 0) for (int i=0;i<count;i++) cs[i]=Sample(h,x[i],z[i]);
        else for (int i=0;i<count;i++) cs[i]=MathF.Sin(x[i]*.784f)*.197f;
    }
    void Native() => native(mode, count, h, x, z, cpp);
    Managed(); Native();
    float max = 0;
    for (int i=0;i<count;i++) max=MathF.Max(max,MathF.Abs(cs[i]-cpp[i]));
    if (!float.IsFinite(max) || max>1e-4f) throw new InvalidDataException($"max error {max}");
    long[] a=new long[21], b=new long[21];
    for (int i=0;i<a.Length;i++) {
        if (i%2==0) {a[i]=Time(Native); b[i]=Time(Managed);}
        else {b[i]=Time(Managed); a[i]=Time(Native);}
    }
    Array.Sort(a); Array.Sort(b);
    double scale = 1e9 / Stopwatch.Frequency / count;
    Console.WriteLine($"{(mode==0?"Terrain":"Swing")} N={count} maxAbs={max:G5} median ns/sample native={a[10]*scale:F2} managed={b[10]*scale:F2}");
}
NativeLibrary.Free(library);
static long Time(Action f) { long t=Stopwatch.GetTimestamp(); f(); return Stopwatch.GetTimestamp()-t; }
static float Sample(float[] h,float x,float z) {
    float u=Math.Clamp((x+768f)/3f,0,512f-1e-4f);
    float v=Math.Clamp((z+384f)/3f,0,256f-1e-4f);
    int i=(int)v*513+(int)u;
    float a=u-(int)u,b=v-(int)v;
    float p=h[i],q=h[i+1],r=h[i+513],s=h[i+514];
    return a+b<=1f ? p+(q-p)*a+(r-p)*b : s+(r-s)*(1f-a)+(q-s)*(1f-b);
}
[UnmanagedFunctionPointer(CallingConvention.Cdecl)]
delegate void Batch(int mode,int count,float[] grid,float[] x,float[] z,[Out] float[] output);

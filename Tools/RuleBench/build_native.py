"""In an x64 MSVC environment, run from the project root. No editor or game is launched."""
import subprocess
from pathlib import Path

source = Path("Source/ThreeBody/ThreeBodyMath.h").read_text(encoding="utf8")
out = Path("Saved/Migration/RuleBench")
out.mkdir(parents=True, exist_ok=True)
code = """
#include <cmath>
#include <algorithm>
using int32=int;
namespace FMath {
template<class T> T Clamp(T f, T lo, T hi){return std::clamp(f,lo,hi);}
float FloorToFloat(float f){return std::floor(f);}
float Sin(float f){return std::sin(f);}
}
namespace ThreeBodyWorldData {
constexpr int TerrainCols=513,TerrainRows=257;
constexpr float PendulumOmega=.784f,PendulumAmplitude=.197f;
static const float* data;
const float* TerrainHeights(){return data;}
}
"""
# Frozen native reference for the swing expression now owned by SwingRules.cs.
code += "inline float PendulumAngle(float t){return FMath::Sin(t*ThreeBodyWorldData::PendulumOmega)*ThreeBodyWorldData::PendulumAmplitude;}\n"
for name in ("TerrainHeightM",):
    start = source.index("inline float "+name+"(")
    code += source[start:source.index("\n\t}",start)+3] + "\n"
code += """
extern "C" __declspec(dllexport) void Batch(int mode,int n,const float* grid,
    const float* x,const float* z,float* result){
    ThreeBodyWorldData::data=grid;
    if(mode==0) for(int i=0;i<n;i++) result[i]=TerrainHeightM(x[i],z[i]);
    else for(int i=0;i<n;i++) result[i]=PendulumAngle(x[i]);
}
"""
(out/"kernel.cpp").write_text(code, encoding="utf8")
subprocess.run(["cl.exe","/nologo","/std:c++17","/O2","/EHsc","/LD","kernel.cpp"],cwd=out,check=True)

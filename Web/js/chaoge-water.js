;(function (root) {
 'use strict'
 // 三体 · 朝歌之路 — 双湖水体：避热湖（开放青绿水面 + 岸边薄冰/泡沫）与浸泡湖（青蓝冰湖 + 浮冰/冰裂，可随 setThaw 解冻）。
 // 依赖全局：T / V（models.js）、CG_WATER / cgLakeOutline / cgLakeQ / chaogeY（chaoge-data.js）。
 // 用法：const water = buildChaogeWater(scene, { floesHot: 40, floesSoak: 54, hotQ: 1.19, soakQ: 1.19, seed: 4242 })
 // 浮冰数量：默认 40 / 54；显式正数限制在 36–44 / 48–60（0 关闭）；浮冰+岸圈总实例 ≤ 190
 // 返回：{ hotLake, soakLake, floes, tick(t, sunDir, fogColor, fogDensity), setThaw(v), dispose() }
 // hotLake / soakLake 为已加入 scene 的 T.Mesh；floes 为已加入 scene 的 T.Group（内含 4 个 InstancedMesh）。

 const MAX_INSTANCES = 190   // 全部浮冰 + 岸冰实例总预算
 const LAKE_VERT = `
attribute float aShore;
uniform float uTime;
uniform float uWaveAmp;
varying vec3 vWorld;
varying vec3 vWNormal;
varying float vShore;
varying float vWaveH;
// 多向短波：返回 (高度(仅前两组用于位移), dh/dx, dh/dz(4 组用于解析法线/闪烁))；与 JS _cgwWaveJS 保持一致
vec3 cgwWave(vec2 p, float t){
 vec2 d1=vec2(0.6235,0.7818), d2=vec2(0.9327,-0.3607), d3=vec2(-0.4197,0.9077), d4=vec2(0.2810,0.9597);
 float p1=dot(p,d1)*0.78+t*1.85;
 float p2=dot(p,d2)*1.35-t*2.35+1.3;
 float p3=dot(p,d3)*2.10+t*2.95+0.6;
 float p4=dot(p,d4)*3.10-t*3.75+2.2;
 float h=0.50*sin(p1)+0.26*sin(p2)+0.15*sin(p3)+0.09*sin(p4);
 vec2 g=0.50*0.78*cos(p1)*d1+0.26*1.35*cos(p2)*d2+0.15*2.10*cos(p3)*d3+0.09*3.10*cos(p4)*d4;
 return vec3(h,g);
}
void main(){
 vec4 wp = modelMatrix * vec4(position, 1.0);
 float sf = clamp(aShore, 0.0, 1.0);
 float t = uTime;
 vec2 q = wp.xz;
 vec2 d1=vec2(0.6235,0.7818), d2=vec2(0.9327,-0.3607), d3=vec2(-0.4197,0.9077), d4=vec2(0.2810,0.9597);
 float p1=dot(q,d1)*0.78+t*1.85, p2=dot(q,d2)*1.35-t*2.35+1.3;
 float p3=dot(q,d3)*2.10+t*2.95+0.6, p4=dot(q,d4)*3.10-t*3.75+2.2;
 // 位移只用较长两组短波（网格可解析），法线叠加全部 4 组 → 细碎高光而非大块起伏
 float hDisp=0.50*sin(p1)+0.26*sin(p2);
 vec2 g=0.50*0.78*cos(p1)*d1+0.26*1.35*cos(p2)*d2+0.15*2.10*cos(p3)*d3+0.09*3.10*cos(p4)*d4;
 float damp = 1.0 - smoothstep(0.80, 0.995, sf);   // 近岸/裙边衰减，避免水面与地形接缝错位
 wp.y += hDisp * uWaveAmp * damp;
 vWorld = wp.xyz;
 vShore = sf;
 vWaveH = (0.50*sin(p1)+0.26*sin(p2)+0.15*sin(p3)+0.09*sin(p4)) * damp;
 vWNormal = normalize(vec3(-g.x * uWaveAmp * damp * 3.3, 1.0, -g.y * uWaveAmp * damp * 3.3));
 gl_Position = projectionMatrix * viewMatrix * wp;
}`

 // 线性 HDR 输出（经全局 cinema composite 的 ACES 风格调色后呈青绿/青蓝）；雾在片元内按场景 FogExp2 公式混合。
 const LAKE_FRAG = `
uniform float uTime;
uniform vec3 uSun;
uniform vec3 uFogColor;
uniform float uFogDensity;
uniform float uFrost;
uniform vec2 uCenter;
uniform vec2 uRotCS;
uniform vec2 uRadii;
uniform float uWobPhase;
varying vec3 vWorld;
varying vec3 vWNormal;
varying float vShore;
varying float vWaveH;

float cgwHash(vec2 p){
 p = fract(p * vec2(0.1031, 0.1030));
 p += dot(p, p.yx + 33.33);
 return fract((p.x + p.y) * p.x);
}
float cgwNoise(vec2 p){
 vec2 i = floor(p), f = fract(p);
 f = f * f * (3.0 - 2.0 * f);
 float a = cgwHash(i);
 float b = cgwHash(i + vec2(1.0, 0.0));
 float c = cgwHash(i + vec2(0.0, 1.0));
 float d = cgwHash(i + vec2(1.0, 1.0));
 return mix(mix(a, b, f.x), mix(c, d, f.x), f.y);
}
float cgwFbm3(vec2 p){
 float s = 0.0, a = 0.5;
 mat2 m = mat2(0.80, 0.60, -0.60, 0.80);
 for (int i = 0; i < 3; i++){
  s += a * cgwNoise(p);
  p = m * p * 2.03 + vec2(17.1, 9.3);
  a *= 0.5;
 }
 return s / 0.875;
}
float cgwFbm(vec2 p){
 float s = 0.0, a = 0.5;
 mat2 m = mat2(0.80, 0.60, -0.60, 0.80);
 for (int i = 0; i < 4; i++){
  s += a * cgwNoise(p);
  p = m * p * 2.03 + vec2(17.1, 9.3);
  a *= 0.5;
 }
 return s / 0.9375;
}
// 与 cgLakeQ 一致的归一化湖内距离 q 与方位角
float cgwLakeQ(vec2 p, out float ang){
 vec2 d = p - uCenter;
 vec2 uv = vec2((d.x * uRotCS.x - d.y * uRotCS.y) / uRadii.x, (d.x * uRotCS.y + d.y * uRotCS.x) / uRadii.y);
 ang = atan(uv.y, uv.x);
 float r = length(uv);
 float wob = 1.0 + 0.085 * sin(3.0 * ang + uWobPhase) + 0.045 * sin(5.0 * ang + 1.9) + 0.028 * sin(2.0 * ang - 0.6);
 return r / wob;
}
// 实际可见水陆交线（由渲染地形与水位交点拟合：q 约 0.85–1.05，避热湖西南岸外凸）
float cgwShoreQ(float a){
#ifdef CG_ICE
 return 0.863 + 0.010 * sin(3.0 * a + 0.75) + 0.012 * sin(2.0 * a + 1.5);
#else
 float b = 0.876 + 0.012 * sin(a) + 0.004 * cos(2.0 * a);
 float d1 = a - 1.72; d1 = atan(sin(d1), cos(d1));
 float w1 = d1 < 0.0 ? 0.52 : 0.14;
 float d2 = a - 2.15; d2 = atan(sin(d2), cos(d2));
 float w2 = d2 < 0.0 ? 0.12 : 0.30;
 return b + 0.165 * exp(-(d1 * d1) / (w1 * w1)) + 0.055 * exp(-(d2 * d2) / (w2 * w2));
#endif
}

// ---------- 开放青绿水面（避热湖，浸泡湖解冻后同样使用） ----------
vec3 cgwOpenWater(vec2 p, vec3 vdir, float shore, float t, vec3 L, float amb, vec3 wn, float pxW, float waveH){
 // 大尺度深浅：墨绿深水 → 深青绿 → 松石绿亮斑（红通道压到近 0，抵消 composite 暖尘雾抬灰）
 float big = cgwFbm(p * 0.016 + vec2(3.1, 7.7));
 float med = cgwFbm(p * 0.040 + vec2(-1.3, 2.2) + vec2(t * 0.012, t * 0.006));
 float fine = cgwFbm3(p * 0.105 + vec2(5.4, 1.8) + vec2(t * 0.030, 0.0));
 float dm = big * 0.56 + med * 0.32 + fine * 0.12;
 vec3 col = mix(vec3(0.0, 0.210, 0.260), vec3(0.0, 0.300, 0.380), smoothstep(0.29, 0.61, dm));
 float liteMask = smoothstep(0.55, 0.80, dm) * (0.50 + 0.50 * smoothstep(0.35, 0.75, fine));
 col = mix(col, vec3(0.0, 0.420, 0.500), liteMask);
 // 湖心更深、近岸浅滩更亮更绿
 col *= mix(0.92, 1.0, smoothstep(0.0, 0.62, shore));
 float shoal = smoothstep(0.64, 0.975, shore);
 col = mix(col, vec3(0.0, 0.440, 0.390), shoal * 0.62);
 col *= amb;
 // 水下浅色光纹（缓慢流动，保持零红）
 float vein = cgwNoise(p * vec2(0.11, 0.30) + vec2(t * 0.025, -t * 0.010));
 col += vec3(0.0, 0.050, 0.045) * smoothstep(0.60, 0.92, vein) * (0.30 + 0.70 * shoal) * amb;

 // 法线扰动：几何波法线 wn + 同相位多向波 + 细碎噪声涟漪（各频按屏幕足迹抗锯齿）
 float aa1 = 1.0 - smoothstep(0.24, 0.62, 0.78 * pxW);
 float aa2 = 1.0 - smoothstep(0.24, 0.62, 1.35 * pxW);
 float aa3 = 1.0 - smoothstep(0.24, 0.62, 2.10 * pxW);
 float aa4 = 1.0 - smoothstep(0.24, 0.62, 3.10 * pxW);
 float aaN = 1.0 - smoothstep(0.24, 0.62, 6.283 * 0.85 * pxW);
 vec2 slope = vec2(0.0);
 float ph1 = dot(p, vec2(0.6235, 0.7818)) * 0.78 + t * 1.85;
 slope += vec2(0.6235, 0.7818) * cos(ph1) * 0.115 * aa1;
 float ph2 = dot(p, vec2(0.9327, -0.3607)) * 1.35 - t * 2.35 + 1.3;
 slope += vec2(0.9327, -0.3607) * cos(ph2) * 0.080 * aa2;
 float ph3 = dot(p, vec2(-0.4197, 0.9077)) * 2.10 + t * 2.95 + 0.6;
 slope += vec2(-0.4197, 0.9077) * cos(ph3) * 0.056 * aa3;
 float ph4 = dot(p, vec2(0.2810, 0.9597)) * 3.10 - t * 3.75 + 2.2;
 slope += vec2(0.2810, 0.9597) * cos(ph4) * 0.038 * aa4;
 vec2 rp = p * 0.85 + vec2(t * 0.22, -t * 0.16);
 float e = 0.16;
 float n0 = cgwNoise(rp);
 slope += vec2(cgwNoise(rp + vec2(e, 0.0)) - n0, cgwNoise(rp + vec2(0.0, e)) - n0) * (0.095 / e) * aaN;
 vec2 wind=mat2(.91,.414,-.414,.91)*p;
 float chop = .59*cgwNoise(wind*vec2(4.1,10.7)+vec2(.27,-.65)*t)+.41*cgwNoise(wind.yx*vec2(12.7,5.3)+slope*1.3+.41*t);
 float ripple = smoothstep(.43,.8,chop+.25*slope.x)*(1.-smoothstep(.022,.075,pxW));
 col *= .95+.12*ripple+.08*slope.y;
 col += vec3(.042,.054,.063)*ripple*shoal*amb;
 vec3 n = normalize(wn + vec3(-slope.x, 0.0, -slope.y));

 // 极轻微波峰透亮（避免大块明暗斑产生胶质感）
 float cw = clamp(waveH, -1.0, 1.0);
 col *= 1.0 + 0.050 * cw * amb;
 col += vec3(0.0, 0.010, 0.009) * smoothstep(0.35, 0.90, cw) * amb;
 // 克制的菲涅尔天空反射（深蓝青，避免泛白）
 float ndv = clamp(dot(n, vdir), 0.0, 1.0);
 float fres = 0.02 + 0.98 * pow(1.0 - ndv, 5.0);
 vec3 skyCol = vec3(0.02, 0.15, 0.33) * mix(0.75, 1.0, smoothstep(0.15, 0.75, L.y)) * amb;
 col = mix(col, skyCol, clamp(fres * 1.0, 0.0, 0.55));

 // 太阳高光与细碎波光（窄高光 + 极弱宽光晕）
 vec3 R = reflect(-vdir, n);
 float sd = max(dot(R, L), 0.0);
 float aaSp = 1.0 - smoothstep(0.24, 0.62, 6.283 * 3.1 * pxW);
 float aaSp2 = 1.0 - smoothstep(0.24, 0.62, 6.283 * 1.7 * pxW);
 float spark = 0.50 + 0.95 * cgwNoise(p * 3.1 + vec2(t * 1.7, -t * 1.2)) * aaSp;
 float spark2 = smoothstep(0.62, 0.95, cgwNoise(p * 1.7 + vec2(-t * 1.15, t * 0.85))) * aaSp2;
 float glint = pow(sd, 560.0) * 5.2 * spark + pow(sd, 140.0) * 0.12 * (0.5 + spark2);
 // 高光色随天象：夜间偏冷月白，白昼/暮色偏暖阳
 float lum = dot(uFogColor, vec3(0.2126, 0.7152, 0.0722));
 vec3 sunTint = mix(vec3(0.62, 0.78, 1.00), vec3(1.0, 0.90, 0.72), smoothstep(0.012, 0.050, lum));
 col += sunTint * glint * smoothstep(0.02, 0.25, L.y);

 // 岸线过渡：内侧浅青晕 + 很薄的浅青亮边/碎泡沫（噪声断开，衔接岸冰不硬切）
 float fn = cgwFbm(p * 0.34 + vec2(t * 0.040, -t * 0.030));
 fn = mix(0.5, fn, 1.0 - smoothstep(0.24, 0.62, 6.283 * 0.34 * pxW));
 float fn2 = cgwNoise(p * 1.10 + vec2(-t * 0.07, t * 0.05));
 fn2 = mix(0.5, fn2, 1.0 - smoothstep(0.24, 0.62, 6.283 * 1.10 * pxW));
 shore += (fn-.5)*.089+(fn2-.5)*.048;
 float edge = smoothstep(0.958, 0.993, shore);
 float halo = smoothstep(0.885, 0.985, shore) * (1.0 - edge);
 col = mix(col, vec3(0.0, 0.40, 0.43), halo * (0.22 + 0.30 * fn));
 float breakUp = smoothstep(0.30, 0.72, fn * 0.72 + fn2 * 0.28);
 float rim = edge * (0.08 + 0.68 * breakUp*breakUp);
 col = mix(col, vec3(0.29, 0.62, 0.69), clamp(rim * 0.80, 0.0, 0.88) * mix(amb, 1.0, 0.5));
 return col;
}

#ifdef CG_ICE
// Voronoi 边距（F2-F1），用于冰面裂纹
float cgwVoro(vec2 x){
 vec2 n = floor(x), f = fract(x);
 float d1 = 8.0, d2 = 8.0;
 for (int j = -1; j <= 1; j++){
  for (int i = -1; i <= 1; i++){
   vec2 g = vec2(float(i), float(j));
   vec2 o = vec2(cgwHash(n + g), cgwHash(n + g + vec2(19.1, 7.3)));
   vec2 r = g + o - f;
   float d = dot(r, r);
   if (d < d1){ d2 = d1; d1 = d; } else if (d < d2){ d2 = d; }
  }
 }
 return sqrt(d2) - sqrt(d1);
}
// ---------- 冰封青蓝湖面（浸泡湖；frost=1 全冰封，frost→0 渐变为开放水面） ----------
vec3 cgwIceColor(vec2 p, vec3 vdir, float shore, vec3 L, float frost, float amb, vec3 wn, float pxW, float waveH){
 // 深青蓝冰面底色：墨蓝 → 青蓝 → 亮青（抬绿压蓝，抵消 composite 暖雾后不偏紫）
 float ib = cgwFbm3(p * 0.030 + vec2(1.7, 4.2));
 float ib2 = cgwFbm3(p * 0.095 + vec2(-3.0, 1.1));
 float base = smoothstep(0.26, 0.74, ib * 0.62 + ib2 * 0.38);
 vec3 col = mix(vec3(0.0, 0.160, 0.300), vec3(0.0, 0.240, 0.420), base);
 float streak = cgwFbm3(vec2(p.x * 0.05 + p.y * 0.03, p.y * 0.16 - p.x * 0.02) + vec2(4.1, 0.7));
 col = mix(col, vec3(0.0, 0.360, 0.580), smoothstep(0.52, 0.84, streak) * 0.55);
 col = mix(col, vec3(0.010, 0.500, 0.740), smoothstep(0.80, 0.96, streak) * smoothstep(0.45, 0.72, ib) * 0.42);
 // 大块白蓝冰斑（约两成覆盖，边缘带碎冰颗粒；亮而不盖过 3D 浮冰）
 float pn = cgwFbm3(p * 0.050 + vec2(8.3, -2.1));
 float pn2 = cgwFbm3(p * 0.170 + vec2(2.7, 6.6));
 float pn3 = cgwNoise(p * 0.46 + vec2(1.3, 4.4));
 float icePatch = smoothstep(0.652, 0.718, pn + (pn2 - 0.5) * 0.22 + (pn3 - 0.5) * 0.09);
 float patchFade = smoothstep(0.12, 0.62, frost);
 vec3 patchCol = mix(vec3(0.22, 0.68, 0.92), vec3(0.55, 1.02, 1.26), smoothstep(0.25, 0.78, pn2));
 col = mix(col, patchCol, icePatch * 0.84 * patchFade);
 // 冰裂纹：稀疏强扭曲 Voronoi 主裂 + ridged 长裂缝（深蓝裂沟 + 细白芯，高对比不过白铺满）
 vec2 warp = vec2(cgwFbm3(p * 0.035 + vec2(3.7, 1.4)), cgwFbm3(p * 0.035 + vec2(9.2, 5.1))) - 0.5;
 vec2 wp = p + warp * 48.0;
 float dv1 = cgwVoro(wp * 0.078);
 float dv2 = cgwVoro(wp.yx * 0.19 + vec2(5.3, 1.9));
 float crackFade = smoothstep(0.05, 0.45, frost);
 float gate1 = 0.28 + 0.72 * smoothstep(0.44, 0.68, cgwFbm3(p * 0.045 + vec2(6.2, 2.8)));
 float halo = (1.0 - smoothstep(0.018, 0.095, dv1)) * gate1;
 float core1 = (1.0 - smoothstep(0.0, 0.026, dv1)) * gate1;
 float core2 = (1.0 - smoothstep(0.0, 0.022, dv2)) * smoothstep(0.58, 0.80, cgwFbm3(p * 0.07 + vec2(13.0, 4.0))) * 0.36;
 float ridge = 1.0 - abs(cgwFbm3(p * 0.060 + vec2(4.4, 1.2)) * 2.0 - 1.0);
 float longCrack = smoothstep(0.930, 0.992, ridge) * smoothstep(0.42, 0.68, cgwFbm3(p * 0.038 + vec2(21.0, 3.0)));
 col = mix(col, vec3(0.0, 0.030, 0.090), clamp(halo * 0.62, 0.0, 1.0) * crackFade);
 col = mix(col, vec3(0.95, 1.42, 1.58), clamp(core1 * 0.58 + core2 + longCrack * 0.52, 0.0, 1.0) * crackFade);
 // 近岸霜冰壳：窄而不规则的白蓝冰脚 + 岸线薄亮边
 float rim = smoothstep(0.885, 0.995, shore);
 float rn = cgwFbm3(p * 0.24 + vec2(0.0, 3.3));
 float crust = smoothstep(0.46, 0.80, rim * 0.95 + (rn - 0.5) * 0.85);
 col = mix(col, vec3(0.40, 0.95, 1.15), crust * 0.70 * smoothstep(0.15, 0.70, frost));
 float edge = smoothstep(0.960, 0.994, shore);
 col = mix(col, vec3(0.50, 1.02, 1.18), edge * (0.32 + 0.45 * smoothstep(0.35, 0.75, rn)) * smoothstep(0.10, 0.60, frost));
 col *= amb;
 // 低光泽高光 + 克制的菲涅尔天光
 vec2 sl = vec2(cgwNoise(p * 0.45 + vec2(4.0, 1.0)), cgwNoise(p * 0.45 + vec2(11.0, 2.0))) - 0.5;
 sl *= 1.0 - smoothstep(0.24, 0.62, 6.283 * 0.45 * pxW);
 vec3 n = normalize(vec3(wn.x * 0.40, 1.0, wn.z * 0.40) + vec3(-sl.x * 0.10, 0.0, -sl.y * 0.10));
 float ndv = clamp(dot(n, vdir), 0.0, 1.0);
 float fres = pow(1.0 - ndv, 4.0);
 vec3 skyCol = vec3(0.02, 0.15, 0.33) * amb;
 col = mix(col, skyCol, fres * 0.16);
 vec3 R = reflect(-vdir, n);
 float sd = max(dot(R, L), 0.0);
 float lum = dot(uFogColor, vec3(0.2126, 0.7152, 0.0722));
 vec3 sunTint = mix(vec3(0.62, 0.78, 1.00), vec3(1.0, 0.93, 0.82), smoothstep(0.012, 0.050, lum));
 col += sunTint * (pow(sd, 52.0) * 0.12 + pow(sd, 10.0) * 0.018) * (0.40 + 0.60 * icePatch);
 col *= 1.0 + 0.04 * clamp(waveH, -1.0, 1.0);
 return col;
}
#endif

void main(){
 vec2 p = vWorld.xz;
 float pxW = max(length(dFdx(p)), length(dFdy(p)));
 vec3 wn = normalize(vWNormal);
 vec3 vdir = normalize(cameraPosition - vWorld);
 vec3 L = normalize(uSun);
 float ang;
 float q = cgwLakeQ(p, ang);
 float shore = q / max(0.2, cgwShoreQ(ang));
 // 由雾色亮度推断天象明暗：寒夜明显压暗（约 0.36）、暮色略收、酷热/蓝日全亮
 float fogLum = dot(uFogColor, vec3(0.2126, 0.7152, 0.0722));
 float amb = mix(0.36, 1.0, smoothstep(0.004, 0.055, fogLum));
 vec3 col = cgwOpenWater(p, vdir, shore, uTime, L, amb, wn, pxW, vWaveH);
#ifdef CG_ICE
 float frost = clamp(uFrost, 0.0, 1.0);
 if (frost > 0.001){
  vec3 ice = cgwIceColor(p, vdir, shore, L, frost, amb, wn, pxW, vWaveH);
  col = mix(col, ice, frost);
 }
#endif
 // 深水吸收红光，远处保留岸边浮冰的亮度
 float iceLight=smoothstep(.36,.88,col.r);
 col=mix(col*vec3(.66,.39,.46)+vec3(.009,.019,.024)*amb,col*.83,iceLight);
 // 与场景 FogExp2 一致的指数平方雾
 float d = length(vWorld - cameraPosition);
 float fogF = 1.0 - exp(-uFogDensity * uFogDensity * d * d);
 col = mix(col, uFogColor, clamp(fogF, 0.0, 1.0));
 gl_FragColor = vec4(col, 1.0);
}`

 // ---------- 确定性随机与地形/湖形工具 ----------
 function _cgwRng(seed) {
  // mulberry32
  let a = (seed >>> 0) || 1
  return function () {
   a = (a + 0x6D2B79F5) | 0
   let t = Math.imul(a ^ (a >>> 15), 1 | a)
   t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t
   return ((t ^ (t >>> 14)) >>> 0) / 4294967296
  }
 }
 function _cgwClamp01(v) { return v < 0 ? 0 : v > 1 ? 1 : v }
 function _cgwSS(a, b, x) { const t = _cgwClamp01((x - a) / (b - a)); return t * t * (3 - 2 * t) }

 // 归一化 q、方位角 a 处的引擎坐标（与 cgLakeOutline 完全一致）
 function _cgwLakePt(lk, q, a) {
  const c = Math.cos(lk.rot || 0), s = Math.sin(lk.rot || 0)
  const wob = 1 + 0.085 * Math.sin(3 * a + 0.7 + lk.x * 0.01) + 0.045 * Math.sin(5 * a + 1.9) + 0.028 * Math.sin(2 * a - 0.6)
  const r = q * wob, u = r * Math.cos(a), v = r * Math.sin(a)
  return [lk.x + c * u * lk.rx + s * v * lk.rz, lk.z - s * u * lk.rx + c * v * lk.rz]
 }
 // 与顶点着色器 cgwWave 完全一致的 JS 波采样：返回 [高度, dh/dx, dh/dz]
 function _cgwWaveJS(x, z, t) {
  const p1 = (x * 0.6235 + z * 0.7818) * 0.78 + t * 1.85
  const p2 = (x * 0.9327 - z * 0.3607) * 1.35 - t * 2.35 + 1.3
  const p3 = (x * -0.4197 + z * 0.9077) * 2.10 + t * 2.95 + 0.6
  const p4 = (x * 0.2810 + z * 0.9597) * 3.10 - t * 3.75 + 2.2
  const c1 = Math.cos(p1), c2 = Math.cos(p2), c3 = Math.cos(p3), c4 = Math.cos(p4)
  return [
   0.50 * Math.sin(p1) + 0.26 * Math.sin(p2) + 0.15 * Math.sin(p3) + 0.09 * Math.sin(p4),
   0.50 * 0.78 * c1 * 0.6235 + 0.26 * 1.35 * c2 * 0.9327 - 0.15 * 2.10 * c3 * 0.4197 + 0.09 * 3.10 * c4 * 0.2810,
   0.50 * 0.78 * c1 * 0.7818 - 0.26 * 1.35 * c2 * 0.3607 + 0.15 * 2.10 * c3 * 0.9077 + 0.09 * 3.10 * c4 * 0.9597
  ]
 }

 // 与 chaoge-world.js 渲染地形一致的 4m 网格双线性高程（只在落位时按需采样 4 个网格顶点，顶点带缓存）
 const _cgwVY = new Map()
 function _cgwVtx(ix, iz) {
  const key = iz * 385 + ix
  let v = _cgwVY.get(key)
  if (v === undefined) {
   v = chaogeY(ix * 4 - 768, iz * 4 - 384)
   if (_cgwVY.size > 40000) _cgwVY.clear()
   _cgwVY.set(key, v)
  }
  return v
 }
 function _cgwGroundY(x, z) {
  const NX = 384, NZ = 192, STEP = 4
  const gx = (x + 768) / STEP, gz = (z + 384) / STEP
  const ix = Math.min(NX - 1, Math.max(0, Math.floor(gx))), iz = Math.min(NZ - 1, Math.max(0, Math.floor(gz)))
  const fx = Math.min(1, Math.max(0, gx - ix)), fz = Math.min(1, Math.max(0, gz - iz))
  const h00 = _cgwVtx(ix, iz), h10 = _cgwVtx(ix + 1, iz), h01 = _cgwVtx(ix, iz + 1), h11 = _cgwVtx(ix + 1, iz + 1)
  return fx + fz <= 1 ? h00 + (h10 - h00) * fx + (h01 - h00) * fz : h11 + (h01 - h11) * (1 - fx) + (h10 - h11) * (1 - fz)
 }

 // 沿方位角 a 从湖心向外扫描，返回连续地形 chaogeY 首次达到 level 的 q（实际水陆交线附近，供岸圈取位）
 function _cgwShoreQ(lk, a, level) {
  let lo = 0.35, hi = 1.12
  let p = _cgwLakePt(lk, lo, a)
  if (chaogeY(p[0], p[1]) >= level) return null
  p = _cgwLakePt(lk, hi, a)
  if (chaogeY(p[0], p[1]) < level) return null
  for (let i = 0; i < 10; i++) {
   const m = (lo + hi) * 0.5
   p = _cgwLakePt(lk, m, a)
   if (chaogeY(p[0], p[1]) < level) lo = m; else hi = m
  }
  return hi
 }

 // ---------- 水面几何：极坐标网格（中心 + 环×扇区）贴合 cgLakeOutline，外缘向下裙边；带 aShore 供波浪顶点位移 ----------
 function _cgwLakeGeometry(lk, q, segments, skirtDepth, rings) {
  const S = Math.max(24, (segments | 0) || 96), R = Math.max(4, (rings | 0) || 18), D = skirtDepth || 1.8
  const pos = [0, 0, 0], shore = [0], idx = [], ringR = []
  for (let j = 1; j <= R; j++) {
   const qj = q * j / R, sf = j / R
   for (let a = 0; a < S; a++) {
    const ang = a / S * Math.PI * 2
    const p = _cgwLakePt(lk, qj, ang)
    const lx = p[0] - lk.x, lz = p[1] - lk.z
    pos.push(lx, 0, lz); shore.push(sf)
    if (j === R) ringR.push([lx, lz])
   }
  }
  const ri = (j, a) => 1 + (j - 1) * S + ((a % S) + S) % S
  for (let a = 0; a < S; a++) idx.push(0, ri(1, a), ri(1, a + 1))
  for (let j = 1; j < R; j++) for (let a = 0; a < S; a++) {
   const a0 = ri(j, a), a1 = ri(j, a + 1), b0 = ri(j + 1, a), b1 = ri(j + 1, a + 1)
   idx.push(a0, b0, a1, a1, b0, b1)
  }
  // 外缘裙边：底环竖直向下 D（静止不随波，避免接缝悬空）
  const btm = pos.length / 3
  for (let a = 0; a < S; a++) { pos.push(ringR[a][0], -D, ringR[a][1]); shore.push(1) }
  for (let a = 0; a < S; a++) {
   const t0 = ri(R, a), t1 = ri(R, a + 1), b0 = btm + a, b1 = btm + ((a + 1) % S)
   idx.push(t0, b0, t1, t1, b0, b1)
  }
  const g = new T.BufferGeometry()
  g.setAttribute('position', new T.Float32BufferAttribute(pos, 3))
  g.setAttribute('aShore', new T.Float32BufferAttribute(shore, 1))
  g.setIndex(idx)
  g.boundingSphere = new T.Sphere(new T.Vector3(0, 0, 0), Math.max(lk.rx, lk.rz) * q * 1.3)
  return g
 }

 // ---------- 浮冰几何：压扁的不规则多边形冰板（单位半径 1，高 1，顶面微拱、底面平坦） ----------
 function _cgwFloeGeometry(sides, seed) {
  const rng = _cgwRng(seed)
  const top = [], bot = []
  for (let i = 0; i < sides; i++) {
   const a = (i / sides) * Math.PI * 2 + (rng() - 0.5) * 0.26
   const r = 0.67 + rng() * 0.44
   const yT = 0.5 + (rng() - 0.5) * 0.10
   top.push([Math.cos(a) * r, yT, Math.sin(a) * r])
   bot.push([Math.cos(a) * r * 0.93, -0.5, Math.sin(a) * r * 0.93])
  }
  const C = [0, 0.6, 0], B = [0, -0.5, 0], tris = [], cols = []
  // 分层顶点色：顶面亮白、侧壁上浅下深冷青蓝（厚边层次）、底面暗蓝灰
  const CTOP = [1.0, 1.0, 1.0], CSIDE_T = [0.72, 0.88, 0.97], CSIDE_B = [0.44, 0.64, 0.82], CBOT = [0.36, 0.54, 0.72]
  const tri = (a, b, c, ca, cb, cc) => {
   tris.push(a[0], a[1], a[2], b[0], b[1], b[2], c[0], c[1], c[2])
   cols.push(ca[0], ca[1], ca[2], cb[0], cb[1], cb[2], cc[0], cc[1], cc[2])
  }
  for (let i = 0; i < sides; i++) {
   const j = (i + 1) % sides
   tri(C, top[j], top[i], CTOP, CSIDE_T, CSIDE_T)                         // 顶面（+Y）
   tri(top[i], top[j], bot[i], CSIDE_T, CSIDE_T, CSIDE_B)          // 侧面（朝外，上浅下深）
   tri(top[j], bot[j], bot[i], CSIDE_T, CSIDE_B, CSIDE_B)
   tri(B, bot[i], bot[j], CBOT, CBOT, CBOT)                        // 底面（-Y）
  }
  const g = new T.BufferGeometry()
  g.setAttribute('position', new T.Float32BufferAttribute(tris, 3))
  g.setAttribute('color', new T.Float32BufferAttribute(cols, 3))
  g.computeVertexNormals()
  return g
 }

 // ---------- 浮冰落位：避热湖（白亮薄冰片，偏南/东/北岸靠岸分布，不占湖心） ----------
 function _cgwHotFloeItems(lk, n, rng) {
  const items = [], placed = []
  let guard = 0
  while (items.length < n && guard++ < n * 140) {
   const a = (rng() * 2 - 1) * Math.PI
   // 方位权重：偏南/东/北岸，西岸明显稀
   const w = 0.42 + 0.58 * (0.5 + 0.5 * Math.cos(a - 0.10))
   if (rng() > w) continue
   const q = rng() < 0.82 ? 0.74 + rng() * 0.25 : 0.60 + rng() * 0.14   // 八成靠岸 0.74–0.99
   const p = _cgwLakePt(lk, q, a)
   const x = p[0], z = p[1]
   const d = 1.0 + 4.5 * Math.pow(rng(), 1.35)                           // 直径 1.0–5.5 m，偏中大块
   const r = d * 0.5
   // 只在真正的水面上放（岸上高地不放）；大块浮冰离岸稍远。连续地形粗筛 + 网格地形精确校验
   const margin = 0.10 + r * 0.06
   if (chaogeY(x, z) > lk.y - margin + 0.35) continue
   if (_cgwGroundY(x, z) > lk.y - margin) continue
   let ok = true
   for (let k = 0; k < placed.length; k++) {
    const f = placed[k], dx = f.x - x, dz = f.z - z, rr = (r + f.r) * 0.72
    if (dx * dx + dz * dz < rr * rr) { ok = false; break }
   }
   if (!ok) continue
   const h = 0.07 + rng() * 0.09                                         // 冰厚 0.07–0.16 m
   const free = 0.08 + rng() * 0.08                                      // 浮出水面 0.08–0.16 m
   const sx = r * (0.84 + rng() * 0.30), sz = r * (0.84 + rng() * 0.30), sy = h + free
   const tint = 0.90 + rng() * 0.10, cool = rng() < 0.30
   items.push({
    x, z, y: lk.y + (free - h) * 0.5,
    tx: (rng() - 0.5) * 0.05, ry: rng() * Math.PI * 2, tz: (rng() - 0.5) * 0.05,
    sx, sy, sz,
    cr: tint * (cool ? 0.88 : 0.985), cg: tint * (cool ? 0.95 : 0.995), cb: tint
   })
   placed.push({ x, z, r })
  }
  return items
 }

 // ---------- 浮冰落位：浸泡湖（2–9m 大浮冰，过半成片拼叠，其余散布 q∈[0.25,0.99] 实际水域） ----------
 function _cgwSoakFloeItems(lk, n, rng) {
  const raw = []
  const clusters = Math.floor(n * 0.56)
  let guard = 0
  // 1) 成片冰群：2–4 块大浮冰相互拼叠
  while (raw.length < clusters && guard++ < 900) {
   const a = (rng() * 2 - 1) * Math.PI
   const q = 0.30 + rng() * 0.52
   const p = _cgwLakePt(lk, q, a)
   const cx = p[0], cz = p[1]
   if (chaogeY(cx, cz) > lk.y + 0.05) continue
   if (_cgwGroundY(cx, cz) > lk.y - 0.45) continue
   const members = 2 + Math.floor(rng() * 3)
   const d0 = 3.6 + rng() * 4.6                                          // 主冰 3.6–8.2 m
   for (let m = 0; m < members && raw.length < clusters; m++) {
    let x = cx, z = cz, d = d0
    if (m > 0) {
     const aa = rng() * Math.PI * 2
     const off = (0.30 + rng() * 0.34) * (d0 * 0.5 + 2.2)               // 与主冰部分重叠成片
     x = cx + Math.cos(aa) * off; z = cz + Math.sin(aa) * off
     d = Math.max(2.0, d0 * (0.52 + rng() * 0.42))
    }
    const margin = 0.10 + d * 0.035
    if (chaogeY(x, z) > lk.y - margin + 0.35) continue
    if (_cgwGroundY(x, z) > lk.y - margin) continue
    if (cgLakeQ(lk, x, z) > 0.975) continue
    raw.push({ x, z, d })
   }
  }
  // 2) 其余散落（q 候选 0.25–0.99，岸上部分由地形水位检查自然剔除）
  guard = 0
  while (raw.length < n && guard++ < n * 160) {
   const a = (rng() * 2 - 1) * Math.PI
   const q = rng() < 0.62 ? 0.42 + rng() * 0.57 : 0.25 + rng() * 0.17
   const p = _cgwLakePt(lk, q, a)
   const x = p[0], z = p[1]
   const d = 2.0 + 7.0 * Math.pow(rng(), 1.35)                           // 直径 2.0–9.0 m
   const margin = 0.10 + d * 0.035
   if (chaogeY(x, z) > lk.y - margin + 0.35) continue
   if (_cgwGroundY(x, z) > lk.y - margin) continue
   if (cgLakeQ(lk, x, z) > 0.975) continue
   raw.push({ x, z, d })
  }
  // 3) 赋予厚度、吃水与随机姿态（浮出高度略错开，叠压处不共面）
  return raw.map(it => {
   const r = it.d * 0.5
   const h = 0.10 + rng() * 0.16                                        // 冰厚 0.10–0.26 m
   const free = 0.06 + rng() * 0.08
   const sx = r * (0.84 + rng() * 0.30), sz = r * (0.84 + rng() * 0.30), sy = h + free
   const tint = 0.88 + rng() * 0.12, cool = rng() < 0.42
   return {
    x: it.x, z: it.z, y: lk.y + (free - h) * 0.5,
    tx: (rng() - 0.5) * 0.05, ry: rng() * Math.PI * 2, tz: (rng() - 0.5) * 0.05,
    sx, sy, sz,
    cr: tint * (cool ? 0.86 : 0.985), cg: tint * (cool ? 0.93 : 0.995), cb: tint
   }
  })
 }

 // ---------- 岸圈碎冰/霜雪：沿实际水陆交线（地形≈水位处）放一圈白色小块，高地坡面不放 ----------
 function _cgwShoreItems(lk, n, rng, hMax, inlandMax) {
  if (n <= 0) return []
  const M = 48, table = new Float32Array(M)
  for (let i = 0; i < M; i++) {
   const a = (i / M) * Math.PI * 2 - Math.PI
   const q = _cgwShoreQ(lk, a, lk.y)
   table[i] = q == null ? 0.88 : q
  }
  const shoreAt = a => {
   let f = (a + Math.PI) / (Math.PI * 2) * M
   f = ((f % M) + M) % M
   const i0 = Math.floor(f) % M, i1 = (i0 + 1) % M, t = f - Math.floor(f)
   return table[i0] * (1 - t) + table[i1] * t
  }
  const items = []
  for (let k = 0; k < n; k++) {
   for (let tries = 0; tries < 36; tries++) {
    const a = ((k + rng()) / n) * Math.PI * 2 - Math.PI   // 沿湖均匀分槽 + 抖动
    const q0 = shoreAt(a)
    const inward = rng() < 0.30
    const q = q0 + (inward ? -0.010 * rng() : 0.002 + rng() * inlandMax)
    const p = _cgwLakePt(lk, q, a)
    const x = p[0], z = p[1]
    const gy = _cgwGroundY(x, z)
    const hAbove = gy - lk.y
    if (hAbove > hMax || hAbove < -0.30) continue          // 只贴水边低处；离水太高或水太深都不放
    const d = 0.50 + 1.70 * Math.pow(rng(), 1.6)           // 直径 0.50–2.20 m
    const r = d * 0.5
    const sy = 0.06 + rng() * 0.13                         // 高 0.06–0.19 m
    const y = Math.max(lk.y, gy) + sy * 0.5 - 0.045
    const tint = 0.90 + rng() * 0.10, cool = rng() < 0.38
    items.push({
     x, z, y,
     tx: (rng() - 0.5) * 0.22, ry: rng() * Math.PI * 2, tz: (rng() - 0.5) * 0.22,
     sx: r * (0.85 + rng() * 0.32), sy, sz: r * (0.85 + rng() * 0.32),
     cr: tint * (cool ? 0.90 : 0.99), cg: tint * (cool ? 0.95 : 0.995), cb: tint
    })
    break
   }
  }
  return items
 }

 function _cgwFogColor(c, out) {
  // 支持 THREE.Color / 十六进制数 / [r,g,b]
  if (c && c.isColor) out.copy(c)
  else if (typeof c === 'number') out.setHex(c)
  else if (c && c.length >= 3) out.setRGB(c[0], c[1], c[2])
  return out
 }

 // ---------- 主入口 ----------
 function buildChaogeWater(scene, opts) {
  opts = opts || {}
  const seed = (opts.seed === undefined ? 4242 : opts.seed) >>> 0
  const hot = CG_WATER.hot, soak = CG_WATER.soak
  const hotQ = opts.hotQ === undefined ? 1.19 : +opts.hotQ
  const soakQ = opts.soakQ === undefined ? 1.19 : +opts.soakQ

  // 实例预算：默认 40 + 54 + 岸圈 96 = 190（避热湖岸圈 46、浸泡湖岸圈 50）
  // 显式传入的正数限制在推荐区间（避热湖 36–44、浸泡湖 48–60），传 0 表示不放浮冰
  const toCount = (v, def) => { const n = v === undefined ? def : +v; return isFinite(n) && n > 0 ? Math.round(n) : 0 }
  let nHot = toCount(opts.floesHot, 40), nSoak = toCount(opts.floesSoak, 54)
  if (opts.floesHot !== undefined && nHot > 0) nHot = Math.min(44, Math.max(36, nHot))
  if (opts.floesSoak !== undefined && nSoak > 0) nSoak = Math.min(60, Math.max(48, nSoak))
  if (nHot + nSoak > MAX_INSTANCES) { const k = MAX_INSTANCES / (nHot + nSoak); nHot = Math.floor(nHot * k); nSoak = MAX_INSTANCES - nHot }
  const shoreBudget = MAX_INSTANCES - nHot - nSoak
  const nShoreHot = Math.round(shoreBudget * 0.48), nShoreSoak = shoreBudget - nShoreHot

  // 共享 uniform（两张水面材质共用同一组对象，tick 只需更新一次）
  const shared = {
   uTime: { value: 0 },
   uSun: { value: new V(0.3, 0.55, -0.45).normalize() },
   uFogColor: { value: new T.Color(0x1d2a3d) },
   uFogDensity: { value: 0.00105 }
  }

  function makeLakeMaterial(lk, isIce) {
   return new T.ShaderMaterial({
    name: isIce ? 'chaoge_soak_lake_mat' : 'chaoge_hot_lake_mat',
    uniforms: {
     uTime: shared.uTime, uSun: shared.uSun, uFogColor: shared.uFogColor, uFogDensity: shared.uFogDensity,
     uFrost: { value: isIce ? 1 : 0 },
     uCenter: { value: new T.Vector2(lk.x, lk.z) },
     uRotCS: { value: new T.Vector2(Math.cos(lk.rot || 0), Math.sin(lk.rot || 0)) },
     uRadii: { value: new T.Vector2(lk.rx, lk.rz) },
     uWobPhase: { value: 0.7 + lk.x * 0.01 },
     uWaveAmp: { value: isIce ? 0.028 : 0.095 }
    },
    defines: isIce ? { CG_ICE: 1 } : {},
    vertexShader: LAKE_VERT,
    fragmentShader: LAKE_FRAG,
    transparent: false, depthWrite: true, depthTest: true, side: T.DoubleSide
   })
  }

  // ---------- 水面网格（不透明；外缘向下 1.8m 裙边，地形在 q≈0.85–1.05 处自然遮挡） ----------
  const hotMat = makeLakeMaterial(hot, false), soakMat = makeLakeMaterial(soak, true)
  const hotGeo = _cgwLakeGeometry(hot, hotQ, 144, 1.8, 36), soakGeo = _cgwLakeGeometry(soak, soakQ, 144, 1.8, 36)
  const hotLake = new T.Mesh(hotGeo, hotMat)
  hotLake.name = 'chaoge_hot_lake'; hotLake.position.set(hot.x, hot.y, hot.z)
  const soakLake = new T.Mesh(soakGeo, soakMat)
  soakLake.name = 'chaoge_soak_lake'; soakLake.position.set(soak.x, soak.y, soak.z)
  scene.add(hotLake, soakLake)

  // ---------- 浮冰与岸圈（InstancedMesh，确定性随机） ----------
  const floeGeo = _cgwFloeGeometry(16, 77)
  // 顶白、侧壁冷青蓝（厚边分层色）；暮色太阳偏暖，纯 PBR 白冰会被染成土褐，用冷色自发光提亮保持白亮读感
  const makeFloeMat = (color, roughness, glow, glowInt) => {
   const m = new T.MeshStandardMaterial({
    color, roughness, metalness: 0, vertexColors: true, emissive: glow, emissiveIntensity: glowInt*.115, envMapIntensity: 0.5
   })
   m.userData.envK = 0.5
   return m
  }
  const floeMatHot = makeFloeMat(0xeef6fb, 0.52, 0xa6d4ea, 1.05)   // 避热湖：白亮薄冰
  const floeMatSoak = makeFloeMat(0xd8e9f3, 0.52, 0x9fcde6, 1.05)  // 浸泡湖：白蓝大浮冰
  const floeMatShore = makeFloeMat(0xe2edf5, 0.68, 0xa4cde2, 0.90) // 岸圈：白蓝碎冰/霜雪
  const floeMats = [floeMatHot, floeMatSoak, floeMatShore]

  const floes = new T.Group()
  floes.name = 'chaoge_floes'
  const floeMeshes = []
  const dummy = new T.Object3D(), tintCol = new T.Color()

  function makeInstanced(name, mat, items, withColor) {
   if (!items.length) return null
   const mesh = new T.InstancedMesh(floeGeo, mat, items.length)
   mesh.name = name
   for (let i = 0; i < items.length; i++) {
    const it = items[i]
    dummy.position.set(it.x, it.y, it.z)
    dummy.rotation.set(it.tx, it.ry, it.tz)
    dummy.scale.set(it.sx, it.sy, it.sz)
    dummy.updateMatrix()
    mesh.setMatrixAt(i, dummy.matrix)
    if (withColor) { tintCol.setRGB(it.cr, it.cg, it.cb); mesh.setColorAt(i, tintCol) }
   }
   mesh.count = items.length
   mesh.instanceMatrix.needsUpdate = true
   if (mesh.instanceColor) mesh.instanceColor.needsUpdate = true
   mesh.castShadow = false
   mesh.receiveShadow = true
   mesh.frustumCulled = false
   floes.add(mesh)
   floeMeshes.push(mesh)
   return mesh
  }

  const hotFloeItems = _cgwHotFloeItems(hot, nHot, _cgwRng(seed ^ 0x1b873593))
  const soakFloeItems = _cgwSoakFloeItems(soak, nSoak, _cgwRng(seed ^ 0x2f9be6c1))
  const shoreHotItems = _cgwShoreItems(hot, nShoreHot, _cgwRng(seed ^ 0x45d9f3b7), 0.55, 0.030)
  const shoreSoakItems = _cgwShoreItems(soak, nShoreSoak, _cgwRng(seed ^ 0x6c8e9cf5), 0.65, 0.024)
  const hotFloeMesh = makeInstanced('cg_floes_hot', floeMatHot, hotFloeItems, true)
  const soakFloeMesh = makeInstanced('cg_floes_soak', floeMatSoak, soakFloeItems, true)
  const shoreHotMesh = makeInstanced('cg_shore_hot', floeMatShore, shoreHotItems, true)
  const shoreSoakMesh = makeInstanced('cg_shore_soak', floeMatShore, shoreSoakItems, true)
  scene.add(floes)
  const counts = {
   hot: hotFloeItems.length, soak: soakFloeItems.length,
   shoreHot: shoreHotItems.length, shoreSoak: shoreSoakItems.length,
   total: hotFloeItems.length + soakFloeItems.length + shoreHotItems.length + shoreSoakItems.length
  }
  floes.userData.counts = counts

  // 解冻时收缩/下沉（只作用于浸泡湖浮冰与岸圈）
  function refillMelt(mesh, items, k, waterY) {
   for (let i = 0; i < items.length; i++) {
    const it = items[i]
    dummy.position.set(
     it.x,
     waterY !== null ? waterY + (it.y - waterY) * k - 0.05 * (1 - k) : it.y - 0.03 * (1 - k),
     it.z
    )
    dummy.rotation.set(it.tx, it.ry, it.tz)
    dummy.scale.set(Math.max(1e-4, it.sx * k), Math.max(1e-4, it.sy * k), Math.max(1e-4, it.sz * k))
    dummy.updateMatrix()
    mesh.setMatrixAt(i, dummy.matrix)
   }
   mesh.instanceMatrix.needsUpdate = true
  }

  // ---------- 解冻接口：setThaw(0..1) → uFrost = 1 - v ----------
  let lastK = 1
  function setThaw(v) {
   v = _cgwClamp01(+v || 0)
   soakMat.uniforms.uFrost.value = 1 - v
   const k = 1 - _cgwSS(0.05, 0.95, v)
   if (Math.abs(k - lastK) > 1e-4) {
    lastK = k
    if (soakFloeMesh) refillMelt(soakFloeMesh, soakFloeItems, k, soak.y)
    if (shoreSoakMesh) refillMelt(shoreSoakMesh, shoreSoakItems, k, null)
   }
  }

  // ---------- 浮冰随波起伏/倾斜（与水面顶点着色器同相位波） ----------
  const WAVE_AMP_HOT = 0.095, WAVE_AMP_SOAK = 0.028
  function bobFloes(t) {
   if (hotFloeMesh) {
    for (let i = 0; i < hotFloeItems.length; i++) {
     const it = hotFloeItems[i]
     const q = cgLakeQ(hot, it.x, it.z) / hotQ
     const damp = 1 - _cgwSS(0.80, 0.995, q)
     const w = _cgwWaveJS(it.x, it.z, t)
     dummy.position.set(it.x, it.y + w[0] * WAVE_AMP_HOT * damp * 0.78, it.z)
     dummy.rotation.set(it.tx - w[2] * WAVE_AMP_HOT * damp * 0.72, it.ry + Math.sin(t * 0.42 + i * 1.7) * 0.035, it.tz + w[1] * WAVE_AMP_HOT * damp * 1.25)
     dummy.scale.set(it.sx, it.sy, it.sz)
     dummy.updateMatrix()
     hotFloeMesh.setMatrixAt(i, dummy.matrix)
    }
    hotFloeMesh.instanceMatrix.needsUpdate = true
   }
   if (soakFloeMesh) {
    const k = lastK
    for (let i = 0; i < soakFloeItems.length; i++) {
     const it = soakFloeItems[i]
     const q = cgLakeQ(soak, it.x, it.z) / soakQ
     const damp = 1 - _cgwSS(0.80, 0.995, q)
     const w = _cgwWaveJS(it.x, it.z, t)
     const baseY = soak.y + (it.y - soak.y) * k - 0.05 * (1 - k)
     dummy.position.set(it.x, baseY + w[0] * WAVE_AMP_SOAK * damp * 0.85 * k, it.z)
     dummy.rotation.set(it.tx - w[2] * WAVE_AMP_SOAK * damp * 0.85, it.ry + Math.sin(t * 0.36 + i * 1.3) * 0.03 * k, it.tz + w[1] * WAVE_AMP_SOAK * damp * 1.1)
     const kk = Math.max(1e-4, k)
     dummy.scale.set(Math.max(1e-4, it.sx * kk), Math.max(1e-4, it.sy * kk), Math.max(1e-4, it.sz * kk))
     dummy.updateMatrix()
     soakFloeMesh.setMatrixAt(i, dummy.matrix)
    }
    soakFloeMesh.instanceMatrix.needsUpdate = true
   }
  }

  // ---------- 每帧更新：uTime / uSun / uFogColor / uFogDensity ----------
  function tick(t, sunDir, fogColor, fogDensity) {
   const tt = +t || 0
   shared.uTime.value = tt
   bobFloes(tt)
   if (sunDir) {
    if (sunDir.isVector3) shared.uSun.value.copy(sunDir)
    else if (sunDir.length >= 3) shared.uSun.value.set(sunDir[0], sunDir[1], sunDir[2])
    if (shared.uSun.value.lengthSq() < 1e-8) shared.uSun.value.set(0.3, 0.55, -0.45)
    shared.uSun.value.normalize()
   }
   if (fogColor !== undefined && fogColor !== null) _cgwFogColor(fogColor, shared.uFogColor.value)
   if (typeof fogDensity === 'number' && isFinite(fogDensity)) shared.uFogDensity.value = Math.max(0, fogDensity)
  }

  // ---------- 释放资源 ----------
  let disposed = false
  function dispose() {
   if (disposed) return
   disposed = true
   for (const m of [hotLake, soakLake]) { scene.remove(m); m.geometry.dispose(); m.material.dispose() }
   for (const m of floeMeshes) { if (m.dispose) m.dispose() }
   scene.remove(floes)
   floes.clear()
   floeGeo.dispose()
   for (const m of floeMats) m.dispose()
   floeMeshes.length = 0
  }

  return { hotLake, soakLake, floes, tick, setThaw, dispose }
 }

 root.buildChaogeWater = buildChaogeWater
})(typeof window !== 'undefined' ? window : globalThis)

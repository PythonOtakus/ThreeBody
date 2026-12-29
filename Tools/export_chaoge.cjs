#!/usr/bin/env node
'use strict';
/*
 * 朝歌之路 UE5 数据导出器（可复现，无第三方依赖）
 * 输入：仓库内 Web/js/chaoge-data.js（只读）
 * 输出：
 *   Content/Data/chaoge-world.json      完整可读导出（地形、路线、双湖、地标、摆阵、天象、交互点）
 *   Content/Data/chaoge-terrain.bin     513×257 Float32-LE 高程网格（米，行优先 z，再 x）
 *   Source/ThreeBody/Generated/ThreeBodyWorldData.h/.cpp  地标与按需加载的地形数据接口
 *
 * 用法：node Tools/export_chaoge.cjs [--check]
 *   --check 仅重新生成并比对现有文件哈希，不写入。
 */
const fs = require('fs');
const path = require('path');
const crypto = require('crypto');

const TOOL_DIR = __dirname;
const PROJECT = path.resolve(TOOL_DIR, '..');
const WEB_ROOT = path.join(PROJECT, 'Web');
const CHECK_ONLY = process.argv.includes('--check');
const DATA_PATH = path.join(WEB_ROOT, 'js', 'chaoge-data.js');

if (!fs.existsSync(DATA_PATH)) {
  console.error('找不到数据源: ' + DATA_PATH);
  process.exit(2);
}
const D = require(DATA_PATH);
const {
  CHAOGE_BOUNDS, CG_WATER, CG_PYRAMID, CG_REGION_LIST, CG_REGIONS, CG_ROUTES,
  CG_RIFT_LINE, CG_PENDULUMS, chaogeY, chaogeSlope, cgWalkable, cgLakeQ,
  cgLakeAt, cgLakeOutline, cgRouteDist, cgCold, cgRockiness, cgMesa, _segDist
} = D;

// ---------------------------------------------------------------------------
// 基础数学（与 Web/js/chaoge-world.js 一致的确定性噪声，仅用于地表配色 / 远山裙边）
// ---------------------------------------------------------------------------
const clamp = (v, a, b) => Math.min(b, Math.max(a, v));
const r4 = v => Math.round(v * 1e4) / 1e4;
const r5 = v => Math.round(v * 1e5) / 1e5;
const smoothstep = (a, b, x) => { const t = clamp((x - a) / (b - a), 0, 1); return t * t * (3 - 2 * t); };
function hash2(ix, iz) {
  let n = Math.imul(ix | 0, 374761393) + Math.imul(iz | 0, 668265263);
  n = Math.imul(n ^ (n >>> 13), 1274126177);
  return ((n ^ (n >>> 16)) >>> 0) / 4294967295;
}
function vnoise(x, z) {
  const ix = Math.floor(x), iz = Math.floor(z), fx = x - ix, fz = z - iz;
  const ux = fx * fx * (3 - 2 * fx), uz = fz * fz * (3 - 2 * fz);
  const a = hash2(ix, iz), b = hash2(ix + 1, iz), c = hash2(ix, iz + 1), d = hash2(ix + 1, iz + 1);
  return a + (b - a) * ux + (c - a) * uz + (a - b - c + d) * ux * uz;
}
function fbm3(x, z) {
  return .55 * vnoise(x, z) + .28 * vnoise(x * 2.03 + 13.7, z * 2.03 - 7.1) + .17 * vnoise(x * 4.07 - 5.3, z * 4.07 + 9.2);
}
function rng(seed) {
  let s = seed >>> 0;
  return () => { s = (Math.imul(s, 1664525) + 1013904223) >>> 0; return s / 4294967296; };
}
function hashString(s) { return crypto.createHash('sha256').update(s).digest('hex'); }
function sha256File(p) { return crypto.createHash('sha256').update(fs.readFileSync(p)).digest('hex'); }

// ---------------------------------------------------------------------------
// 1. 完整地形：513 × 257 顶点（3 m 网格，精确覆盖 1536 × 768 m）
// ---------------------------------------------------------------------------
const NX = 512, NZ = 256, GX = NX + 1, GZ = NZ + 1;
const STEPX = 1536 / NX, STEPZ = 768 / NZ, X0 = -768, Z0 = -384;
const heights = new Array(GX * GZ);
let minH = Infinity, maxH = -Infinity;
for (let iz = 0; iz < GZ; iz++) {
  const z = Z0 + iz * STEPZ;
  for (let ix = 0; ix < GX; ix++) {
    const x = X0 + ix * STEPX;
    const h = chaogeY(x, z);
    if (!Number.isFinite(h)) throw new Error('chaogeY 非有限值 @ ' + x + ',' + z);
    heights[iz * GX + ix] = r4(h);
    if (h < minH) minH = h;
    if (h > maxH) maxH = h;
  }
}
function gridY(x, z) {
  // 与 Web/js/chaoge-world.js groundY() 完全一致的三角剖分插值（对角线 b–d）
  const u = clamp((x + 768) / STEPX, 0, NX - 1e-4), v = clamp((z + 384) / STEPZ, 0, NZ - 1e-4);
  const ix = Math.floor(u), iz = Math.floor(v), fx = u - ix, fz = v - iz, i0 = iz * GX + ix;
  const h00 = heights[i0], h10 = heights[i0 + 1], h01 = heights[i0 + GX], h11 = heights[i0 + GX + 1];
  return (fx + fz <= 1)
    ? h00 + (h10 - h00) * fx + (h01 - h00) * fz
    : h11 + (h01 - h11) * (1 - fx) + (h10 - h11) * (1 - fz);
}
function heightAtIdx(ix, iz) { return heights[clamp(iz, 0, NZ) * GX + clamp(ix, 0, NX)]; }

// 地表三通道权重（R 暖赭砂岩 / G 冷灰板岩 / B 霜雪），按 Web/js/chaoge-world.js cgWeights 的口径重算
function cgWeights(x, z, y, slope, ndl) {
  const east = smoothstep(-340, 360, x), north = smoothstep(-80, 240, -z), hi = smoothstep(38, 96, y);
  const se = smoothstep(15, 215, z) * smoothstep(-400, 80, x);
  const cf = cgCold(x, z, y);
  let cool = clamp(east * .34 + north * .10 + hi * .22 + se * .40 + cf * .22 - .10, 0, 1);
  cool = smoothstep(.22, .56, cool);
  const flat = smoothstep(1.35, .42, slope);
  const sN = vnoise(x * .018 + 1.8, z * .023 - 5.3), sN2 = vnoise(x * .051 + z * .018, z * .062);
  const band = smoothstep(.38, .64, sN * .62 + sN2 * .38);
  const coldS = clamp(cf * .25 + se * .36 + hi * .34 + north * .09 + .018, 0, 1);
  const highBel = smoothstep(.34, .70, coldS);
  const lee = ndl === undefined ? 1 : .55 + .70 * smoothstep(.78, .18, ndl);
  let snow = highBel * (.13 + .74 * band) * (.44 + .56 * flat) * lee;
  if (snow > 1.05) snow = 1.05;
  if (x >= -768 && x <= 768 && z >= -384 && z <= 384) snow *= 1 - .45 * cgRockiness(x, z);
  if (hi > .62) snow += (hi - .62) * cool * band * .34;
  const nq0 = Math.min(cgLakeQ(CG_WATER.hot, x, z), cgLakeQ(CG_WATER.soak, x, z));
  if (nq0 < 1.34) {
    const shore = (1 - smoothstep(1.0, 1.3, nq0)) * smoothstep(.86, .995, nq0);
    snow = Math.max(snow, shore * .78); cool = Math.min(1, cool + shore * .35);
    if (nq0 < .86) { const u = 1 - nq0 / .86; snow *= (1 - u); cool = Math.min(1, cool + u * .45); }
  }
  const dIce = _segDist(CG_ROUTES.altLower.pts, x, z).d;
  if (dIce < 22) { const t = 1 - smoothstep(3, 22, dIce); snow = Math.max(snow, t * .52); cool = Math.min(1, cool + t * .42); }
  snow = Math.min(.92, snow);
  return [(1 - cool) * (1 - snow), cool * (1 - snow * .88), snow];
}
function weightsAt(x, z) {
  const u = clamp((x + 768) / STEPX, 1, NX - 1), v = clamp((z + 384) / STEPZ, 1, NZ - 1);
  const ix = Math.floor(u), iz = Math.floor(v), fx = u - ix, fz = v - iz, i0 = iz * GX + ix;
  const y = gridY(x, z);
  const hL = heights[i0 - 1], hU = heights[i0 - GX];
  const dxs = (y - hL) / STEPX, dzs = (y - hU) / STEPZ;
  const slope = Math.max(Math.abs(dxs), Math.abs(dzs));
  const ndl = (0.77 * dxs + 0.47 + 0.51 * dzs) / Math.sqrt(1 + dxs * dxs + dzs * dzs);
  return cgWeights(x, z, y, slope, ndl);
}
const PALETTE = { warm: [166, 126, 94], cold: [108, 112, 124], snow: [227, 235, 243] };
function blendWeights(w) {
  const s = w[0] + w[1] + w[2] || 1;
  return [0, 1, 2].map(k => (w[0] * PALETTE.warm[k] + w[1] * PALETTE.cold[k] + w[2] * PALETTE.snow[k]) / s);
}
const CH_COLS = 12, CH_ROWS = 6;
const chunkColors = [];
for (let cz = 0; cz < CH_ROWS; cz++) {
  for (let cx = 0; cx < CH_COLS; cx++) {
    const acc = [0, 0, 0];
    for (let sy = 0; sy < 3; sy++) for (let sx = 0; sx < 3; sx++) {
      const x = -768 + (cx + (sx + .5) / 3) * 128, z = -384 + (cz + (sy + .5) / 3) * 128;
      const w = weightsAt(x, z); acc[0] += w[0]; acc[1] += w[1]; acc[2] += w[2];
    }
    const rgb = blendWeights(acc).map(v => Math.round(clamp(v, 0, 255)));
    chunkColors.push({ cx, cz, color: rgb });
  }
}
// 地图底色 96 × 48（每格 16 m），包含双湖填色与金字塔暗部
const MAP_COLS = 96, MAP_ROWS = 48;
const mapColors = new Uint8Array(MAP_COLS * MAP_ROWS * 3);
const mapHeights = new Array(MAP_COLS * MAP_ROWS);
for (let iy = 0; iy < MAP_ROWS; iy++) for (let ix = 0; ix < MAP_COLS; ix++) {
  const x = -768 + (ix + .5) * 16, z = -384 + (iy + .5) * 16;
  const y = gridY(x, z); mapHeights[iy * MAP_COLS + ix] = r4(y);
  let c = blendWeights(weightsAt(x, z));
  const qh = cgLakeQ(CG_WATER.hot, x, z), qs = cgLakeQ(CG_WATER.soak, x, z), qmin = Math.min(qh, qs);
  if (qmin < 0.99) {
    const water = qmin === qh ? [30, 78, 98] : [42, 88, 112];
    const t = smoothstep(0.99, 0.86, qmin);
    c = c.map((v, k) => v * (1 - t) + water[k] * t);
  } else if (qmin < 1.10) {
    const t = 1 - smoothstep(0.99, 1.10, qmin);
    c = c.map((v, k) => v * (1 - t * .45) + [150, 182, 196][k] * t * .45);
  }
  const dp = Math.hypot(x - CG_PYRAMID.x, z - CG_PYRAMID.z);
  if (dp < 96) { const d = 1 - dp / 96; c = c.map((v, k) => v * (1 - .42 * d)); }
  // 微弱的坡面明暗
  const u = clamp((x + 768) / STEPX, 1, NX - 1), v = clamp((z + 384) / STEPZ, 1, NZ - 1);
  const shade = 0.88 + 0.12 * (ndlFromGrid(Math.floor(u), Math.floor(v)));
  const o = (iy * MAP_COLS + ix) * 3;
  for (let k = 0; k < 3; k++) mapColors[o + k] = Math.round(clamp(c[k] * shade, 0, 255));
}
function ndlFromGrid(ix, iz) {
  const y = heightAtIdx(ix, iz);
  const dxs = (y - heightAtIdx(ix - 1, iz)) / STEPX, dzs = (y - heightAtIdx(ix, iz - 1)) / STEPZ;
  return (0.77 * dxs + 0.47 + 0.51 * dzs) / Math.sqrt(1 + dxs * dxs + dzs * dzs);
}

// ---------------------------------------------------------------------------
// 2. 地标、出生点、路线
// ---------------------------------------------------------------------------
const CG_SPAWNS = { A: [-704, 204], B: [-492, 90], C: [-281, 152], D: [-60, 22], E: [216, -104], F: [448, -50], G: [660, -140], H: [512, -268] };
const regions = CG_REGION_LIST.map(r => ({
  id: r.id, key: r.key, name: r.name, east: r.east, north: r.north, x: r.x, z: r.z,
  elev: r.elev, r: r.r, sub: r.sub, desc: r.desc,
  actualY: r4(gridY(r.x, r.z)), slope: r4(chaogeSlope(r.x, r.z)), walkable: cgWalkable(r.x, r.z),
  spawn: CG_SPAWNS[r.id], spawnY: r4(gridY(CG_SPAWNS[r.id][0], CG_SPAWNS[r.id][1]))
}));
const ROUTE_META = {
  gold: { name: '建议首通（金线）', dash: false, unlock: false, show3d: true, role: 'main' },
  altLower: { name: '下层 · 冰沟', dash: true, unlock: false, show3d: true, role: 'alt' },
  altRidge: { name: '旧仓脊线', dash: true, unlock: false, show3d: true, role: 'alt' },
  altPatrol: { name: '避摆巡道', dash: true, unlock: false, show3d: true, role: 'alt' },
  unlockLadder: { name: '绳梯捷径', dash: true, unlock: true, show3d: false, role: 'unlock' },
  unlockRidge: { name: '湖西回营', dash: true, unlock: true, show3d: true, role: 'unlock' },
  unlockTransport: { name: '运卷道', dash: true, unlock: true, show3d: true, role: 'unlock' }
};
const routes = {};
for (const k of Object.keys(CG_ROUTES)) {
  const rt = CG_ROUTES[k], m = ROUTE_META[k];
  let len = 0, maxSlope = 0, blocked = 0, maxStepDelta = 0, lastY = gridY(rt.pts[0][0], rt.pts[0][1]);
  const samples = 512;
  for (let i = 0; i < rt.pts.length - 1; i++) {
    const a = rt.pts[i], b = rt.pts[i + 1], L = Math.hypot(b[0] - a[0], b[1] - a[1]); len += L;
    const n = Math.max(2, Math.ceil(L / 1.5));
    for (let j = 0; j < n; j++) {
      const t = (j + 1) / n, x = a[0] + (b[0] - a[0]) * t, z = a[1] + (b[1] - a[1]) * t;
      const y = gridY(x, z), sl = chaogeSlope(x, z);
      maxSlope = Math.max(maxSlope, sl);
      maxStepDelta = Math.max(maxStepDelta, Math.abs(y - lastY));
      // 与运行时一致的静态阻挡口径：地图边界余量、深水、坡度 > 53.5°（只用位置判定，不用逐步高差）
      const qh = cgLakeQ(CG_WATER.hot, x, z), qs = cgLakeQ(CG_WATER.soak, x, z);
      const deepHot = qh < 1.32 && y < CG_WATER.hot.y - 0.30;
      const deepSoak = qs < 1.32 && y < CG_WATER.soak.y - 0.30;
      const nearEdge = x < CHAOGE_BOUNDS.minX + 4 || x > CHAOGE_BOUNDS.maxX - 4 || z < CHAOGE_BOUNDS.minZ + 4 || z > CHAOGE_BOUNDS.maxZ - 4;
      if (nearEdge || deepHot || deepSoak || sl > 1.35) blocked++;
      lastY = y;
    }
  }
  routes[k] = {
    key: k, name: m.name, color: '#' + rt.color.toString(16).padStart(6, '0'), colorHex: rt.color,
    width: rt.width, dash: !!rt.dash, unlock: m.unlock, show3d: m.show3d, role: m.role,
    points: rt.pts.map(([x, z]) => ({ x: r4(x), z: r4(z), y: r4(gridY(x, z)), east: r4(x + 768), north: r4(384 - z) })),
    lengthM: r4(len), length2D: r4(len), maxSlope: r4(maxSlope), maxStepDelta: r4(maxStepDelta), blockedSamples: blocked
  };
}

// ---------------------------------------------------------------------------
// 3. 双湖与浮冰（与 Web/js/chaoge-water.js 参数一致：40 / 54 / 46 / 50 = 190）
// ---------------------------------------------------------------------------
function lakeObj(lk, key) {
  return {
    key, x: lk.x, z: lk.z, rx: lk.rx, rz: lk.rz, rot: lk.rot || 0, y: lk.y, floor: lk.floor,
    outline: cgLakeOutline(lk, 1.19, 96).map(([x, z]) => ({ x: r4(x), z: r4(z) })),
    mapOutline: cgLakeOutline(lk, 1.0, 72).map(([x, z]) => ({ x: r4(x), z: r4(z) }))
  };
}
const lakes = { hot: lakeObj(CG_WATER.hot, 'hot'), soak: lakeObj(CG_WATER.soak, 'soak') };
function lakePoint(lk, a, q, inward = 1) {
  const wob = 1 + 0.085 * Math.sin(3 * a + 0.7 + lk.x * 0.01) + 0.045 * Math.sin(5 * a + 1.9) + 0.028 * Math.sin(2 * a - 0.6);
  const r = q * wob * inward, c = Math.cos(lk.rot || 0), s = Math.sin(lk.rot || 0), u = r * Math.cos(a), v = r * Math.sin(a);
  return [lk.x + c * u * lk.rx + s * v * lk.rz, lk.z - s * u * lk.rx + c * v * lk.rz];
}
const floes = [];
{
  const hot = CG_WATER.hot, soak = CG_WATER.soak;
  const mk = (seed, count, cat, lk, qMin, qMax, dMin, dMax, flatRatio) => {
    const rnd = rng(seed);
    for (let i = 0; i < count; i++) {
      const a = rnd() * Math.PI * 2, q = Math.sqrt(qMin * qMin + rnd() * (qMax * qMax - qMin * qMin));
      const [x, z] = lakePoint(lk, a, q), d = dMin + (dMax - dMin) * rnd();
      const gy = gridY(x, z);
      floes.push({
        x: r4(x), z: r4(z), y: r4(Math.max(lk.y + .03, gy + .02)), diameter: r4(d),
        height: r4(d * flatRatio), rot: r4(rnd() * Math.PI * 2), category: cat
      });
    }
  };
  mk(0x1b873593 ^ 4242, 40, 0, hot, 0.10, 0.84, 0.55, 1.65, 0.16);
  mk(0x2f9be6c1 ^ 4242, 54, 1, soak, 0.10, 0.86, 1.3, 5.2, 0.18);
  mk(0x45d9f3b7 ^ 4242, 46, 2, hot, 1.06, 1.31, 0.42, 1.25, 0.20);
  mk(0x6c8e9cf5 ^ 4242, 50, 3, soak, 1.06, 1.31, 0.48, 1.45, 0.20);
}

// ---------------------------------------------------------------------------
// 4. 金字塔网格（按 Web/js/chaoge-world.js 的 8 层收分 + 外挑檐口几何复算）
// ---------------------------------------------------------------------------
const pyr = CG_PYRAMID;
const pyramid = (() => {
  const levels = [1, .865, .735, .61, .49, .375, .265, .16, .07, 0];
  const apexY = pyr.ground + 104;
  const corners = pyr.corners.map(([cx, cz]) => [cx - pyr.x, cz - pyr.z]);
  const yAt = s => apexY - (apexY - pyr.base) * s;
  const P = [], Idx = [];
  function addTri(a, b, c) {
    const ux = b[0] - a[0], uy = b[1] - a[1], uz = b[2] - a[2];
    const vx = c[0] - a[0], vy = c[1] - a[1], vz = c[2] - a[2];
    const nx = uy * vz - uz * vy, ny = uz * vx - ux * vz, nz = ux * vy - uy * vx;
    const mx = (a[0] + b[0] + c[0]) / 3, mz = (a[2] + b[2] + c[2]) / 3;
    const outward = nx * mx + nz * mz, base = P.length; // P 存放的是逐顶点三元组数组，顶点数即 P.length
    if (outward >= 0) P.push([...a], [...b], [...c]); else P.push([...a], [...c], [...b]);
    Idx.push(base, base + 1, base + 2);
  }
  for (let k = 0; k < levels.length - 1; k++) {
    const s0 = levels[k], s1 = levels[k + 1], y0 = yAt(s0), y1 = yAt(s1);
    const r0 = corners.map(([cx, cz]) => [cx * s0, y0, cz * s0]);
    const r1 = corners.map(([cx, cz]) => [cx * Math.max(0, s1), y1, cz * Math.max(0, s1)]);
    for (let i = 0; i < 4; i++) {
      const j = (i + 1) % 4, ly = y0 - .55;
      const l0 = [r0[i][0] * 1.018, ly, r0[i][2] * 1.018], l1 = [r0[j][0] * 1.018, ly, r0[j][2] * 1.018];
      addTri(l0, r0[i], r0[j]); addTri(l0, r0[j], l1);
      if (s1 <= 0.0001) addTri(r0[i], r0[j], [0, y1, 0]);
      else { addTri(r0[i], r0[j], r1[j]); addTri(r0[i], r1[j], r1[i]); }
    }
  }
  return {
    levels: levels.length - 1, tiers: 8, height: 104, base: pyr.base, apexY: r4(apexY),
    x: pyr.x, z: pyr.z, ground: pyr.ground, corners: pyr.corners,
    portal: { x: pyr.corners[0][0], z: pyr.corners[0][1], normalX: -0.25, normalZ: 0.9683 },
    vertices: P.map(v => [r4(v[0]), r4(v[1]), r4(v[2])]),
    indices: Idx
  };
})();

// ---------------------------------------------------------------------------
// 5. 巨摆、火源、旗杆、枯树、拾取点、NPC / 星碑点位
// ---------------------------------------------------------------------------
const pendulums = CG_PENDULUMS.map(([x, z, h], i) => {
  const H = h * 1.08;
  return {
    index: i, x, z, ground: r4(gridY(x, z)), hBase: h, h: r4(H), span: r4(H * .56), pillarWidth: r4(H * .09),
    // 网页版 pendula.js 的球心在 -0.772H（球底离地约 3 m，只作剪影）。策划案要求石球掠过地面并参与扫掠碰撞，
    // 因此 UE 版把球心绳长下放到 -0.922H：过中线时球底 ≈ +0.001H 贴地，摆幅 0.197 rad 时抬升约 0.4 m。
    bobLocalYSource: r4(-H * .772), bobLocalY: r4(-H * .922), bobRadius: r4(H * .077), amplitude: 0.197, omega: 0.784,
    period: r4(2 * Math.PI / 0.784), ring: i < 6 ? 'outer' : 'inner',
    hasRopeTeam: (i % 2) === 0,
    bobAdjustment: 'UE 版为地面扫掠碰撞将球心由 -0.772H 下放到 -0.922H；塔高、摆心、球半径、角速度与振幅不变'
  };
});
const workerStations = pendulums.filter(p => p.hasRopeTeam).map(p => ({
  pendulum: p.index, x: r4(p.x + Math.sign(p.x) * 1.62), z: r4(p.z + 3.84), ground: r4(gridY(p.x + Math.sign(p.x) * 1.62, p.z + 3.84))
}));
const pout = [-0.25, 0.9683];
const portal = { x: pyr.corners[0][0], z: pyr.corners[0][1], nx: pout[0], nz: pout[1] };
const rawFires = [
  [-503, 86, 0, 'camp', 'B', false, true],
  [-487, 84, 1.5, 'torch', 'B', true, false],
  [-44.2, 3.2, 0, 'camp', 'D', true, false],
  [-64.5, 27.5, 0, 'camp', 'D', true, false],
  [-41.5, 4.4, 1.7, 'torch', 'D', true, false],
  [-58, 34, 1.55, 'torch', 'D', true, false],
  [208, -92, 1.75, 'torch', 'E', true, false],
  [239, -108, 1.75, 'torch', 'E', true, false],
  [426, -30, 1.8, 'torch', 'F', true, false],
  [478, -60, 1.8, 'torch', 'F', true, false],
  [524, -86, 1.8, 'torch', 'F', true, false],
  [572, -66, 1.8, 'torch', 'F', true, false],
  [610, -98, 1.85, 'torch', 'F', true, false],
  [644, -126, 1.9, 'torch', 'F', true, false],
  [portal.x + pout[0] * 2.2, portal.z + pout[1] * 2.2, 1.25, 'bowl', 'G', true, false],
  [portal.x + pout[0] * 4.3 - 2.0, portal.z + pout[1] * 4.3 + 0.5, 1.9, 'torch', 'G', true, false],
  [portal.x + pout[0] * 4.3 + 2.0, portal.z + pout[1] * 4.3 - 0.5, 1.9, 'torch', 'G', true, false],
  [506, -264, 0.5, 'camp', 'H', true, false],
  [518, -282, 0.5, 'camp', 'H', true, false],
  [500.5, -277.5, 1.55, 'torch', 'H', true, false],
  [505.5, -266.5, 1.7, 'torch', 'H', true, false],
  [523, -260.2, 1.6, 'torch', 'H', true, false]
];
const STYLE_ID = { camp: 0, torch: 1, bowl: 2 };
const fires = rawFires.map(([x, z, high, style, region, lit, ignitable], i) => {
  const g = gridY(x, z);
  return { index: i, x: r4(x), z: r4(z), ground: r4(g), high, y: r4(g + high), style, styleId: STYLE_ID[style], region, initiallyLit: lit, ignitable };
});
const rawPoles = [
  [432, -44, 8.2, 1.5, 4.8], [470, -66, 8.2, 1.5, 4.8], [584, -114, 7.6, 1.35, 4.2],
  [portal.x + pout[0] * 5.0 + 2.9, portal.z + pout[1] * 5.0 + .75, 8.0, 1.5, 4.8],
  [portal.x + pout[0] * 5.0 - 2.9, portal.z + pout[1] * 5.0 - .75, 8.0, 1.5, 4.8],
  [497, -257.5, 6.4, 1.2, 3.8], [498, -288, 6.4, 1.2, 3.8]
];
const poles = rawPoles.map(([x, z, h, span, len], i) => ({ index: i, x: r4(x), z: r4(z), ground: r4(gridY(x, z)), h, span, len }));
const rawTrees = [[-486, 106, 10.5], [-506, 112, 5.2], [-522, 96, 4.6], [-476, 84, 4.2], [-536, 114, 3.8], [-470, 116, 3.4],
  [-668, 176, 4.2], [-640, 206, 3.6], [-316, 186, 3.8], [-238, 166, 3.2], [-44, 42, 3.6], [560, -236, 3.8], [390, -236, 3.2]];
const trees = rawTrees.map(([x, z, h], i) => ({ index: i, x, z, h, ground: r4(gridY(x, z)), trunkRadius: r4(h * .042), collideRadius: r4(h * .05) }));
const woodPickups = [[-494, 95], [-515, 91], [-499, 76]].map(([x, z], i) => ({
  index: i, x, z, ground: r4(gridY(x, z)), yaw: r4(i * 1.7), lakeQ: r4(Math.min(cgLakeQ(CG_WATER.hot, x, z), cgLakeQ(CG_WATER.soak, x, z))), walkable: cgWalkable(x, z)
}));
const scrollPickups = [];
{
  const rnd = rng(90210 ^ 0x5151);
  for (let i = 0; i < 10; i++) {
    const x = 522.3 + i * 2.1, z = -250.2 + (rnd() - .5) * .6;
    scrollPickups.push({ index: i, x: r4(x), z: r4(z), ground: r4(gridY(x, z)), yaw: r4((rnd() - .5) * .2), stack: (i % 3) === 1 ? 1 : 0 });
  }
}
const followerH = { x: 510, z: -281, ground: r4(gridY(510, -281)), lakeQ: r4(Math.min(cgLakeQ(CG_WATER.hot, 510, -281), cgLakeQ(CG_WATER.soak, 510, -281))), walkable: cgWalkable(510, -281) };

// 星碑：按 Web/js/chaoge-world.js E 段 [rx,rz,rot] 计算
const starSites = [[-7.3, 3.1, -.17], [6.5, -3.9, .15]].map(([rx, rz, rot], i) => {
  const mx = 224 + rx, mz = -110 + rz, mgy = gridY(mx, mz), dl = Math.hypot(-rx, -rz);
  return {
    index: i, steleX: r4(mx), steleZ: r4(mz), steleGround: r4(mgy), rot: r4(rot),
    diskX: r4(mx + (-rx) / dl * 2.15), diskZ: r4(mz + (-rz) / dl * 2.15), diskY: r4(mgy + 3.35),
    platform: { x: 224, z: -110, rx: 11.0, topOffset: 0.52 }, slab: { x: 228, z: -108, ground: r4(gridY(228, -108)) }
  };
});

// ---------------------------------------------------------------------------
// 6. 碎石与裂谷岩块（确定性散布；避开路线、地标核心、湖面、金字塔与巨摆阵）
// ---------------------------------------------------------------------------
function rectDist(x, z, cx, cz, hx, hz) {
  const dx = Math.max(Math.abs(x - cx) - hx, 0), dz = Math.max(Math.abs(z - cz) - hz, 0); return Math.hypot(dx, dz);
}
function boulderBlocked(x, z, rad, marginRoute = 4.2, regionScale = 0.62) {
  if (x < -752 || x > 752 || z < -374 || z > 374) return true;
  if (cgRouteDist(x, z) < marginRoute + rad) return true;
  if (Math.min(cgLakeQ(CG_WATER.hot, x, z), cgLakeQ(CG_WATER.soak, x, z)) < 1.28) return true;
  if (Math.hypot(x - pyr.x, z - pyr.z) < 104 + rad) return true;
  if (Math.hypot((x - 510) / 100, (z + 148) / 84) < 1.26) return true;
  if (rectDist(x, z, 533, -272, 12, 24) < 8 + rad) return true;
  if (Math.hypot(x - 224, z + 110) < 17 + rad) return true;
  for (const r of CG_REGION_LIST) if (Math.hypot(x - r.x, z - r.z) < r.r * regionScale + rad) return true;
  return false;
}
const boulders = [];
{
  const rnd = rng(0x5eed1234);
  let guard = 0;
  while (boulders.length < 260 && guard++ < 20000) {
    const x = -752 + rnd() * 1504, z = -374 + rnd() * 748;
    const rad = 0.55 + rnd() * rnd() * 2.2, h = rad * (0.62 + rnd() * 0.55);
    if (boulderBlocked(x, z, rad)) continue;
    const gy = gridY(x, z);
    boulders.push({ x: r4(x), z: r4(z), ground: r4(gy), radius: r4(rad), height: r4(h), rot: r4(rnd() * Math.PI * 2), cold: r4(cgCold(x, z, gy)), rift: false });
  }
  // 裂谷崖肩岩块（装饰性，按折线两侧确定性放置）
  for (let i = 0; i < 54; i++) {
    const seg = Math.floor(rnd() * (CG_RIFT_LINE.length - 1)), a = CG_RIFT_LINE[seg], b = CG_RIFT_LINE[seg + 1], t = rnd();
    const dx = b[0] - a[0], dz = b[1] - a[1], L = Math.hypot(dx, dz) || 1, nx = dz / L, nz = -dx / L;
    const side = (i % 2 ? 1 : -1) * (3.8 + rnd() * 5.0);
    const x = a[0] + dx * t + nx * side, z = a[1] + dz * t + nz * side;
    const gy = gridY(x, z), rad = 1.5 + rnd() * 2.1;
    boulders.push({ x: r4(x), z: r4(z), ground: r4(gy), radius: r4(rad), height: r4(rad * (1.0 + rnd() * .6)), rot: r4(rnd() * Math.PI * 2), cold: r4(cgCold(x, z, gy)), rift: true });
  }
}

// ---------------------------------------------------------------------------
// 7. 天象（Web/js/chaoge-world.js CG_SKY_STATES 原值）
// ---------------------------------------------------------------------------
function rgb(hex) { return [(hex >> 16) & 255, (hex >> 8) & 255, hex & 255]; }
const skies = [
  { key: 'dusk', label: '乱纪元 · 暮', day: .27, twilight: .16, azure: 0, sunColor: 0xffe2c2, sunIntensity: 4.45, hemiColor: 0xa4bbe0, groundColor: 0x6e5d4c, hemiIntensity: .74, fogColor: 0x66788c, fogDensity: .00034, sunDir: [-.77, .47, -.51], lens: '', count: 1, veil: .34 },
  { key: 'night', label: '寒夜', day: -.2, twilight: 0, azure: 0, sunColor: 0x93aee8, sunIntensity: .9, hemiColor: 0x6d82ad, groundColor: 0x262a33, hemiIntensity: .5, fogColor: 0x0d1524, fogDensity: .0007, sunDir: [-.3, .6, -.7], lens: '', count: 1, veil: .5 },
  { key: 'heat', label: '大太阳 · 酷热', day: .46, twilight: 0, azure: 0, sunColor: 0xff9d5e, sunIntensity: 4.5, hemiColor: 0xffd0a0, groundColor: 0x6b4a36, hemiIntensity: 1.0, fogColor: 0x5e4636, fogDensity: .00095, sunDir: [-.2, .95, -.26], lens: 'triple', count: 1, veil: .85 },
  { key: 'blue', label: '恒纪元 · 蓝日', day: .2, twilight: 0, azure: 1.0, sunColor: 0x9fc6ff, sunIntensity: 2.35, hemiColor: 0xa8c4f0, groundColor: 0x3c4658, hemiIntensity: .9, fogColor: 0x2e4664, fogDensity: .00055, sunDir: [.36, .42, -.83], lens: '', count: 1, veil: .42 }
].map(s => ({
  ...s, sunRGB: rgb(s.sunColor), hemiRGB: rgb(s.hemiColor), groundRGB: rgb(s.groundColor), fogRGB: rgb(s.fogColor),
  sunColorHex: '#' + s.sunColor.toString(16).padStart(6, '0'), hemiColorHex: '#' + s.hemiColor.toString(16).padStart(6, '0'),
  groundColorHex: '#' + s.groundColor.toString(16).padStart(6, '0'), fogColorHex: '#' + s.fogColor.toString(16).padStart(6, '0')
}));

// ---------------------------------------------------------------------------
// 8. 汇总与哈希
// ---------------------------------------------------------------------------
const body = {
  format: 'chaoge-ue5-export',
  version: 1,
  coordinateSystem: {
    note: '数据保留网页版引擎坐标（米）：x 向东、z 向南、y 向上；UE5 运行时换算为 X=x*100、Y=z*100、Z=y*100（厘米）。',
    units: 'meter', bounds: CHAOGE_BOUNDS, designOrigin: { eastOffset: -768, northOffset: 384 }
  },
  terrain: {
    cols: GX, rows: GZ, cellX: STEPX, cellZ: STEPZ, minX: X0, minZ: Z0, maxX: 768, maxZ: 384,
    minY: r4(minH), maxY: r4(maxH), rowMajor: 'iz*cols+ix', zero: { x: 0, z: 0, y: r4(gridY(0, 0)) },
    heights, chunkCols: CH_COLS, chunkRows: CH_ROWS, chunkColors,
    materials: { warm: PALETTE.warm, cold: PALETTE.cold, snow: PALETTE.snow },
    mapCols: MAP_COLS, mapRows: MAP_ROWS, mapHeights, mapColors: Array.from(mapColors)
  },
  regions, spawns: CG_SPAWNS, routes, routeOrder: Object.keys(routes),
  riftLine: CG_RIFT_LINE.map(([x, z]) => ({ x, z, y: r4(gridY(x, z)) })),
  lakes, floes, pendulumParams: { amplitude: 0.197, omega: 0.784, sync: true, formula: 'rotation.z = sin(t*0.784)*0.197' },
  pendulums, workerStations, fires, poles, trees, woodPickups, scrollPickups, followerH,
  pyramid, starSites, boulders,
  skyOrder: ['dusk', 'night', 'heat', 'blue'], skies,
  interaction: {
    woodTarget: 3, scrollCount: 10, observeCount: 2, observeSeconds: 2.0,
    heatMax: 100, heatSunPerSec: 10, heatCoverPerSec: 3, heatShadePerSec: -16, heatHysteresis: 0.2, shadeRays: 3, shadeMinBlocked: 2,
    walkSpeed: 4.35, sprintSpeed: 8.1, cargoFactor: 0.86, jumpSpeed: 5.5, gravity: 15,
    cameraDistance: 7.4, cameraMin: 2.6, cameraMax: 26, cameraPitchMin: -0.35, cameraPitchMax: 1.25,
    pendulumSafeWindowTarget: 2.2, thaw: 1.0, boundsMargin: 4
  },
  docs: { sourceDoc: 'Web/docs/朝歌之路-箱庭式动作冒险策划案.md', implDoc: 'Web/docs/朝歌地图-实现说明.md' }
};
const canonical = JSON.stringify(body);
const contentSha = hashString(canonical);
const sourceSha = sha256File(DATA_PATH);
const toolSha = sha256File(__filename);
const summary = {
  counts: {
    terrainVertices: GX * GZ, terrainTriangles: NX * NZ * 2, terrainChunks: CH_COLS * CH_ROWS,
    regions: regions.length, routes: Object.keys(routes).length, routePoints: Object.values(routes).reduce((a, r) => a + r.points.length, 0),
    lakes: 2, lakeOutlinePoints: 96, floes: floes.length, pendulumCount: pendulums.length, ropeWorkers: workerStations.length * 4,
    fires: fires.length, poles: poles.length, trees: trees.length, woodPickups: woodPickups.length, scrollPickups: scrollPickups.length,
    boulders: boulders.length, pyramidTiers: pyramid.tiers, pyramidVertices: pyramid.vertices.length / 3, pyramidTriangles: pyramid.indices.length / 3,
    starSites: starSites.length, skies: skies.length
  },
  terrain: { cols: GX, rows: GZ, minY: r4(minH), maxY: r4(maxH) },
  routeLengthsM: Object.fromEntries(Object.values(routes).map(r => [r.key, r.lengthM])),
  routeMaxSlope: Object.fromEntries(Object.values(routes).map(r => [r.key, r.maxSlope])),
  routeBlockedSamples: Object.fromEntries(Object.values(routes).map(r => [r.key, r.blockedSamples])),
  contentSha256: contentSha,
  sourceSha256: sourceSha,
  toolSha256: toolSha
};
body.meta = {
  generatedBy: 'Tools/export_chaoge.cjs', reproducible: true, source: 'Web/js/chaoge-data.js',
  sourceSha256: sourceSha, toolSha256: toolSha, contentSha256: contentSha,
  note: '确定性导出：不含时间戳；--check 会重新计算并比对产物哈希。'
};
// 主 JSON 把 meta 放最前，便于阅读
const finalJsonObj = { meta: body.meta, ...Object.fromEntries(Object.entries(body).filter(([k]) => k !== 'meta')) };
const jsonText = JSON.stringify(finalJsonObj, null, 1) + '\n';

// Float32-LE 高程二进制
const f32 = new Float32Array(heights.length);
for (let i = 0; i < heights.length; i++) f32[i] = heights[i];
const terrainBin = Buffer.from(f32.buffer, f32.byteOffset, f32.byteLength);

// ---------------------------------------------------------------------------
// 9. C++ 生成
// ---------------------------------------------------------------------------
function cppStr(s) {
  return 'TEXT("' + String(s).replace(/\\/g, '\\\\').replace(/"/g, '\\"').replace(/\r/g, '').replace(/\n/g, '\\n') + '")';
}
function fnum(v, digits = 4) {
  if (!Number.isFinite(v)) throw new Error('非有限数值');
  if (Number.isInteger(v)) return v + '.0f';
  return String(Number(v.toFixed(digits))) + 'f';
}
function inum(v) { return String(Math.trunc(v)); }
function wrapNums(arr, perLine = 14, digits = 4) {
  const lines = [];
  for (let i = 0; i < arr.length; i += perLine) lines.push('    ' + arr.slice(i, i + perLine).map(v => fnum(v, digits)).join(', ') + (i + perLine < arr.length ? ',' : ''));
  return lines.join('\n');
}
function wrapInts(arr, perLine = 20) {
  const lines = [];
  for (let i = 0; i < arr.length; i += perLine) lines.push('    ' + arr.slice(i, i + perLine).map(inum).join(', ') + (i + perLine < arr.length ? ',' : ''));
  return lines.join('\n');
}
const routeKeys = Object.keys(routes);
const flatRoutePts = []; const routeFirst = {}; let routeExtraCount = 0;
for (const k of routeKeys) { routeFirst[k] = flatRoutePts.length; for (const p of routes[k].points) flatRoutePts.push(p); }
const header = `// 本文件由 Tools/export_chaoge.cjs 自动生成，请勿手改。源数据：Web/js/chaoge-data.js（只读）。
// 坐标：场景点保留网页引擎坐标（米）：x 东、z 南、y 上；UE5 运行时使用 (X=x*100, Y=z*100, Z=y*100) 厘米。
#pragma once
#include "CoreMinimal.h"

namespace ThreeBodyWorldData
{
    struct FRegionDef { TCHAR Id; const TCHAR* Key; const TCHAR* Name; const TCHAR* Sub; const TCHAR* Desc; float East; float North; float X; float Z; float Elev; float Radius; float ActualY; };
    struct FPoint2 { float X; float Z; };
    struct FColoredPoint { float X; float Z; float Y; };
    struct FRouteDef { const TCHAR* Key; const TCHAR* Name; uint32 ColorHex; float Width; bool bDash; bool bUnlockable; bool bShowIn3D; int32 FirstPoint; int32 NumPoints; float LengthM; };
    struct FWaterDef { float X; float Z; float Rx; float Rz; float Rot; float Y; float Floor; };
    struct FFloeDef { float X; float Z; float Y; float Diameter; float Height; float Rot; int32 Category; };
    struct FPendulumDef { float X; float Z; float Ground; float HBase; float H; float Span; float PillarWidth; float BobLocalY; float BobRadius; };
    struct FWorkerStation { int32 Pendulum; float X; float Z; float Ground; };
    struct FFireDef { int32 Index; float X; float Z; float Ground; float High; float Y; int32 StyleId; int32 RegionIndex; bool bInitiallyLit; bool bIgnitable; };
    struct FPoleDef { float X; float Z; float Ground; float H; float Span; float Len; };
    struct FTreeDef { float X; float Z; float Ground; float H; float TrunkRadius; float CollideRadius; };
    struct FPickupDef { float X; float Z; float Ground; float Yaw; };
    struct FScrollPickupDef { float X; float Z; float Ground; float Yaw; int32 Stack; };
    struct FFollowerSpot { float X; float Z; float Ground; };
    struct FStarSiteDef { float SteleX; float SteleZ; float SteleGround; float Rot; float DiskX; float DiskZ; float DiskY; float SlabX; float SlabZ; float SlabGround; };
    struct FBoulderDef { float X; float Z; float Ground; float Radius; float Height; float Rot; float Cold; bool bRift; };
    struct FSkyDef { const TCHAR* Key; const TCHAR* Label; uint8 SunR; uint8 SunG; uint8 SunB; float SunDirX; float SunDirY; float SunDirZ; float SunIntensity; uint8 HemiR; uint8 HemiG; uint8 HemiB; uint8 GroundR; uint8 GroundG; uint8 GroundB; float HemiIntensity; uint8 FogR; uint8 FogG; uint8 FogB; float FogDensity; float Veil; float Day; };
    struct FPyramidVertex { float X; float Y; float Z; };

    constexpr int32 TerrainCols = 513;
    constexpr int32 TerrainRows = 257;
    constexpr float TerrainCellM = 3.0f;
    constexpr float TerrainOriginX = -768.0f;
    constexpr float TerrainOriginZ = -384.0f;
    constexpr int32 MapCols = 96;
    constexpr int32 MapRows = 48;
    constexpr int32 ChunkCols = 12;
    constexpr int32 ChunkRows = 6;
    constexpr int32 LakeOutlineCount = 96;
    constexpr int32 NumRegions = 8;
    constexpr int32 NumRoutes = ${routeKeys.length};
    constexpr int32 NumRoutePoints = ${flatRoutePts.length};
    constexpr int32 NumFloes = ${floes.length};
    constexpr int32 NumPendulums = ${pendulums.length};
    constexpr int32 NumWorkerStations = ${workerStations.length};
    constexpr int32 NumFires = ${fires.length};
    constexpr int32 NumPoles = ${poles.length};
    constexpr int32 NumTrees = ${trees.length};
    constexpr int32 NumWoodPickups = ${woodPickups.length};
    constexpr int32 NumScrollPickups = ${scrollPickups.length};
    constexpr int32 NumBoulders = ${boulders.length};
    constexpr int32 NumStarSites = ${starSites.length};
    constexpr int32 NumSkies = ${skies.length};
    constexpr int32 NumPyramidVertices = ${pyramid.vertices.length};
    constexpr int32 NumPyramidTriangles = ${pyramid.indices.length / 3};
    constexpr int32 NumPyramidIndices = ${pyramid.indices.length};

    extern const TCHAR* const ExportContentSha256;
    extern const TCHAR* const ExportSourceSha256;
    extern const FRegionDef Regions[NumRegions];
    extern const FPoint2 Spawns[NumRegions];
    extern const FRouteDef Routes[NumRoutes];
    extern const FColoredPoint RoutePoints[NumRoutePoints];
    extern const FColoredPoint RiftLine[${CG_RIFT_LINE.length}];
    extern const FWaterDef HotWater;
    extern const FWaterDef SoakWater;
    extern const FColoredPoint LakeHotOutline[LakeOutlineCount];
    extern const FColoredPoint LakeSoakOutline[LakeOutlineCount];
    extern const FFloeDef Floes[NumFloes];
    extern const FPendulumDef Pendulums[NumPendulums];
    extern const FWorkerStation WorkerStations[NumWorkerStations];
    extern const FFireDef Fires[NumFires];
    extern const FPoleDef Poles[NumPoles];
    extern const FTreeDef Trees[NumTrees];
    extern const FPickupDef WoodPickups[NumWoodPickups];
    extern const FScrollPickupDef ScrollPickups[NumScrollPickups];
    extern const FFollowerSpot FollowerH;
    extern const FStarSiteDef StarSites[NumStarSites];
    extern const FBoulderDef Boulders[NumBoulders];
    extern const FSkyDef Skies[NumSkies];
    extern const FPyramidVertex PyramidVertices[NumPyramidVertices];
    extern const int32 PyramidIndices[NumPyramidIndices];
    extern const float PyramidCenterX;
    extern const float PyramidCenterZ;
    extern const float PyramidGround;
    extern const float PortalX;
    extern const float PortalZ;
    extern const float PortalNormalX;
    extern const float PortalNormalZ;
    extern const FPoint2 PyramidCorners[4];
    const TArray<float>& TerrainHeights();
    const TArray<uint8>& MapColors();
    const TArray<uint8>& TerrainChunkColors();

    // 运行时可读的设计数值（来自策划案 / 网页实现）
    constexpr float PendulumAmplitude = 0.197f;
    constexpr float PendulumOmega = 0.784f;
    constexpr float WalkSpeedMs = 4.35f;
    constexpr float SprintSpeedMs = 8.1f;
    constexpr float CargoFactor = 0.86f;
    constexpr float JumpSpeedMs = 5.5f;
    constexpr float GravityMs2 = 15.0f;
    constexpr float CameraDistanceM = 7.4f;
    constexpr float CameraMinM = 2.6f;
    constexpr float CameraMaxM = 26.0f;
    constexpr int32 WoodTarget = 3;
    constexpr int32 ScrollTarget = 10;
    constexpr int32 ObserveTarget = 2;
    constexpr float ObserveSeconds = 2.0f;
}
`;

function regionDef(r) {
  return `    { TEXT('${r.id}'), ${cppStr(r.key)}, ${cppStr('region.'+r.key+'.name')}, ${cppStr('region.'+r.key+'.sub')}, ${cppStr('region.'+r.key+'.desc')}, ${fnum(r.east)}, ${fnum(r.north)}, ${fnum(r.x)}, ${fnum(r.z)}, ${fnum(r.elev)}, ${fnum(r.r)}, ${fnum(r.actualY)} }`;
}
function routeDef(k) {
  const r = routes[k];
  return `    { ${cppStr(r.key)}, ${cppStr('route.'+r.key+'.name')}, 0x${r.colorHex.toString(16).padStart(6, '0')}u, ${fnum(r.width)}, ${r.dash ? 'true' : 'false'}, ${r.unlock ? 'true' : 'false'}, ${r.show3d ? 'true' : 'false'}, ${r.points.length ? routeFirst[k] : 0}, ${r.points.length}, ${fnum(r.lengthM)} }`;
}
function colorLines(values, perLine = 24) {
  const lines = [];
  for (let i = 0; i < values.length; i += perLine) lines.push('    ' + values.slice(i, i + perLine).map(v => String(v | 0)).join(', ') + (i + perLine < values.length ? ',' : ''));
  return lines.join('\n');
}
const cpp = `// 本文件由 Tools/export_chaoge.cjs 自动生成，请勿手改。源数据：Web/js/chaoge-data.js。
#include "Generated/ThreeBodyWorldData.h"
#include "Misc/FileHelper.h"
#include "Misc/Paths.h"

namespace ThreeBodyWorldData
{
    const TCHAR* const ExportContentSha256 = TEXT("${contentSha}");
    const TCHAR* const ExportSourceSha256 = TEXT("${sourceSha}");

    const FRegionDef Regions[NumRegions] = {
${regions.map(regionDef).join(',\n')}
    };

    const FPoint2 Spawns[NumRegions] = {
${regions.map(r => `    { ${fnum(r.spawn[0])}, ${fnum(r.spawn[1])} }`).join(',\n')}
    };

    const FRouteDef Routes[NumRoutes] = {
${routeKeys.map(routeDef).join(',\n')}
    };

    const FColoredPoint RoutePoints[NumRoutePoints] = {
${flatRoutePts.map(p => `    { ${fnum(p.x)}, ${fnum(p.z)}, ${fnum(p.y)} }`).join(',\n')}
    };

    const FColoredPoint RiftLine[${CG_RIFT_LINE.length}] = {
${CG_RIFT_LINE.map(([x, z]) => `    { ${fnum(x)}, ${fnum(z)}, ${fnum(gridY(x, z))} }`).join(',\n')}
    };

    const FWaterDef HotWater = { ${fnum(lakes.hot.x)}, ${fnum(lakes.hot.z)}, ${fnum(lakes.hot.rx)}, ${fnum(lakes.hot.rz)}, ${fnum(lakes.hot.rot)}, ${fnum(lakes.hot.y)}, ${fnum(lakes.hot.floor)} };
    const FWaterDef SoakWater = { ${fnum(lakes.soak.x)}, ${fnum(lakes.soak.z)}, ${fnum(lakes.soak.rx)}, ${fnum(lakes.soak.rz)}, ${fnum(lakes.soak.rot)}, ${fnum(lakes.soak.y)}, ${fnum(lakes.soak.floor)} };

    const FColoredPoint LakeHotOutline[LakeOutlineCount] = {
${lakes.hot.outline.map(p => `    { ${fnum(p.x)}, ${fnum(p.z)}, ${fnum(lakes.hot.y)} }`).join(',\n')}
    };
    const FColoredPoint LakeSoakOutline[LakeOutlineCount] = {
${lakes.soak.outline.map(p => `    { ${fnum(p.x)}, ${fnum(p.z)}, ${fnum(lakes.soak.y)} }`).join(',\n')}
    };

    const FFloeDef Floes[NumFloes] = {
${floes.map(f => `    { ${fnum(f.x)}, ${fnum(f.z)}, ${fnum(f.y)}, ${fnum(f.diameter)}, ${fnum(f.height)}, ${fnum(f.rot)}, ${f.category} }`).join(',\n')}
    };

    const FPendulumDef Pendulums[NumPendulums] = {
${pendulums.map(p => `    { ${fnum(p.x)}, ${fnum(p.z)}, ${fnum(p.ground)}, ${fnum(p.hBase)}, ${fnum(p.h)}, ${fnum(p.span)}, ${fnum(p.pillarWidth)}, ${fnum(p.bobLocalY)}, ${fnum(p.bobRadius)} }`).join(',\n')}
    };

    const FWorkerStation WorkerStations[NumWorkerStations] = {
${workerStations.map(w => `    { ${w.pendulum}, ${fnum(w.x)}, ${fnum(w.z)}, ${fnum(w.ground)} }`).join(',\n')}
    };

    const FFireDef Fires[NumFires] = {
${fires.map(f => `    { ${f.index}, ${fnum(f.x)}, ${fnum(f.z)}, ${fnum(f.ground)}, ${fnum(f.high)}, ${fnum(f.y)}, ${f.styleId}, ${'ABCDEFGH'.indexOf(f.region)}, ${f.initiallyLit ? 'true' : 'false'}, ${f.ignitable ? 'true' : 'false'} }`).join(',\n')}
    };

    const FPoleDef Poles[NumPoles] = {
${poles.map(p => `    { ${fnum(p.x)}, ${fnum(p.z)}, ${fnum(p.ground)}, ${fnum(p.h)}, ${fnum(p.span)}, ${fnum(p.len)} }`).join(',\n')}
    };

    const FTreeDef Trees[NumTrees] = {
${trees.map(t => `    { ${fnum(t.x)}, ${fnum(t.z)}, ${fnum(t.ground)}, ${fnum(t.h)}, ${fnum(t.trunkRadius)}, ${fnum(t.collideRadius)} }`).join(',\n')}
    };

    const FPickupDef WoodPickups[NumWoodPickups] = {
${woodPickups.map(p => `    { ${fnum(p.x)}, ${fnum(p.z)}, ${fnum(p.ground)}, ${fnum(p.yaw)} }`).join(',\n')}
    };
    const FScrollPickupDef ScrollPickups[NumScrollPickups] = {
${scrollPickups.map(p => `    { ${fnum(p.x)}, ${fnum(p.z)}, ${fnum(p.ground)}, ${fnum(p.yaw)}, ${p.stack} }`).join(',\n')}
    };
    const FFollowerSpot FollowerH = { ${fnum(followerH.x)}, ${fnum(followerH.z)}, ${fnum(followerH.ground)} };

    const FStarSiteDef StarSites[NumStarSites] = {
${starSites.map(s => `    { ${fnum(s.steleX)}, ${fnum(s.steleZ)}, ${fnum(s.steleGround)}, ${fnum(s.rot)}, ${fnum(s.diskX)}, ${fnum(s.diskZ)}, ${fnum(s.diskY)}, ${fnum(s.slab.x)}, ${fnum(s.slab.z)}, ${fnum(s.slab.ground)} }`).join(',\n')}
    };

    const FBoulderDef Boulders[NumBoulders] = {
${boulders.map(b => `    { ${fnum(b.x)}, ${fnum(b.z)}, ${fnum(b.ground)}, ${fnum(b.radius)}, ${fnum(b.height)}, ${fnum(b.rot)}, ${fnum(b.cold)}, ${b.rift ? 'true' : 'false'} }`).join(',\n')}
    };

    const FSkyDef Skies[NumSkies] = {
${skies.map(s => `    { ${cppStr(s.key)}, ${cppStr('sky.'+s.key+'.name')}, ${s.sunRGB[0]}, ${s.sunRGB[1]}, ${s.sunRGB[2]}, ${fnum(s.sunDir[0])}, ${fnum(s.sunDir[1])}, ${fnum(s.sunDir[2])}, ${fnum(s.sunIntensity)}, ${s.hemiRGB[0]}, ${s.hemiRGB[1]}, ${s.hemiRGB[2]}, ${s.groundRGB[0]}, ${s.groundRGB[1]}, ${s.groundRGB[2]}, ${fnum(s.hemiIntensity)}, ${s.fogRGB[0]}, ${s.fogRGB[1]}, ${s.fogRGB[2]}, ${fnum(s.fogDensity, 6)}, ${fnum(s.veil)}, ${fnum(s.day)} }`).join(',\n')}
    };

    const FPyramidVertex PyramidVertices[NumPyramidVertices] = {
${pyramid.vertices.map(v => `    { ${fnum(v[0])}, ${fnum(v[1])}, ${fnum(v[2])} }`).join(',\n')}
    };
    const int32 PyramidIndices[NumPyramidIndices] = {
${wrapInts(pyramid.indices, 24)}
    };
    const float PyramidCenterX = ${fnum(pyramid.x)};
    const float PyramidCenterZ = ${fnum(pyramid.z)};
    const float PyramidGround = ${fnum(pyramid.ground)};
    const float PortalX = ${fnum(portal.x)};
    const float PortalZ = ${fnum(portal.z)};
    const float PortalNormalX = ${fnum(portal.nx)};
    const float PortalNormalZ = ${fnum(portal.nz)};
    const FPoint2 PyramidCorners[4] = {
${pyr.corners.map(p => `        { ${fnum(p[0])}, ${fnum(p[1])} }`).join(',\n')}
    };

    template<class T, int32 Count>
    static TArray<T> ReadGrid(const TCHAR* Name)
    {
        TArray<uint8> Bytes;
        TArray<T> Result;
        Result.SetNumZeroed(Count);
        const FString Path = FPaths::ProjectContentDir() / TEXT("Data") / Name;
        if (FFileHelper::LoadFileToArray(Bytes, *Path) && Bytes.Num() == Count * sizeof(T))
        {
            FMemory::Memcpy(Result.GetData(), Bytes.GetData(), Bytes.Num());
            UE_LOG(LogTemp, Display, TEXT("[WorldGrid] %s entries=%d"), Name, Count);
        }
        else
        {
            UE_LOG(LogTemp, Error, TEXT("[WorldGrid] Missing or corrupt grid %s"), *Path);
        }
        return Result;
    }

    const TArray<float>& TerrainHeights()
    {
        static TArray<float> HeightData;
        if (HeightData.Num() != TerrainCols * TerrainRows)
            HeightData = ReadGrid<float, TerrainCols * TerrainRows>(TEXT("chaoge-terrain.bin"));
        return HeightData;
    }

    const TArray<uint8>& MapColors()
    {
        static const auto Grid = ReadGrid<uint8, MapRows * MapCols * 3>(TEXT("chaoge-map.rgb"));
        return Grid;
    }

    const TArray<uint8>& TerrainChunkColors()
    {
        static const auto Grid = ReadGrid<uint8, ChunkRows * ChunkCols * 3>(TEXT("chaoge-chunks.rgb"));
        return Grid;
    }
}
`;

// ---------------------------------------------------------------------------
// 10. 写出 / 比对
// ---------------------------------------------------------------------------
const outputs = [
  { file: 'Content/Data/chaoge-world.json', data: Buffer.from(jsonText, 'utf8') },
  { file: 'Content/Data/chaoge-terrain.bin', data: terrainBin },
  { file: 'Content/Data/chaoge-map.rgb', data: Buffer.from(mapColors) },
  { file: 'Content/Data/chaoge-chunks.rgb', data: Buffer.from(chunkColors.flatMap(c => c.color)) },
  { file: 'Source/ThreeBody/Generated/ThreeBodyWorldData.h', data: Buffer.from('\uFEFF' + header, 'utf8') },
  { file: 'Source/ThreeBody/Generated/ThreeBodyWorldData.cpp', data: Buffer.from('\uFEFF' + cpp, 'utf8') },
  { file: 'Tools/export-summary.json', data: Buffer.from(JSON.stringify(summary, null, 2) + '\n', 'utf8') }
];
let mismatch = 0;
for (const o of outputs) {
  const p = path.join(PROJECT, o.file);
  if (CHECK_ONLY) {
    const old = fs.existsSync(p) ? fs.readFileSync(p) : null;
    const same = !!old && Buffer.compare(old, o.data) === 0;
    console.log((same ? 'OK   ' : 'DIFF ') + o.file + (same ? '' : '  (sha256 ' + hashString(o.data) + ')'));
    if (!same) mismatch++;
  } else {
    fs.mkdirSync(path.dirname(p), { recursive: true });
    fs.writeFileSync(p, o.data);
    console.log('WRITE ' + o.file + '  ' + o.data.length + ' bytes');
  }
}
console.log('源哈希 ' + sourceSha.slice(0, 16) + '…  内容哈希 ' + contentSha.slice(0, 16) + '…');
console.log('计数 ' + JSON.stringify(summary.counts));
console.log('主线长度 ' + summary.routeLengthsM.gold.toFixed(1) + ' m，路线最大坡度 ' + JSON.stringify(summary.routeMaxSlope));
console.log('不可通行采样点 ' + JSON.stringify(summary.routeBlockedSamples));
if (CHECK_ONLY) {
  if (mismatch) { console.error('导出产物不一致: ' + mismatch + ' 个文件'); process.exit(1); }
  console.log('导出产物与重新计算结果一致。');
}

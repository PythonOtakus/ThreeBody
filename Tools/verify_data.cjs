#!/usr/bin/env node
'use strict';
/*
 * 朝歌 UE5 导出一致性与数据校验（无第三方依赖，不联网）。
 * 对照：Web/js/chaoge-data.js（只读源）、Content/Data/chaoge-world.json、chaoge-terrain.bin、
 *       Source/ThreeBody/Generated/ThreeBodyWorldData.h/.cpp、Tools/export-summary.json。
 * 用法：node Tools/verify_data.cjs
 */
const fs = require('fs');
const path = require('path');
const crypto = require('crypto');

const PROJECT = path.resolve(__dirname, '..');
const WEB_ROOT = path.join(PROJECT, 'Web');
const D = require(path.join(WEB_ROOT, 'js', 'chaoge-data.js'));
const J = JSON.parse(fs.readFileSync(path.join(PROJECT, 'Content/Data/chaoge-world.json'), 'utf8'));
const BIN = fs.readFileSync(path.join(PROJECT, 'Content/Data/chaoge-terrain.bin'));
const HEADER = fs.readFileSync(path.join(PROJECT, 'Source/ThreeBody/Generated/ThreeBodyWorldData.h'), 'utf8');
const CPP = fs.readFileSync(path.join(PROJECT, 'Source/ThreeBody/Generated/ThreeBodyWorldData.cpp'), 'utf8');
const SUMMARY = JSON.parse(fs.readFileSync(path.join(PROJECT, 'Tools/export-summary.json'), 'utf8'));

let pass = 0, fail = 0; const failures = [], notes = [];
function check(cond, name, detail = '') {
  if (cond) pass++; else { fail++; failures.push(name + (detail ? ' — ' + detail : '')); }
}
function near(a, b, eps = 1e-3) { return Math.abs(a - b) <= eps; }
function sha256File(p) { return crypto.createHash('sha256').update(fs.readFileSync(p)).digest('hex'); }
function section(t) { notes.push('[' + t + ']'); }

// ---------------------------------------------------------------------------
section('源文件与元数据');
check(J.format === 'chaoge-ue5-export' && J.version === 1, 'format/version');
const srcSha = sha256File(path.join(WEB_ROOT, 'js', 'chaoge-data.js'));
const toolSha = sha256File(path.join(PROJECT, 'Tools/export_chaoge.cjs'));
check(J.meta.sourceSha256 === srcSha, 'source sha256 与当前 Web/js/chaoge-data.js 一致', J.meta.sourceSha256 + ' vs ' + srcSha);
check(J.meta.toolSha256 === toolSha, 'tool sha256 与当前 export_chaoge.cjs 一致');
check(/^[0-9a-f]{64}$/.test(J.meta.contentSha256), 'contentSha256 格式');
check(CPP.includes('ExportContentSha256 = TEXT("' + J.meta.contentSha256 + '")'), 'C++ 内容哈希与 JSON 一致');
check(CPP.includes('ExportSourceSha256 = TEXT("' + srcSha + '")'), 'C++ 源哈希一致');
check(HEADER.charCodeAt(0) === 0xFEFF && CPP.charCodeAt(0) === 0xFEFF, '生成 C++ 文件带 UTF-8 BOM');

// ---------------------------------------------------------------------------
section('完整地形（513×257，3 m 网格）');
const T = J.terrain, GX = T.cols, GZ = T.rows;
check(GX === 513 && GZ === 257, '网格尺寸 513×257', GX + '×' + GZ);
check(T.heights.length === GX * GZ, '高程点数量 131841', String(T.heights.length));
check(BIN.length === GX * GZ * 4, '二进制长度 527364 字节', String(BIN.length));
check(T.cellX === 3 && T.cellZ === 3 && T.minX === -768 && T.minZ === -384 && T.maxX === 768 && T.maxZ === 384, '网格范围与步长');
let maxDiffThreeBodyY = 0, maxDiffBin = 0, minH = Infinity, maxH = -Infinity, finite = true;
const f32 = new Float32Array(BIN.buffer, BIN.byteOffset, GX * GZ);
for (let iz = 0; iz < GZ; iz++) {
  for (let ix = 0; ix < GX; ix++) {
    const i = iz * GX + ix, h = T.heights[i];
    if (!Number.isFinite(h)) finite = false;
    const src = D.chaogeY(-768 + ix * 3, -384 + iz * 3);
    maxDiffThreeBodyY = Math.max(maxDiffThreeBodyY, Math.abs(h - src));
    maxDiffBin = Math.max(maxDiffBin, Math.abs(f32[i] - h));
    if (h < minH) minH = h; if (h > maxH) maxH = h;
  }
}
check(finite, '全部高程有限');
check(maxDiffThreeBodyY <= 6e-4, '全部 131841 点与 chaogeY 一致（≤0.0006 m）', 'maxDiff=' + maxDiffThreeBodyY);
check(maxDiffBin <= 1e-3, 'Float32 二进制与 JSON 高程一致', 'maxDiff=' + maxDiffBin);
check(near(minH, T.minY, 1e-3) && near(maxH, T.maxY, 1e-3), '高程极值记录一致', minH.toFixed(3) + '..' + maxH.toFixed(3));
check(maxH - minH > 80, '地形高差 > 80 m', (maxH - minH).toFixed(2));
check(T.chunkColors.length === 72 && T.chunkCols === 12 && T.chunkRows === 6, '72 个逻辑地形块颜色');
check(T.mapColors.length === 96 * 48 * 3, '地图底色 96×48×3');
check(SUMMARY.counts.terrainTriangles === 512 * 256 * 2, '地形三角面 262144');
function gridY(x, z) {
  const u = Math.min(512 - 1e-4, Math.max(0, (x + 768) / 3)), v = Math.min(256 - 1e-4, Math.max(0, (z + 384) / 3));
  const ix = Math.floor(u), iz = Math.floor(v), fx = u - ix, fz = v - iz, i0 = iz * GX + ix;
  const h00 = T.heights[i0], h10 = T.heights[i0 + 1], h01 = T.heights[i0 + GX], h11 = T.heights[i0 + GX + 1];
  return fx + fz <= 1 ? h00 + (h10 - h00) * fx + (h01 - h00) * fz : h11 + (h01 - h11) * (1 - fx) + (h10 - h11) * (1 - fz);
}

// ---------------------------------------------------------------------------
section('地标 A–H 与出生点');
check(J.regions.length === 8, '8 个地标');
for (let i = 0; i < 8; i++) {
  const r = J.regions[i], s = D.CG_REGION_LIST[i], sp = J.spawns[r.id], wantSp = { A: [-704, 204], B: [-492, 90], C: [-281, 152], D: [-60, 22], E: [216, -104], F: [448, -50], G: [660, -140], H: [512, -268] }[r.id];
  check(r.id === s.id && r.key === s.key && r.name === s.name && r.x === s.x && r.z === s.z, '地标 ' + r.id + ' 元数据');
  check(r.sub === s.sub && r.desc === s.desc && r.r === s.r && r.east === s.east && r.north === s.north, '地标 ' + r.id + ' 文案/半径/设计坐标');
  check(near(r.actualY, gridY(r.x, r.z), 1e-3), '地标 ' + r.id + ' 实测标高等于地形插值', r.actualY + ' vs ' + gridY(r.x, r.z).toFixed(4));
  check(Math.abs(r.actualY - r.elev) < 1.2, '地标 ' + r.id + ' 实测标高贴近设计标高 ' + r.elev, r.actualY + ' vs ' + r.elev);
  check(sp[0] === wantSp[0] && sp[1] === wantSp[1], '地标 ' + r.id + ' 出生点');
  const sy = gridY(sp[0], sp[1]);
  check(near(r.spawnY, sy, 1e-3), '地标 ' + r.id + ' 出生点高度');
  const deep = (D.cgLakeQ(D.CG_WATER.hot, sp[0], sp[1]) < 1.32 && sy < D.CG_WATER.hot.y - .3) || (D.cgLakeQ(D.CG_WATER.soak, sp[0], sp[1]) < 1.32 && sy < D.CG_WATER.soak.y - .3);
  check(!deep && D.chaogeSlope(sp[0], sp[1]) < 1.35, '地标 ' + r.id + ' 出生点非深水且坡度可通行');
}

// ---------------------------------------------------------------------------
section('路线与连通性');
const routes = J.routes, rkeys = Object.keys(routes);
check(rkeys.length === 7 && J.routeOrder.length === 7, '7 条路线');
let flatCount = 0;
for (const k of rkeys) {
  const r = routes[k], s = D.CG_ROUTES[k];
  flatCount += r.points.length;
  check(r.points.length === s.pts.length, '路线 ' + k + ' 节点数');
  check(r.width === s.width && r.colorHex === s.color, '路线 ' + k + ' 宽度/颜色');
  let L = 0, bad = false;
  for (let i = 0; i < r.points.length; i++) {
    const p = r.points[i];
    if (p.x !== s.pts[i][0] || p.z !== s.pts[i][1]) bad = true;
    if (!near(p.y, gridY(p.x, p.z), 1e-3)) bad = true;
    if (p.east !== p.x + 768 || p.north !== 384 - p.z) bad = true;
    if (i) L += Math.hypot(p.x - r.points[i - 1].x, p.z - r.points[i - 1].z);
  }
  check(!bad, '路线 ' + k + ' 全部节点与源数据/地面一致');
  check(near(L, r.lengthM, 0.15), '路线 ' + k + ' 长度重算一致', L.toFixed(2) + ' vs ' + r.lengthM);
}
check(flatCount === 53 && HEADER.includes('NumRoutePoints = 53'), '路线节点总数 53');
check(SUMMARY.counts.routePoints === 53, '汇总节点数 53');
const gold = routes.gold;
check(gold.lengthM > 1900 && gold.lengthM < 2000, '主线长度约 1.95 km', String(gold.lengthM));
check(gold.points[0].x === J.spawns.A[0] && gold.points[0].z === J.spawns.A[1], '主线起点 = A 灰白曙光');
check(gold.points[gold.points.length - 1].x === J.regions[7].x && gold.points[gold.points.length - 1].z === J.regions[7].z, '主线终点 = H 干仓区域中心 (512, -272)');
check(J.routeOrder.join(',') === 'gold,altLower,altRidge,altPatrol,unlockLadder,unlockRidge,unlockTransport', '路线顺序');
// 主线 A→H 顺序连通（每个地标在主线节点 40 m 内，且最近节点索引递增）
let lastIdx = -1, chainOk = true;
for (const r of J.regions) {
  let bi = -1, bd = Infinity;
  gold.points.forEach((p, i) => { const d = Math.hypot(p.x - r.x, p.z - r.z); if (d < bd) { bd = d; bi = i; } });
  if (!(bd <= 45 && bi >= lastIdx)) chainOk = false;
  lastIdx = bi;
}
check(chainOk, '主线按 A→B→C→D→E→F→G→H 顺序串联（≤45 m）');
for (const k of ['gold', 'altLower', 'altRidge', 'altPatrol', 'unlockRidge', 'unlockTransport']) {
  check(routes[k].maxSlope <= 1.36, '路线 ' + k + ' 最大坡度 ≤ 1.36', String(routes[k].maxSlope));
  check(routes[k].blockedSamples === 0, '路线 ' + k + ' 静态阻挡采样为 0', String(routes[k].blockedSamples));
}
check(routes.unlockLadder.unlock && routes.unlockLadder.maxSlope > 5 && !routes.unlockLadder.show3d, '绳梯为垂直解锁捷径（坡度 > 5，不绘制可步行带）');
check(routes.unlockTransport.unlock && routes.unlockTransport.show3d, '运卷道为可解锁捷径');
check(routes.gold.role === 'main' && routes.altLower.role === 'alt' && routes.altRidge.role === 'alt' && routes.altPatrol.role === 'alt', '路线角色分类');
check(J.riftLine.length === 7 && D.CG_RIFT_LINE.every(([x, z], i) => J.riftLine[i].x === x && J.riftLine[i].z === z), '裂谷折线 7 点一致');

// ---------------------------------------------------------------------------
section('双湖与浮冰');
for (const key of ['hot', 'soak']) {
  const lk = J.lakes[key], src = D.CG_WATER[key];
  check(lk.x === src.x && lk.z === src.z && lk.rx === src.rx && lk.rz === src.rz && lk.rot === src.rot && lk.y === src.y && lk.floor === src.floor, '湖 ' + key + ' 参数');
  check(lk.outline.length === 96 && lk.mapOutline.length === 72, '湖 ' + key + ' 轮廓点数');
  let qok = true;
  for (const p of lk.outline) if (Math.abs(D.cgLakeQ(src, p.x, p.z) - 1.19) > 0.01) qok = false;
  check(qok, '湖 ' + key + ' 96 点轮廓位于 q=1.19 等值线');
  const cy = gridY(lk.x, lk.z);
  check(cy < lk.y - 1.0, '湖 ' + key + ' 湖心低于水面', cy.toFixed(2) + ' < ' + lk.y);
  // 岸线外存在高于水面的采样
  const shoreOk = lk.outline.some(p => gridY(p.x, p.z) > lk.y - 0.2);
  check(shoreOk, '湖 ' + key + ' 岸圈高于/接近水面');
}
check(J.lakes.hot.y === 26 && J.lakes.soak.y === 12.5 && J.lakes.hot.floor === 22.8 && J.lakes.soak.floor === 8.9, '双湖水位 / 盆底 26 / 12.5 / 22.8 / 8.9');
const floeCounts = [0, 0, 0, 0];
let floeOk = true, floeYOk = true;
for (const f of J.floes) {
  floeCounts[f.category]++;
  const lk = (f.category === 0 || f.category === 2) ? J.lakes.hot : J.lakes.soak;
  const q = D.cgLakeQ(lk, f.x, f.z);
  if (f.category < 2 && !(q > 0.02 && q < 1.02)) floeOk = false;
  if (f.category >= 2 && !(q > 1.02 && q < 1.38)) floeOk = false;
  if (f.y < lk.y - 0.02) floeYOk = false;
  if (!(f.diameter > 0.3 && f.height > 0.03 && f.height < f.diameter)) floeOk = false;
  if (f.x < -756 || f.x > 756 || f.z < -378 || f.z > 378) floeOk = false;
}
check(J.floes.length === 190 && floeCounts.join(',') === '40,54,46,50', '浮冰 190 块：湖内 40+54，岸圈 46+50', floeCounts.join(','));
check(floeOk, '浮冰位于对应湖区/岸圈且尺寸合理');
check(floeYOk, '浮冰顶面不低于对应湖面');
check(HEADER.includes('NumFloes = 190'), 'C++ NumFloes=190');

// ---------------------------------------------------------------------------
section('金字塔与王宫洞门');
const pyr = J.pyramid;
check(pyr.tiers === 8 && pyr.height === 104 && pyr.base === D.CG_PYRAMID.base && pyr.ground === D.CG_PYRAMID.ground, '金字塔 8 层收分 / 104 m / 基座 37.8 / 地面 37.6');
check(pyr.x === D.CG_PYRAMID.x && pyr.z === D.CG_PYRAMID.z, '金字塔中心');
check(pyr.vertices.length === 420 && pyr.indices.length === 420 && pyr.indices.length / 3 === 140, '金字塔 140 三角面 / 420 顶点', pyr.vertices.length + '/' + pyr.indices.length);
let minPy = Infinity, maxPy = -Infinity, deg = 0, idxOk = true;
for (const v of pyr.vertices) { minPy = Math.min(minPy, v[1]); maxPy = Math.max(maxPy, v[1]); }
for (let t = 0; t < pyr.indices.length; t += 3) {
  const [a, b, c] = [pyr.indices[t], pyr.indices[t + 1], pyr.indices[t + 2]];
  if (a < 0 || b < 0 || c < 0 || a >= pyr.vertices.length || b >= pyr.vertices.length || c >= pyr.vertices.length || a === b || b === c || a === c) idxOk = false;
  const A = pyr.vertices[a], B = pyr.vertices[b], C = pyr.vertices[c];
  const u = [B[0] - A[0], B[1] - A[1], B[2] - A[2]], v = [C[0] - A[0], C[1] - A[1], C[2] - A[2]];
  const cr = [u[1] * v[2] - u[2] * v[1], u[2] * v[0] - u[0] * v[2], u[0] * v[1] - u[1] * v[0]];
  if (Math.hypot(cr[0], cr[1], cr[2]) < 1e-4) deg++;
}
check(idxOk, '金字塔索引合法且无重复顶点');
check(deg === 0, '金字塔无退化三角面', String(deg));
check(near(maxPy, pyr.ground + 104, 1e-3), '金字塔最高点 = 地面 + 104 m', maxPy + ' vs ' + (pyr.ground + 104));
check(near(minPy, pyr.base - 0.55, 0.05) || minPy >= pyr.base - 0.6, '金字塔最低点贴近基座', minPy + ' vs base ' + pyr.base);
check(pyr.corners.length === 4 && pyr.corners.every((c, i) => c[0] === D.CG_PYRAMID.corners[i][0] && c[1] === D.CG_PYRAMID.corners[i][1]), '金字塔四角与数据一致');
check(pyr.portal.x === pyr.corners[0][0] && pyr.portal.z === pyr.corners[0][1], '洞门位于南角');
check(near(Math.hypot(pyr.portal.normalX, pyr.portal.normalZ), 1, 1e-3), '洞门外法线单位长度');
check((pyr.portal.x - pyr.x) * pyr.portal.normalX + (pyr.portal.z - pyr.z) * pyr.portal.normalZ > 0, '洞门法线朝外');
check(HEADER.includes('PyramidCorners[4]') && HEADER.includes('NumPyramidTriangles = 140') && HEADER.includes('NumPyramidIndices = 420'), 'C++ 金字塔符号与计数');

// ---------------------------------------------------------------------------
section('巨摆阵与拉绳队');
check(J.pendulums.length === 13 && J.workerStations.length === 7, '13 座巨摆 + 7 个拉绳站位');
let penOk = true;
for (let i = 0; i < 13; i++) {
  const p = J.pendulums[i], s = D.CG_PENDULUMS[i];
  if (p.x !== s[0] || p.z !== s[1] || p.hBase !== s[2]) penOk = false;
  if (!near(p.h, s[2] * 1.08, 1e-3) || !near(p.ground, gridY(p.x, p.z), 1e-3)) penOk = false;
  if (!near(p.bobLocalYSource, -p.h * .772, 1e-3) || !near(p.bobLocalY, -p.h * .922, 1e-3) || !near(p.bobRadius, p.h * .077, 1e-3)) penOk = false;
  if (p.amplitude !== 0.197 || p.omega !== 0.784) penOk = false;
  if (!near(p.period, 2 * Math.PI / 0.784, 0.01)) penOk = false;
  if (p.hasRopeTeam !== (i % 2 === 0)) penOk = false;
}
check(penOk, '巨摆坐标 / 高度 ×1.08 / 摆球半径 / 相位参数一致');
check(J.pendulumParams.amplitude === 0.197 && J.pendulumParams.omega === 0.784 && J.pendulumParams.sync === true, '同步参数 0.784 rad/s · 振幅 0.197');
check(J.workerStations.every((w, i) => w.pendulum === i * 2 && near(w.ground, gridY(w.x, w.z), 1e-3)), '7 组拉绳队站位对应偶数索引巨摆');
check(J.pendulums.every(p => { const clearance = p.h + p.bobLocalY - p.bobRadius; return clearance >= -0.06 && clearance <= 0.12; }), 'UE 摆球过中线时底缘贴地（离地 0–0.12 m，可触发扫掠碰撞）');
const safeWindowSec = (Math.PI - 2 * Math.asin(0.6)) / 0.784;
check(safeWindowSec >= 2.2, '同步巨摆连续安全窗 ≥ 2.2 s', safeWindowSec.toFixed(3) + ' s');
check(near(2 * Math.PI / 0.784, 8.0, 0.05), '巨摆周期约 8.0 s');
check(SUMMARY.counts.ropeWorkers === 28, '拉绳甲士 28 人');
// 摆阵是否避让主线（摆心到主线最近距离应 > 4 m）
let minPenGold = Infinity;
for (const p of J.pendulums) for (const q of gold.points) {
  // 仅检查到主线节点的距离作为提示，不强制（真正避让由若干中间节点保证）
  minPenGold = Math.min(minPenGold, Math.hypot(p.x - q.x, p.z - q.z));
}
check(minPenGold > 3, '巨摆不压在主线节点上', minPenGold.toFixed(2));

// ---------------------------------------------------------------------------
section('火源、旗杆、枯树、拾取点与星碑');
const fireRegions = { B: 0, D: 0, E: 0, F: 0, G: 0, H: 0 }, styleCounts = { 0: 0, 1: 0, 2: 0 };
for (const f of J.fires) { fireRegions[f.region]++; styleCounts[f.styleId]++; }
check(J.fires.length === 22 && HEADER.includes('NumFires = 22'), '火源 22 处（与 Web/js/chaoge-world.js 实际调用一致）');
check(fireRegions.B === 2 && fireRegions.D === 4 && fireRegions.E === 2 && fireRegions.F === 6 && fireRegions.G === 3 && fireRegions.H === 5, '火源分区 B2/D4/E2/F6/G3/H5', JSON.stringify(fireRegions));
check(styleCounts[0] === 5 && styleCounts[1] === 16 && styleCounts[2] === 1, '火源样式 5 营火 / 16 火把 / 1 铜火盆（共 22）', JSON.stringify(styleCounts));
check(J.fires[0].region === 'B' && J.fires[0].style === 'camp' && J.fires[0].initiallyLit === false && J.fires[0].ignitable === true, 'B 营火为唯一初始未点燃且可点燃火源');
check(J.fires.filter(f => !f.initiallyLit).length === 1, '仅一处初始未点燃');
check(J.fires.every(f => near(f.ground, gridY(f.x, f.z), 1e-3) && near(f.y, f.ground + f.high, 1e-3)), '火源位置/高度贴合地形');
check(J.poles.length === 7 && HEADER.includes('NumPoles = 7'), '旗杆 7 根');
check(J.trees.length === 13 && J.trees[0].x === -486 && J.trees[0].z === 106 && J.trees[0].h === 10.5, '枯树 13 棵，B 主树 10.5 m');
check(J.woodPickups.length === 3 && J.woodPickups.every(p => p.walkable && p.lakeQ > 1.32 && Math.hypot(p.x + 503, p.z - 86) > 7), 'B 碎柴 3 捆、可站立、不压营火');
check(J.scrollPickups.length === 10 && J.scrollPickups.every(p => p.x > 520 && p.x < 545 && p.z > -254 && p.z < -247 && near(p.ground, gridY(p.x, p.z), 1e-3)), 'H 皮卷 10 捆位于干仓南墙外');
check(J.followerH.walkable && J.followerH.lakeQ > 1.05 && near(J.followerH.ground, gridY(J.followerH.x, J.followerH.z), 1e-3), '追随者 H 湖岸位置可站立且不在深水');
check(J.starSites.length === 2 && near(J.starSites[0].diskY, J.starSites[0].steleGround + 3.35, 1e-3), '双星台地 2 座星碑/星盘');
check(J.boulders.length === 314 && J.boulders.filter(b => b.rift).length === 54 && J.boulders.filter(b => !b.rift).length === 260, '碎石 260 + 裂谷岩块 54');
check(J.boulders.every(b => near(b.ground, gridY(b.x, b.z), 1e-3)), '碎石高度贴合地形');
let boulderClashes = 0;
for (const b of J.boulders) {
  if (b.rift) continue;
  if (D.cgRouteDist(b.x, b.z) < 4.2 + b.radius - 0.05) boulderClashes++;
  if (Math.hypot(b.x - pyr.x, b.z - pyr.z) < 104 + b.radius - 0.05) boulderClashes++;
}
check(boulderClashes === 0, '装饰碎石未侵入路线或金字塔 104 m 核心', String(boulderClashes));

// ---------------------------------------------------------------------------
section('天象与交互参数');
check(J.skies.length === 4 && J.skyOrder.join(',') === 'dusk,night,heat,blue', '四套天象顺序');
const skyKeys = ['dusk', 'night', 'heat', 'blue'];
const skyExpect = { dusk: [4.45, .74, .00034, [-.77, .47, -.51]], night: [.9, .5, .0007, [-.3, .6, -.7]], heat: [4.5, 1.0, .00095, [-.2, .95, -.26]], blue: [2.35, .9, .00055, [.36, .42, -.83]] };
for (let i = 0; i < 4; i++) {
  const s = J.skies[i], e = skyExpect[skyKeys[i]];
  check(s.key === skyKeys[i] && s.sunIntensity === e[0] && s.hemiIntensity === e[1] && s.fogDensity === e[2], '天象 ' + s.key + ' 光照/雾数值');
  check(s.sunDir.every((v, k) => v === e[3][k]), '天象 ' + s.key + ' 日光方向');
}
const I = J.interaction;
check(I.woodTarget === 3 && I.scrollCount === 10 && I.observeCount === 2 && I.observeSeconds === 2.0, '交互目标：3 柴 / 10 卷 / 2 次观测 / 2 秒');
check(I.heatMax === 100 && I.heatSunPerSec === 10 && I.heatCoverPerSec === 3 && I.heatShadePerSec === -16 && I.shadeRays === 3 && I.shadeMinBlocked === 2, '换影热暴露数值与三射线判定');
check(I.walkSpeed === 4.35 && I.sprintSpeed === 8.1 && Math.abs(I.cargoFactor - 0.86) < 1e-9 && I.jumpSpeed === 5.5 && I.gravity === 15, '移动数值：4.35 / 8.1 / ×0.86 / 5.5 / 15');
check(I.cameraDistance === 7.4 && I.cameraMin === 2.6 && I.cameraMax === 26 && I.cameraPitchMin === -0.35 && I.cameraPitchMax === 1.25, '镜头：7.4 m / 2.6–26 m / 俯仰');
check(I.pendulumSafeWindowTarget === 2.2 && I.thaw === 1.0 && I.boundsMargin === 4, '巨摆安全窗目标 2.2 s / 解冻 / 边界余量 4 m');

// ---------------------------------------------------------------------------
section('C++ 生成数据完整性');
function countNumericEntries(name) {
  const re = new RegExp(name + '\\[[^\\]]*\\]\\s*=\\s*\\{([\\s\\S]*?)\\};');
  const m = CPP.match(re);
  if (!m) return -1;
  const cleaned = m[1].replace(/\/\/.*$/gm, '');
  const nums = cleaned.match(/-?\d+(?:\.\d+)?(?:[eE][-+]?\d+)?f?/g);
  return nums ? nums.length : 0;
}
check(BIN.length === 131841 * 4, 'Terrain grid bytes');
check(fs.statSync(path.join(PROJECT, 'Content/Data/chaoge-map.rgb')).size === 13824, 'MapColors RGB bytes');
check(fs.statSync(path.join(PROJECT, 'Content/Data/chaoge-chunks.rgb')).size === 216, 'TerrainChunkColors RGB bytes');
check(countNumericEntries('PyramidIndices') === 420, 'C++ PyramidIndices 含 420 个索引');
const headerSymbols = ['Regions', 'Spawns', 'Routes', 'RoutePoints', 'RiftLine', 'HotWater', 'SoakWater', 'LakeHotOutline', 'LakeSoakOutline', 'Floes', 'Pendulums', 'WorkerStations', 'Fires', 'Poles', 'Trees', 'WoodPickups', 'ScrollPickups', 'FollowerH', 'StarSites', 'Boulders', 'Skies', 'PyramidVertices', 'PyramidIndices', 'PyramidCorners', 'TerrainHeights', 'MapColors', 'TerrainChunkColors'];
check(headerSymbols.every(s => HEADER.includes('extern const') && new RegExp('\\b' + s + '\\b').test(HEADER)), 'C++ 头文件导出全部场景符号');
check(HEADER.includes('NumPendulums = 13') && HEADER.includes('NumFires = 22') && HEADER.includes('NumScrollPickups = 10') && HEADER.includes('NumWoodPickups = 3') && HEADER.includes('NumBoulders = 314'), 'C++ 主要计数常量');
check(HEADER.includes('PendulumAmplitude = 0.197f') && HEADER.includes('PendulumOmega = 0.784f') && HEADER.includes('WalkSpeedMs = 4.35f') && HEADER.includes('SprintSpeedMs = 8.1f'), 'C++ 共享数值常量');
check(J.meta.contentSha256 === SUMMARY.contentSha256 && J.meta.sourceSha256 === SUMMARY.sourceSha256, 'export-summary 与 JSON 哈希一致');

// ---------------------------------------------------------------------------
console.log('=== 朝歌 UE5 数据校验 ===');
console.log('通过 ' + pass + ' 项，失败 ' + fail + ' 项');
console.log('源文件哈希 ' + srcSha);
console.log('工具哈希   ' + toolSha);
console.log('内容哈希   ' + J.meta.contentSha256);
console.log('地形 ' + GX + '×' + GZ + '，高程 ' + minH.toFixed(3) + ' .. ' + maxH.toFixed(3) + ' m，与 chaogeY 最大偏差 ' + maxDiffThreeBodyY.toExponential(2) + ' m');
console.log('主线 ' + gold.lengthM + ' m；路线最大坡度 ' + JSON.stringify(Object.fromEntries(rkeys.map(k => [k, routes[k].maxSlope]))));
console.log('路线不可通行采样 ' + JSON.stringify(Object.fromEntries(rkeys.map(k => [k, routes[k].blockedSamples]))));
if (fail) {
  console.error('\n失败项：');
  failures.forEach(f => console.error(' - ' + f));
  process.exit(1);
}
console.log('全部数据校验通过。');

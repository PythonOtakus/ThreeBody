// Extract compact joint curve tables from Mixamo-rigged Xbot.glb (walk/run/idle) for our procedural rig.
// Each joint stores its deviation from the clip's mean pose as a rotation vector (radians, parent frame).
// Extracts compact walk / run / idle joint-swing curves from the Mixamo-rigged Xbot model
// shipped with three.js examples (r160), used by the procedural rig in js/models.js.
// Source model (not redistributed):
//   https://raw.githubusercontent.com/mrdoob/three.js/r160/examples/models/gltf/Xbot.glb
// Usage: node tools/extract-motion.cjs [path-to-Xbot.glb]
const fs = require('fs'), path = require('path'), os = require('os');
const SRC = process.argv[2] || path.join(os.tmpdir(), 'Xbot.glb');
const OUT = path.join(__dirname, '..', 'js', 'motion.js');
const buf = fs.readFileSync(SRC);
const jsonLen = buf.readUInt32LE(12);
const gltf = JSON.parse(buf.slice(20, 20 + jsonLen).toString('utf8'));
const bin = buf.slice(20 + jsonLen + 8);
const CT = { 5120: Int8Array, 5121: Uint8Array, 5122: Int16Array, 5123: Uint16Array, 5125: Uint32Array, 5126: Float32Array };
const NC = { SCALAR: 1, VEC2: 2, VEC3: 3, VEC4: 4 };
function readAccessor(idx) {
  const a = gltf.accessors[idx], bv = gltf.bufferViews[a.bufferView];
  const n = NC[a.type], off = (bv.byteOffset || 0) + (a.byteOffset || 0);
  const stride = bv.byteStride || n * CT[a.componentType].BYTES_PER_ELEMENT;
  const out = new Float32Array(a.count * n);
  for (let i = 0; i < a.count; i++) {
    const arr = new CT[a.componentType](bin.buffer, bin.byteOffset + off + i * stride, n);
    for (let k = 0; k < n; k++) out[i * n + k] = arr[k];
  }
  return { data: out, count: a.count, n };
}
const qMul = (a, b) => { const ax=a[0],ay=a[1],az=a[2],aw=a[3], bx=b[0],by=b[1],bz=b[2],bw=b[3]; return [aw*bx+ax*bw+ay*bz-az*by, aw*by-ax*bz+ay*bw+az*bx, aw*bz+ax*by-ay*bx+az*bw, aw*bw-ax*bx-ay*by-az*bz]; };
const qInv = a => [-a[0], -a[1], -a[2], a[3]];
const qNorm = a => { const l = Math.hypot(...a) || 1; return a.map(v => v / l); };
const qSlerp = (a, b, t) => {
  let d = a[0]*b[0]+a[1]*b[1]+a[2]*b[2]+a[3]*b[3];
  if (d < 0) { b = b.map(v => -v); d = -d; }
  if (d > 0.9995) return qNorm(a.map((v, i) => v + (b[i] - v) * t));
  const th = Math.acos(d), s = Math.sin(th), wa = Math.sin((1 - t) * th) / s, wb = Math.sin(t * th) / s;
  return a.map((v, i) => v * wa + b[i] * wb);
};
function qToRV(q) {
  q = qNorm(q);
  if (q[3] < 0) q = q.map(v => -v);
  const s = Math.hypot(q[0], q[1], q[2]);
  if (s < 1e-7) return [0, 0, 0];
  const ang = 2 * Math.atan2(s, q[3]);
  return [q[0] / s * ang, q[1] / s * ang, q[2] / s * ang];
}
const nodes = gltf.nodes, byName = {};
nodes.forEach((n, i) => (byName[n.name] = i));
const restRot = nodes.map(n => n.rotation ? qNorm([...n.rotation]) : [0, 0, 0, 1]);
const restPos = nodes.map(n => n.translation ? [...n.translation] : [0, 0, 0]);
function sampleAnim(name) {
  const anim = gltf.animations.find(a => a.name.toLowerCase() === name.toLowerCase());
  const chans = {}; let dur = 0;
  for (const ch of anim.channels) {
    const s = anim.samplers[ch.sampler], times = readAccessor(s.input), vals = readAccessor(s.output);
    dur = Math.max(dur, times.data[times.count - 1]);
    chans[ch.target.node + ':' + ch.target.path] = { times: times.data, vals, count: times.count, n: vals.n };
  }
  function at(node, path, t, rest) {
    const c = chans[node + ':' + path];
    if (!c) return rest;
    const { times, vals, count, n } = c;
    if (t <= times[0]) return Array.from(vals.data.slice(0, n));
    if (t >= times[count - 1]) return Array.from(vals.data.slice((count - 1) * n, count * n));
    let lo = 0, hi = count - 1;
    while (hi - lo > 1) { const mid = (lo + hi) >> 1; if (times[mid] <= t) lo = mid; else hi = mid; }
    const u = (t - times[lo]) / (times[hi] - times[lo]);
    const a = Array.from(vals.data.slice(lo * n, lo * n + n)), b = Array.from(vals.data.slice(hi * n, hi * n + n));
    return path === 'rotation' ? qSlerp(qNorm(a), qNorm(b), u) : a.map((v, i) => v + (b[i] - v) * u);
  }
  return { dur, at };
}
const JOINTS = {
  hipRot: 'Hips', chest: 'Spine2', head: 'Head',
  armL: 'LeftArm', foreL: 'LeftForeArm', armR: 'RightArm', foreR: 'RightForeArm',
  thighL: 'LeftUpLeg', calfL: 'LeftLeg', footL: 'LeftFoot',
  thighR: 'RightUpLeg', calfR: 'RightLeg', footR: 'RightFoot',
};
const mean = a => a.reduce((s, v) => s + v, 0) / a.length;
function extract(clipName, N) {
  const anim = sampleAnim(clipName), T = anim.dur;
  const local = {}; // joint -> list of local delta quats (relative to rest)
  for (const [name, bone] of Object.entries(JOINTS)) {
    const n = byName['mixamorig:' + bone];
    const qRestInv = qInv(restRot[n]);
    local[name] = [];
    for (let i = 0; i < N; i++) {
      const qa = qNorm(anim.at(n, 'rotation', (i / N) * T, restRot[n]));
      local[name].push(qNorm(qMul(qa, qRestInv)));
    }
  }
  // use t=0 pose as reference; convert each quaternion to rotation vector, unwrap, average
  const out = {};
  for (const name of Object.keys(JOINTS)) {
    const qs = local[name];
    const q0 = qs[0].map((v, i) => i === 3 ? v : -v); // inverse of first pose
    const rv0 = qToRV(qs[0]);
    const rvFrames = qs.map(q => {
      // deviation from the first frame then rotate into mean-ish frame: use d = inv(q0) * q (deviation from frame 0)
      let d = qMul(qInv(qs[0]), q);
      if (d[3] < 0) d = d.map(v => -v);
      const rv = qToRV(d);
      return rv.map((v, k) => v + rv0[k]); // accumulated absolute rotation vector (continuous)
    });
    // mean rotation vector over the clip, then deviation
    const m = [0, 1, 2].map(k => mean(rvFrames.map(r => r[k])));
    out[name] = { x: rvFrames.map(r => +(r[0] - m[0]).toFixed(3)), y: rvFrames.map(r => +(r[1] - m[1]).toFixed(3)), z: rvFrames.map(r => +(r[2] - m[2]).toFixed(3)) };
  }
  // hip translation: bob/sway in metres relative to mean (armature scale 0.01, model ~1.8 m tall)
  const hipNode = byName['mixamorig:Hips'];
  const hp = { x: [], y: [], z: [] };
  for (let i = 0; i < N; i++) {
    const p = anim.at(hipNode, 'translation', (i / N) * T, restPos[hipNode]);
    hp.x.push(p[0]); hp.y.push(p[1]); hp.z.push(p[2]);
  }
  const scale = 0.01; // Xbot is authored in centimetres
  const hipPos = {};
  for (const k of ['x', 'y', 'z']) { const m = mean(hp[k]); hipPos[k] = hp[k].map(v => +((v - m) * scale).toFixed(3)); }
  const rng = a => (Math.max(...a) - Math.min(...a)).toFixed(2);
  console.log('\n' + clipName, 'dur', T.toFixed(3) + 's', 'frames', N);
  for (const k of Object.keys(JOINTS)) console.log(('  ' + k).padEnd(9), 'x/y/z range', rng(out[k].x), rng(out[k].y), rng(out[k].z));
  console.log('  hipPos   x/y/z range', rng(hipPos.x), rng(hipPos.y), rng(hipPos.z), 'm');
  return { frames: N, dur: +T.toFixed(3), hipPos, joints: out };
}
const motion = { walk: extract('walk', 32), run: extract('run', 24), idle: extract('idle', 24) };
const banner = `// Joint swing curves extracted from Mixamo-rigged Xbot.glb (three.js r160 examples).\n// Values are rotation-vector deviations (radians) from the mean pose, per joint in parent space;\n// hipPos is metres relative to the mean. Arrays cover one cycle (phase 0..1) or the idle loop.\n`;
fs.writeFileSync(OUT, banner + 'const MOTION=' + JSON.stringify(motion) + ';\n', 'utf8');
console.log('\nwrote', OUT, (fs.statSync(OUT).size / 1024).toFixed(1) + ' KB');

'use strict'
/**
 * 三体 · 朝歌之路 — 实例化岩石散布升级（层状崖壁/方山、风化巨石堆、碎石裙、冷区厚雪帽）
 *
 * 依赖（均为经典脚本全局）：THREE（T / models.js）、chaoge-data.js 的地形/湖区/路线/地标/冷区数据。
 * 本文件不访问 DOM，不依赖 chaoge-world.js 内部的 groundY；所有随机数均走调用方传入的 rnd / rr。
 *
 * 全局导出：
 *   chaogeRocksUpgrade(opts) -> {
 *     cliffs, boulders, pebbles, snowcaps, meshes,          // 主统计（cliffs 含主崖层块）
 *     heroClusters, heroCliffs, heroSnowcaps                // 主崖/主崖雪盖诊断附加字段
 *   }
 *
 * opts:
 *   scene           {THREE.Scene}  必填主场景（只传 nature 也可）
 *   nature          {THREE.Group}  可选挂载组（缺省挂 scene；其自身变换会被逆变换抵消）
 *   groundY         {Function}     (x,z) -> 渲染地形高度（必填；与地形网格一致）
 *   rnd             {Function}     可选 () -> [0,1) 确定性随机；缺省用 opts.seed + LCG
 *   rr              {Function}     可选 (a,b) -> 随机数；缺省由 rnd 推导
 *   seed            {number}       未传 rnd 时的随机种子
 *   rockMat         {Material}    relief('rock', climate)，用于中性巨石、碎石与染色克隆底材
 *   cliffMat        {Material}    relief('cliff', climate) 冷灰层状岩
 *   cliffWarmMat    {Material}    可选暖赭砂岩
 *   材质说明：小崖冷/暖为私有 clone（蓝灰 [.56,.64,.74] / 压暗暖棕 [.78,.52,.36]）；
 *             主崖冷/暖为私有 clone（暗蓝灰 [.30,.35,.42] / 暗暖棕 [.42,.24,.14]），均保留原 relief 着色器、
 *             不改动传入材质对象，userData.shared=false（场景切换时可随自有材质释放）。
 *   snowMat         {Material}    可选雪材质；缺省白蓝 MeshStandardMaterial(0xd9e6f0, roughness .82)
 *   iceMat          {Material}    可选（保留；雪帽不强制使用，避免额外材质/draw call）
 *   pyramid         {{x,z}}       可选金字塔中心；缺省 CG_PYRAMID
 *   routeClear      {number=3.2}  巨石/小崖离路线的最小净距（内部下限 3.6m）
 *   landmarkMargin  {number=2}    地标核心（r*0.45）之外再留出的净距（米）
 *   objects         {Array}       可选碰撞圆数组；仅追加较大的巨石 [x,z,r]
 *   coldFn          {Function}    可选 (x,z,y) -> 0..1 冷区基权重；模块再叠加 z>90 南侧山脊与高海拔权重
 *   layers          {Array}       可选保留字段（当前不读取，兼容调用方传参）
 *
 * 可选性能/数量调参（一般无需传）：
 *   cliffStep=6  cliffSlope=0.62  maxCliffClusters=640（上限 900；小崖每簇 3–5 层）
 *   heroClusters=125（夹在 90..150；主崖每簇计划 5–7 层，实际平均约 5.5 层，≥3 层即成簇）
 *   boulderCount=650（夹在 520..700，4–9 块成堆）  pebbles=1680（夹在 1200..1800）
 *   maxSnowcaps=430（上限 460；其中冷区主崖顶大雪盖优先占 ≤100 片）
 *
 * 性能预算：小崖 4（板/柱 × 冷暖）+ 主崖 2（冷/暖）+ 巨石 3 + 碎石 1 + 雪帽 1
 *           = 11 个 InstancedMesh / 11 draw call；约 38 万三角形；构建实测约 200–320ms。
 * 小崖：6m 网格初筛 + groundY 差分，入选格点用 chaogeSlope 复核；3–5 层阶梯板/柱，立面露头 ≥0.61H。
 * 主崖（hero cliffs）：拓扑/净空放宽选点（cgMesa 低门槛 + 曲率/高度/坡度，坡 0.38–1.25，间距 12–13m），
 *   底层约 L14–26m × H3.4–5.1m × D6.5–11.5m，向上 ×0.88(L)/×0.82(D)/×0.94(H) 收小，错台 1.2–2.6m，总高约 10–19m；
 *   首块在四条地形角上拟合（chaogeY 复核防悬空），上层沿用同朝向、平行叠在下层顶面上并保持 1.2–2.6m 错台；
 *   每层竖向立面 ≥0.62H；所有层中心/角点避开路线（中心 max(4, .78*半对角+1.6)，再用四角+四边中点距路线 ≥2m 复核）、
 *   湖面、金字塔（84+.6*半对角）与地标中心 r+2.5。
 * 巨石：4–9 块成堆（半径规模 1.2–6.5m，少数 hero 6.6–8.3m，40–70% 埋入）；雪帽为贴合岩顶的厚雪穹。
 */
function chaogeRocksUpgrade(opts) {
  opts = opts || {}
  const stats = { cliffs: 0, boulders: 0, pebbles: 0, snowcaps: 0, meshes: 0, heroClusters: 0, heroCliffs: 0, heroSnowcaps: 0 }
  if (!opts.scene && !opts.nature) return stats
  const TT = (typeof T !== 'undefined' && T) ? T : ((typeof THREE !== 'undefined') ? THREE : null)
  if (!TT) return stats

  // ---------- 基础常量与小工具 ----------
  const TAU = (typeof tau === 'number' && isFinite(tau)) ? tau : Math.PI * 2
  const Y_AXIS = new TT.Vector3(0, 1, 0)
  const num = (v, d) => { const n = Number(v); return (v !== null && v !== undefined && isFinite(n)) ? n : d }
  const c01 = v => v < 0 ? 0 : (v > 1 ? 1 : v)
  const clampN = (v, a, b) => v < a ? a : (v > b ? b : v)
  const sstep = (a, b, x) => { const t = c01((x - a) / (b - a)); return t * t * (3 - 2 * t) }
  const isFin = Number.isFinite

  const parent = opts.nature || opts.scene
  const groundFn = (typeof opts.groundY === 'function') ? opts.groundY
    : ((typeof chaogeY === 'function') ? chaogeY : null)
  if (!groundFn) return stats
  function gy(x, z) {
    const v = groundFn(x, z)
    return (typeof v === 'number' && isFinite(v)) ? v : NaN
  }

  // 数据全局（经典脚本的顶层 const 绑定）；缺失时降级而非抛错
  const WATER = (typeof CG_WATER !== 'undefined' && CG_WATER) ? CG_WATER : null
  const LAKES = []
  if (WATER) {
    if (WATER.hot) LAKES.push(WATER.hot)
    if (WATER.soak) LAKES.push(WATER.soak)
  }
  const PYR = opts.pyramid || ((typeof CG_PYRAMID !== 'undefined' && CG_PYRAMID) ? CG_PYRAMID : { x: 676, z: -208 })
  const REGIONS = []
  if (typeof CG_REGION_LIST !== 'undefined' && Array.isArray(CG_REGION_LIST)) {
    for (const rg of CG_REGION_LIST) {
      const rx = num(rg.x, NaN), rz = num(rg.z, NaN), rr0 = num(rg.r, 0)
      if (isFin(rx) && isFin(rz) && rr0 > 0) REGIONS.push({ id: rg.id || '', x: rx, z: rz, r: rr0 })
    }
  }
  const PENDULUMS = []
  if (typeof CG_PENDULUMS !== 'undefined' && Array.isArray(CG_PENDULUMS)) {
    for (const p of CG_PENDULUMS) {
      if (p && isFin(+p[0]) && isFin(+p[1]) && isFin(+p[2])) PENDULUMS.push([+p[0], +p[1], +p[2]])
    }
  }
  const fSlope = (typeof chaogeSlope === 'function') ? chaogeSlope : null
  const fRouteDist = (typeof cgRouteDist === 'function') ? cgRouteDist : null
  const fLakeQ = (typeof cgLakeQ === 'function') ? cgLakeQ : null
  const fLakeOutline = (typeof cgLakeOutline === 'function') ? cgLakeOutline : null
  const fMesa = (typeof cgMesa === 'function') ? cgMesa : null
  const fRock = (typeof cgRockiness === 'function') ? cgRockiness : null

  // ---------- 确定性随机 ----------
  let fallbackSeed = ((num(opts.seed, 0x5eed1234) >>> 0) || 0x5eed1234) >>> 0
  function fallbackRand() {
    fallbackSeed = (Math.imul(fallbackSeed, 1664525) + 1013904223) >>> 0
    return fallbackSeed / 4294967296
  }
  const extRnd = (typeof opts.rnd === 'function') ? opts.rnd : null
  const extRr = (typeof opts.rr === 'function') ? opts.rr : null
  function rand() {
    if (!extRnd) return fallbackRand()
    const v = +extRnd()
    if (!isFin(v)) return 0
    return v <= 0 ? 0 : (v < 1 ? v : 0.999999999)
  }
  function range(a, b) {
    if (extRr) {
      const v = +extRr(a, b)
      if (isFin(v)) return v
    }
    return a + (b - a) * rand()
  }
  function intRange(a, b) { return Math.floor(a + (b - a + 1) * rand()) }

  // ---------- 冷区权重：coldFn 基权重 + z>90 南侧脊线 + 高海拔 ----------
  const extCold = (typeof opts.coldFn === 'function') ? opts.coldFn : null
  function coldAt(x, z, y) {
    let base = 0
    if (extCold) {
      const v = +extCold(x, z, y)
      if (isFin(v)) base = c01(v)
    } else {
      // 无 coldFn 时的兜底：西暖东冷 + 北/南过渡 + 高海拔
      base = c01(0.72 * sstep(-40, 150, x) + 0.32 * sstep(-130, 40, -z) + 0.34 * sstep(44, 74, y))
    }
    // 南侧山脊（z>90 一带明显转冷）：东/南权重高，西部仍保留暖荒原；高海拔独立加冷（山顶覆雪）
    const south = sstep(50, 120, z)
    const eastMix = 0.35 + 0.65 * sstep(-250, 60, x)
    const high = sstep(44, 76, y)
    const ridge = c01(0.92 * south * eastMix + 0.48 * high)
    return c01(Math.max(base, ridge))
  }

  const routeMin = Math.max(3.6, num(opts.routeClear, 3.2))
  const landMargin = Math.max(0, num(opts.landmarkMargin, 2))
  const pebbleRouteMin = Math.max(2.25, num(opts.routeClear, 3.2) - 0.6)

  function lakeQ(lk, x, z) {
    if (!fLakeQ) return 99
    const q = +fLakeQ(lk, x, z)
    return isFin(q) ? q : 99
  }
  function routeD(x, z) {
    if (!fRouteDist) return 99
    const d = +fRouteDist(x, z)
    return isFin(d) ? d : 0
  }
  function nearRegion(x, z, margin) {
    for (const rg of REGIONS) if (Math.hypot(x - rg.x, z - rg.z) < rg.r + margin) return true
    return false
  }

  // ---------- 材质：模块私有克隆（保留 relief 着色器，不修改传入共享材质） ----------
  function fallbackMat(color, roughness, envK) {
    const m = new TT.MeshStandardMaterial({ color, roughness })
    m.userData.envK = envK === undefined ? 0.42 : envK
    return m
  }
  function tintRelief(base, r, g, b, fallbackColor, envK) {
    let m
    if (!base) m = fallbackMat(fallbackColor || 0x9b8f80, 0.88, envK)
    else if (typeof base.clone !== 'function') return base
    else {
      m = base.clone()
      // Material.clone 不复制 onBeforeCompile / customProgramCacheKey，这里显式保留三平面层理/岩石着色
      if (typeof base.onBeforeCompile === 'function') m.onBeforeCompile = base.onBeforeCompile
      if (typeof base.customProgramCacheKey === 'function') m.customProgramCacheKey = base.customProgramCacheKey
      if (m.color && typeof m.color.setRGB === 'function') m.color.setRGB(r, g, b)
      if (!m.userData) m.userData = {}
      m.userData.envK = (base.userData && isFin(+base.userData.envK)) ? +base.userData.envK : (envK === undefined ? 0.42 : envK)
      m.needsUpdate = true
    }
    if (!m.userData) m.userData = {}
    m.userData.shared = false // 模块自有材质，允许场景切换时释放
    return m
  }

  const rockBase = opts.rockMat || fallbackMat(0x9a8d7c, 0.9)
  // 冷灰崖壁：蓝灰调；暖赭崖壁：压暗成参考图的暖棕砂岩（不修改传入的 cliffWarmMat）
  const cliffColdMat = tintRelief(opts.cliffMat || null, 0.56, 0.64, 0.74, 0x7f8b99, 0.45)
  const cliffWarmMat = tintRelief(opts.cliffWarmMat || opts.cliffMat || null, 0.78, 0.52, 0.36, 0x9a6e4d, 0.42)
  // 大型主崖/方山：更暗的暖棕 (0.42,0.24,0.14) 与蓝灰 (0.30,0.35,0.42)，比地面更沉，实例色再提亮顶面
  const heroWarmMat = tintRelief(opts.cliffWarmMat || opts.cliffMat || null, 0.42, 0.24, 0.14, 0x4a3022, 0.38)
  const heroColdMat = tintRelief(opts.cliffMat || null, 0.30, 0.35, 0.42, 0x5a6572, 0.42)
  const boulderWarmMat = tintRelief(rockBase, 0.88, 0.62, 0.43, 0xa98b6f, 0.42)
  const boulderNeutralMat = rockBase
  const boulderCoolMat = tintRelief(rockBase, 0.52, 0.60, 0.70, 0x8593a2, 0.42)
  const snowMat = opts.snowMat || fallbackMat(0xd9e6f0, 0.82, 0.55)

  // ---------- 几何：平直硬边层状棱柱（板岩 80 tri / 方柱 60 tri） ----------
  function buildPrismGeometry(sides, rings, jitter, seed) {
    const P = [], N = []
    function addTri(a, b, c, inside) {
      const ux = b[0] - a[0], uy = b[1] - a[1], uz = b[2] - a[2]
      const vx = c[0] - a[0], vy = c[1] - a[1], vz = c[2] - a[2]
      let nx = uy * vz - uz * vy, ny = uz * vx - ux * vz, nz = ux * vy - uy * vx
      const len = Math.hypot(nx, ny, nz)
      if (len < 1e-10) return
      nx /= len; ny /= len; nz /= len
      const mx = (a[0] + b[0] + c[0]) / 3 - inside[0]
      const my = (a[1] + b[1] + c[1]) / 3 - inside[1]
      const mz = (a[2] + b[2] + c[2]) / 3 - inside[2]
      if (nx * mx + ny * my + nz * mz < 0) {
        const t = b; b = c; c = t
        nx = -nx; ny = -ny; nz = -nz
      }
      P.push(a[0], a[1], a[2], b[0], b[1], b[2], c[0], c[1], c[2])
      N.push(nx, ny, nz, nx, ny, nz, nx, ny, nz)
    }
    const ringVerts = []
    for (let k = 0; k < rings.length; k++) {
      const rg = rings[k], arr = []
      for (let i = 0; i < sides; i++) {
        const a = (i + 0.5) * TAU / sides + (k % 2) * 0.035
        const ca = Math.cos(a), sa = Math.sin(a)
        const sq = 0.5 / Math.max(Math.abs(ca), Math.abs(sa))
        const wob = 1 + jitter * (0.58 * Math.sin(i * 2.17 + rg.y * 7.1 + seed * 1.31) + 0.34 * Math.sin(i * 4.13 - rg.y * 9.7 + seed * 0.73))
        const rad = (rg.rad === undefined ? 1 : rg.rad) * sq * wob
        arr.push([(rg.dx || 0) + ca * rad, rg.y, (rg.dz || 0) + sa * rad])
      }
      ringVerts.push(arr)
    }
    for (let k = 0; k < rings.length - 1; k++) {
      const inside = [(rings[k].dx + rings[k + 1].dx) * 0.5, (rings[k].y + rings[k + 1].y) * 0.5, (rings[k].dz + rings[k + 1].dz) * 0.5]
      for (let i = 0; i < sides; i++) {
        const j = (i + 1) % sides
        const a = ringVerts[k][i], b = ringVerts[k][j], c = ringVerts[k + 1][j], d = ringVerts[k + 1][i]
        addTri(a, b, c, inside)
        addTri(a, c, d, inside)
      }
    }
    for (const cap of [0, rings.length - 1]) {
      const rg = rings[cap], verts = ringVerts[cap]
      const center = [rg.dx || 0, rg.y, rg.dz || 0]
      const inside = [rg.dx || 0, rg.y + (cap === 0 ? 1 : -1), rg.dz || 0]
      for (let i = 0; i < sides; i++) addTri(center, verts[i], verts[(i + 1) % sides], inside)
    }
    const geo = new TT.BufferGeometry()
    geo.setAttribute('position', new TT.Float32BufferAttribute(P, 3))
    geo.setAttribute('normal', new TT.Float32BufferAttribute(N, 3))
    geo.computeBoundingBox(); geo.computeBoundingSphere()
    return geo
  }

  // 层状板岩：八边形截面、五道收放环（上下倒角 + 中部岩层凹缝）
  const slabGeo = buildPrismGeometry(8, [
    { y: -0.50, rad: 0.78, dx: 0.000, dz: 0.000 },
    { y: -0.29, rad: 1.00, dx: 0.014, dz: -0.008 },
    { y: -0.04, rad: 0.925, dx: -0.012, dz: 0.014 },
    { y: 0.23, rad: 1.00, dx: 0.010, dz: -0.010 },
    { y: 0.50, rad: 0.83, dx: 0.020, dz: 0.012 }
  ], 0.085, 1.7)
  // 节理石柱：六边形截面、明显柱身节理
  const pillarGeo = buildPrismGeometry(6, [
    { y: -0.50, rad: 0.84, dx: 0.000, dz: 0.000 },
    { y: -0.27, rad: 1.00, dx: 0.018, dz: -0.012 },
    { y: -0.02, rad: 0.90, dx: -0.016, dz: 0.016 },
    { y: 0.24, rad: 1.00, dx: 0.012, dz: -0.012 },
    { y: 0.50, rad: 0.85, dx: 0.022, dz: 0.010 }
  ], 0.115, 3.1)
  // 大型主崖/方山：十边形截面、五道宽环（强层间内收岩缝），100 tri
  const heroGeo = buildPrismGeometry(10, [
    { y: -0.50, rad: 0.86, dx: 0.000, dz: 0.000 },
    { y: -0.27, rad: 1.00, dx: 0.016, dz: -0.010 },
    { y: -0.02, rad: 0.86, dx: -0.014, dz: 0.014 },
    { y: 0.26, rad: 0.98, dx: 0.012, dz: -0.010 },
    { y: 0.50, rad: 0.79, dx: 0.020, dz: 0.012 }
  ], 0.058, 5.3)

  // 非索引三角面 → 同位置合并求平均法线（圆润风化面 / 雪穹平滑面）
  function smoothGeoFromPositions(P) {
    const pos = new Float32Array(P), count = pos.length / 3
    const keys = new Array(count), acc = new Map()
    for (let i = 0; i < count; i++) {
      const key = Math.round(pos[i * 3] * 1e4) + ',' + Math.round(pos[i * 3 + 1] * 1e4) + ',' + Math.round(pos[i * 3 + 2] * 1e4)
      keys[i] = key
      if (!acc.has(key)) acc.set(key, [0, 0, 0])
    }
    for (let f = 0; f + 2 < count; f += 3) {
      const a = f * 3, b = (f + 1) * 3, c = (f + 2) * 3
      const ux = pos[b] - pos[a], uy = pos[b + 1] - pos[a + 1], uz = pos[b + 2] - pos[a + 2]
      const vx = pos[c] - pos[a], vy = pos[c + 1] - pos[a + 1], vz = pos[c + 2] - pos[a + 2]
      const nx = uy * vz - uz * vy, ny = uz * vx - ux * vz, nz = ux * vy - uy * vx
      for (let k = 0; k < 3; k++) {
        const s = acc.get(keys[f + k]); s[0] += nx; s[1] += ny; s[2] += nz
      }
    }
    const nrm = new Float32Array(count * 3)
    for (let i = 0; i < count; i++) {
      const s = acc.get(keys[i]), l = Math.hypot(s[0], s[1], s[2]) || 1
      nrm[i * 3] = s[0] / l; nrm[i * 3 + 1] = s[1] / l; nrm[i * 3 + 2] = s[2] / l
    }
    const geo = new TT.BufferGeometry()
    geo.setAttribute('position', new TT.Float32BufferAttribute(pos, 3))
    geo.setAttribute('normal', new TT.Float32BufferAttribute(nrm, 3))
    geo.type = 'BufferGeometry' // 避免被全局 gravelRange(scene) 误当小碎石做相机剔除并改写 count
    geo.computeBoundingBox(); geo.computeBoundingSphere()
    return geo
  }

  function smoothIcoGeometry(detail, deform) {
    let geo = new TT.IcosahedronGeometry(1, detail)
    if (geo.index && typeof geo.toNonIndexed === 'function') geo = geo.toNonIndexed()
    const pos = geo.attributes.position, P = new Array(pos.count * 3)
    for (let i = 0; i < pos.count; i++) {
      const o = deform(pos.getX(i), pos.getY(i), pos.getZ(i))
      P[i * 3] = o[0]; P[i * 3 + 1] = o[1]; P[i * 3 + 2] = o[2]
    }
    const g = smoothGeoFromPositions(P), bb = g.boundingBox
    return { geo: g, minY: bb.min.y, maxY: bb.max.y }
  }

  // 0: 矮圆风化卵石（detail 1, 80 tri）；1: 主景圆润巨石（detail 2, 180 tri）；2: 拉长棱裂巨块（detail 1, 80 tri）
  const icoInfos = [
    smoothIcoGeometry(1, (x, y, z) => {
      const f = 1 + 0.15 * Math.sin(3.9 * x + 4.7 * y + 0.6) * Math.cos(3.6 * z - 2.2 * x + 0.3) + 0.072 * Math.sin(6.9 * y + 3.3 * z)
      return [x * f * 0.98 + 0.04 * y, y * f * 0.82, z * f * 0.96 - 0.03 * x]
    }),
    smoothIcoGeometry(2, (x, y, z) => {
      const f = 1 + 0.115 * Math.sin(3.3 * x + 4.1 * y + 1.2) * Math.cos(3.7 * z - 2.0 * x + 0.5)
        + 0.06 * Math.sin(6.8 * z + 2.6 * y + 1.7) + 0.032 * Math.sin(11.0 * x - 8.0 * z)
      return [x * f * 0.95, y * f * 0.86, z * f * 0.93]
    }),
    smoothIcoGeometry(1, (x, y, z) => {
      const f = 1 + 0.17 * Math.sin(4.8 * x - 3.6 * y + 0.2) * Math.cos(4.3 * z + 2.1 * x + 1.1) + 0.06 * Math.sin(7.8 * z + 5.1 * y + 2.2)
      return [x * f * 0.85 + 0.04 * z, y * f * 0.92, z * f * 1.05]
    })
  ]

  // 雪帽：贴合岩顶的厚雪穹（不规则裙边 + 穹顶，9 边 × 4 环，72 tri，平滑法线）
  const snowGeo = (() => {
    const sides = 9, rings = [
      { y: -0.30, r: 0.80, j: 0.02 },
      { y: 0.00, r: 1.00, j: 0.035 },
      { y: 0.27, r: 0.82, j: 0.045 },
      { y: 0.52, r: 0.50, j: 0.04 }
    ]
    const P = [], apex = [0.05, 0.74, -0.04], base = [0.0, -0.33, 0.0]
    function vert(k, i) {
      const a = i / sides * TAU, rg = rings[k]
      const lobe = 1 + 0.11 * Math.sin(2 * a + 0.8) + 0.07 * Math.sin(3 * a + 2.1 + k * 0.5) + 0.045 * Math.sin(5 * a - 0.6)
      const rad = rg.r * lobe * (1 + 0.045 * Math.sin(i * 2.3 + k * 1.7))
      const y = rg.y + rg.j * (Math.sin(i * 1.9 + k * 2.3) + 0.55 * Math.sin(2 * a + 0.4 + k * 0.7)) + (k === 1 ? 0.035 * Math.sin(3 * a + 1.1) : 0)
      return [Math.cos(a) * rad, y, Math.sin(a) * rad]
    }
    function tri(a, b, c, inside) {
      const ux = b[0] - a[0], uy = b[1] - a[1], uz = b[2] - a[2]
      const vx = c[0] - a[0], vy = c[1] - a[1], vz = c[2] - a[2]
      let nx = uy * vz - uz * vy, ny = uz * vx - ux * vz, nz = ux * vy - uy * vx
      const mx = (a[0] + b[0] + c[0]) / 3 - inside[0], my = (a[1] + b[1] + c[1]) / 3 - inside[1], mz = (a[2] + b[2] + c[2]) / 3 - inside[2]
      if (nx * mx + ny * my + nz * mz < 0) { const t = b; b = c; c = t }
      P.push(a[0], a[1], a[2], b[0], b[1], b[2], c[0], c[1], c[2])
    }
    const inside = [0, 0.16, 0]
    for (let k = 0; k < rings.length - 1; k++) {
      for (let i = 0; i < sides; i++) {
        const j = (i + 1) % sides
        const a = vert(k, i), b = vert(k, j), c = vert(k + 1, j), d = vert(k + 1, i)
        tri(a, b, c, inside); tri(a, c, d, inside)
      }
    }
    for (let i = 0; i < sides; i++) {
      const j = (i + 1) % sides
      tri(vert(rings.length - 1, i), vert(rings.length - 1, j), apex, inside)
      tri(vert(0, j), vert(0, i), base, inside)
    }
    return smoothGeoFromPositions(P)
  })()

  // 碎石：IcosahedronGeometry(1,0) 轻微削角扰动，20 tri，非索引平直面
  const pebbleGeo = (() => {
    let g = new TT.IcosahedronGeometry(1, 0)
    if (g.index && typeof g.toNonIndexed === 'function') g = g.toNonIndexed()
    const pos = g.attributes.position
    for (let i = 0; i < pos.count; i++) {
      const x = pos.getX(i), y = pos.getY(i), z = pos.getZ(i)
      const f = 1 + 0.16 * Math.sin(4.1 * x + 3.2 * y + 0.7) * Math.cos(3.3 * z - 2.7 * x + 0.4) + 0.06 * Math.sin(7.3 * z + 5.2 * y)
      pos.setXYZ(i, x * f * 1.03, y * f * 0.96, z * f * 0.98)
    }
    pos.needsUpdate = true
    g.computeVertexNormals(); g.computeBoundingBox(); g.computeBoundingSphere()
    g.type = 'BufferGeometry' // 同上：不让全局 gravelRange 接管
    return g
  })()

  // ---------- 父组逆矩阵与 InstancedMesh 汇总器 ----------
  let parentInv = null
  try {
    if (parent && typeof parent.updateWorldMatrix === 'function') {
      parent.updateWorldMatrix(true, false)
      const e = parent.matrixWorld.elements
      const ident = Math.abs(e[0] - 1) < 1e-6 && Math.abs(e[5] - 1) < 1e-6 && Math.abs(e[10] - 1) < 1e-6 &&
        Math.abs(e[12]) < 1e-6 && Math.abs(e[13]) < 1e-6 && Math.abs(e[14]) < 1e-6
      if (!ident) parentInv = new TT.Matrix4().copy(parent.matrixWorld).invert()
    }
  } catch (err) { parentInv = null }

  const tmpM = new TT.Matrix4(), tmpC = new TT.Color()
  function makeInstanced(name, geo, mat, items, castShadow, receiveShadow) {
    if (!items || !items.length) return null
    const mesh = new TT.InstancedMesh(geo, mat, items.length)
    for (let i = 0; i < items.length; i++) {
      const it = items[i], m = it.m || it
      mesh.setMatrixAt(i, parentInv ? tmpM.multiplyMatrices(parentInv, m) : m)
      if (it.c && typeof mesh.setColorAt === 'function') {
        tmpC.setRGB(it.c[0], it.c[1], it.c[2])
        mesh.setColorAt(i, tmpC)
      }
    }
    mesh.instanceMatrix.needsUpdate = true
    if (TT.StaticDrawUsage !== undefined && mesh.instanceMatrix.setUsage) mesh.instanceMatrix.setUsage(TT.StaticDrawUsage)
    if (mesh.instanceColor) {
      mesh.instanceColor.needsUpdate = true
      if (TT.StaticDrawUsage !== undefined && mesh.instanceColor.setUsage) mesh.instanceColor.setUsage(TT.StaticDrawUsage)
    }
    mesh.castShadow = !!castShadow
    mesh.receiveShadow = !!receiveShadow
    mesh.frustumCulled = false
    mesh.name = name
    parent.add(mesh)
    stats.meshes++
    return mesh
  }

  // 雪帽候选池（巨石顶雪帽 + 小崖板顶雪被）；主崖厚雪盖单独放 heroSnowCands 并优先入选
  const snowCands = []

  // ============================================================================
  // 1) 层状崖壁 / 方山：6m 网格初筛 + chaogeSlope 复核；3–5 层阶梯大板 / 高柱
  // ============================================================================
  const slabCold = [], slabWarm = [], pillarCold = [], pillarWarm = []
  const cliffSites = []

  const cliffStep = clampN(num(opts.cliffStep, 6), 5, 10)
  const slopeMin = num(opts.cliffSlope, 0.62)
  const maxClusters = Math.max(0, Math.min(900, Math.floor(num(opts.maxCliffClusters, 640))))
  const CLIFF_PYR_CLEAR = 88
  const CLIFF_SINK = 0.18
  const CLIFF_ROUTE_BASE = 8.2
  const CLIFF_LAND_BASE = 8.2

  // 簇心硬净空：高度 >6、离开金字塔/双湖、地标中心 r+8、路线 >8.2m
  function cliffSpotBase(x, z) {
    if (!isFin(x) || !isFin(z)) return false
    if (x < -750 || x > 750 || z < -374 || z > 374) return false
    const h = gy(x, z)
    if (!isFin(h) || h <= 6) return false
    if (Math.hypot(x - PYR.x, z - PYR.z) < 88.2) return false
    for (const lk of LAKES) if (lakeQ(lk, x, z) <= 1.08) return false
    if (nearRegion(x, z, CLIFF_LAND_BASE)) return false
    if (routeD(x, z) <= CLIFF_ROUTE_BASE) return false
    return true
  }

  const cliffCands = []
  for (let gx = -740; gx <= 740.001; gx += cliffStep) {
    for (let gz = -370; gz <= 370.001; gz += cliffStep) {
      const x = Math.round(gx * 100) / 100, z = Math.round(gz * 100) / 100
      const e = 1.8
      const hx1 = gy(x + e, z), hx0 = gy(x - e, z), hz1 = gy(x, z + e), hz0 = gy(x, z - e)
      if (!isFin(hx1) || !isFin(hx0) || !isFin(hz1) || !isFin(hz0)) continue
      const dx = (hx1 - hx0) / (2 * e), dz = (hz1 - hz0) / (2 * e)
      const qs = Math.hypot(dx, dz)
      if (!(qs > slopeMin)) continue
      if (!cliffSpotBase(x, z)) continue
      const mesa = fMesa ? c01(+fMesa(x, z) || 0) : 0
      const rock = fRock ? c01(+fRock(x, z) || 0) : 0
      // 陡坡 >.75 明显加权，cgMesa（若全局存在）与 cgRockiness 再叠加
      const prio = rand() * 0.42 + (qs > 0.75 ? 1.0 : 0) + c01((qs - slopeMin) / 0.55) * 0.65 + mesa * 0.85 + rock * 0.26
      cliffCands.push({ x, z, slope: qs, ux: dx / qs, uz: dz / qs, prio, used: false })
    }
  }
  cliffCands.sort((a, b) => (b.prio - a.prio) || (a.x - b.x) || (a.z - b.z))
  const deferred = [], cellUse = new Map()
  const CELL = 44

  // 复用对象，降低 3000+ 层块落位时的 GC 压力
  const cliffObj = new TT.Object3D(); cliffObj.rotation.order = 'YXZ'
  const cV1 = new TT.Vector3(), cV2 = new TT.Vector3(), cV3 = new TT.Vector3()

  function placeCliffCluster(c) {
    let cx = c.x + range(-1.7, 1.7), cz = c.z + range(-1.7, 1.7)
    if (!cliffSpotBase(cx, cz)) { cx = c.x; cz = c.z }
    const h0 = gy(cx, cz)
    if (!isFin(h0)) return false
    const snapSC = slabCold.length, snapSW = slabWarm.length, snapPC = pillarCold.length, snapPW = pillarWarm.length, snapSnow = snowCands.length

    // 局部地形梯度：+Z_local 指向上坡，X_local 沿等高线
    const eg = 1.5
    let gx = (gy(cx + eg, cz) - gy(cx - eg, cz)) / (2 * eg)
    let gz = (gy(cx, cz + eg) - gy(cx, cz - eg)) / (2 * eg)
    if (!isFin(gx) || !isFin(gz)) { gx = c.ux; gz = c.uz }
    let sl = Math.hypot(gx, gz)
    if (!(sl > 0.08)) { gx = c.ux; gz = c.uz; sl = c.slope }
    const ux = gx / sl, uz = gz / sl
    const s = clampN(sl, 0.58, 1.9)
    const coldC = coldAt(cx, cz, h0)
    const baseYaw = Math.atan2(ux, uz)
    const latX = uz, latZ = -ux
    const ang = Math.atan(s)

    // 每簇 3–5 层；先定尺寸与层型，再按 0.28–0.55H 的竖向错台求水平步距
    const nLayers = 3 + (rand() < 0.62 ? 1 : 0) + (rand() < 0.22 ? 1 : 0)
    const liftFrac = range(0.66, 0.80)
    const baseL = range(6.4, 11.8), baseD = range(4.2, 6.5), baseH = range(1.65, 2.35)
    const plans = []
    for (let i = 0; i < nLayers; i++) {
      const topness = i / (nLayers - 1)
      const isPillar = (i > 0 && rand() < (0.19 + 0.08 * (s > 0.95 ? 1 : 0) + 0.05 * topness)) || (i === 0 && rand() < 0.025)
      let L, H, D, blend, minD
      if (isPillar) {
        L = clampN(range(2.2, 3.9) * (1 - 0.055 * i), 1.8, 4.2)
        D = clampN(range(2.1, 3.7) * (1 - 0.045 * i), 1.75, 3.9)
        H = clampN(range(2.25, 3.9) * Math.pow(0.965, i), 2.0, 4.0)
        blend = clampN(0.86 + 0.10 * clampN((s - 0.7) / 0.6, 0, 1) + range(-0.03, 0.03), 0.80, 0.98)
        minD = 1.75
      } else {
        L = clampN(baseL * (1 - 0.075 * i) * range(0.94, 1.06), 4.4, 12.2)
        D = clampN(baseD * (1 - 0.060 * i) * range(0.95, 1.05), 3.4, 6.8)
        H = clampN(baseH * Math.pow(0.962, i) * range(0.94, 1.06), 1.35, 2.45)
        if (i === 0) H = clampN(H, 1.52, 2.4)
        blend = clampN(0.80 + 0.13 * clampN((s - 0.68) / 0.65, 0, 1) + range(-0.035, 0.035), 0.74, 0.97)
        minD = i === 0 ? 3.2 : 3.3
      }
      plans.push({ isPillar, L, H, D, blend, minD, lift: H * clampN(liftFrac + range(-0.02, 0.03), 0.62, 0.82) })
    }
    let runTotal = 0
    const steps = [0]
    for (let i = 1; i < nLayers; i++) {
      // 水平步距使地形抬升 ≈ 0.30–0.55 倍上层厚度 → 上下错台
      const st = clampN(range(0.30, 0.55) * plans[i].H / Math.max(s, 0.58), 0.5, 2.3)
      steps.push(st); runTotal += st
    }

    let upOff = -runTotal * 0.5
    let placedHere = 0
    let prevM = null, prevInv = null
    for (let i = 0; i < nLayers; i++) {
      const pl = plans[i], topness = i / (nLayers - 1)
      if (i > 0) upOff += steps[i] + range(-0.10, 0.10)
      const L = pl.L, H = pl.H, baseDcur = pl.D, lift = pl.lift, isPillar = pl.isPillar, minD = pl.minD
      const pitch = clampN(ang * pl.blend + range(-0.028, 0.028), 0.12, 0.92)
      const yaw = baseYaw + range(-0.12, 0.12)
      const roll = range(-0.045, 0.045)
      const lat = isPillar ? range(-0.5, 0.5) + (i % 2 ? 0.25 : -0.25) : range(-0.55, 0.55) + (i % 2 ? 1 : -1) * range(0.12, 0.55)
      const px = cx + latX * lat + ux * upOff
      const pz = cz + latZ * lat + uz * upOff
      if (px < -750 || px > 750 || pz < -373 || pz > 373) continue
      const g0 = gy(px, pz)
      if (!isFin(g0) || g0 < 4.8) continue
      const halfDiag = Math.hypot(L, baseDcur) * 0.5
      if (Math.hypot(px - PYR.x, pz - PYR.z) < CLIFF_PYR_CLEAR + halfDiag) continue
      let nearLand = false
      for (const rg of REGIONS) if (Math.hypot(px - rg.x, pz - rg.z) < rg.r + 4.5) { nearLand = true; break }
      if (nearLand) continue
      // 足迹外接半径 + 1.9m 离开路线中心线（绝不压路线）
      if (routeD(px, pz) < halfDiag + 1.9) continue
      let nearHot = false, nearSoak = false
      if (WATER && WATER.hot) { const q = lakeQ(WATER.hot, px, pz); if (q < 1.058) continue; nearHot = q < 1.34 }
      if (WATER && WATER.soak) { const q = lakeQ(WATER.soak, px, pz); if (q < 1.058) continue; nearSoak = q < 1.34 }

      let bestM = null, bestExp = -1e9, bestD = baseDcur
      let Dfit = baseDcur
      const targetExp = Math.min(lift - 0.02 * H, 0.74 * H)
      for (let attempt = 0; attempt < 3; attempt++) {
        cliffObj.position.set(px, g0 + lift - H * 0.5, pz)
        cliffObj.rotation.set(-pitch, yaw, roll)
        cliffObj.scale.set(L, H, Dfit)
        cliffObj.updateMatrix()
        let gap = -1e9, bad = false
        cornerLoop: for (const ccx of [-0.5, 0.5]) {
          for (const ccz of [-0.5, 0.5]) {
            // 归一化几何顶点（缩放已在 cliffObj.matrix 内）→ 世界角点
            cV1.set(ccx, -0.5, ccz).applyMatrix4(cliffObj.matrix)
            if (cV1.x < -752 || cV1.x > 752 || cV1.z < -375 || cV1.z > 375) { bad = true; break cornerLoop }
            const hc = gy(cV1.x, cV1.z)
            if (!isFin(hc)) { bad = true; break cornerLoop }
            let support = hc
            // 上层由相邻下层板体承托（下层顶面 ±0.62 归一化包络内视为承托面）
            if (prevM && prevInv) {
              cV2.copy(cV1).applyMatrix4(prevInv)
              if (Math.abs(cV2.x) <= 0.62 && Math.abs(cV2.z) <= 0.62) {
                cV3.set(cV2.x, 0.5, cV2.z).applyMatrix4(prevM)
                if (cV3.y > support) support = cV3.y
              }
            }
            if (nearHot && lakeQ(WATER.hot, cV1.x, cV1.z) < 1.02) { bad = true; break cornerLoop }
            if (nearSoak && lakeQ(WATER.soak, cV1.x, cV1.z) < 1.02) { bad = true; break cornerLoop }
            const gcorner = cV1.y - (support - CLIFF_SINK)
            if (gcorner > gap) gap = gcorner
          }
        }
        if (bad) break
        if (gap > 0) { cliffObj.position.y -= gap; cliffObj.updateMatrix() }
        const exp = cliffObj.position.y + H * 0.5 - g0
        if (exp > bestExp) { bestExp = exp; bestD = Dfit; bestM = cliffObj.matrix.clone() }
        if (exp >= targetExp || Dfit <= minD + 0.03) break
        // 被地形/下层顶面顶得太多：缩短沿坡深度再试，保住 ≥0.55H 的露头
        Dfit = Math.max(minD, Dfit * 0.84)
      }
      if (!bestM || bestExp < 0.30 * H) continue

      const coldLayer = c01(coldC + range(-0.15, 0.15)) > 0.5
      const b = range(0.86, 1.08)
      const col = coldLayer ? [b * 0.94, b * 0.99, b * 1.06] : [b * 1.04, b * 0.97, b * 0.88]
      if (isPillar) (coldLayer ? pillarCold : pillarWarm).push({ m: bestM, c: col })
      else (coldLayer ? slabCold : slabWarm).push({ m: bestM, c: col })
      placedHere++
      prevM = bestM
      prevInv = new TT.Matrix4().copy(bestM).invert()

      // 冷区板顶零星厚雪被（雪穹，贴在台阶平面）
      if (!isPillar) {
        const cw = sstep(0.42, 0.78, coldC)
        if (cw > 0.05 && rand() < (0.055 + 0.11 * topness) * cw) {
          const capLx = L * range(0.20, 0.32), capLz = bestD * range(0.18, 0.30), capH = range(0.36, 0.58)
          const qY = new TT.Quaternion().setFromAxisAngle(Y_AXIS, yaw + range(-0.5, 0.5))
          const loc = new TT.Matrix4().compose(
            new TT.Vector3(range(-0.06, 0.06), 0.5 + 0.012 / H, range(-0.05, 0.05)),
            qY,
            new TT.Vector3(capLx / L, capH / H, capLz / bestD)
          )
          snowCands.push({
            m: new TT.Matrix4().multiplyMatrices(bestM, loc),
            score: 0.30 + 0.56 * coldC + 0.10 * topness + rand() * 0.10
          })
        }
      }
    }
    if (placedHere < 3) {
      slabCold.length = snapSC; slabWarm.length = snapSW
      pillarCold.length = snapPC; pillarWarm.length = snapPW
      snowCands.length = snapSnow
      return false
    }
    // 供碎石裙（talus）采样：中心、坡向、沿等高线半长、沿坡半深
    cliffSites.push([cx, cz, ux, uz, baseL * 0.48, baseD * 0.45 + runTotal * 0.25])
    return true
  }

  let cliffClusters = 0
  function tryAcceptCliff(c, enforceCell) {
    if (c.used) return false
    let key = 0
    if (enforceCell) {
      key = Math.floor((c.x + 756) / CELL) * 100 + Math.floor((c.z + 384) / CELL)
      if ((cellUse.get(key) || 0) >= 4) return false
    }
    if (fSlope) {
      const cs = +fSlope(c.x, c.z)
      if (!isFin(cs) || cs <= slopeMin) { c.used = true; return false }
    }
    c.used = true
    if (!placeCliffCluster(c)) return false
    if (enforceCell) cellUse.set(key, (cellUse.get(key) || 0) + 1)
    cliffClusters++
    return true
  }
  for (let i = 0; i < cliffCands.length && cliffClusters < maxClusters; i++) {
    const c = cliffCands[i]
    if (!tryAcceptCliff(c, true)) {
      if (!c.used) deferred.push(c)
    }
  }
  for (let i = 0; i < deferred.length && cliffClusters < maxClusters; i++) tryAcceptCliff(deferred[i], false)

  // ============================================================================
  // 1b) 大型主崖 / 方山露头（hero cliffs）：目标 90–150 处（默认 125），每处 3–7 层巨板
  //     底层约 L 14–26m × H 3.2–5.1m × D 6.5–11.5m，向上 ×0.88 收小；错台 1.2–2.6m，总高约 10–19m
  // ============================================================================
  const heroCold = [], heroWarm = [], heroSnowCands = []
  const heroPicked = []
  const fChaogeY = (typeof chaogeY === 'function') ? chaogeY : null
  const heroTarget = clampN(Math.floor(num(opts.heroClusters, 125)), 90, 150)
  let heroClusters = 0
  const heroObj = new TT.Object3D(); heroObj.rotation.order = 'YXZ'
  const hV1 = new TT.Vector3()
  const HERO_ROUTE_PROBES = [[0.5, 0], [-0.5, 0], [0, 0.5], [0, -0.5], [0.5, 0.5], [-0.5, 0.5], [0.5, -0.5], [-0.5, -0.5]]

  // 主崖簇心净空：路线 >15m（给逐层外接半径+上移留余量；逐层再按实际占地精验）、地标 r+2.5（只验中心）、金字塔底 84m、双湖 q>1.06
  function heroClearOk(x, z) {
    if (!isFin(x) || !isFin(z)) return false
    if (x < -740 || x > 740 || z < -360 || z > 360) return false
    const h = gy(x, z)
    if (!isFin(h) || h <= 6) return false
    if (Math.hypot(x - PYR.x, z - PYR.z) < 84) return false
    if (nearRegion(x, z, 2.5)) return false
    for (const lk of LAKES) if (lakeQ(lk, x, z) <= 1.06) return false
    if (routeD(x, z) <= 15) return false
    return true
  }

  // 选点（放宽版）：坡 0.38–1.25；mesa 仅作优先级/低门槛；qual = mesa>.30 || curv>.70&s>.50 || h>48&s>.55 || s>.75
  // relaxed=true 时用于第二轮补足（去 mesa 硬门槛、放宽曲率/坡度）
  function heroInfo(x, z, mesaMin, relaxed) {
    if (!heroClearOk(x, z)) return null
    const e = 1.8
    const hx1 = gy(x + e, z), hx0 = gy(x - e, z), hz1 = gy(x, z + e), hz0 = gy(x, z - e)
    if (!isFin(hx1) || !isFin(hx0) || !isFin(hz1) || !isFin(hz0)) return null
    const gx = (hx1 - hx0) / (2 * e), gz = (hz1 - hz0) / (2 * e)
    const s = Math.hypot(gx, gz)
    if (!(s >= 0.38 && s <= 1.25)) return null
    if (fSlope && !relaxed) {
      const cs = +fSlope(x, z)
      if (!isFin(cs) || cs <= 0.38) return null
    }
    const h = gy(x, z)
    if (!isFin(h) || h <= 6) return null
    let mesa = 0
    if (fMesa) {
      mesa = c01(+fMesa(x, z) || 0)
      const mm = relaxed ? 0 : (mesaMin === undefined ? 0.12 : mesaMin)
      if (mesa < mm) return null
    }
    const e2 = 4.0
    const hL = gy(x - e2, z), hR = gy(x + e2, z), hD = gy(x, z - e2), hU = gy(x, z + e2)
    let curv = 0
    if (isFin(hL) && isFin(hR) && isFin(hD) && isFin(hU)) curv = Math.abs(hL + hR - 2 * h) + Math.abs(hD + hU - 2 * h)
    const qual = relaxed
      ? ((fMesa && mesa > 0.08) || (curv > 0.45 && s > 0.42) || (h > 42 && s > 0.45) || s > 0.62 || curv > 0.85)
      : ((fMesa && mesa > 0.30) || (curv > 0.70 && s > 0.50) || (h > 48 && s > 0.55) || s > 0.75)
    if (!qual) return null
    // 优先级：cgMesa 高值为主；坡度在 0.55–0.90 最利于巨板贴合，过陡只保留很低的入选项权重
    const slopeBias = s <= 0.90 ? clampN(s, 0.38, 0.90) * 0.30 : Math.max(0, 0.90 - 0.85 * (s - 0.90))
    return {
      x, z, s, ux: gx / s, uz: gz / s, mesa, curv, h,
      score: mesa * 1.0 + slopeBias + clampN(curv, 0, 3) * 0.18 + rand() * 0.30
    }
  }

  // 求上一主崖层顶面（局部 y=0.5 平面）在竖直柱 (wx,wz) 上的世界高度
  function heroTopPlaneY(M, wx, wz) {
    const e = M.elements
    const ax = e[0], ay = e[1], az = e[2], bx = e[8], by = e[9], bz = e[10]
    const det = ax * bz - az * bx
    const oy = e[13] + 0.5 * e[5]
    if (Math.abs(det) < 1e-6) return oy
    const ox = e[12] + 0.5 * e[4], oz = e[14] + 0.5 * e[6]
    const dx = wx - ox, dz = wz - oz
    const u = (dx * bz - dz * bx) / det
    const v = (ax * dz - az * dx) / det
    return oy + u * ay + v * by
  }
  // 冷区主崖顶面大雪盖（雪穹贴在巨板顶面，长约 2–6m）
  function addHeroSnow(top, coldC, outIndex) {
    const capLx = Math.min(range(1.05, 2.55), top.L * 0.25)
    const capLz = Math.min(range(0.85, 1.95), top.D * 0.26)
    const capH = range(0.42, 0.74)
    const maxOx = Math.max(0, 0.36 - capLx / top.L)
    const maxOz = Math.max(0, 0.34 - capLz / top.D)
    const ox = range(-maxOx, maxOx), oz = range(-maxOz, maxOz)
    const qY = new TT.Quaternion().setFromAxisAngle(Y_AXIS, range(-0.65, 0.65))
    const loc = new TT.Matrix4().compose(
      new TT.Vector3(ox, 0.5 + 0.012 / top.H, oz),
      qY,
      new TT.Vector3(capLx / top.L, capH / top.H, capLz / top.D)
    )
    heroSnowCands.push({
      m: new TT.Matrix4().multiplyMatrices(top.m, loc),
      score: 0.66 + 0.30 * coldC - 0.04 * outIndex + rand() * 0.08
    })
  }

  function placeHeroCluster(info) {
    let cx = info.x + range(-1.6, 1.6), cz = info.z + range(-1.6, 1.6)
    if (!heroClearOk(cx, cz)) { cx = info.x; cz = info.z }
    const h0 = gy(cx, cz)
    if (!isFin(h0)) return false
    const eg = 1.8
    let gx = (gy(cx + eg, cz) - gy(cx - eg, cz)) / (2 * eg)
    let gz = (gy(cx, cz + eg) - gy(cx, cz - eg)) / (2 * eg)
    if (!isFin(gx) || !isFin(gz)) { gx = info.ux * info.s; gz = info.uz * info.s }
    let sl = Math.hypot(gx, gz)
    if (!(sl >= 0.38 && sl <= 1.25)) { sl = info.s; gx = info.ux * sl; gz = info.uz * sl }
    const s = clampN(sl, 0.38, 1.25), ang = Math.atan(s)
    if (s > 1.10) return false // 超过 1.10 的坡在 H≤5.2/D≥4.2 下无法同时满足防悬空与 ≥0.55H 露出
    const ux = gx / sl, uz = gz / sl
    const baseYaw = Math.atan2(ux, uz), latX = uz, latZ = -ux
    const coldC = coldAt(cx, cz, h0)
    const snapHC = heroCold.length, snapHW = heroWarm.length

    // 露头按局部断裂程度保留 3–5 层
    let nLayers = 3
    if (rand() < 0.56) nLayers++
    if (nLayers === 4 && rand() < 0.24) nLayers++
    // 陡坡自动选更厚(H↑)更窄(D↓)的底层巨板，使底层首块也能露出 ≥0.55H
    const steep = clampN((s - 0.70) / 0.35, 0, 1)
    const baseL = range(14.5, 25.5), baseD = range(6.5, 10.8 - 1.8 * steep), baseH = range(3.5 + 0.8 * steep, 4.9 + 0.2 * steep)
    const expFrac = range(0.60, 0.72)
    const plans = []
    for (let i = 0; i < nLayers; i++) {
      let L = clampN(baseL * Math.pow(0.82, i) * range(0.8, 1.13), 5.5, 27.0)
      let D = clampN(baseD * Math.pow(0.88, i) * range(0.95, 1.05), 3.6, 11.6)
      let H = clampN(baseH * Math.pow(0.94, i) * range(0.79, 1.21), 2.6, 5.2)
      if (i === 0) { L = clampN(L, 14.0, 26.2); D = clampN(D, 6.5, 11.5); H = clampN(H, 3.4, 5.15) }
      plans.push({ L, D, H })
    }
    // 错台：本层顶面高出下层顶面所在坡面约 1.2–2.6m；叠加下层顶面向上坡抬升后总高约 10–19m
    const targetTotal = range(6.7, 11.8)
    const firstExp = plans[0].H * expFrac
    const riseFactor = 1.36 // 小步上移(0.25)叠加平行顶面沿坡抬升后的实际竖向爬升系数
    const avgStep = clampN((targetTotal - firstExp) / (Math.max(1, nLayers - 1) * riseFactor), 1.2, 2.6)
    const stepsH = [0], stepsUp = [0]
    let totalUp = 0
    for (let i = 1; i < nLayers; i++) {
      const sh = clampN(avgStep + range(-0.62, 0.38), 1.2, 2.6)
      stepsH.push(sh)
      const su = sh / Math.max(s, 0.6) * 0.25
      stepsUp.push(su)
      totalUp += su
    }
    let upOff = -totalUp * 0.5
    let placed = 0, prevM = null, prevTop = -1e9, topLayer = null
    let prevPitch = 0.6, prevYaw = 0, prevRoll = 0, prevCp = 1

    layerLoop: for (let i = 0; i < nLayers; i++) {
      const pl = plans[i], topness = i / (nLayers - 1)
      if (i > 0) upOff += stepsUp[i] + range(-0.10, 0.10)
      const lat = range(-0.85, 0.85) + (i % 2 ? 0.25 : -0.25)
      const px = cx + latX * lat + ux * upOff, pz = cz + latZ * lat + uz * upOff
      if (px < -742 || px > 742 || pz < -366 || pz > 366) continue layerLoop
      const g0 = gy(px, pz)
      if (!isFin(g0) || g0 < 4.2) continue layerLoop
      const halfDiag = Math.hypot(pl.L, pl.D) * 0.5
      // 金字塔：84 + 0.6*halfDiag；路线：max(4.0, 0.78*halfDiag + 1.6)（单层不合格只跳过该层）
      if (Math.hypot(px - PYR.x, pz - PYR.z) < 84 + halfDiag * 0.6) continue layerLoop
      if (routeD(px, pz) < Math.max(4.0, halfDiag * 0.78 + 1.6)) continue layerLoop
      let nearHot = false, nearSoak = false
      if (WATER && WATER.hot) { const q = lakeQ(WATER.hot, px, pz); if (q < 1.055) continue layerLoop; nearHot = q < 1.34 }
      if (WATER && WATER.soak) { const q = lakeQ(WATER.soak, px, pz); if (q < 1.055) continue layerLoop; nearSoak = q < 1.34 }

      // 陡倾贴合：首块每次拟合按 atan(D/2H) 取露头最优倾角（≤0.90 rad，竖向立面 ≥0.62H）；
      // 之后各层沿用已验证下层朝向，使上层底面与下层顶面平行，落在下层顶面上稳定叠台
      const layerYaw = prevM ? prevYaw : baseYaw + range(-0.10, 0.10)
      const layerRoll = prevM ? prevRoll : range(-0.04, 0.04)
      const cr = Math.cos(layerRoll)
      // 首层优先做到 0.57H 顶心露出；若地形凸凹把四角压低，则允许以 0.26H 顶心 + ≥0.62H 竖向立面成层（四角仍全部入土/入下层）
      const expTarget = pl.H * clampN(expFrac + range(-0.02, 0.02), 0.58, 0.75)
      const gateHigh = (prevM ? 0.56 : 0.57) * pl.H
      const gateLow = (prevM ? 0.40 : 0.26) * pl.H
      const minD = i === 0 ? 4.2 : Math.max(3.8, pl.D * 0.62)
      let Dfit = pl.D, bestM = null, bestD = Dfit, bestTop = -1e9, bestExp = -1e9, bestPitch = 0.6, bestCp = 1
      // 下层顶面在“本层中心竖柱 (px,pz)”处的高度（倾斜顶面沿上坡已抬高，错台从该处起算）
      let prevTopHere = prevTop
      if (prevM) prevTopHere = Math.max(prevTop, heroTopPlaneY(prevM, px, pz))

      for (let attempt = 0; attempt < 7; attempt++) {
        const pitch = prevM ? prevPitch : clampN(Math.atan2(Dfit, 2 * pl.H) * 0.98, 0.42, 0.90)
        const cp = prevM ? prevCp : Math.cos(pitch) * cr
        // 首层：局部露出目标；上层：顶面 = 下层顶面（本处高度）+ 错台，且不低于本层局部露出门槛
        const wantTop = prevM ? Math.max(prevTopHere + stepsH[i], g0 + gateHigh) : (g0 + expTarget)
        heroObj.position.set(px, wantTop - pl.H * 0.5 * cp, pz)
        heroObj.rotation.set(-pitch, layerYaw, layerRoll)
        heroObj.scale.set(pl.L, pl.H, Dfit)
        heroObj.updateMatrix()
        let gap = -1e9, bad = false
        heroCorners: for (const ccx of [-0.5, 0.5]) {
          for (const ccz of [-0.5, 0.5]) {
            hV1.set(ccx, -0.5, ccz).applyMatrix4(heroObj.matrix)
            if (hV1.x < -753 || hV1.x > 753 || hV1.z < -375 || hV1.z > 375) { bad = true; break heroCorners }
            const hc = gy(hV1.x, hV1.z)
            if (!isFin(hc)) { bad = true; break heroCorners }
            let support = hc
            if (prevM) {
              // 上层直接由下层巨板顶面（平行平面）承托，允许略探出下层顶沿；不再因下方地形凹陷被压低
              const py = heroTopPlaneY(prevM, hV1.x, hV1.z)
              if (py > support) support = py
            }
            if (nearHot && lakeQ(WATER.hot, hV1.x, hV1.z) < 1.02) { bad = true; break heroCorners }
            if (nearSoak && lakeQ(WATER.soak, hV1.x, hV1.z) < 1.02) { bad = true; break heroCorners }
            const gc = hV1.y - (support - CLIFF_SINK)
            if (gc > gap) gap = gc
          }
        }
        if (bad) break
        if (gap > 0) { heroObj.position.y -= gap; heroObj.updateMatrix() }
        // 真实世界顶面高度 = 中心 y + 0.5H*cos(pitch)*cos(roll)
        const actualTop = heroObj.position.y + pl.H * 0.5 * cp
        const expLocal = actualTop - g0
        const stepAct = prevM ? actualTop - prevTop : 1e9
        if (expLocal > bestExp) { bestExp = expLocal; bestTop = actualTop; bestD = Dfit; bestM = heroObj.matrix.clone(); bestPitch = pitch; bestCp = cp }
        if (expLocal >= gateHigh && (!prevM || stepAct >= 0.75)) break
        if (Dfit <= minD + 0.03) break
        Dfit = Math.max(minD, Dfit * 0.82)
      }
      if (!bestM || bestExp < gateLow) continue layerLoop
      if (prevM && bestTop - prevTop < 0.68) continue layerLoop

      // chaogeY 复核：四角若略悬，整体下沉后仍需满足露出/错台门槛
      if (fChaogeY) {
        let gapY = -1e9
        for (const ccx of [-0.5, 0.5]) {
          for (const ccz of [-0.5, 0.5]) {
            hV1.set(ccx, -0.5, ccz).applyMatrix4(bestM)
            const hy = +fChaogeY(hV1.x, hV1.z)
            if (!isFin(hy)) continue
            let support = hy
            if (prevM) {
              const py = heroTopPlaneY(prevM, hV1.x, hV1.z)
              if (py > support) support = py
            }
            const gc = hV1.y - (support - CLIFF_SINK)
            if (gc > gapY) gapY = gc
          }
        }
        if (gapY > 0) { bestM.elements[13] -= gapY; bestTop -= gapY; bestExp -= gapY }
      }
      if (bestExp < gateLow) continue layerLoop
      if (prevM && bestTop - prevTop < 0.68) continue layerLoop
      // 路面复核：四角+四边中点逐一检查离路线中心线 ≥2.0m（路面半宽约 1.25m，确保不压路）
      if (fRouteDist) {
        let onRoute = false
        for (let rp = 0; rp < HERO_ROUTE_PROBES.length; rp++) {
          const probe = HERO_ROUTE_PROBES[rp]
          hV1.set(probe[0], -0.5, probe[1]).applyMatrix4(bestM)
          if (routeD(hV1.x, hV1.z) < 2.0) { onRoute = true; break }
        }
        if (onRoute) continue layerLoop
      }

      const coldLayer = c01(coldC + range(-0.15, 0.15)) > 0.5
      const b = range(0.82, 0.98) + 0.10 * topness // 顶面层略浅，层理明暗可读
      const col = coldLayer ? [b, b * 1.01, b * 1.04] : [b * 1.05, b * 0.98, b * 0.90]
      ;(coldLayer ? heroCold : heroWarm).push({ m: bestM, c: col })
      placed++
      if (!prevM) { prevPitch = bestPitch; prevYaw = layerYaw; prevRoll = layerRoll; prevCp = bestCp }
      prevM = bestM
      prevTop = bestTop
      topLayer = { m: bestM, L: pl.L, H: pl.H, D: bestD, yaw: layerYaw }
    }
    if (placed < 3 || !topLayer) {
      heroCold.length = snapHC; heroWarm.length = snapHW
      return false
    }
    heroClusters++
    cliffSites.push([cx, cz, ux, uz, baseL * 0.42, baseD * 0.42 + totalUp * 0.25]) // 主崖崖脚也铺碎石裙
    // 冷区主崖顶面雪盖：每处 1 片，强冷区 23% 追加第 2 片
    if (coldC >= 0.50) {
      const nPatches = (coldC > 0.66 && rand() < 0.23) ? 2 : 1
      for (let sp = 0; sp < nPatches; sp++) addHeroSnow(topLayer, coldC, sp)
    }
    return true
  }

  function addHeroAt(info, spacing) {
    if (!info || heroClusters >= heroTarget) return false
    const sp = spacing || 13
    for (const p of heroPicked) if (Math.hypot(info.x - p[0], info.z - p[1]) < sp) return false
    if (!placeHeroCluster(info)) return false
    heroPicked.push([info.x, info.z])
    return true
  }
  // 采样簇心：每槽最多采 pickN 个候选取 score 最高者（优先 cgMesa / 坡度 / 曲率），失败继续补采
  function runHeroZone(want, sampler, spacing, mesaMin, maxTries, relaxed, pickN) {
    let added = 0, tries = 0
    const lim = maxTries || Math.max(240, want * 160)
    const pn = pickN || 1
    while (added < want && tries < lim && heroClusters < heroTarget) {
      let best = null
      for (let k = 0; k < pn && tries < lim; k++) {
        tries++
        const p = sampler()
        if (!p) continue
        const info = heroInfo(p[0], p[1], mesaMin, relaxed)
        if (info && (!best || info.score > best.score)) best = info
      }
      if (best && addHeroAt(best, spacing)) added++
    }
    return added
  }

  // ① 裂谷 C–D 北侧台缘 + 南侧冰沟外围
  const heroRiftSegs = []
  let heroRiftTotal = 0
  if (typeof CG_RIFT_LINE !== 'undefined' && Array.isArray(CG_RIFT_LINE)) {
    for (let i = 1; i < CG_RIFT_LINE.length; i++) {
      const a = CG_RIFT_LINE[i - 1], b = CG_RIFT_LINE[i]
      const len = Math.hypot(b[0] - a[0], b[1] - a[1])
      if (len > 1e-4) {
        heroRiftSegs.push({ ax: a[0], az: a[1], bx: b[0], bz: b[1], len, acc: heroRiftTotal, tx: (b[0] - a[0]) / len, tz: (b[1] - a[1]) / len })
        heroRiftTotal += len
      }
    }
  }
  function sampleHeroRift(side, offMin, offMax) {
    if (!heroRiftSegs.length) return null
    const d = rand() * heroRiftTotal
    let seg = heroRiftSegs[heroRiftSegs.length - 1]
    for (const sg of heroRiftSegs) if (d <= sg.acc + sg.len) { seg = sg; break }
    const f = c01((d - seg.acc) / seg.len)
    const px = seg.ax + (seg.bx - seg.ax) * f, pz = seg.az + (seg.bz - seg.az) * f
    const nx = -seg.tz, nz = seg.tx
    const off = range(offMin, offMax), al = range(-8, 8)
    return [px + nx * side * off + seg.tx * al, pz + nz * side * off + seg.tz * al]
  }
  runHeroZone(11, () => sampleHeroRift(-1, 6, 30), 13, 0.12, 1500, false, 3) // 北侧台缘（法线反侧）
  runHeroZone(11, () => sampleHeroRift(1, 10, 36), 13, 0.12, 1500, false, 3) // 南侧冰沟外围

  // ② 避热湖 / 浸泡湖外围岸上岩台
  function lakeHeroSampler(lk, rings, jitter) {
    if (!lk || !rings.length) return () => null
    return () => {
      const ring = rings[Math.floor(rand() * rings.length) % rings.length]
      if (!ring || !ring.length) return null
      const p = ring[Math.floor(rand() * ring.length) % ring.length]
      return [p[0] + range(-jitter, jitter), p[1] + range(-jitter, jitter)]
    }
  }
  const heroHotRings = (WATER && WATER.hot && fLakeOutline) ? [1.15, 1.24, 1.35, 1.48].map(q => fLakeOutline(WATER.hot, q, 72)) : []
  const heroSoakRings = (WATER && WATER.soak && fLakeOutline) ? [1.13, 1.22, 1.32].map(q => fLakeOutline(WATER.soak, q, 72)) : []
  runHeroZone(14, lakeHeroSampler(WATER && WATER.hot, heroHotRings, 6.0), 13, 0.10, 1700, false, 3)
  runHeroZone(9, lakeHeroSampler(WATER && WATER.soak, heroSoakRings, 5.5), 13, 0.10, 1300, false, 3)

  // ③ 西部 A/B badlands 沟壁与台地边
  runHeroZone(22, () => [range(-740, -220), range(-300, 362)], 13, 0.10, 2200, false, 3)
  // ④ 金字塔西北高地 + 东南/南侧雪岭脊线
  runHeroZone(8, () => [range(462, 680), range(-356, -232)], 13, 0.08, 1100, false, 3)
  runHeroZone(20, () => (rand() < 0.58 ? [range(30, 742), range(70, 362)] : [range(-140, 310), range(105, 360)]), 13, 0.10, 2000, false, 3)
  // ⑤ 地图四角 / 边界内侧山脊
  runHeroZone(12, () => {
    const c = Math.floor(rand() * 4) % 4
    const sx = (c & 1) ? 1 : -1, sz = (c & 2) ? 1 : -1
    if (rand() < 0.58) return [sx * range(540, 738), sz * range(175, 356)]
    if (rand() < 0.5) return [sx * range(555, 738), range(-352, 356)]
    return [range(-738, 738), sz * range(215, 356)]
  }, 13, 0.08, 1500, false, 3)
  // 第一轮全图补足；若仍不足 90，第二轮放宽 mesa/曲率/坡度再补（间距 12m）
  runHeroZone(heroTarget - heroClusters, () => [range(-738, 738), range(-358, 358)], 13, 0.12, 11000, false, 2)
  if (heroClusters < heroTarget) runHeroZone(heroTarget - heroClusters, () => [range(-738, 738), range(-358, 358)], 12, 0.0, 16000, true, 1)

  // ============================================================================
  // 2) 风化巨石堆：每堆 4–9 块、依偎 55–80% 中心距、40–70% 埋入；主石 1.2–6.5m、hero 6.6–8.3m
  // ============================================================================
  const boulderTarget = clampN(Math.floor(num(opts.boulderCount, 650)), 520, 700)
  const boulderHardCap = Math.min(700, Math.max(boulderTarget, 690))
  const boulderBuckets = [[], [], []] // 0 暖赭圆石, 1 中性主景圆石(detail 2), 2 冷灰棱裂石
  const boulderSites = []
  const collisionOut = Array.isArray(opts.objects) ? opts.objects : null
  const bObj = new TT.Object3D(); bObj.rotation.order = 'YXZ'
  const sObj = new TT.Object3D(); sObj.rotation.order = 'YXZ'
  let boulderCount = 0

  function sizeHero() { return range(6.6, 8.3) }
  function sizeLarge() { return rand() < 0.24 ? range(5.4, 6.5) : range(3.6, 5.2) }
  function sizeCompanion() {
    const r = rand()
    if (r < 0.20) return range(3.2, 4.8)
    if (r < 0.66) return 1.55 + Math.pow(rand(), 1.2) * 1.9
    return 1.2 + rand() * 0.75
  }
  function sizeScatter() {
    const r = rand()
    if (r < 0.14) return range(3.8, 5.2)
    if (r < 0.64) return 1.6 + Math.pow(rand(), 1.25) * 2.2
    return 1.2 + rand() * 0.9
  }

  function boulderSpotOk(x, z, s) {
    if (!(s >= 1.2 && s <= 9.0)) return false
    if (!isFin(x) || !isFin(z)) return false
    const pad = s * 0.50
    if (x < -752 + pad || x > 752 - pad || z < -375 + pad || z > 375 - pad) return false
    const h = gy(x, z)
    if (!isFin(h)) return false
    for (const lk of LAKES) {
      const q = lakeQ(lk, x, z)
      if (q < 1.10 + s * 0.003) return false
      if (q < 1.38 && h <= lk.y + 0.22 + s * 0.08) return false
    }
    if (Math.hypot(x - PYR.x, z - PYR.z) < 92 + s * 0.25) return false
    for (const rg of REGIONS) {
      if (Math.hypot(x - rg.x, z - rg.z) < rg.r * 0.45 + landMargin + s * 0.35) return false
    }
    for (const p of PENDULUMS) {
      if (Math.hypot(x - p[0], z - p[1]) < p[2] * 0.36 + 1.2 + s * 0.46) return false
    }
    if (routeD(x, z) < routeMin + s * 0.38) return false
    return true
  }

  function addBoulder(x, z, s) {
    if (boulderCount >= boulderHardCap) return false
    if (!boulderSpotOk(x, z, s)) return false
    const h0 = gy(x, z)
    const cold = coldAt(x, z, h0)
    const chance = rand()
    let kind
    if (s >= 3.2) {
      if (cold > 0.52) kind = (chance < 0.56) ? 2 : 1
      else if (cold < 0.42) kind = (chance < 0.46) ? 0 : 1
      else kind = (chance < 0.36) ? 0 : (chance < 0.68 ? 2 : 1)
    } else {
      if (cold > 0.56) kind = (chance < 0.72) ? 2 : 1
      else if (cold < 0.42) kind = (chance < 0.68) ? 0 : 1
      else kind = (chance < 0.36) ? 0 : (chance < 0.68 ? 2 : 1)
    }
    const info = icoInfos[kind]
    let sx, sy, sz
    if (kind === 0) { sx = s * range(0.92, 1.12); sy = s * range(0.68, 0.86); sz = s * range(0.90, 1.14) }
    else if (kind === 1) { sx = s * range(0.94, 1.12); sy = s * range(0.82, 0.98); sz = s * range(0.92, 1.12) }
    else { sx = s * range(0.90, 1.04); sy = s * range(0.74, 0.92); sz = s * range(0.96, 1.20) }

    // 足迹最低点承托：按总高 40–70% 埋入（exposed = 30–60%），保证不悬空
    const rx = Math.max(0.4, sx * 0.58), rz = Math.max(0.4, sz * 0.58)
    const hA = gy(x + rx, z), hB = gy(x - rx, z), hC = gy(x, z + rz), hD = gy(x, z - rz)
    let hmin = h0, hmax = h0
    for (const h of [hA, hB, hC, hD]) {
      if (!isFin(h)) continue
      if (h < hmin) hmin = h
      if (h > hmax) hmax = h
    }
    const span = info.maxY - info.minY
    if ((hmax - hmin) > 1.15 * span * sy) return false // 过陡处不放巨石
    const exposed = range(0.30, 0.60)
    const cy = hmin + (exposed * span - info.maxY) * sy
    const topY = cy + info.maxY * sy
    if (!(topY > h0 + 0.10 * sy)) return false

    const yaw = range(0, TAU), tiltX = range(-0.12, 0.12), tiltZ = range(-0.12, 0.12)
    bObj.position.set(x, cy, z)
    bObj.rotation.set(tiltX, yaw, tiltZ)
    bObj.scale.set(sx, sy, sz)
    bObj.updateMatrix()
    const b = range(0.86, 1.07)
    let col
    if (kind === 0) col = [b * 1.02, b * 0.97, b * 0.90]
    else if (kind === 2) col = [b * 0.94, b * 0.98, b * 1.05]
    else {
      const tc = c01(cold + range(-0.22, 0.22))
      col = [(1.03 + (0.86 - 1.03) * tc) * b, (0.95 + (0.96 - 0.95) * tc) * b, (0.86 + (1.02 - 0.86) * tc) * b]
    }
    boulderBuckets[kind].push({ m: bObj.matrix.clone(), c: col })
    boulderCount++

    if (collisionOut && s >= 3.0) collisionOut.push([x, z, Math.min(4.2, s * 0.55)])

    // 冷区大中型巨石厚雪帽（雪穹贴合顶面，宽 ≈ 岩宽 68–84%，厚 ≈ 0.13–0.25 倍竖向半轴探出）
    // 冷区（cold≥.5）概率约 50–60%，暖区仅少量高海拔/过渡带偶发
    const coldGate = sstep(0.40, 0.54, cold)
    const snowChance = (coldGate * 0.72 + c01((cold - 0.36) * 0.22) * 0.10) * clampN((s - 1.2) / 1.0, 0.86, 1.08)
    if (s >= 1.6 && rand() < snowChance) {
      const capH = sy * range(0.50, 0.66)
      const rxS = sx * range(0.60, 0.74), rzS = sz * range(0.60, 0.74)
      cV1.set(range(-0.07, 0.07) * sx, info.maxY * sy - 0.20 * sy, range(-0.07, 0.07) * sz).applyQuaternion(bObj.quaternion)
      sObj.position.set(x + cV1.x, cy + cV1.y, z + cV1.z)
      sObj.rotation.set(tiltX * 0.9, yaw + range(-0.25, 0.25), tiltZ * 0.9)
      sObj.scale.set(rxS, capH, rzS)
      sObj.updateMatrix()
      snowCands.push({
        m: sObj.matrix.clone(),
        score: 0.52 + 0.44 * cold + 0.10 * clampN(s / 8, 0, 1) + rand() * 0.10
      })
    }
    return true
  }

  // 成堆布置：1 块大锚石 + 3–8 块依偎伴石（吸附到锚石/上一块伴石，中心距 ≈ 0.58–0.80 半径和）
  function addPile(cx, cz, cfg) {
    cfg = cfg || {}
    if (boulderCount >= boulderHardCap) return 0
    let want = intRange(cfg.min || 4, cfg.max || 9)
    const room = Math.min(boulderHardCap - boulderCount, cfg.cap === undefined ? 99 : cfg.cap)
    if (room <= 0) return 0
    if (want > room) want = room
    let anchor = null
    for (let t = 0; t < 10 && !anchor; t++) {
      const isHeroTry = cfg.heroChance && t === 0 && rand() < cfg.heroChance
      const sA = isHeroTry ? sizeHero() : (t < 6 ? sizeLarge() : sizeCompanion())
      const a = range(0, TAU), d = t === 0 ? 0 : range(0, 3.0)
      const ax = cx + Math.cos(a) * d, az = cz + Math.sin(a) * d
      if (addBoulder(ax, az, sA)) anchor = { x: ax, z: az, s: sA }
    }
    if (!anchor) return 0
    let added = 1, last = anchor
    let reach = anchor.s * 1.05
    for (let k = 1; k < want && boulderCount < boulderHardCap; k++) {
      let sC = sizeCompanion()
      const rr0 = rand()
      if (rr0 < 0.15) sC = range(2.8, 4.7)
      else if (rr0 < 0.66) sC = 1.5 + Math.pow(rand(), 1.15) * 1.75
      else sC = 1.2 + rand() * 0.75
      if (sC >= anchor.s && anchor.s >= 2.2) sC = Math.max(1.2, anchor.s * range(0.42, 0.72))
      const base = (k >= 2 && rand() < 0.38) ? last : anchor
      let ok = false
      for (let tr = 0; tr < 8 && !ok; tr++) {
        const a = range(0, TAU)
        const shrink = tr > 4 ? 0.80 : 1
        const dist = (0.90 * base.s + 0.90 * sC) * range(0.58, 0.80) * shrink
        const nx = base.x + Math.cos(a) * dist, nz = base.z + Math.sin(a) * dist
        if (addBoulder(nx, nz, sC)) {
          last = { x: nx, z: nz, s: sC }
          reach = Math.max(reach, Math.hypot(nx - anchor.x, nz - anchor.z) + sC * 0.85)
          added++; ok = true
        }
      }
    }
    boulderSites.push([anchor.x, anchor.z, reach])
    return added
  }

  // 堆心采样：中等坡（<1.05）且给锚石留出净空
  function pileSpotOk(x, z, clearR) {
    if (!boulderSpotOk(x, z, clearR)) return false
    const e = 2.4
    const gx0 = gy(x + e, z), gx1 = gy(x - e, z), gz1 = gy(x, z + e), gz0 = gy(x, z - e)
    if (!isFin(gx0) || !isFin(gx1) || !isFin(gz1) || !isFin(gz0)) return false
    return Math.hypot(gx0 - gx1, gz1 - gz0) / (2 * e) < 1.08
  }
  function findRegionPile(rg, f0, f1, clearR) {
    if (!rg) return null
    for (let t = 0; t < 72; t++) {
      const a = range(0, TAU), rad = rg.r * range(f0, f1)
      const x = rg.x + Math.cos(a) * rad, z = rg.z + Math.sin(a) * rad
      if (pileSpotOk(x, z, clearR)) return [x, z]
    }
    return null
  }
  function addRegionPiles(id, n, f0, f1, clearR, heroChance, cMin, cMax) {
    const rg = REGIONS.find(r0 => r0.id === id)
    if (!rg) return
    for (let c = 0; c < n && boulderCount < boulderTarget + 14; c++) {
      const p = findRegionPile(rg, f0, f1, clearR)
      if (p) addPile(p[0], p[1], { min: cMin, max: cMax, heroChance })
    }
  }
  // ① 地标环带：B 枯树、C 缩影岩、E 台地下坡、F 摆阵外围、H 干仓外 + A/D 少量
  addRegionPiles('B', 4, 0.60, 1.12, 4.4, 0.24, 4, 9)
  addRegionPiles('C', 4, 0.58, 1.12, 4.4, 0.24, 4, 9)
  addRegionPiles('E', 6, 0.62, 1.18, 4.2, 0.14, 4, 8)
  addRegionPiles('F', 7, 0.62, 1.28, 4.0, 0.08, 4, 8)
  addRegionPiles('H', 4, 0.58, 1.22, 4.2, 0.12, 4, 8)
  addRegionPiles('D', 2, 0.58, 1.10, 4.0, 0.10, 4, 7)
  addRegionPiles('A', 2, 0.58, 1.10, 4.2, 0.10, 4, 7)

  // ② 裂谷两侧崖顶 / 沟底 / 冰瀑周边
  const riftSegs = []
  let riftTotal = 0
  if (typeof CG_RIFT_LINE !== 'undefined' && Array.isArray(CG_RIFT_LINE)) {
    for (let i = 1; i < CG_RIFT_LINE.length; i++) {
      const a = CG_RIFT_LINE[i - 1], b = CG_RIFT_LINE[i]
      const len = Math.hypot(b[0] - a[0], b[1] - a[1])
      if (len > 1e-4) {
        riftSegs.push({ ax: a[0], az: a[1], bx: b[0], bz: b[1], len, acc: riftTotal, tx: (b[0] - a[0]) / len, tz: (b[1] - a[1]) / len })
        riftTotal += len
      }
    }
  }
  function sampleRift(offMin, offMax) {
    if (!riftSegs.length) return null
    const d = rand() * riftTotal
    let seg = riftSegs[riftSegs.length - 1]
    for (const sg of riftSegs) if (d <= sg.acc + sg.len) { seg = sg; break }
    const f = c01((d - seg.acc) / seg.len)
    const px = seg.ax + (seg.bx - seg.ax) * f, pz = seg.az + (seg.bz - seg.az) * f
    const side = rand() < 0.5 ? -1 : 1, off = range(offMin, offMax)
    return [px - seg.tz * side * off + seg.tx * range(-4, 4), pz + seg.tx * side * off + seg.tz * range(-4, 4)]
  }
  for (let c = 0; c < 16 && boulderCount < boulderTarget + 10; c++) {
    for (let t = 0; t < 40; t++) {
      const p = sampleRift(8.5, 24)
      if (!p) break
      if (pileSpotOk(p[0], p[1], 4.4)) { addPile(p[0], p[1], { min: 4, max: 9, heroChance: 0.16 }); break }
    }
  }
  // 冰瀑带（沿裂谷中段 x -236→-154）两侧再补 4 堆
  for (let c = 0; c < 4 && boulderCount < boulderTarget + 10; c++) {
    for (let t = 0; t < 36; t++) {
      const f = range(0, 1), cx0 = -236 + 80 * f, cz0 = 126 - 19 * f
      const side = rand() < 0.5 ? -1 : 1, off = range(8, 20)
      const x = cx0 + range(-4, 4), z = cz0 + side * off + range(-3, 3)
      if (pileSpotOk(x, z, 4.2)) { addPile(x, z, { min: 4, max: 8, heroChance: 0.10 }); break }
    }
  }

  // ③ 避热湖东/南岸 + 浸泡湖四周岸坡
  function addLakePiles(lk, n, q0, q1, eastSouthBias, clearR, heroChance) {
    if (!lk || !fLakeOutline) return
    for (let c = 0; c < n && boulderCount < boulderTarget + 10; c++) {
      const outline = fLakeOutline(lk, range(q0, q1), 84)
      if (!outline || !outline.length) continue
      for (let t = 0; t < 70; t++) {
        const p = outline[Math.floor(rand() * outline.length) % outline.length]
        const dx = p[0] - lk.x, dz = p[1] - lk.z
        if (eastSouthBias && !(dx > 0.08 * lk.rx || dz > -0.05 * lk.rz)) continue
        const x = p[0] + range(-3.2, 3.2), z = p[1] + range(-3.2, 3.2)
        if (pileSpotOk(x, z, clearR)) { addPile(x, z, { min: 4, max: 8, heroChance }); break }
      }
    }
  }
  addLakePiles(WATER && WATER.hot, 10, 1.14, 1.30, true, 4.2, 0.14)
  addLakePiles(WATER && WATER.soak, 9, 1.13, 1.28, false, 4.2, 0.14)

  // ④ 东南 / 南侧山脊带（冷区灰白岩石 + 厚雪帽）
  for (let c = 0; c < 18 && boulderCount < boulderTarget + 8; c++) {
    for (let t = 0; t < 60; t++) {
      let x, z
      if (rand() < 0.62) { x = range(30, 736); z = range(65, 362) }
      else { x = range(-150, 170); z = range(105, 362) }
      if (pileSpotOk(x, z, 4.4)) { addPile(x, z, { min: 4, max: 9, heroChance: 0.16 }); break }
    }
  }
  // ⑤ 路线交汇 / H 外缘路径旁的岩堆
  const routeSegs = []
  let routeTotal = 0
  {
    const list = []
    if (typeof CG_ALL_ROUTES !== 'undefined' && Array.isArray(CG_ALL_ROUTES)) for (const rt of CG_ALL_ROUTES) list.push(rt)
    else if (typeof CG_ROUTES !== 'undefined' && CG_ROUTES) for (const k in CG_ROUTES) list.push(CG_ROUTES[k])
    for (const rt of list) {
      const pts = rt && (rt.pts || rt)
      if (!Array.isArray(pts)) continue
      for (let i = 1; i < pts.length; i++) {
        const a = pts[i - 1], b = pts[i]
        const len = Math.hypot(b[0] - a[0], b[1] - a[1])
        if (len > 1e-4) {
          routeSegs.push({ ax: a[0], az: a[1], bx: b[0], bz: b[1], len, acc: routeTotal, tx: (b[0] - a[0]) / len, tz: (b[1] - a[1]) / len })
          routeTotal += len
        }
      }
    }
  }
  function sampleRoute(minOff, maxOff, along) {
    if (!routeSegs.length) return null
    const d = rand() * routeTotal
    let seg = routeSegs[routeSegs.length - 1]
    for (const sg of routeSegs) if (d <= sg.acc + sg.len) { seg = sg; break }
    const f = c01((d - seg.acc) / seg.len)
    const px = seg.ax + (seg.bx - seg.ax) * f, pz = seg.az + (seg.bz - seg.az) * f
    const side = rand() < 0.5 ? -1 : 1, off = range(minOff, maxOff), al = along ? range(-along, along) : 0
    return [px + (-seg.tz) * side * off + seg.tx * al, pz + seg.tx * side * off + seg.tz * al]
  }
  for (let c = 0; c < 6 && boulderCount < boulderTarget + 12; c++) {
    for (let t = 0; t < 44; t++) {
      const p = sampleRoute(9.5, 16, 5)
      if (!p) break
      if (pileSpotOk(p[0], p[1], 4.2)) { addPile(p[0], p[1], { min: 4, max: 8, heroChance: 0.08 }); break }
    }
  }
  // ⑥ 西部 A / B 荒原散堆
  for (let c = 0; c < 14 && boulderCount < boulderTarget + 10; c++) {
    for (let t = 0; t < 60; t++) {
      const x = range(-738, -235), z = range(-320, 362)
      if (pileSpotOk(x, z, 4.0)) { addPile(x, z, { min: 4, max: 8, heroChance: 0.16 }); break }
    }
  }

  // ⑦ 全图零散补足（西部偏多，小堆 2–5 块，不引入新 hero）
  function scatterPiles(goal, westBias) {
    let tries = 0, guard = 0
    while (boulderCount < goal && tries < 700 && guard < 160) {
      guard++
      const west = rand() < westBias
      const x = west ? range(-740, -140) : range(-738, 738)
      const z = range(-360, 364)
      if (!pileSpotOk(x, z, 3.4)) { tries++; continue }
      const need = goal - boulderCount
      addPile(x, z, { min: need >= 3 ? 2 : 1, max: Math.min(5, need), heroChance: 0 })
    }
  }
  if (boulderCount < boulderTarget) {
    const rem = boulderTarget - boulderCount
    scatterPiles(boulderCount + Math.floor(rem * 0.42), 0.9)
    scatterPiles(boulderTarget, 0.35)
  }

  // ============================================================================
  // 3) 碎石 / 砾石裙（talus）：围绕崖脚与石堆脚聚集，再补路径/湖岸/全图；共 1 个 InstancedMesh
  // ============================================================================
  const pebbleTarget = clampN(Math.floor(num(opts.pebbles, 1680)), 1200, 1800)
  const pebbles = []
  const pObj = new TT.Object3D()
  const pebSize = (large) => {
    const r = Math.pow(rand(), large ? 1.25 : 2.1)
    return clampN((large ? 0.16 : 0.12) + r * (large ? 0.46 : 0.42), 0.12, 0.6)
  }
  function pebbleSpotOk(x, z, s) {
    if (!isFin(x) || !isFin(z)) return false
    if (x < -753 || x > 753 || z < -375 || z > 375) return false
    const h = gy(x, z)
    if (!isFin(h)) return false
    for (const lk of LAKES) {
      const q = lakeQ(lk, x, z)
      if (q < 1.06 + s * 0.02) return false
      if (q < 1.34 && h <= lk.y + 0.08 + s * 0.18) return false
    }
    if (Math.hypot(x - PYR.x, z - PYR.z) < 90.5 + s * 0.5) return false
    for (const rg of REGIONS) {
      if (Math.hypot(x - rg.x, z - rg.z) < rg.r * 0.45 + landMargin * 0.55 + s) return false
    }
    for (const p of PENDULUMS) {
      if (Math.hypot(x - p[0], z - p[1]) < p[2] * 0.34 + 1.1 + s) return false
    }
    if (routeD(x, z) < pebbleRouteMin + s * 0.45) return false
    return true
  }
  function addPebble(x, z, s) {
    if (pebbles.length >= pebbleTarget) return false
    if (!(s >= 0.12 && s <= 0.6)) return false
    if (!pebbleSpotOk(x, z, s)) return false
    const h0 = gy(x, z)
    const cold = coldAt(x, z, h0)
    const sx = s * range(0.85, 1.25), sy = s * range(0.50, 0.86), sz = s * range(0.80, 1.18)
    const hmin = Math.min(h0, gy(x + sx * 0.58, z), gy(x - sx * 0.58, z), gy(x, z + sz * 0.58), gy(x, z - sz * 0.58))
    const baseH = isFin(hmin) ? hmin : h0
    pObj.position.set(x, baseH + sy * 0.40, z)
    pObj.rotation.set(range(-0.48, 0.48), range(0, TAU), range(-0.48, 0.48))
    pObj.scale.set(sx, sy, sz)
    pObj.updateMatrix()
    const b = range(0.72, 1.02)
    const tc = c01(cold + range(-0.30, 0.30))
    const col = [(1.03 + (0.82 - 1.03) * tc) * b, (0.93 + (0.91 - 0.93) * tc) * b, (0.80 + (1.02 - 0.80) * tc) * b]
    pebbles.push({ m: pObj.matrix.clone(), c: col })
    return true
  }

  // 3a) 崖脚碎石裙（沿下坡方向铺在坡脚/崖脚两侧）
  const quotaCliff = Math.floor(pebbleTarget * 0.50)
  let pebStart = pebbles.length
  for (let pass = 0; pass < 2 && pebbles.length - pebStart < quotaCliff; pass++) {
    for (let i = 0; i < cliffSites.length && pebbles.length - pebStart < quotaCliff; i++) {
      const cs = cliffSites[i]
      for (let k = 0; k < 2; k++) {
        const side = range(-1, 1) * cs[4] * range(0.45, 1.05)
        const down = cs[5] + range(0.2, 3.6)
        const x = cs[0] + cs[3] * side - cs[2] * down + range(-1.0, 1.0)
        const z = cs[1] - cs[2] * side - cs[3] * down + range(-1.0, 1.0)
        if (addPebble(x, z, pebSize(true)) && pebbles.length - pebStart >= quotaCliff) break
      }
    }
  }
  // 3b) 巨石堆脚 talus
  const quotaPile = Math.floor(pebbleTarget * 0.25)
  pebStart = pebbles.length
  for (let pass = 0; pass < 2 && pebbles.length - pebStart < quotaPile; pass++) {
    for (let i = 0; i < boulderSites.length && pebbles.length - pebStart < quotaPile; i++) {
      const bs = boulderSites[i]
      for (let k = 0; k < 4; k++) {
        const a = range(0, TAU), d = bs[2] * range(0.82, 1.16) + range(0.6, 2.8)
        if (addPebble(bs[0] + Math.cos(a) * d, bs[1] + Math.sin(a) * d, pebSize(true)) && pebbles.length - pebStart >= quotaPile) break
      }
    }
  }
  // 3c) 路径两侧砂砾
  const quotaPath = Math.floor(pebbleTarget * 0.10)
  pebStart = pebbles.length
  for (let t = 0; t < 4000 && pebbles.length - pebStart < quotaPath; t++) {
    const p = sampleRoute(pebbleRouteMin + 0.25, pebbleRouteMin + 3.5, 2.5)
    if (!p) break
    addPebble(p[0], p[1], pebSize(false))
  }
  // 3d) 湖岸干带砾石
  const quotaLake = Math.floor(pebbleTarget * 0.05)
  pebStart = pebbles.length
  if (fLakeOutline) {
    for (let t = 0; t < 1800 && pebbles.length - pebStart < quotaLake; t++) {
      const lk = LAKES.length ? LAKES[Math.floor(rand() * LAKES.length) % LAKES.length] : null
      if (!lk) break
      const ring = fLakeOutline(lk, range(1.065, 1.19), 64)
      if (!ring || !ring.length) continue
      const pp = ring[Math.floor(rand() * ring.length) % ring.length]
      addPebble(pp[0] + range(-1.6, 1.6), pp[1] + range(-1.6, 1.6), pebSize(false))
    }
  }
  // 3e) 全图补足（西部偏暖多砾）
  for (let t = 0; t < 26000 && pebbles.length < pebbleTarget; t++) {
    const westBias = rand() < 0.42
    const x = westBias ? range(-744, -70) : range(-744, 744)
    const z = range(-368, 368)
    addPebble(x, z, pebSize(false))
  }
  for (let t = 0; t < 22000 && pebbles.length < pebbleTarget; t++) addPebble(range(-745, 745), range(-370, 370), pebSize(false))

  // ============================================================================
  // 4) 汇总创建 InstancedMesh（小崖 4 + 主崖 2 + 巨石 3 + 碎石 1 + 雪帽 1 = 11 draw calls）
  // ============================================================================
  makeInstanced('chaoge_cliff_slabs_cold', slabGeo, cliffColdMat, slabCold, true, true)
  makeInstanced('chaoge_cliff_slabs_warm', slabGeo, cliffWarmMat, slabWarm, true, true)
  makeInstanced('chaoge_cliff_pillars_cold', pillarGeo, cliffColdMat, pillarCold, true, true)
  makeInstanced('chaoge_cliff_pillars_warm', pillarGeo, cliffWarmMat, pillarWarm, true, true)
  const baseCliffCount = slabCold.length + slabWarm.length + pillarCold.length + pillarWarm.length
  makeInstanced('chaoge_hero_cliffs_cold', heroGeo, heroColdMat, heroCold, true, true)
  makeInstanced('chaoge_hero_cliffs_warm', heroGeo, heroWarmMat, heroWarm, true, true)
  stats.heroCliffs = heroCold.length + heroWarm.length
  stats.heroClusters = heroClusters
  stats.cliffs = baseCliffCount + stats.heroCliffs

  makeInstanced('chaoge_boulders_warm', icoInfos[0].geo, boulderWarmMat, boulderBuckets[0], true, true)
  makeInstanced('chaoge_boulders_hero', icoInfos[1].geo, boulderNeutralMat, boulderBuckets[1], true, true)
  makeInstanced('chaoge_boulders_cool', icoInfos[2].geo, boulderCoolMat, boulderBuckets[2], true, true)
  stats.boulders = boulderBuckets[0].length + boulderBuckets[1].length + boulderBuckets[2].length

  makeInstanced('chaoge_pebbles', pebbleGeo, rockBase, pebbles, false, true)
  stats.pebbles = pebbles.length

  // 雪帽：冷区主崖顶面厚雪盖优先（≤100 片），其余按分数取常规雪帽；默认总上限 430（可调至 460）
  const snowMax = clampN(Math.floor(num(opts.maxSnowcaps, 430)), 0, 460)
  heroSnowCands.sort((a, b) => b.score - a.score)
  const heroSnowChosen = heroSnowCands.slice(0, Math.min(100, snowMax, heroSnowCands.length))
  snowCands.sort((a, b) => b.score - a.score)
  const restSlots = Math.max(0, snowMax - heroSnowChosen.length)
  const snowChosen = heroSnowChosen.concat(snowCands.slice(0, Math.min(restSlots, snowCands.length)))
  makeInstanced('chaoge_snowcaps', snowGeo, snowMat, snowChosen, false, true)
  stats.snowcaps = snowChosen.length
  stats.heroSnowcaps = heroSnowChosen.length

  return stats
}
// 经典脚本顶层函数即 window.chaogeRocksUpgrade；再显式挂一次，兼容模块作用域加载
if (typeof window !== 'undefined') window.chaogeRocksUpgrade = chaogeRocksUpgrade

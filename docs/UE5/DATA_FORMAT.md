# 朝歌 UE5 导出数据格式（`chaoge-world.json` / `chaoge-terrain.bin` / `ThreeBodyWorldData.*`）

> 导出工具：`Tools/export_chaoge.cjs`（Node 标准库，无网络）。事实源：`Web/js/chaoge-data.js` 及 `Web/js/chaoge-world.js` 中的确定性参数。
> 本文件说明字段单位、坐标换算、可追溯调整字段与校验和。机器可读的完整数据见 `Content/Data/chaoge-world.json`。

## 1. 坐标系与单位

| 层 | 坐标定义 | 单位 |
|---|---|---|
| JSON / 生成 C++ 中的场景点 | `x` 向东，`z` 向南，`y` 向上（网页版引擎坐标） | 米 |
| 设计坐标（地标/路线额外附带） | `east = x + 768`，`north = 384 - z`；范围 east 0–1536、north 0–768 | 米 |
| UE5 世界坐标 | `X = x × 100`，`Y = z × 100`，`Z = y × 100` | 厘米 |
| 角度 | 导出中的 `rot`/`yaw` 为弧度；C++ 内需要时转 UE `FRotator`（度） | rad / deg |
| 高度插值 | 与 `Web/js/chaoge-world.js groundY()` 相同的三角剖分：`fx+fz≤1` 用左下三角，否则右上三角（对角线 b–d） | — |

注意：UE 为左手系，旋转语义不等同于 Three.js；运行时的朝向（镜头 yaw、摆球摆动轴、灯笼/旗帜旋转）均按 UE 坐标重新定义，点位置映射保持 `(x,z,y) → (X,Y,Z)`。

## 2. JSON 顶层结构

```json
{
  "meta": {
    "generatedBy": "Tools/export_chaoge.cjs",
    "reproducible": true,
    "source": "Web/js/chaoge-data.js",
    "sourceSha256": "…64 hex…",
    "toolSha256": "…64 hex…",
    "contentSha256": "…64 hex…",
    "note": "确定性导出：不含时间戳；--check 会重新计算并比对产物哈希。"
  },
  "format": "chaoge-ue5-export",
  "version": 1,
  "coordinateSystem": { "units": "meter", "bounds": {…}, "designOrigin": { "eastOffset": -768, "northOffset": 384 } },
  "terrain": {…},
  "regions": [ … 8 项 … ],
  "spawns": { "A": [-704,204], … },
  "routes": { "gold": {…}, … },
  "routeOrder": ["gold","altLower","altRidge","altPatrol","unlockLadder","unlockRidge","unlockTransport"],
  "riftLine": [ { "x": -284, "z": 156, "y": … }, … 7 项 ],
  "lakes": { "hot": {…}, "soak": {…} },
  "floes": [ … 190 项 … ],
  "pendulumParams": { "amplitude": 0.197, "omega": 0.784, "sync": true, "formula": "rotation.z = sin(t*0.784)*0.197" },
  "pendulums": [ … 13 项 … ],
  "workerStations": [ … 7 项 … ],
  "fires": [ … 22 项 … ],
  "poles": [ … 7 项 … ],
  "trees": [ … 13 项 … ],
  "woodPickups": [ … 3 项 … ],
  "scrollPickups": [ … 10 项 … ],
  "followerH": { "x": 510, "z": -281, "ground": …, "lakeQ": …, "walkable": true },
  "pyramid": {…},
  "starSites": [ … 2 项 … ],
  "boulders": [ … 314 项 … ],
  "skyOrder": ["dusk","night","heat","blue"],
  "skies": [ … 4 项 … ],
  "interaction": {…},
  "docs": {…}
}
```

`contentSha256` 对除 `meta` 外的主体做稳定键序 JSON 的 SHA-256，生成 C++ 中的 `ThreeBodyWorldData::ExportContentSha256` 与 JSON `meta.contentSha256` 相同。`toolSha256` 是导出脚本自身哈希，`sourceSha256` 是 `Web/js/chaoge-data.js` 哈希；校验脚本会重新计算并比对。

## 3. 地形

### 3.1 `terrain`

| 字段 | 含义 |
|---|---|
| `cols`, `rows` | `513 × 257` 顶点（512×256 个 3 m 单元） |
| `cellX`, `cellZ` | 3 m |
| `minX/minZ/maxX/maxZ` | -768 / -384 / 768 / 384 |
| `minY`, `maxY` | 4.375 / 144.622 m（以实际导出为准） |
| `heights` | 长度 131,841，行优先 `iz * cols + ix`，`x = -768 + ix*3`，`z = -384 + iz*3`；保留 4 位小数 |
| `zero` | `chaogeY(0,0)` 参考 |
| `chunkCols`, `chunkRows` | 12 × 6 = 72 个逻辑地形块（每块跨 128 m，与策划案一致） |
| `chunkColors` | `[{cx,cz,color:[r,g,b]}, …]`，每块按 3×3 采样平均三通道权重混合的 sRGB 颜色 |
| `materials` | 三通道调色板 `warm / cold / snow`（sRGB） |
| `mapCols`, `mapRows` | 96 × 48（每格 16 m） |
| `mapHeights` | 96×48 格心地面高度（米） |
| `mapColors` | 96×48×3 sRGB 字节；含双湖 q<0.99 填色与金字塔暗部 |

### 3.2 `chaoge-terrain.bin`

- 131,841 个 Float32 小端，字节序为 `iz * 513 + ix`，单位米；与 JSON `heights` 数值的 Float32 表示一致（最大差 ≤ 1e-4 m）。
- 大小 `131841 * 4 = 527,364` 字节。

### 3.3 C++ 对应

- 首次调用时，`TerrainHeights()` 读取 chaoge-terrain.bin，`MapColors()` 读取 chaoge-map.rgb（13,824 字节），`TerrainChunkColors()` 读取 chaoge-chunks.rgb（216 字节）。两份颜色数据均按 RGB 顺序存储，每通道占一个字节。
- 运行时 `ThreeBody::TerrainHeightM(x,z)` 实现与 `groundY` 相同的三角插值；`ThreeBody::ApronY(x,z)` 按 `Web/js/chaoge-world.js` 的 `apronY` 公式（同一 `_vnoise` 整数哈希）计算远山裙边，不另存 JSON 数组。

## 4. 地标与路线

### 4.1 `regions[i]`

`id`（A–H）、`key`、`name`、`east`、`north`、`x`、`z`、`elev`（设计标高）、`r`（交互半径，米）、`sub`、`desc`、`actualY`（三角插值实测标高）、`slope`（`chaogeSlope`）、`walkable`（`cgWalkable(x,z)`）、`spawn:[x,z]`、`spawnY`（出生点地面插值高度）。

`spawns` 为 A–H 的 `CG_SPAWN` 字典（来自 `Web/js/chaoge-app.js`）。区域中心 `(x,z)` 与出生点不同（例如 H 区域中心 (512,-272)，出生点 (512,-268)）。

### 4.2 `routes.<key>`

| 字段 | 含义 |
|---|---|
| `key` | `gold/altLower/altRidge/altPatrol/unlockLadder/unlockRidge/unlockTransport` |
| `name` | 中文名（见 `routeOrder`） |
| `color`, `colorHex`, `width` | 网页原色与宽度（米） |
| `dash`, `unlock`, `show3d`, `role` | 表现/解锁/是否生成 3D 带/角色（main/alt/unlock） |
| `points[]` | `{x,z,y,east,north}`：引擎坐标、贴地高度、设计坐标 |
| `lengthM` | 折线总长（米） |
| `maxSlope` | 按 1.5 m 采样调用 `chaogeSlope` 的最大值 |
| `maxStepDelta` | 相邻 1.5 m 采样最大高差（米，参考） |
| `blockedSamples` | 按运行时静态口径（边界余量 4 m、深水、坡度 >1.35）的阻挡采样数 |

说明：`unlockLadder` 设计上就是 C→D 垂直崖梯，因此 `maxSlope≈7.72`、`blockedSamples=3` 属预期，且 `show3d=false`；其余 6 条 `blockedSamples=0`、`maxSlope<1.36`。

## 5. 双湖与浮冰

### 5.1 `lakes.hot` / `lakes.soak`

`x,z,rx,rz,rot,y,floor`（中心、椭圆半径、旋转、水面高度、盆底基准），`outline[96]`（`cgLakeOutline(lk, 1.19, 96)`，水面渲染扇面边界），`mapOutline[72]`（`q=1.0`，路线图轮廓）。

湖形归一化距离：

```text
dx=x-lk.x, dz=z-lk.z
u=(dx*cos(rot)-dz*sin(rot))/rx, v=(dx*sin(rot)+dz*cos(rot))/rz
q = sqrt(u²+v²) / (1 + .085 sin(3a+.7+lk.x*.01) + .045 sin(5a+1.9) + .028 sin(2a-.6)),  a=atan2(v,u)
```

`q<1` 在湖内；岸线/行走阻挡使用 `q<1.32 且地面 < 水位-0.30`。

### 5.2 `floes[i]`

`{x,z,y,diameter,height,rot,category}`：

- `category=0`：避热湖内 40 块（`q∈[.10,.84]`，小浮冰 0.55–1.65 m）
- `category=1`：浸泡湖内 54 块（`q∈[.10,.86]`，大浮冰 1.3–5.2 m）
- `category=2`：避热湖岸圈 46 块（`q∈[1.06,1.31]`，小碎冰）
- `category=3`：浸泡湖岸圈 50 块（`q∈[1.06,1.31]`）
- `y` 为浮冰顶面高度（米），不低于对应水面；`rot` 为弧度。类别 1、3 的解冻显隐由运行时 `Thaw` 控制（>0.40 / >0.88 隐藏）。
- 位置由独立确定性 LCG 生成（种子常量见导出器），不复用网页 `chaoge-water.js` 内部私有函数，但数量、湖形与尺寸区间对齐。

## 6. 金字塔与洞门 `pyramid`

| 字段 | 含义 |
|---|---|
| `levels`, `tiers`, `height`, `base`, `apexY` | 9 个控制层 / 8 层收分 / 104 m / 37.8 / 141.6 m |
| `x,z,ground` | 中心 (676,-208)，地面 37.6 m |
| `corners[4]` | 四角 (x,z)，第 0 个为南角（洞门所在） |
| `portal` | `{x,z,normalX,normalZ}`：南角坐标与外法线 (-0.25, 0.9683) |
| `vertices[]` | `[xRel, yAbs, zRel]`：相对金字塔中心的 x/z（米）与绝对高程（米）；共 140 三角面 ×3=420 顶点（每面独立顶点） |
| `indices[]` | 420 个索引，修复后为 `[0,1,2, 3,4,5, …]` 的独立三角面 |

运行时将顶点换算到世界 UE 厘米坐标，并按“面法线相对中心轴朝外”统一绕序后建 PMC 复杂碰撞。`PyramidCorners[4]` 另导出到 C++ 供 HUD 地图使用。

## 7. 巨摆与拉绳队

### 7.1 `pendulums[i]`

| 字段 | 含义 |
|---|---|
| `x,z,ground` | 摆心地面投影与地表高度（插值） |
| `hBase` | `CG_PENDULUMS[i][2]`（17.5–21.0 m） |
| `h` | 塔高 = `hBase × 1.08`（18.9–22.68 m）；摆心高度 = 地面 + h |
| `span`, `pillarWidth` | `.56h`（两塔中心距）、`.09h`（塔柱截面） |
| `bobLocalYSource` | 网页版 `pendula.js` 球心相对摆心高度：`-0.772h`（保留溯源） |
| `bobLocalY` | **UE 版实际使用**：`-0.922h`（下放使球底贴地，见 `bobAdjustment`） |
| `bobRadius` | `.077h`（球水平半径，米） |
| `amplitude`, `omega`, `period` | 0.197 rad、0.784 rad/s、≈8.014 s；13 座全部同相 |
| `ring`, `hasRopeTeam` | 前 6 座 `outer`、后 7 座 `inner`；偶数索引配 4 人拉绳队 |
| `bobAdjustment` | 调整原因的中文说明 |

绝对球心位置（运行时每帧）：

```text
angle(t) = sin(t * 0.784) * 0.197           // 弧度，所有摆相同
bobCenter(t) = (x, ySouth=z, ground + h) + R_pitch(angle) * (0, 0, bobLocalY)
```

球底过中线离地间隙 = `h + bobLocalY - bobRadius = +0.001h`（约 2–3 cm）。`pendulumParams.formula` 沿用网页描述（网页绕 Z 轴，UE 绕 Y 轴）。

### 7.2 `workerStations[j]`

`{pendulum: 2j, x: 摆x + sign(摆x)*1.62, z: 摆z + 3.84, ground}`，共 7 站，每站 4 人 → 28 人。

安全窗换算：以 `|sin(phase)| ≥ 0.6` 为安全间隙（危险区为摆球接近中线的窗口），每个半周期连续安全时间 `(π - 2·asin(0.6)) / 0.784 = 2.365 s`（≥ 2.2 s 目标）。HUD 的 `GetPendulumDanger01` 使用同一门槛。

## 8. 火源、旗杆、树、拾取物、星碑、碎石

### 8.1 `fires[i]`（22 处）

`{index,x,z,ground,high,y,style,styleId,region,initiallyLit,ignitable}`：

- `styleId`: 0=营火（5 处：B1、D2、H2），1=火把（16 处），2=铜火盆（1 处：G 洞门内）；
- `y = ground + high`；`region` 按 B→H 分区统计 `B2/D4/E2/F6/G3/H5`；
- 仅索引 0（B 枯树火场营火，-503,86）`initiallyLit=false, ignitable=true`；其余 21 处初始点燃、不可重复点燃。

### 8.2 其他

| 字段 | 项数 | 内容 |
|---|---|---|
| `poles` | 7 | `{x,z,ground,h,span,len}`：F 3 根、G 2 根、H 2 根旗杆 |
| `trees` | 13 | `{x,z,h,ground,trunkRadius=h*.042,collideRadius=h*.05}`；首项 B 主枯树 (−486,106,10.5 m) |
| `woodPickups` | 3 | B 火场旁碎柴 `{x,z,ground,yaw,lakeQ,walkable}`；(−494,95)、(−515,91)、(−499,76) |
| `scrollPickups` | 10 | H 干仓南墙外皮卷 `{x,z,ground,yaw,stack}`，`x=522.3+i*2.1`，`z≈-250.2±0.3` |
| `followerH` | 1 | H 湖岸复苏点 (510,−281) 与地面高度/可站立校验 |
| `starSites` | 2 | E 双星碑：`steleX/Z/Ground/rot`、星盘 `diskX/Z/Y`（地面+3.35 m）、石刻基线位置 |
| `boulders` | 314 | `{x,z,ground,radius,height,rot,cold,rift}`：260 个非裂谷（`cold` 用于冷/暖材质分组）+54 个裂谷岩块；仅装饰无碰撞 |
| `riftLine` | 7 | `{x,z,y}` 裂谷崖线 |

## 9. 天象 `skies[4]` 与 `interaction`

### 9.1 天象

顺序固定为 `dusk / night / heat / blue`。每项：

- `key`, `label`（中文）
- `sunColor/hemiColor/groundColor/fogColor`（整型十六进制）与 `sunRGB/hemiRGB/groundRGB/fogRGB`（sRGB 0–255）、`*ColorHex`
- `sunDir:[x,yUp,zSouth]`（网页方向定义，指向太阳）、`sunIntensity`、`hemiIntensity`、`fogDensity`、`veil`、`day`、`twilight`、`azure`、`lens`、`count`
- 运行时换算 `ToSunUE = (x, zSouth, yUp)`；方向光前向 `-ToSunUE`；雾密度 UE 值 = `clamp(fogDensity*45, .004, .075)`。

### 9.2 `interaction`

```json
{
  "woodTarget": 3, "scrollCount": 10, "observeCount": 2, "observeSeconds": 2.0,
  "heatMax": 100, "heatSunPerSec": 10, "heatCoverPerSec": 3, "heatShadePerSec": -16,
  "heatHysteresis": 0.2, "shadeRays": 3, "shadeMinBlocked": 2,
  "walkSpeed": 4.35, "sprintSpeed": 8.1, "cargoFactor": 0.86, "jumpSpeed": 5.5, "gravity": 15,
  "cameraDistance": 7.4, "cameraMin": 2.6, "cameraMax": 26,
  "cameraPitchMin": -0.35, "cameraPitchMax": 1.25,
  "pendulumSafeWindowTarget": 2.2, "thaw": 1.0, "boundsMargin": 4
}
```

这些值同时以 `constexpr` 形式写入 `Generated/ThreeBodyWorldData.h` 尾部并被 `ThreeBodyCharacter` / `ThreeBodyGameMode` 引用；校验脚本对照 JSON 与静态常量检查。

## 10. C++ 生成约定

- 头文件：`Source/ThreeBody/Generated/ThreeBodyWorldData.h`，包括按需读取网格的函数，以及 `namespace ThreeBodyWorldData` 下的 POD 结构体与 `extern const` 数组；字符串用 `const TCHAR*`（UTF-8 源文件带 BOM）。
- 源文件：`ThreeBodyWorldData.cpp`，静态地标、网格读取器与哈希常量；包含 `PyramidCorners[4]`、`ExportContentSha256`、`ExportSourceSha256`。
- `NumPyramidVertices=420`、`NumPyramidIndices=420`、`NumPyramidTriangles=140`。
- 导出器写生成 C++ 时会自带 `\uFEFF` BOM；手写 C++ 文件由 `Tools/ensure_utf8_bom.py` 统一补 BOM。
- 运行时从 Content/Data 读取上述三份网格及 bo-wardrobe.vertices、bo-wardrobe.indices。ThreeBody.Build.cs 将五份文件登记为 UFS。打包验收须另查实际容器内容。

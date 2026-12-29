# BoGarmentFit · 实现、数据格式与调参

> 路径：所有生成物仅位于 `Stage/Characters/BoGarmentFit/`。重建/验证只读工程与 `E:\DevTools\UE_5.9`、`E:\Blender\blender.exe`，不启动 UE。

## 1. 方案总览

```
真实身体资产 SKM_MHC_Bo_Candidate_BodyMesh.uasset
  └─ 内嵌 RefSkeleton（342骨，Bo真实绑定姿态）+ LOD1（948v/1478t，实机强制显示档）
       └─ 仅取腿管：2×126 顶点 / 416 三角（z 8.3–77.2cm；不含脚壳/脚掌球壳/躯干/手）
            └─ 保留权重骨：thigh_l / thigh_r / calf_l / calf_r / pelvis（按顶点归一）
                 │
                 ▼  Blender 5.2.2 LTS headless（blender_transfer.py）
      Blender 原生 DataTransfer 修改器：
        source = Bo 腿管网格 + 5 个顶点组（真实 LOD1 权重）
        target = 现有 Robe_Body 网格（29×72=2,088 顶点 / 3,994 三角）
        data_types_verts={VGROUP_WEIGHTS}, vert_mapping=POLYINTERP_NEAREST,
        layers_vgroup_select_src=ALL, layers_vgroup_select_dst=NAME, mix_mode=REPLACE
                 │  raw weights (2088×5)   [实测 0.02s，unassigned=0]
                 ▼  build_garment_fit.py 确定性后处理（numpy）
  1) 展开到衣层 77 关节槽；2) 29×72 网格 2 次 Laplacian 平滑（α=0.4，θ 循环、行夹紧）；
  3) 腰部高度渐变：z≤84cm 全用传递权重；84<z<100 以 smoothstep 混回原嵌入权重；z≥100 保持原字节；
  4) 下摆破边 16×8、左补丁/后补丁及缝线（共 300 顶点）按最近 Robe_Body 表面重心插值 + 同高度混合
     （保证饰片与袍面同步变形，不另绑到身体）；
  5) top-4 剪枝 + 四舍五入到 255（残差加到最大项；确定性排序）；仅与基线不同的字节写入覆写文件。
                 ▼
  Content/Chaoge/Wardrobe/BoGarmentFit/bo_garment_weights_v1.bin (15,736B)
  Patches/01_ThreeBodyBoWardrobe.weight_override.patch (+1,000行内纯插入136行加载器)
```

- **不改的东西**：`ThreeBodyBoWardrobeData.inl`（内嵌 Base64 原始数据逐字节不变）、所有顶点位置/法线/UV/顶点色/三角形索引、关节槽名字与数量（77）、骨数/骨架/绑定布局、`BO_FIT_FINAL` 的 LBS 矩阵顺序与 `UpdateCloth`、追加的运行时细节几何（头带/绳尾/布条/腰部布尾等）、其它服装分区（袖子/领口/斗篷/兽皮/腰带/皮囊/火镰/短剑/裹缠/靴子）、默认服装/脸/头发/材质/贴图。
- **改动范围**：仅长袍裙身 + 下摆饰片共 1,308 个顶点的关节槽/权重字节；最大改动高度 z=97.5cm；其余 16,678 顶点原样。

## 2. 权重数据文件格式（`BOGFIT01` v1）

小端序；总大小 40 + 12×N 字节（当前 N=1,308 → 15,736B）。

| 偏移 | 类型 | 字段 | 值 |
|---:|---|---|---|
| 0 | char[8] | Magic | `BOGFIT01` |
| 8 | uint32 | Version | 1 |
| 12 | uint32 | NumVerts | 17986（必须等于 `ThreeBodyWardrobeData::NumVerts`） |
| 16 | uint32 | NumJointSlots | 77（必须等于 `NumJointSlots`） |
| 20 | uint32 | NumRecords | 1308 |
| 24 | uint32 | RecordBytes | 12 |
| 28 | uint64 | PayloadHash | FNV-1a 64（offset basis 1469598103934665603，prime 1099511628211），覆盖全部记录字节 |
| 36 | uint32 | Reserved | 0 |
| 40+12r | uint32 | VertexIndex | 严格升序，<17986 |
| +4 | uint8[4] | Joint[4] | 关节槽 0..76；仅 W>0 的槽必须 <77 |
| +8 | uint8[4] | Weight[4] | 权重和必须 ==255；量化后第 0 项>0 |

当前文件：SHA-256 `3a05de667e9dd55735e4bf452235035b8b89329ec2746d246f8049e4016b5a19`；PayloadHash `7636393683986182149`；index 0..2595；`Robe_Body` 中 1,008 个（行 0–13 及下摆对应部分；z=100 以上不动），饰片 300 个（16 条 Fray 128 + `Robe_Patch_L` 42 + 其 Stitch 44 + `Robe_Patch_Back` 42 + 其 Stitch 44）。

## 3. C++ 加载器（`ThreeBodyBoWardrobe.inl` 纯插入 136 行）

新增内容（详见 `Patches/01_...patch`）：

1. `#include "Misc/FileHelper.h"`、`#include "Misc/Paths.h"`（CoreMinimal 已带其余类型）。
2. `namespace Internal` 中 5 个只读/纯函数：`ReadU32LE`、`ReadU64LE`、`Fnv1a64`、`TryApplyWeightOverride`，以及 4 个 `static const` 常量（相对路径 `Chaoge/Wardrobe/BoGarmentFit/bo_garment_weights_v1.bin`、版本、头/记录尺寸）——与原有 `MaterialPath/VertexRecordBytes/...` 同风格，无静态可变状态。
3. `Init()` 内、`BoneIndex` 解析与 `MissingSlots` 检查之后、原逐顶点关节槽合法性校验之前调用：

```cpp
bool bWeightOverrideFile = false;
FString WeightOverrideDetail;
const bool bWeightOverrideApplied = TryApplyWeightOverride(Verts, N, ThreeBodyWardrobeData::NumJointSlots, bWeightOverrideFile, WeightOverrideDetail);
// 日志：ThreeBodyWardrobe: WEIGHT_OVERRIDE applied records=1308 path=...
//       ThreeBodyWardrobe: WEIGHT_OVERRIDE absent ...; keeping embedded baseline weights
//       ThreeBodyWardrobe: WEIGHT_OVERRIDE rejected <reason> ...; keeping embedded baseline weights
```

**安全语义**：

- 文件路径由 `FPaths::ProjectContentDir()` 拼接；`FFileHelper::LoadFileToArray` 只读；文件不存在 → 不告警（Info 日志），保持内嵌基线权重。
- 校验顺序：长度/魔数 → 版本/顶点数/槽数/记录尺寸/总长度 → FNV-1a → 记录索引严格升序且在范围内 → 权重和=255 → 有效槽 <77。**两遍**：全部校验通过后才写 `Verts[i].J/W`，任一失败零写入并打 `Warning`（原子回退）。
- 覆写只作用于已解码到内存的 `FBoVertex.J/W`；随后原有逻辑照常进行 `BoneIndex` 映射与 `SkinM = InvRefM[B] * Pose[B].ToMatrixWithScale()` 蒙皮；`WeightSum==0` 预检查在覆写前执行、覆写记录自身校验 sum=255，故不会绕过。
- 生命周期：无新增成员变量、无新增 UObject/反射/持久结构、无静态容器/单例/析构；不依赖 PIE 结束清理；删除/改名数据文件后下一次 `AttachToBo` 自动使用内嵌基线权重（**无需重编译**）。
- 兼容性：补丁不触碰 CompanionFlow 补丁 01（`ThreeBodyWorldDirectorFollower.inl`）；与补丁 02 的 5 个 hunk 区段（结构体字段、Init 末尾委托注册/日志、Tick、OnBoneTransformsFinalized、Shutdown）全部错开，可任意顺序应用（`Reports/patch_replay.json` 验证）。
- 与同帧刷新协同：权重加载只发生在 `Init()`；`UpdateCloth` 使用相同的 `Verts[i].J/W` 与 `SkinM`，因此无论 30Hz Ticker 还是 `OnBoneTransformsFinalized` 每帧刷新，衣层姿态与身体同帧且权重一致。

## 4. 后处理参数与依据（`build_garment_fit.py` 顶部常量）

| 参数 | 值 | 依据 |
|---|---|---|
| 传递源 | 真实 Bo 身体 LOD1 腿管 2×126 顶点 / 416 三角 | 实机显示 LOD1；无躯干/髋；LOD0 主权重为衣层不存在的辅助骨 |
| 源权重保留骨 | `thigh_l, thigh_r, calf_l, calf_r, pelvis` | 衣层 77 槽内存在；避免 hem 绑到 `foot/ball` 滚动骨；源网格踝底最多丢弃 0.41 权重（位于 z≈8.4 踝环，目标裙摆最近采样 z≥16.5 不受影响，输出权重中 foot/ball=0） |
| Blender 映射 | `POLYINTERP_NEAREST`（最近面重心插值） | 与手写 numpy 原型逐顶点最大差 9.1e-7，权重确定性 |
| 网格平滑 | 2 次，α=0.4；29×72 拓扑（列循环/行夹紧） | 1 次跨中心线混合仍偏硬；6 次会把膝区 thigh/calf 过度摊平并造成背面穿出；2 次在中心线约 2 列形成平滑过渡且各侧保持 ~99% 同侧跟随 |
| 腰部混合 | z≤84 全传递；84–100cm smoothstep；z≥100 保持原字节 | 让裙身随腿，同时腰带/腰布/骨盆过渡保持原状；改变顶点的最高 z=97.5 |
| 饰片绑定 | 最近 `Robe_Body` 三角重心插值（29×72 最终权重）+ 高度混合 | 补丁/缝线/破边与袍面同步，不撕裂不脱节 |
| 量化 | top-4，权重和=255，最大项吸收舍入残差，稳定排序 | 与 4 骨 LBS 数据格式一致（`uint8 J[4]/W[4]`） |
| 权重统计结果 | 侧向同侧跟随 0.415→0.991；下摆 z<40cm 腿骨 59.0%→100%；膝区腿骨 43.0%→100%；腰区非腿混合保持 | 见 `Reports/build_report.json`、`offline_report.json` |

## 5. 调参（无需重编译，改数据文件即可）

- **快速 A/B/禁用**：移除或改名 `Content/Chaoge/Wardrobe/BoGarmentFit/bo_garment_weights_v1.bin`，重进 PIE → `WEIGHT_OVERRIDE absent`，回到内嵌基线权重；放回即恢复（无需改源/编译）。
- **想调整静止开衩露肤幅度**（若 PIE 目检认为右前开衩覆盖过多/过少）：修改 `build_garment_fit.py` 常量后重跑生成器（会自动重写候选 `.bin`/补丁，重新安装数据文件即可，无需再编译加载器）：
  - `WAIST_Z_LO_CM` / `WAIST_Z_HI_CM`：整体裙身传递上下界（默认 84/100）。
  - `SMOOTH_ITERS` / `SMOOTH_ALPHA`：中心线/膝弯过渡柔和度（默认 2 / 0.4）。
  - `SOURCE_BONES`：保持只含大腿/小腿/骨盆，不建议加入 foot/ball（会让下摆随脚踝滚动）。
  - 如需局部保留开衩边缘旧权重，可在 `build_garment_fit.py` 4b 附近对 `Robe_Body` 指定列/扇区增加 `t_blend` 下限（仅作用于开衩两侧窄带、保留 z<55 小腿跟随），改完必须重跑 `verify_garment_fit.py` 的 ID 渲染断言（尤其 `run_a/run_b` 正面与 `spawn` 3q_fr 开衩可见性）。
- **调整后校验**：`python -B Stage\Characters\BoGarmentFit\Tools\BoGarmentFit\build_garment_fit.py`（约 4s）→ `python -B Stage\Characters\BoGarmentFit\Tools\BoGarmentFit\verify_garment_fit.py`（约 2–3 分钟，含 Blender CPU 证据渲染；快速迭代可加 `--skip-previews` 或 `--skip-renders`）。注意：重跑 build 要求工程当前 `Source/ThreeBody/ThreeBodyBoWardrobe.inl` 仍与 `Baseline/` 一致；若已安装，先用 `install_bo_garmentfit.py --restore-backup <备份>` 还原再重建。

## 6. 重建命令

```powershell
# Blender 路径默认 E:\Blender\blender.exe，可用 --blender 覆盖
python -B Stage\Characters\BoGarmentFit\Tools\BoGarmentFit\build_garment_fit.py
python -B Stage\Characters\BoGarmentFit\Tools\BoGarmentFit\verify_garment_fit.py
```

生成器会覆盖 `Stage/Characters/BoGarmentFit/Content/.../bo_garment_weights_v1.bin`、`Candidate/`、`Patches/`、`Baseline/`（仅首次创建）、`Reports/build_report.json` 与 `weight_override_manifest.json`；不会写 `Source/`、`Content/`、`Config/`、`Tools/`、`Stage/Animation/CompanionFlow/`。

## 7. 离线校验器覆盖内容（`Reports/offline_report.json`）

1. 基线与 20 个只读控制/真实资产哈希未变；数据文件大小/SHA/头/FNV/记录数/权重和/槽合法性/改动范围（z<100 且仅长袍件）；7 类畸形数据被原子拒绝（截断/坏魔数/坏哈希/长度不符/权重和错/索引乱序）。
2. 候选与补丁静态检查：`BO_FIT_FINAL` 矩阵顺序唯一保留；补丁纯插入 136 行；新增行无反射宏/静态可变容器/结构体字段/`new`/`delete`/LBS/时序修改；引擎 5.9 头文件存在 `FFileHelper::LoadFileToArray` 与 `FPaths::ProjectContentDir`；括号平衡；合并候选保留 CompanionFlow 委托与同帧 `UpdateCloth`。
3. `git apply` 沙箱回放 5 种场景（独立；CF02→本补丁；本补丁→CF02；CF combined→本补丁；本补丁 02 应用于 CF 候选）全部逐字节等于候选。
4. 安装器沙箱：dry-run 不写；`--apply` 安装独立候选+数据并生成备份；重复 apply 幂等不新增备份；`--restore-backup` 恢复源字节并删除新增数据；CompanionFlow 状态自动选合并候选并可回退；冲突源文件退出码 3 且零写入。
5. LBS 恒等性；11 姿态旧/新 ID 掩膜统计与断言；着色 before/after 预览与对比拼图。

## 8. 许可/来源

仅使用工程已有资产（Epic MetaHuman Bo 角色/骨架/身体资产、现有 Wardrobe 数据与脚本记录）与本机已安装 Blender 5.2.2 LTS；无新外部下载、无新第三方资产、无上传。

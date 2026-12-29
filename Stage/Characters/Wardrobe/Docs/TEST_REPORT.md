# 实测与未测报告（Bo 服饰与青铜短剑）

- 报告整理：2026-12-21
- 执行范围：仅 `ChaogeUE5/Stage/Characters/Wardrobe/`；未写 `Source/`、`Config/`、`.uproject`、`Content/`；未启动/操作 `UnrealEditor.exe` 或其他进程；未改系统；未下载额外软件；未购买、未委派；未向外部上传项目/小说/截图。
- 主要本机工具：`E:\Blender\blender.exe` 5.2.2 LTS（后台 `-b --factory-startup`，Cycles CPU）、系统 Python 3.14 + numpy/Pillow、引擎随附 UE 5.9 头文件/插件源码（只读）。
- 只读输入：
  - `ChaogeUE5/Docs/CAST_REFERENCE.md`（尤其 §3.2 追随者、§5 验收/红线）
  - `ChaogeUE5/Content/Chaoge/Cast/MHC_Bo_Candidate.uasset`（另一会话正在组装；本轮仅早期只读探测过文件头/大小，后续未触碰；最终保持存在）
  - `ChaogeUE5/Content/Chaoge/Cast/MH_Bo_Optimized/...`（另一会话 19:56 落盘的成品只读资产，确认 `SKM_BHC...`、骨架/默认服装路径与 `metahuman_base_skel` 342 骨）
  - `ChaogeUE5/Saved/ResidentReview/mhc_step7_verify_bp_bones.json`（另一会话 20:00 只读核验日志：Bo 成品骨架 67 根唯一骨的组件空间位置/旋转，导出摘要见 `Docs/bo_skeleton_landmarks.json`）
  - `ChaogeUE5/Saved/ResidentReview/mhc_bo_preview_rigged_textured.png`（只读目视：宽脸厚实体格，因此选用偏壮男性身体代理 `m_med_ovw.dna`，未按参考文档建议的“清瘦”刻板处理）
  - 引擎 `MetaHumanCharacter/Content/Optional/Body/FixedCompatibility/m_med_ovw.dna`、`Defs`/DNA 格式公开文档/UE 5.9 头文件（只读）。

## 1. 已实测（在本机离线执行）

### 1.1 DNA 解析与真实身体/骨架

| 项目 | 实测结果 |
|---|---|
| `Scripts/dna_v25.py` | 成功解析 MetaHuman DNA v2.5.0 分块表（9 层）与 `desc/defn/geom`；修正了面索引必须经 `layouts[0]` 映射到顶点（直接使用会越界导致 Cycles 崩溃，修复后正常） |
| `m_med_ovw.dna` 真实拓扑 | 54,412 顶点、54,410 个四边面（108,820 三角）、342 关节、4 级 LOD；逐顶点权重按 DNA 继承 |
| Bo 实测骨架标定 | 从只读日志取 Bo 组件空间关节位置：骨盆 (0, 2.626, 91.482) cm、头顶骨 (0, 1.668, 163.136) cm、左肩 19.544/-1.845/144.127 cm 等；对 `m_med_ovw` 作平滑轴向/横向标定后，身高 173.8 → **182.9 cm**（含头骨上方几何；模型代理），所有 21 个标定点源/目标残差由构造精确满足（水平镜像补全右侧） |
| 第一版拟合失败与修正 | RBF 在密集头/颈/肩 landmark 上外推导致肩臂被拉向头部（预览发现），弃用；改为轴向分段线性 + 侧向平滑放大，复核预览正常 |

### 1.2 建模、降面与导出

| 项目 | 实测结果 |
|---|---|
| Blender 后台构建 | `build_bo_wardrobe.py`（Cycles 不可用 Eevee：本机 OpenGL 驱动 `atio6axx.dll` 访问冲突；改 Cycles CPU 且关闭 OIDN 去噪后稳定） |
| 服装/道具部件 | 145 个部件，单一合并网格；**17,986 顶点 / 31,695 三角**（导出剔除 251 个零/近零面积或重复索引三角后） |
| 贴体壳降面 | 仅用于生成贴体壳（裹缠/靴）的副本身体 Decimate 0.34：54,412→18,501 顶点、108,820→36,998 三角；权重仍从完整身体表面 BVH 传递；贴体壳顶点/穿模统计见 1.3 |
| 部件清单（摘要） | 长袍袍身/16 磨破须/4 交领带/2 补丁+缝线/左右袖+10 袖须；斗篷袍身/12 垂须/卷领/青铜扣（底+环+凸钉）；兽皮披肩/27 毛簇/斜皮绑带+4 铆钉；前臂裹缠×2/小腿裹缠×2/旧靴×2+踝带+铜钉；腰带 3 层/腰结+缠带+2 垂带+4 须/皮腰带+5 带环+尾带/铜框扣 4 件；皮囊体+翻盖+铜钉+挂环；火镰皮环+钢圈+C 形锻铁+燧石；剑鞘身+喉箍+中箍+鞘尾+2 吊带+2 皮箍+2 连接皮条；剑护手+剑箍+露刃+握柄+双铜箍+圆首+双面钉；独立全剑 GLB 额外含 33 cm 叶形宽短剑身（含 2 处缺刃）与全部护手/握柄件 |
| 运行时数据导出 | `export_bo_runtime.py`：26 B/顶点 × 17,986 + uint16 三角 × 31,695 = **657,806 B**；写入 Base64 后 `ChaogeBoWardrobeData.inl` **912,417 B**；77 个使用中的关节槽；从 `.inl` 文本解码回来的字节与原始逐字节一致（断言通过） |
| 顶点量化校验 | 权重 uint8 和 17,986/17,986 个顶点 = 255（运行时 /255 = 1.0）；关节槽最大 76 < 77；索引最大 17,985；UV ∈ [0,1]；无退化三角；ProceduralMesh 绕序与顶点法线一致率 **99.99%**（4 个极小面积面因平滑法线相消被标为不一致，不影响轮廓/剔除） |
| GLB 导出 | `Bo_Follower_Outfit.glb` 2,836,912 B；`Bo_BronzeSword.glb` 2,005,868 B（均内嵌 JPEG 图集；Blender 警告活动顶点色未写入 GLB，运行时 `.inl` 数据包含顶点色） |

### 1.3 贴合/穿模检查（对 Bo 标定真实 MetaHuman 身体代理表面）

以 BVH 最近点 + 法线方向计算有符号距离（正值=在体外；负值=进入体内），单位 cm；完整明细见 `Docs/validation_metrics.json`。

| 部件 | 进入体内 >5 mm 的顶点比例 | 最小/5% 分位 (cm) | 说明 |
|---|---|---|---|
| 长袍袍身 | 3.3% | -3.81 / +0.72 | 肩坡、开衩内折等被衣层/斗篷遮挡区 |
| 短斗篷袍身 | 7.5% | -5.39 / -1.53 | 肩颈/腋下贴体区，位于兽皮与卷领下；预览未见外穿 |
| 卷领 | 10.9% | -1.36 / -0.89 | 从早期 23.6%/-5.03cm 调整贴颈轮廓后改善；剩余为贴颈内侧 |
| 兽皮披肩 | 7.5% | -4.99 / -1.15 | 右肩/背与斗篷/肩颈接触区；外部毛面中位 +4.79cm |
| 前臂/小腿裹缠 | **0%**（四项） | 最小 +0.66 ~ +0.74 | 全贴合壳在代理表面外 6.6–9.0 mm |
| 旧靴 | 5.5% | -0.60 / -0.51 | 仅鞋底/趾端贴入 ≤6 mm，属可接受贴身 |
| 腰带/布腰带/皮囊/剑鞘/护手/握柄/兽皮绑带 | **0%** | 最小 +1.32 ~ +8.61 | 均位于代理表面外 |
| 毛簇/袖口须/斗篷垂须小件 | 少数 12–38% | 最小 -3.07 | 垂须与毛簇为贴体下垂/翻卷造型，部分尖端回贴身体/外层；不影响主体外轮廓 |

### 1.4 运行时数据 LBS 数值测试（Python 复现 `.inl` 同一公式与量化记录）

| 项目 | 实测结果 |
|---|---|
| 绑定姿态恒等 | 合成 77 槽参考变换，令 `Pose = Ref`：位置最大误差 **7.72e-6 cm**；法线最大误差 5.1e-3 |
| 合成旋转姿态 | 8 个槽施加 22° 随机轴旋转，其余保持：全部有限无 NaN；平均位移 2.56 cm（说明权重/矩阵方向生效） |
| 权重归一 | 最小/最大 1.0 / 1.0 |

### 1.5 贴图与图集

| 项目 | 实测结果 |
|---|---|
| 源贴图 | 5 组 × 4 张 1K JPG（共 20 张、12.8 MB），`sources.json` 记录全部 SHA-256，逐个文件重算一致（check 通过） |
| 图集 | BC 2048×2048 RGB、N(DX) 2048×2048、N_GL 2048×2048、ORM 2048×2048；8 个分区像素方差均 > 13（非空区）；`make_texture_atlas.py` 17 s 内完成 |
| 图集处理 | 颜色重映射/平铺/程序化噪声/土尘/铜绿斑块/金属度与粗糙度联动；UE 法线翻转 G 为 DirectX；输出体积 BC 9.24MB + N 3.79MB + N_GL 3.79MB + ORM 6.23MB + 预览 0.35MB |

### 1.6 材质导入脚本（离线/mock）

| 项目 | 实测结果 |
|---|---|
| 语法 | `py_compile` 通过 |
| mock 流程（**非真实 UE**） | 用本地伪 `unreal` 模块（伪 `EditorAssetLibrary / AssetTools / MaterialEditingLibrary / AssetImportTask`）执行 `main()`：成功导入 3 张图集并创建 15 个材质表达式节点的 `M_BoWardrobe`，贴图参数名 `BaseColorTex / NormalTex / OrmTex`；mock 生成的报告已删除，不冒充真实 UE 记录 |
| 真实 UE | **未运行**（见 §2） |

### 1.7 静态/一致性质检与预览

| 项目 | 实测结果 |
|---|---|
| `check_wardrobe_assets.py` | **44 项全部通过、0 错误、0 警告**（文件/图集尺寸与分区方差/来源哈希/运行时记录/关节槽/退化面/绕序/括号平衡/关键 API 标记/GLB/py_compile/mock 流程）；结果在 `Docs/check_report.json` |
| 成品预览 | Cycles CPU 56 采样 920×1200 共 6 视图（`Docs/preview/01..06.jpg` + `00_contact_sheet.jpg`）；每张约 5–25 s；已目检确认整体轮廓、层次、材质、开衩、腰带、皮囊、火镰、剑与鞘、裹缠、补丁可读 |
| 资料体积 | 清理临时文件后 55 文件 / 42.46 MB（含 20 张源贴图、6 预览、2 GLB、2 运行时 `.inl`、全部脚本和报告；`ASSET_MANIFEST.json` 生成后为 56 文件约 42.5 MB） |

## 2. 未测与原因（必须由集成方实机复核）

| 未测项 | 原因 | 风险/建议复核 |
|---|---|---|
| **UE C++ 编译 / Live Coding / UHT** | 硬约束：不可改 `Source/`、不可操作编辑器/另启进程、不可改系统；`.inl` 只在 Stage | 已逐项对照本机 UE 5.9 头文件：`UProceduralMeshComponent::CreateMeshSection_LinearColor` / `UpdateMeshSection_LinearColor`、`SetBoundsScale`、`FTSTicker::GetCoreTicker().AddTicker(tchar*, delay, TUniqueFunction<bool(float)>&&)`、`GetComponentSpaceTransforms`、`GetRefBonePose`、`GetParentIndex`、`Initialize` of `TWeakObjectPtr` 等。首次合入若报错，最可能是日志格式串/格式参数或 `TSharedPtr` 转换的编译细节；按报错点修正即可，数据文件无需动 |
| **`import_bo_wardrobe_ue.py` 在真实 UE 编辑器运行** | 同为约束；只做 mock 流程 | 复核 `Docs/import_bo_wardrobe_report.json`。`GraphBuilder` 的引脚名解析沿用工程 `Stage/World/SurfaceNext` 验证过的写法；即使材质失败，`.inl` 仍可用 `BasicShapeMaterial` 显示几何（无贴图）。重跑前如贴图已存在，脚本当前复用旧资产而非覆盖 |
| **真实 Bo 骨架下逐帧 LBS 与观感** | 未启动 PIE/独立游戏；数据测试是合成骨架变换 | 重点看：A-pose→Idle/Walk 时袖/袖口须/腰带剑鞘/兽皮/斗篷的形变；肩、腋、胯、膝是否穿插；蹲行/C 段大动作是否出现鞘/囊穿腿；如穿插按 `INTEGRATION.md §7` 调整或重生成 |
| **真实 Bo 体表 vs 代理体表** | 未逆向压缩的 `MHC_Bo_Optimized/Body/SKM_..._DNA.uasset`，也未读取运行时 Bo 顶点；用真实同源 MetaHuman 男性偏壮 DNA（`m_med_ovw.dna`）按 Bo 67 个主骨实测位置标定 | 若 Bo 实际腰腹/上臂/肩宽与 `m_med_ovw` 有差，袍/斗篷可能局部贴入；可用 `Builder` 调整对应 `ease/offsets` 并重导。真实 Bo 脸/头/发型/默认体态未在本目录改变 |
| **默认白 T 恤/短裤隐藏** | 属另一会话的 Bo 装配体；不触碰其资产 | 必须由集成方隐藏 `MHC_Bo_Candidate_Outfits`/对应组件，否则默认白衣可能从领口露出（见 `INTEGRATION.md §2.1`） |
| **帧耗时/显存** | 无 UE 进程 | 预估：1 Draw Call、31,695 三角，CPU 每帧最多 17,986×4 次矩阵位置+法线变换（30Hz 节流），每次 `UpdateMeshSection` 提交约 18k 顶点属性；实际 GPU/渲染线程耗时未测。可调 `SetUpdateRateHz`、`SetPaused`、`SetVisible` |
| **可选出鞘手持/动画** | 范围仅服饰与腰挂；无角色动画/武器系统接口 | 提供独立 `Bo_BronzeSword.glb`（护手原点，刃 +Z）与完整剑几何生成函数；运行时只包含右腰挂带鞘短剑（剑身藏于鞘内）与可见露刃段，不自动切换到手持，不修改原角色动画 |
| **贴图/材质在 UE 中的最终 PBR 观感** | 未在 UE 渲染；预览为 Blender Cycles（AgX） | 注意 UE 图集法线已是 DX，无需再翻转 G；顶点色为线性乘子，材质 `bSRGBConversion=false`；若整体偏亮/偏暗可调材质 `AO floor 0.62` 或 tiling 图集重生成 |
| **Bo 头发/刘海改造** | CAST_REFERENCE 建议“降低现代侧分刘海”，但属头部/发型（Groom）而非服饰，本目录不造头/发/身体 | 保留原 Bo 头发/眉毛/胡须装饰由角色会话处理；本方案未修改毛发生成资产 |
| **皮卷/火镰使用逻辑** | 皮卷为另一个道具/玩法系统；火镰只做腰挂视觉资产 | 本目录不含皮卷网格/绳结/复苏逻辑；不把皮卷当燃料/食物/商品等演出红线由玩法/过场遵守 |

## 3. 与 `CAST_REFERENCE.md` 的对应与取舍

| 参考要求 | 本方案对应 |
|---|---|
| `【原】` 追随者同样穿破烂长袍、裹肮脏兽皮、带又宽又短的青铜剑 | 灰麻长袍（破边/破袖/垂须/补丁）、右肩背脏毛皮披肩（毛簇/撕口）、约 50 cm 宽叶短剑/暗哑青铜+铜绿+缺刃，右腰挂鞘 |
| `【案】` 灰紫短斗篷 `#6D6176`、灰麻长袍 `#8A7A66`、暗褐兽皮 `#4F4338`、锈红腰带 `#7B4A36`；右肩兽皮遮部分斗篷；整体比周文王冷、比海人灰暗 | 图集 tile 0/1/2/5 按这些色值压制；兽皮覆盖右肩至右背并压住灰紫斗篷；无鲜亮锦缎/金饰；三人剪影/配色可区分 |
| 前臂与小腿旧布裹缠、软底旧靴 | 贴体布裹壳（前臂 2 + 小腿 2）+ 软底皮靴（靴壳+踝带+铜钉） |
| 火镰与小皮囊挂腰带 | 左前腰锻铁 C 形火镰+钢圈+燧石+皮环；左后腰立体皮囊（翻盖+铜钉） |
| 不加盔甲、头盔、玉冠、鲜亮锦缎；不是周文王 | 无甲/盔/冠；剑较周文王设定略轻小（约 50 cm、33 cm 刃）；仅制作追随者服饰，不改周文王/海人 |
| `【猜】` 表观 22–32 岁、清瘦灵活 | 选角属于脸/身体；本方案依据真实 Bo 实装预览的厚实体格（圆脸宽肩）采用偏壮代理并留足袖围/腰围，不把衣服做成瘦削人台；如实机 Bo 更瘦可在代理中调整 |
| 献历/画卦/不拿实体万年历/书卷/日晷 | 服饰无书卷/历书/日晷/木箱（木箱为周文王专属，本目录不涉及） |

## 4. 复现命令与结果文件

```powershell
# 图集（约 17 s）
python ChaogeUE5\Stage\Characters\Wardrobe\Scripts\make_texture_atlas.py
# 运行时数据 .inl（约 9 s）
& E:\Blender\blender.exe -b --factory-startup --python ChaogeUE5\Stage\Characters\Wardrobe\Scripts\export_bo_runtime.py
# 成品预览 + GLB（约 122 s，Cycles CPU）
& E:\Blender\blender.exe -b --factory-startup --python ChaogeUE5\Stage\Characters\Wardrobe\Scripts\render_bo_wardrobe.py
# LBS/穿模验证（约 25 s）
& E:\Blender\blender.exe -b --factory-startup --python ChaogeUE5\Stage\Characters\Wardrobe\Scripts\validate_wardrobe.py
# 静态/模拟质检（0 错误）
python ChaogeUE5\Stage\Characters\Wardrobe\Scripts\check_wardrobe_assets.py
# 清单哈希
python ChaogeUE5\Stage\Characters\Wardrobe\Scripts\make_manifest.py
```

结果文件：`Docs/runtime_data_report.json`、`Docs/validation_metrics.json`、`Docs/check_report.json`、`Docs/texture_atlas_layout.json`、`Docs/ASSET_MANIFEST.json`。

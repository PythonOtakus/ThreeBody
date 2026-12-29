# 预览、质控与性能预算（RENDERS & QA）

> 全部渲染为 **Blender 5.2.2 LTS 后台 `--factory-startup -t 4`、Cycles CPU** 离线预览；未使用 GPU 渲染、未启动 UE。调度追加保护期间未发起新渲染/重内存任务、未终止任何 Blender；`Saved/RecoveryWen/RESTORED.md` 落盘且 `ASSEMBLY_ACTIVE.flag` 不存在后，等待到无其它 Blender 占用的空档，错峰完成最终重建（28.4 s）与四张 1440×900 / 28 spp 最终渲染（20:46:27–20:51:53，退出码 0）。

## 1. 预览产物

最终成品预览位于 `Exports/Previews/`（均为 **1440×900 PNG、Cycles CPU 28 spp + OIDN**，文件哈希见 `Exports/MANIFEST.json`）：

| 文件 | 机位/内容 | 说明 |
|---|---|---|
| `01_day_side_3q.png` | 白天、洞门对角 3/4 远景（**两面塔坡 + 角脊 + 底层小洞门/岩翼**） | 暖白低角度斜阳+冷天光补光；验证“不是单一三角形”的完整体量与分面明暗 |
| `02_night_side_3q.png` | 寒夜、低机位两面大远景 | 冷蓝月光掠射+稀疏星空（equirect 预览底图），近黑山体轮廓+暖小洞门/火光；保留石材反光 |
| `03_portal_close_dusk.png` | 近距洞门成品（蓝调暮光+暖火光） | 重砌门房、氧化青铜承重垫块/狗骨拉结/榫键/护角、裂损过梁、磨耗踏步/门槛、两侧扫描岩垫坡入画；可见隧道真实内壁与远端纵深 |
| `04_tunnel_interior.png` | 隧道内视（2.25 m 处沿 +X 望向 46 m 端环） | 真实石壁/叠涩肩/顶板/铺石地面与火把光池，证明非贴图假洞 |
| `Sky_Night_Equirect.png` | 夜景预览用 2048×1024 星空环境底图 | **仅预览环境**，非交付贴图、不在 FBX/UE 清单 |

- 最终渲染实际命令（已执行，**必须使用绝对输出路径**；`Build/render_final.log`）：
  ```powershell
  & 'E:\Blender\blender.exe' -b --factory-startup -t 4 -P 'E:\Projects\ThreeBody\Stage\World\PalaceArt\Scripts\blender_render_previews.py' -- --out 'E:\Projects\ThreeBody\Stage\World\PalaceArt\Exports\Previews' --shots day,night,portal,tunnel --samples 28 --width 1440 --height 900
  ```
- 最终出图耗时（4 线程 CPU）：day 49.1 s / night 54.4 s / portal 93.1 s / tunnel 128.5 s；文件字节 1,420,855 / 1,363,893 / 1,724,069 / 2,095,915，落盘时间 20:47:18 / 20:48:12 / 20:49:45 / 20:51:53。
- 迭代记录：`Build/preview_tests*` 为调光/几何检查过程图（非最终交付）；`Build/preview_final_check` 为最终相机/新垫坡 960×600/12 spp 复核；`Build/render_*.log` 为对应日志。
- 只读视觉参照：`Web/docs/media/chaoge/arrival.png`（深蓝黑双坡面金字塔、底部暖橙小洞门；未复制进交付目录）。

## 2. 美术验收反馈 → 已落实改动（真实更新于模型/FBX/贴图）

| 反馈 | 本目录落实 |
|---|---|
| 直矩形金色浮块、无纹理新铜 | 删除长横金带与 6 块大金板；改为承重垫块+牛腿鼻、跨过梁裂缝的两道狗骨拉结、左右墩身榫形拉结键、窄护角；全部使用 1K 氧化青铜 PBR（铜绿 17.2%、烟熏 10.6%、拉丝/粗糙度/金属度/法线），并嵌入/紧贴石面 |
| 斜划纹重复、尺度不一 | 统一世界尺度（Basalt 4.0 m、Aged 3.4 m、Tunnel 3.2 m、Floor 3.4 m、Bronze 1.2 m）；每块随机 0/90/180/270° UV 旋转+偏移；大尺度下块面只截取扫描贴图局部 |
| 法线噪点过强、近景像现代砌块 | 法线切向强度烘焙降至 0.60–0.72；所有砌块加入几何崩角/崩边（chips），踏步/门槛加磨耗与缺角；门槛/过梁分块不对称并留真实裂缝 |
| 门房与山体衔接不稳、需岩块垫坡 | 新增两侧各 2 块阶梯扶壁（W1/W2）伸入塔脚；贴门侧扫描垫坡：左 `rock_face_02`（3 处实例，含贴门侧高 3.26 m 的垫坡巨石）、右 `namaqualand_boulder_04`（2 处实例，含贴门侧巨石），另 12 块半埋碎屑；全部 z<0 埋入地面，不漂浮、不占中央步道/守卫区；最终洞门近景左右两侧均可见扫描岩体与扶壁 |
| 塔体随机亮色补丁 | 塔面砌石 100% 改用 `M_Palace_Basalt`；退台压顶/收边与基座混用约 38% `M_Palace_Aged`（低对比旧化差异，非亮色补丁），远景干净统一 |
| 两面大远景、低机位、暖小洞口 | 白天/夜晚相机移至洞门对角 3/4 低机位（可同时看到左右两面塔坡与角脊），洞门居中底部暖光；夜景使用暗蓝背景+掠射月光+稀疏星空 |

## 3. 自动校验结果（`Build/verify_report.json` / `Build/build_report.json`）

| 检查 | 结果 |
|---|---|
| 受保护文件（15 个：生成数据、导演 cpp/h、CAST_REFERENCE、DATA_FORMAT、DARK_RUINS、FAB 清单、Web 策划/地图、AGENTS、uproject、OpenEditor.ps1、第 7/8 章本地原文） | **0 改动 / 0 缺失**（SHA-256 全同） |
| 四角复算 | 4/4 命中官方坐标，最大误差 **0.000000 m** |
| 顶点/塔高 | 局部 (57.943593, 0, 104.0) → 世界 (676, -208, 141.6)，误差 0；轴夹角校验 1.000000 |
| 洞门/隧道 LOD0 净空 AABB 校验 | **PASS，0 违规**（洞口 3.05×1.68 m、隧道下段 3.05×2.10 m、上段中心 2.56×0.52 m、端环保持开口） |
| FBX 二进制文件 | **12/12** 有效 `Kaydara FBX Binary` 头，含 9 个渲染 LOD FBX + 1 个 LOD3 + 2 个碰撞 FBX；大小与 SHA-256 记录在 verify_report |
| 贴图完整性 | `texture_manifest.json` 中所有交付贴图存在；`texture_manifest` 无缺失（6 套使用中扫描岩） |
| 最终预览文件 | `verify_report.json → checks.previews_final_ok=true`：4 张最终图均存在且 PNG IHDR 为 1440×900（天空 equirect 2048×1024 仅预览） |
| 恢复期保护标记（校验时快照） | `RESTORED.md` 存在、`ASSEMBLY_ACTIVE.flag` 不存在；本任务未触碰 UE |
| 本地回滚演练 | `rollback_drill_report.json`：`pass=true`，仅沙箱自有目录被移除，父目录保留，真实交付未动 |
| 临时路径清理 | `C:\Stage` 不存在（早期预览误落 2 张测试图已迁回/删除） |

### 3.1 三角数与 LOD

| 资产 | LOD0 | LOD1 | LOD2 | LOD3 |
|---|---:|---:|---:|---:|
| `SM_Palace_BlackPyramid` | 135,794 | 36,718 | 17,974 | 2,026 |
| `SM_Palace_GateTunnel` | 50,844 | 12,316 | 336 | — |
| `SM_Palace_GateFlanks` | 111,353 | 41,791 | 8,443 | — |
| **合计** | **297,991** | **90,825** | **26,753** | 2,026 |
| 碰撞 | 塔 228 三角（布尔留洞） + 门/隧道 17 盒 204 三角 | | | |

- FBX 体积：LOD0 合计约 9.16 MB（塔 3.99 MB、门 1.22 MB、岩翼 3.95 MB）；LOD1/2 更小。
- 4GB 显存：LOD0 约 29.8 万三角 + 2K 压缩贴图约 128 MB + 碰撞 432 三角，预算宽裕；LOD1 总 9.1 万、LOD2 总 2.7 万三角适合中远景；不启用 Nanite 也可运行。门/隧道/岩翼仅在 G 140 m 内显示（补丁草稿 Tick 逻辑），A–B 不渲染。

### 3.2 几何/贴图规模

| 网格 | 放置块/实例计数 | 主要来源 |
|---|---:|---|
| 塔 LOD0 | 8,225 个砌块/模板 + 芯壳（含裙边、9 段、退台压顶/收边/裙边块、坡面 Ashlar、顶石） | 程序化砌筑（无贴图假平面，真实独立块体+暗芯） |
| 门/隧道 LOD0 | 511 块/盒（约 24 块高精度门房石、2 块 cuts=6 过梁、隧道墙/叠涩/顶板/铺石/端环、氧化青铜件） | 程序化砌筑 + 氧化青铜 PBR |
| 岩翼 LOD0 | 7 块大型真实扫描岩体（`cliff_01` 1、`rock_face_01` 1、`rock_face_02` 3、`boulder_04` 2；减面 0.18–0.50）+ 12 块真实扫描碎屑（`rock_09` 7、`rock_07` 5） | Poly Haven CC0 实扫 glTF 几何 + 2K 扫描贴图 |

## 4. 已知限制与待调度会话完成的实机项

1. **未在 UE 内导入/编译/PIE 验收**：FBX 坐标系/材质槽/LOD 追加/碰撞 `Use Complex as Simple` 等需按 `Docs/UE_IMPORT_PLAN.md` 在调度会话中实机复核；离线包围盒/对齐/净空/哈希/预览已通过。恢复日志（`Saved/RecoveryWen/RESTORED.md`）显示恢复编辑器曾因 UnrealSharp/.NET SDK 缺失停在提示态，本任务未触碰 UE，实机导入/补丁验收须由用户另行调度。
2. `Patches/01_ThreeBodyPalaceArt.inl` 为草稿，未编译；已做逻辑审查与补丁 dry-run（临时副本 `git apply --check/apply` 通过、原文件未改）。实机需注意：原 `BuildPyramidAndGate()` 被条件替换后，若 PalaceArt 资产缺失则完整回退；守卫/火把/碰撞进入新门房后的表现需 PIE 验证。
3. 最终图已按 1440×900 / 28 spp 落盘（非 32 spp；实际耗时约 5.4 min，兼顾恢复期低峰约定）；如需更高采样/更大尺寸，可按 §1 命令重跑，本目录 `.blend` 与渲染脚本已就绪。
4. 4GB 显存预算为静态核算（贴图尺寸/格式/三角数/无 VT/无 Nanite，压缩贴图约 128 MB）；真实显存占用与帧耗时需在 PIE 用 `stat GPU`/内存统计复核。
5. 远景预览地面/远山与星空为 Blender 预览布景，不导出 UE；到达 `arrival.png` 中的巨摆阵/人物/营地属于正式工程既有内容，不包含在本暂存资产范围，未在预览中搭建。
6. 预览为 Cycles 离线证明图，不是 UE 实机截图；光照观感可能与工程 PIE 低配渲染/现有天象系统略有差异，接入后以实机对照为准。

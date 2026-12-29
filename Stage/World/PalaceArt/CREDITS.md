# Credits / 素材来源与权属

> 本目录所有素材仅落入 `Stage/World/PalaceArt`。下方“实际使用”指最终可交付 `.blend` / FBX / 贴图 / 预览实际引用；未使用项仅保留于 `Source/` 供复核并明确标出。  
> 精确逐文件哈希与原始下载 URL 见 `Source/metadata/sources_manifest.json`。

## 1. 实际使用的 CC0 素材

### 1.1 ambientCG（CC0 1.0，无需署名）— PBR 岩石/铺石

| 素材名 | 来源页 | 许可 | 原始包 | 实际用途 |
|---|---|---|---|---|
| `Rock031` | https://ambientcg.com/a/Rock031 | CC0 1.0 | `Rock031_2K-PNG.zip` | 主黑玄武岩（金字塔/门房砌石/芯体底图）`M_Palace_Basalt`、`M_Palace_Core` |
| `Rock035` | https://ambientcg.com/a/Rock035 | CC0 1.0 | `Rock035_2K-PNG.zip` | 洞内石壁/叠涩/顶板/铺石洞段 `M_Palace_Tunnel` |
| `Rock062` | https://ambientcg.com/a/Rock062 | CC0 1.0 | `Rock062_2K-JPG.zip` | 旧化收边/退台压顶/垫坡基座辅材 `M_Palace_Aged` |
| `PavingStones127` | https://ambientcg.com/a/PavingStones127 | CC0 1.0 | `PavingStones127_2K-PNG.zip` | 门槛/踏步/前庭/隧道铺地 `M_Palace_Floor` |

### 1.2 Poly Haven（CC0 1.0，无需署名）— 真实扫描岩体（几何 + 2K 扫描贴图）

| 素材名 | 作者 | 来源页 | 实际用途 |
|---|---|---|---|
| `Namaqualand Cliff 01`（`namaqualand_cliff_01`） | Jenelle van Heerden, Rico Cilliers | https://polyhaven.com/a/namaqualand_cliff_01 | 门侧外翼主岩壁（减面扫描几何） |
| `Rock Face 01`（`rock_face_01`） | Dario Barresi | https://polyhaven.com/a/rock_face_01 | 门侧岩壁/垫坡（减面扫描几何） |
| `Rock Face 02`（`rock_face_02`） | Dario Barresi, Rico Cilliers | https://polyhaven.com/a/rock_face_02 | 门侧内层岩体 + 左门侧贴坡巨石（3 处，减面扫描几何） |
| `Namaqualand Boulder 04`（`namaqualand_boulder_04`） | Jenelle van Heerden | https://polyhaven.com/a/namaqualand_boulder_04 | 门侧主巨石 + 右门侧贴坡巨石（2 处，减面扫描几何） |
| `Rock 09`（`rock_09`） | Jenelle van Heerden | https://polyhaven.com/a/rock_09 | 门侧/垫坡脚 6 处真实扫描碎屑（缩放 1.8–2.7） |
| `Rock 07`（`rock_07`） | Jenelle van Heerden | https://polyhaven.com/a/rock_07 | 门侧/垫坡脚 4 处真实扫描碎石（缩放 1.25–1.55） |

> 所有扫描素材的原始 UV0 保留；仅做 2K 贴图暗色冷调校准、ARM 拆分、法线减强度烘焙与 LOD 减面。扫描岩翼**不参与碰撞**、不占主通道/守卫区。

### 1.3 本任务原创（无需第三方许可）

| 项 | 说明 | 路径 |
|---|---|---|
| 黑塔/门房/隧道程序化砌石生成器、模板、LOD、碰撞、UV 规范、绑定清单 | 本任务原创离线代码与几何；仅加载/排布 CC0 实物素材并程序化砌筑细化 | `Scripts/blender_build_palace.py`、`Exports/*.fbx`、`Blender/Chaoge_PalaceArt.blend` |
| 氧化青铜 PBR 贴图组 | 本任务原创确定性生成（numpy FFT 噪声：铜绿、烟熏、拉丝、粗糙度、金属度、法线），非第三方素材 | `Exports/Textures/Bronze/`、`Source/metadata/bronze_generation.json` |
| 夜景 equirect 星空背景 | 仅 Blender 预览用，不进入 FBX/游戏 | `Exports/Previews/Sky_Night_Equirect.png` |

## 2. 已获取/评估但最终未使用的素材（不计入成品依赖）

| 素材 | 来源 / 状态 | 未使用原因 |
|---|---|---|
| `Rock063`（ambientCG CC0，`Rock063_2K-PNG.zip`） | 已下载到 `Source/ambientCG/Rock063`，仅评估 | 苔藓/偏绿，与黑玄武岩王宫气质不符；不进入任何最终材质/FBX |
| `Boulder 01`（Poly Haven CC0，`boulder_01`，Rico Cilliers） | 已下载到 `Source/PolyHaven/boulder_01`，仅评估/减面池备用 | 最终布点由其余 6 种扫描岩已足够；未放入最终 FBX/贴图输出 |
| `Namaqualand Boulder 03`（Poly Haven CC0，`namaqualand_boulder_03`，Dario Barresi / Jenelle van Heerden） | 已下载到 `Source/PolyHaven/namaqualand_boulder_03`，评估后未用 | 贴门侧改为更立体、更高大的 `rock_face_02` 垫坡巨石；未放入最终 FBX/贴图输出 |
| Fab 指定 4 个候选（Pyramids Optimized / Ancient Pyramids Pack / Ancient Step Pyramid Stone Building / Pyramid of Khafre） | 仅查官方公开页，**未入库、未下载、未选许可、未付款** | 埃及/吉萨题材、未提供合法免费直接领取、体量/规格不合；详见 `fab_candidates.md` |
| `Dark Ruins Megascans Sample`（Quixel Megascans，Fab Listing `836ed2f8-e2d6-49be-98d3-59d104bd351e`） | 已入库获取到 `Stage/Fab/DarkRuinsSample`（25.46 GB，Personal 许可实据见 `Saved/ResidentReview/fab_user_picks.md`、`docs/UE5/DARK_RUINS_RETRY.md`） | 只读作写实标尺/对照；其扫描为欧美海岸崖/教堂砖石且为 UE5.9 Nanite/大贴图 `.uasset`，本任务禁止接触 UE，**未复制任何字节**；不放入任何交付 FBX/贴图 |

## 3. 只读参考资料（未复制、未上传、未外传）

- `docs/UE5/CAST_REFERENCE.md`、`docs/UE5/DATA_FORMAT.md`、`Source/ThreeBody/Generated/ThreeBodyWorldData.cpp/.h`、`Source/ThreeBody/ThreeBodyWorldDirector.cpp`
- `Web/docs/朝歌地图-实现说明.md`、`Web/docs/朝歌之路-箱庭式动作冒险策划案.md`
- `reference/三体(电子书)/第8章 三体、周文王、长夜(2).txt`（GBK，仅本地读取）
- `Web/docs/media/chaoge/arrival.png`（仅作为远景/夜色美术参照；未复制到交付目录）
- `Stage/Fab/DarkRuinsSample/`、`Stage/World/Surface/`、`docs/UE5/DARK_RUINS*.md`、`docs/UE5/FAB_*.md`（只读对照）

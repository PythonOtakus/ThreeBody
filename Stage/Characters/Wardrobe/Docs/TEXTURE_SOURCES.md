# 贴图来源与图集说明

## 许可与获取范围

- **全部源贴图**来自 **Poly Haven** 官方公开站点/接口（`https://polyhaven.com`、`https://api.polyhaven.com`、`https://dl.polyhaven.org`），许可为 **CC0 1.0 Universal（公有领域贡献）**。CC0 不要求署名；本目录仍完整记录作者、页面、CDN URL、字节数与 SHA-256，便于审计和复现。
- 来源清单机器可读文件：`Assets/Source/PolyHaven/sources.json`；下载脚本：`Scripts/fetch_polyhaven_cc0.py`（可重复运行，逐文件校验 CDN 返回大小）。
- 仅下载了下列 5 个材质 × 4 张 1K JPG（Diffuse、Normal GL、ARM、Displacement）＝ 20 文件，总计约 12.8 MB；未下载 HDRI/模型/其它作者素材，未访问需要登录或付费的接口。
- 处理脚本：`Scripts/make_texture_atlas.py`。处理仅在本机完成，未向任何外部服务上传项目、小说、截图或贴图。
- 图集由上述 CC0 贴图调色、重复平铺、混合程序化噪声/铜绿/灰尘得到；没有使用任何未经授权素材、影视/游戏截图或外部生成图。

## 源素材表

| 源资产（Poly Haven） | 页面 | 作者（API `authors`） | 1K 文件 | 本方案用途 |
|---|---|---|---|---|
| `hessian_230`（Hessian 230） | https://polyhaven.com/a/hessian_230 | colormass（摄影）、Rico Cilliers（处理） | `diff` 1,062,404 B / `nor_gl` 1,030,521 B / `arm` 1,139,496 B / `disp` 720,828 B | 灰麻长袍、锈红腰带（粗麻平纹） |
| `rough_linen`（Rough Linen） | https://polyhaven.com/a/rough_linen | colormass（摄影）、Rico Cilliers（处理） | 835,801 / 916,843 / 1,191,393 / 882,066 B | 灰紫短斗篷、浅麻裹缠/领里/补丁 |
| `brown_leather`（Brown Leather） | https://polyhaven.com/a/brown_leather | Rob Tuytel | 503,348 / 863,280 / 436,931 / 359,644 B | 旧皮带/靴/囊/绑带（Leather）与深色皮木/剑鞘/握柄（Dark） |
| `green_metal_rust`（Green Metal Rust） | https://polyhaven.com/a/green_metal_rust | Rob Tuytel | 212,088 / 121,379 / 108,674 / 355,245 B | 带铜绿旧青铜短剑/扣/铆钉（Bronze） |
| `curly_teddy_natural`（Curly Teddy Natural） | https://polyhaven.com/a/curly_teddy_natural | colormass（摄影）、Rico Cilliers（处理） | 673,494 / 576,152 / 1,027,248 / 346,134 B | 右肩污旧兽皮披肩与毛簇（Hide） |

所有源文件的完整 SHA-256 见 `Assets/Source/PolyHaven/sources.json` 与 `Docs/ASSET_MANIFEST.json`。

## 图集布局（2048×2048，4 列 × 2 行）

- 坐标约定（运行时/UE）：`u=0` 左，`v=0` 上；每个分区 **512×1024 px**。
- `Docs/texture_atlas_layout.json` 记录相同的索引与源资产对应关系。
- Blender 预览网格使用 `v_gl = 1 - v_ue` 和 `T_BoWardrobe_N_GL.png`；GLB 中为 Blender 视角烘焙的预览图；运行时 `.inl` 使用 `u, v_ue` 与 `T_BoWardrobe_N.png`。

| Tile | 名称 | 源贴图 | 平铺次数 (x,y) | 颜色梯度（暗→中→亮） | 说明 |
|---|---|---|---|---|---|
| 0（上行 0 列） | Robe | `hessian_230` | 2×4 | `#372F26 → #7D6D58 → #A99980` | 灰麻粗织长袍/外领带/补丁；混入土灰污渍 |
| 1（上行 1 列） | Cloak | `rough_linen` | 2×4 | `#2E2837 → #5F5369 → #877B91` | 灰紫短斗篷/卷领 |
| 2（上行 2 列） | Hide | `curly_teddy_natural` | 1×2 | `#19130F → #3D3126 → #5E4E3C` | 暗褐脏毛皮；叠定向毛流明暗、土尘 |
| 3（上行 3 列） | Leather | `brown_leather` | 2×4 | `#1F140D → #463120 → #71563C` | 旧皮腰带/皮囊/绑带/靴/剑鞘外箍 |
| 4（下行 0 列） | Wraps | `rough_linen` | 2×4 | `#5F5343 → #9A8970 → #C7B79C` | 前臂/小腿旧布裹缠、内领、浅色补丁 |
| 5（下行 1 列） | Sash | `hessian_230` | 2×4 | `#45261B → #7B4935 → #A56A50` | 褪色锈红腰带、腰结与垂带 |
| 6（下行 2 列） | Bronze | `green_metal_rust` | 1×2 | 裸铜 `#453925 → #7E6A46 → #B7A067`；铜绿 `#335244 → #5C7F69` | 裸铜/磨亮纹 + 噪声驱动铜绿斑块；Metallic 与 Roughness 随铜绿联动 |
| 7（下行 3 列） | Dark | `brown_leather` | 2×4 | `#0F0C0A → #291F19 → #49392C` | 深色皮/鞘身/缠柄/燧石 |

## 输出通道

| 文件 | 色彩空间 | 内容 |
|---|---|---|
| `T_BoWardrobe_BC.png`（9,237,537 B） | sRGB | 已调色/做旧的 BaseColor 图集 |
| `T_BoWardrobe_N.png`（3,789,883 B） | Linear / Normal | 切线空间法线，**DirectX（绿向下）**，供 UE 使用（`flip_green_channel=false`） |
| `T_BoWardrobe_N_GL.png`（3,789,956 B） | Linear / Normal | 同一法线的 OpenGL（绿向上）版本，仅供 Blender 预览材质 |
| `T_BoWardrobe_ORM.png`（6,234,933 B） | Linear / Masks | R=AO，G=Roughness，B=Metallic |
| `T_BoWardrobe_BC_preview.jpg` | sRGB | 1024 缩略图，仅文档预览（不导入 UE） |

## UE 导入设置（`import_bo_wardrobe_ue.py`）

| 资产 | Compression | sRGB | LOD Group | 其它 |
|---|---|---|---|---|
| `T_BoWardrobe_BC` | `TC_DEFAULT` | true | `TEXTUREGROUP_CHARACTER` | `compression_no_alpha=true` |
| `T_BoWardrobe_N` | `TC_NORMALMAP` | false | `TEXTUREGROUP_CHARACTER_NORMAL_MAP` | `flip_green_channel=false`、`normalize_normals=true` |
| `T_BoWardrobe_ORM` | `TC_MASKS` | false | `TEXTUREGROUP_CHARACTER` | `compression_no_alpha=true` |

- 顶点色在运行时以线性乘子传入（`bSRGBConversion=false`，RGBA 0..255 → 0..1），材质里与 BC 相乘，再乘 `lerp(0.62, 1.0, AO)`；它表达下摆/袖口/靴/裹缠的泥污、毛簇尖端加深、局部磨损变化。
- 法线强度在 Blender 预览材质中为 0.85；UE 材质直接使用 `T_BoWardrobe_N`（图集生成时等效强度见 `make_texture_atlas.py` 各 tile 的 `normal_strength`）。
- 预览用 GLB 因 Blender glTF 导出器不打包 `ShaderNodeVertexColor` 的顶点色属性，缺少顶点色脏污乘子（贴图已含源级脏污）；运行时 `.inl` 与 UE 材质包含完整顶点色。

## 许可文本提示

Poly Haven 素材页统一标注 CC0；CC0 1.0 全文：https://creativecommons.org/publicdomain/zero/1.0/ 。本目录保留来源记录是工程可追溯要求，不构成额外授权限制。

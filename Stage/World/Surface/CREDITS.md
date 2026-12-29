# 资产来源与授权（ChaogeUE5 / Stage / Surface）

本目录中的全部贴图均通过 **Poly Haven 官方公开 API**（`https://api.polyhaven.com`，无需密钥、免费）获取，原始文件来自官方 CDN `https://dl.polyhaven.org`，未使用任何第三方镜像或付费素材。

- 提供方：Poly Haven — https://polyhaven.com
- 授权：**CC0 1.0 Universal（公共领域贡献）**，可商用、可修改、无需署名
- Poly Haven 授权说明：https://polyhaven.com/license
- CC0 1.0 全文：https://creativecommons.org/publicdomain/zero/1.0/
- 机器可读清单（API 链接、文件大小、MD5、API MD5、SHA-256、导入配置、实测亮度统计）：[`manifest.json`](manifest.json)

> 说明：CC0 不要求署名；以下作者与链接仅作为来源追溯与良好实践保留。

## 1. Sandy Gravel 02（荒漠砂砾 / 冷灰冻土与砾石底材）

- 资产页：https://polyhaven.com/a/sandy_gravel_02
- 官方 API：https://api.polyhaven.com/info/sandy_gravel_02 ｜ https://api.polyhaven.com/files/sandy_gravel_02
- 作者：Dario Barresi（All）
- 分类 / 标签：`outdoor / terrain / natural / sand / gravel / collection: namaqualand`；desert、sand、gravel、stony、dusty、pebbles
- 原始物理尺寸：约 2.53 m × 2.53 m
- 选用级别：**2K（2048×2048）JPG**，Diffuse + normal DX + Rough
- 本地文件：`Textures/sandy_gravel_02_diff_2k.jpg`、`Textures/sandy_gravel_02_nor_dx_2k.jpg`、`Textures/sandy_gravel_02_rough_2k.jpg`

| 通道 | 实际文件 | 尺寸 | 字节数 | MD5（实测 = 官方 API） | 官方原始直链 |
| --- | --- | --- | ---: | --- | --- |
| Diffuse（sRGB） | `Textures/sandy_gravel_02_diff_2k.jpg` | 2048×2048 | 4,097,984 | `0ae7373189752d85642f589c12093ec2` | https://dl.polyhaven.org/file/ph-assets/Textures/jpg/2k/sandy_gravel_02/sandy_gravel_02_diff_2k.jpg |
| Normal DX（线性，绿通道向下） | `Textures/sandy_gravel_02_nor_dx_2k.jpg` | 2048×2048 | 5,311,442 | `7dfcf9e2181b903e00260749ad283dd1` | https://dl.polyhaven.org/file/ph-assets/Textures/jpg/2k/sandy_gravel_02/sandy_gravel_02_nor_dx_2k.jpg |
| Roughness（线性灰度） | `Textures/sandy_gravel_02_rough_2k.jpg` | 2048×2048 | 1,732,319 | `753a7d079971702788c0b2501de65b1a` | https://dl.polyhaven.org/file/ph-assets/Textures/jpg/2k/sandy_gravel_02/sandy_gravel_02_rough_2k.jpg |

SHA-256：Diffuse `db0d563089e4a4e2f6da0172297168718c9bd4413ff7912f0180bfda33b8c2b3`；Normal `1216bbfdfe7752bb48ac0574cb936853dc5ffa791f226dbd7fd9ebb1343c5f3d`；Rough `e34b6cf6f59bd17293eca5b629d2a8af8d544587c61d5ec5002e25d6c72de851`。

## 2. Rock Boulder Dry（浅色风化岩 / 岩层与露头）

- 资产页：https://polyhaven.com/a/rock_boulder_dry
- 官方 API：https://api.polyhaven.com/info/rock_boulder_dry ｜ https://api.polyhaven.com/files/rock_boulder_dry
- 作者：Dimitrios Savva（Photography）、Rico Cilliers（Processing）
- 分类 / 标签：`rock / outdoor / natural / terrain`；weathered、chipped、eroded、cracked、pale sandy-gray
- 原始物理尺寸：约 1.80 m × 1.80 m
- 选用级别：**2K（2048×2048）JPG**，Diffuse + normal DX + Rough
- 本地文件：`Textures/rock_boulder_dry_diff_2k.jpg`、`Textures/rock_boulder_dry_nor_dx_2k.jpg`、`Textures/rock_boulder_dry_rough_2k.jpg`

| 通道 | 实际文件 | 尺寸 | 字节数 | MD5（实测 = 官方 API） | 官方原始直链 |
| --- | --- | --- | ---: | --- | --- |
| Diffuse（sRGB） | `Textures/rock_boulder_dry_diff_2k.jpg` | 2048×2048 | 3,437,626 | `fbc9cf377db427f54381f463c0639e1f` | https://dl.polyhaven.org/file/ph-assets/Textures/jpg/2k/rock_boulder_dry/rock_boulder_dry_diff_2k.jpg |
| Normal DX（线性，绿通道向下） | `Textures/rock_boulder_dry_nor_dx_2k.jpg` | 2048×2048 | 3,308,534 | `42754245d4c684620f263449cc6561d2` | https://dl.polyhaven.org/file/ph-assets/Textures/jpg/2k/rock_boulder_dry/rock_boulder_dry_nor_dx_2k.jpg |
| Roughness（线性灰度） | `Textures/rock_boulder_dry_rough_2k.jpg` | 2048×2048 | 2,706,723 | `f69a2caafb58d427cb17cab31c202e0e` | https://dl.polyhaven.org/file/ph-assets/Textures/jpg/2k/rock_boulder_dry/rock_boulder_dry_rough_2k.jpg |

SHA-256：Diffuse `c66de7f7b48ef1ba542c17af780787ca6d43da2160a46ff3544dd9fcdf65ca30`；Normal `d95f1b4972e7d83ab4b02688b28661b60b60f8991b50d4ea6e989e3221d01f47`；Rough `63bb4105e6f60b5968da785afc292b94026a5afa6f18388e98b00232e9e2c433`。

## 3. 汇总与落盘校验

| 项目 | 结果 |
| --- | --- |
| 资产套数 / 文件数 | 2 套（荒漠砂砾 + 浅色风化岩）/ 6 张 JPG |
| 分辨率 | 全部 2048×2048（解析 JPEG SOF 实测） |
| 总字节数 | **20,594,628 字节 = 19.64 MiB**（20.59 MB 十进制），低于 40 MiB 上限 |
| 非空校验 | 6/6 通过 |
| 完整性 | 6/6 的实测 MD5 同时等于下载前官方 API 返回值；SHA-256 记录于 `manifest.json` 并由离线校验脚本复核 |
| 授权 | 全部 CC0；Poly Haven 页面逐项标明 CC0，官方授权说明见 https://polyhaven.com/license |
| 可复现性 | `Scripts/fetch_polyhaven.py`（官方 API 下载、校验、生成清单）；`Scripts/fetch_polyhaven.py --verify`（离线复核） |

## 4. 落选候选（仅记录，未下载落盘）

- `gravel_stones`：灰砾石过暗，接近沥青，不适合暖色荒漠分区。
- `sandy_gravel`：浅米色过于均匀，缺少砾石/细砂层次。
- `ground_grey`：灰色调合适，但缺少浅色风化岩，无法在“两套以内”同时覆盖岩石；其冷灰冻土/砾石效果改由 `sandy_gravel_02` 的高强度冷灰调色实现（见 README 的 22 分区表）。

## 5. 引擎产物（由集成会话在真实 UE 5.9 中生成）

本会话始终未运行 UE 或编译。集成会话于 2026-12-21 16:08（本地时间）在真实 UE 5.9（`5.9.0-61469031+++UE5+Release-5.9`）中执行 `Scripts/import_surface_ue.py`，结果 `import_report.json` `status=ok`，并写出：

- `ChaogeUE5/Content/Chaoge/Surface/Textures/T_Chaoge_{Gravel|Rock}_{D|N|R}.uasset`（6 张，2048×2048）
- `ChaogeUE5/Content/Chaoge/Surface/Materials/M_ChaogeTerrain_PBR.uasset`

它们是在上述 CC0 源文件基础上生成的引擎派生资产，仍按 CC0 处理；实际产物大小、日志与校验结果见 `VALIDATION.md`。`import_report.json` 为真实 UE 写出的原始导入报告，本会话未修改。

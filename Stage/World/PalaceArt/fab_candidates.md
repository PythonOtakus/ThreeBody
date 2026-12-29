# Fab 成品候选核对表（仅官方公开页只读检索）

> 核对时间：2026-12-22（本机，UTC+8）
> 边界：只请求了 `https://www.fab.com/listings/<uid>` 公开页面；未登录、未选择许可档、未加购、未付款、未领取/接受条款、未下载任何候选包、未接触 UE。  
> **结论**：用户点名的 4 个候选均为埃及/吉萨金字塔题材（或含吉萨原型），且公开页均显示 **“Select a license / Buy now / Add to cart”** 并带标价，不属于可直接免费取用的合格成品；全部 **未采用**。朝歌需要的“非埃及、暗玄武岩、非黄色、真正可通行低洞门 + 狭长隧道外段 + 不改变四角/塔高/门轴”的整包成品在公开候选中不存在，故按用户要求转入“已入库 Fab/CC0 实物 + Blender 5.2 离线细化”的暂存生产路线。

## 1. 指定候选逐项结果

| # | 公开页标题 / 卖家 | Fab Listing UID | 官方公开页可见内容 | 许可/价格（公开页） | 不采用原因 | 调度建议 |
|---|---|---|---|---|---|---|
| 1 | **Pyramids Optimized** / Orangujanusz Store | `13360263-9ffd-4f34-9187-e12911b875cc` | 3 座吉萨原型金字塔（胡夫/哈夫拉/门卡乌拉，多版本含/不含入口）、部分走廊构件与石块；写实版+低模风格化版；HISM + 蓝图（`BP_Pyramid`/`BP_PyramidLimestone`），仅 Unreal Engine 格式；写实三角数约 9.7k–15.7k/座 | 页面无可直接领取的免费按钮，显示 `Select a license`、`Buy now`、`Add to cart`；JSON-LD 标价 `39960 KRW`（未含税，非结算价） | 埃及吉萨符号与题材直接冲突；蓝图/HISM 结构依赖；许可档位与最终价格需已登录界面核实 | 如仍需评估，请用户在官方页面核对是否有免费/可用档与当前授权范围；本任务不选档、不购买 |
| 2 | **Ancient Pyramids Pack** / Dazzling Divine | `1cf828e7-5e25-4844-8edc-254027cda4a3` | “多种古代金字塔 + 3 个沙漠地形网格”，8K 贴图；标签含 Egypt/Egyptian/Giza/Pharaoh/Sphinx/Temple；格式 UE + FBX | `Select a license`、`Buy now`、`Add to cart`；JSON-LD 标价 `26635 KRW`（未含税） | 埃及/沙漠/狮身人面像标签与朝歌不符；8K 贴图显存/体积超 4GB 低开销目标；含地形网格不能直接替换现有运行时地形 | 如需人工查价/查许可/资源体积，由用户在有权限官方界面核查 |
| 3 | **Ancient Step Pyramid Stone Building** / chetan Bhausaheb Satkar | `b807fafd-86e0-4555-8d72-ca8a7b07c6dc` | 单件合并 GLB；275,732 三角；4K PBR（base color/metallic/roughness）；埃及式阶梯金字塔、黄褐砂岩石块、底部一个入口，仅外观模型，无内部隧道/通行数据 | `Select a license`、`Buy now`、`Add to cart`；JSON-LD 标价 `3984 KRW`（未含税） | 埃及式且为黄色/黄褐砂岩；单网格 27.6 万三角无 LOD 且 4K 贴图；无真实可通行低洞与隧道，造型/文化均不可用 | 不建议采用；若仅作比例参考也无需购入 |
| 4 | **Pyramid of Khafre** / Theo Derory | `121ee153-6cee-4e81-89d4-9cf0e5898532` | 吉萨哈夫拉金字塔；格式 OBJ（公开页列转换 GLB/glTF/USDZ）；页面无贴图/面数规格；作者提示另有更高精度版本 | `Select a license`、`Buy now`、`Add to cart`；JSON-LD 标价 `19973 KRW`（未含税） | 埃及古迹单体，材质规格不透明，无洞门/隧道/可通行信息，不能作为成品替换 | 如人工核价后仍考虑，仅可当远景比例参考；本任务不采用 |

> 价格说明：以上 `KRW` 数字取自各公开页 JSON-LD 的 `offers.price`；Fab 页面同时写有“Prices shown don’t include taxes”，且本地化货币与最终结算价可能不同。因公开页不提供可直接领取按钮，**价格与可用许可档位均需用户调度在有权限的官方界面复核**；本轮未尝试选择任何档位。

## 2. 项目已有 Fab/Quixel 包检索结论

| 条目 | 状态与实据 | 与朝歌需求的差距 | 本轮实际用途 |
|---|---|---|---|
| **Dark Ruins Megascans Sample**（Quixel Megascans，Listing `836ed2f8-e2d6-49be-98d3-59d104bd351e`） | **已实际获取到本地**：`Stage/Fab/DarkRuinsSample` 13,803 文件 / 25.46 GB，UE 5.9 完整工程；授权实据见 `Saved/ResidentReview/fab_user_picks.md`（`owned=true`、`licenses=["personal"]`）及 `docs/UE5/DARK_RUINS_RETRY.md` | 是西方/北欧海岸悬崖、采石场、教堂砖石遗迹等通用扫描资产，不含黑色阶梯金字塔、低洞门、狭长隧道外段整套成品；完整工程体量巨大（27.3 GB），含 Nanite/虚拟纹理/外部 Actor；前序 `DARK_RUINS_PASS01` 已证实只适合抽取极少量扫描网格并改用工程 2K 材质 | **只读比较与写实标尺**：记录其 `Quarry_Cliff_ubhubhyda`、`Cracked_Nordic_Beach_Cliff_ulypfbkqa`、`Quarry_Cliff_*`、`Nordic_Beach_Boulder_*` 等扫描对象作为粗糙度/颗粒感/天然崩边参照；因其 `.uasset` 为 UE5.9 Nanite/大块数据且本任务禁止启动 UE，**未复制任何网格/贴图字节**，仅作对照 |
| 库目录缓存 91 条（`Stage/Fab/fab_library_cached_assets.json`） | 全部“仅缓存、未下载”（见 `docs/UE5/FAB_INVENTORY.md`）；VaultCache 无对应内容 | 其中 `African Slate Quarry`、`Soul: Cave`、`Midgardr FREE` 等为大体量自然/洞窟包，非朝歌宫殿成品；`Ancient Temple Ruins` 为西式神庙遗迹 | 未下载、未采用 |
| 工程既有 `Content/Chaoge/Surface`（Poly Haven CC0 `rock_boulder_dry`、`sandy_gravel_02` 2K 贴图） | 已在主工程落地（见 `docs/UE5/FAB_SCENE.md`），仅 2 套地表贴图，无金字塔/洞门实体 | 仅足够作地表回退，不能构成成品 | 未修改；本暂存用新获取的 CC0 暗色岩石与扫描岩体独立制作，避免占用正式内容目录 |

## 3. 下一步人工调度（仅当用户想走 Fab 购买/授权路线）

1. 在已登录官方 Fab 页面复核 #1–#4 的当前许可档位、是否出现免费档、税费后人民币价格及 UE 5.9 兼容；**不要由代理代选档位或接受新条款**。
2. 即便获取，也需另行改造：去除埃及式黄砂岩石块/符号与蓝图依赖，重做暗玄武岩材质、阶梯收分、门轴/洞口净空、真实隧道内壁与 LOD；改造成本不低于本暂存路线，且仍无法直接满足“非黄色/非埃及/可通行隧道”的硬约束。
3. 本任务已按用户指示完成替代路线（见 `README.md`、`Docs/ASSET_SPEC.md`、`Docs/UE_IMPORT_PLAN.md`），可直接由用户调度复核后再决定是否接入常驻 UE。

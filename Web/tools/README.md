# tools/ 开发与验证脚本

所有命令都在 `Web/` 目录（网页版根目录）执行。脚本内的路径基于自身位置解析，克隆到任意目录均可使用。

## 环境要求

- Node.js 22+ 与 `playwright`（脚本启动本机已安装的 Edge，路径为 `C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe`，其他环境请改脚本中的 `executablePath`）。
- Python 3.10+，依赖 `Pillow` 与 `numpy`（仅 `build-pbr.py` 需要）。

## 脚本

| 脚本 | 作用 | 输出 |
|---|---|---|
| `build-pbr.py` | 直接读取 bundle 内嵌的 WebP 图集：从 `mantle / bronze / portraits / armour / regalia` 推导法线与 ORM（R=AO，G=粗糙度，B=金属度），从 `shale / masonry / mineral` 推导平铺法线，全部以 JPEG data URL 写入 `assets/pbr.js` | `assets/pbr.js`，QA 拼图写入临时目录 |
| `pbr-shots.cjs <tag> [ids]` | 在 7 个固定任务机位（或指定 `ch.step`）截取对话/场景画面 | `docs/media/pbr/pbr-<tag>-<id>.jpg` |
| `pbr-closeup.cjs <tag>` | 截取纣王特写（演出回放） | `docs/media/pbr/pbr-<tag>-king.jpg` |
| `pbr-face.cjs <tag>` | 拍照模式截取英雄（3.0 场景）与周文王（0.0 场景）面部特写 | `docs/media/pbr/pbr-<tag>-face-hero.jpg` / `-face-wen.jpg` |
| `extract-motion.cjs [Xbot.glb]` | 从 three.js 示例模型 Xbot.glb（Mixamo 骨骼）提取 walk/run/idle 关节曲线并写入 `js/motion.js`；模型不随仓库分发，默认读取系统临时目录 `Xbot.glb` | `js/motion.js` |
| `pbr-audit.cjs` | 检查 PBR 贴图缓存、环境探针、绘制调用、低画质切换 | 控制台 |
| `checks/verify16.cjs` | 场景对比页交互、暂停步进、拍照 PNG、摆锤同步等回归 | 截图至 `tools/out/` |
| `checks/events16.cjs` | 浸泡、三日凌空、日轮、人列计算机、巨摆、启航等事件回归 | 截图至 `tools/out/` |
| `checks/lines16.cjs` | 逐句推进全部 11 段演出并刷新对比页缩略图 | `docs/media/scene16-*.jpg`、`tools/out/reply16-*.jpg` |
| `checks/replay16.cjs` | 演出回放目录、暂停、推进与存档隔离 | `tools/out/` |
| `checks/gallery16.cjs` | 对比页 10 组机位、统计与移动端宽度 | `tools/out/` |
| `checks/gameplay16.cjs` / `offline16.cjs` / `path16.cjs` / `saves16.cjs` | 帧率/移动、离线下全流程、全部路线、旧存档与设置保持 | `tools/out/` |
| `checks/chaoge.cjs [tag]` | 朝歌大地图验收：离线载入 `?chaoge=A`、帧率、A–H 地标镜头、俯瞰、路线图与 WASD 行走 | `docs/media/chaoge/in-game/cg-<tag>-*.jpg` |
| `checks/beard21.cjs` | 2.1 版九组角色口型/胡须底网贴合回归 | 控制台 |

## 说明

- 图集以 WebP data URL 内嵌在 `assets/materials-bundle.js`、`outfit.js`、`regalia.js`、`mineral.js`（合计约 6.2 MB），派生贴图以 JPEG data URL 内嵌在 `assets/pbr.js`；全部保持 `file://` 离线可用。
- `docs/media/pbr/` 中 `pbr-before-*` 为 1.6 原版，`pbr-after-*` 为 1.7 材质升级版，`pbr-v18-*` 为 1.8 世界法线/积雪/SSAO 版，`pbr-v19-*` 为 1.9 WebP 管线/湿润层版，`pbr-v20-*` 与 `pbr-face-*` 为 2.0 动作/面部/图集重制版。
- `tools/out/`、`_archive/`、`releases/`（均位于 `Web/` 内）与仓库根目录的 `reference/` 已列入 `.gitignore`。
- `checks/*16.cjs` 保留发布 1.6 时的文件名；它们直接测试仓库根目录的当前版本。
- `_archive/check/` 保存了 1.1–1.6 的整包快照、历史脚本与未用于页面的旧截图，仅作本地参考，不随仓库分发。

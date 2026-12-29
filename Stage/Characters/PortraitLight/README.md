# Stage/Characters/PortraitLight · 人物背光补光最小补丁（暂存待合并）

> 独占目录：`Stage/Characters/PortraitLight/`。**本阶段仅离线准备与校验**：未改动现用 `Source/`、`Content/`、`Script/`、`Config/`、`Tools/` 或 `Stage/` 其它目录；未使用 UE MCP、未编译、未启动/操作 UE 或独立窗口、未改系统、未读凭据、未上传/付费、未执行 git 清理/提交。详细设计与验收手册见 [`Docs/PORTRAIT_LIGHT.md`](Docs/PORTRAIT_LIGHT.md)。

## 解决什么

默认渲染关闭 Lumen GI/反射、AutoExposure 与 VSM，逆光/阴影人物缺少间接反弹。真实截图实测：
- 逆光主角躯干中位 **3.0/255**（62.5% 像素 ≤4）；
- Bo 近景暗侧脸中位 **2.5/255**（72.6% ≤4）；
- 寒夜终局主角背面中位 **12.1**、卫士 **4.4**；
- 受光对照脸中位 115–131、无高光裁剪（材质本身健康）。

## 交付内容

| 路径 | 作用 |
|---|---|
| `Source/ThreeBody/ThreeBodyPortraitLight.inl`（新） | 非反射运行时：3 盏无阴影可移动灯（视角侧天空漫射 + 地面反弹 + 近景 650cm 柔光反射板），只照人物通道 1；四天象平滑参数；世界清理与日志 |
| `Source/ThreeBody/ThreeBodyWorldDirector.cpp`（仅 +5 行） | include、BuildWorld Reset/Build、CreateFigure 标记、UpdateVisuals Tick；零头文件/反射/结构体/玩法改动 |
| `Content/Data/threebody-portrait-light.json`（新） | 四天象补光参数、受限半径/偏移/跟随速度、A/B 验收阈值 |
| `Tools/PortraitLight/*.py` | 配置规范、像素度量、参考截图证据、光照预算模拟、综合离线校验、增量安装器、实机 A/B+性能+清理评审工具 |
| `Patches/01…03*.patch` | 标准 unified diff（导演 cpp + 新文件 + 可选文档） |
| `Baseline/` | 改前快照与哈希清单 |
| `Docs/evidence/` | 真实截图 `reference_metrics.json`、光照预算 `lighting_budget.json` |
| `Docs/OFFLINE_REPORT.json` | 最近一次离线校验完整报告 |

## 核心特性

- **正常游玩生效**（非预览灯）；G 卫士预览时自动淡出到 0，保持已验收预览表现。
- **不洗白地面**：人物 primitive `SetLightingChannels(true,true,false)` 保留原通道 0 并加通道 1；三盏新灯仅 `(false,true,false)`；地形/地面/道具保持仅通道 0，新灯对世界贡献严格为 0。
- **不偏红/不自发光/不改材质曝光**：天空/近景色 R≤B，反弹色仅略暖中性（R/B≤1.08），合成补光 R/G≈0.94；无材质、自发光、后处理、AutoExposure、阴影改动。
- **避免相机转动跳变**：方向补光 3.2/s、反射板位置 10/s 平滑；固定站位距人物恒定（不随镜头拉近爆亮）；切换对焦先淡出再切；超过 1100–1600cm 平滑淡出。
- **低开销/安全生命周期**：3 盏无阴影/无体积/无间接/无反射贡献灯，通道隔离只影响角色像素；无静态析构、无裸 UObject 缓存、弱引用、`OnWorldCleanup` 释放并注销 `pl.PortraitLight.Enable`；零反射/零头文件改动，可 Live Coding。

## 快速使用

```powershell
cd E:\Projects\ThreeBody

# 离线校验（只读工程，写 Stage 报告）
python Stage\Characters\PortraitLight\Tools\PortraitLight\verify_portrait_light.py

# 预演 / 安装（带备份与回退）
python Stage\Characters\PortraitLight\Tools\PortraitLight\install_portrait_light.py --dry-run
python Stage\Characters\PortraitLight\Tools\PortraitLight\install_portrait_light.py --apply
# 回退
python Tools\PortraitLight\install_portrait_light.py --restore-backup Stage\Characters\PortraitLight\Backups\<时间戳>

# 合并后由后续常驻会话执行（本阶段未执行）
python Tools\ResidentReview\start_pie.py --expected-pid <PID>
python Tools\PortraitLight\review_portrait_light.py --expected-pid <PID>
python Tools\ResidentReview\stop_pie.py --expected-pid <PID>
python Tools\PortraitLight\review_portrait_light.py --cleanup-log
```

## 离线自测摘要

- `verify_portrait_light.py`：基线/控制哈希、+5 行最小 diff、静态安全、JSON↔C++ 默认值一致、本地 UE5.9 源码 API 证据、补丁沙箱逐字节回放、安装器沙箱（dry-run/apply/幂等/冲突/强制/回退）、工具语法全部通过（详见 `Docs/OFFLINE_REPORT.json`）。
- 真实截图参考指标 26/26 通过；校准光照预算 32/32 通过：逆光正面估算（肤/衣/发）暮 69/31/20、寒夜 46/19/11、烈日 67/29/19、蓝日 55/23/14；寒夜营火 54/23/14；受光正面仅温和提升、无裁剪；补光比例为主光 20–24%（寒夜 45%），永不压过主光；地面新增 0。
- **未执行**：UE 编译/Live Coding、PIE 实机 A/B 截图与 360° 检查、实际帧时/GPU、4GB 显存实测、完整流程回归；这些必须由后续调度会话用 `review_portrait_light.py` 在常驻编辑器中确认。

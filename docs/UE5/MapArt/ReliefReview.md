# 西岭与宫门灯火

[五组实机对照](ReliefReview.html) · [上轮记录](RidgeReview.md)

## 地形

西侧山脊以原始高度表为基准离线处理。保留道路中心线两侧 16 米的采样点，避开火源、拾取物等已有锚点，按坡度混合两种尺度的起伏。最高改变量 4 米，影响 14487 个网格点。火场上方 144 × 114 米样区内，3 米间隔高差超过 3 米的相邻边由 375 条降至 60 条。这是地形连续性检查，不代表角色能攀上所有坡面。

源文件位于 Stage/World/SurfaceNext/Trail/chaoge-terrain-base.bin。用 Python 与 NumPy 执行 Stage/World/SurfaceNext/Scripts/bake_western_ridges.py 可复建 Content/Data/chaoge-terrain.bin。若目标存在独立编辑，先合并。高度表在进程内静态缓存，更新数据后保存工作，正常关闭并用项目固定入口重开。不要用 Live Coding 改静态缓存名刷新数据。本轮尝试发生空数组断言，已还原加载器，重新构建后成功加载 131841 个高度值。

## 宫门

复用 T_Palace_Outcrop_BC 和原有玄武岩法线。Stage/World/PalaceArt/Scripts/weather_palace_ue.py 对两个石材母材质叠加错层色差。法线在距相机 24 到 135 米之间逐渐减弱。门前增加两处无阴影暖光，73 米开始淡出，105 米剔除。未修改全局曝光、剧情或任务。

## 验收

编辑器内试玩按 F7。每次传送后可用 `gm back` 返回，测试进度建议不保存。实拍使用自由相机，视高与正常试玩不同。图组光照和植被存在时刻差异。

| 指令 | 观察位置 |
|---|---|
| `gm tp b` | 枯树火场火把后方的山坡 |
| `gm tp -462 76 -78` | 侧看岩壁，实拍相机高度为世界坐标 39 米 |
| `gm tp f` | 巨摆外环看王宫塔身 |
| `gm tp gate` | 门前旗帜、守卫和台阶，向前走进火廊 |

本轮通过编辑器构建、两次恢复后视口拍摄与 862 项离线检查。未全程跑图、逐处验证碰撞或测量 GPU 帧时。既有启动日志仍有 AutomationTest 条件失败和部分 PVE 资源缺类警告。回退备份位于 Saved/ArtReview/relief，包含旧高度表、宫门源码、材质与脚本。恢复前核查后续变更。

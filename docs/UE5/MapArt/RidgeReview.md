# 山道转折、巨摆与宫门

[五组实机对照](RidgeReview.html) · [上一轮地表说明](TrailSurface.md)

B 的石堆和火把引向转弯处。近处草甸留出通行空间，中景用岩组标记坡脚，远处以高低错落的山脊打断水平切面。F 以巨摆为视觉主角，收敛银杏高光。G 让红旗、火光先于门洞从林间出现，进入后保留连续石板和两侧壁火。

## 资产与实现

- ThreeBodyRouteArt.inl 使用已有 Megascans Beach Boulder（uisjbbis、ukopeess）和 Icelandic Rock Plates（skxfS）。27 组布置使用独立随机流，复用 HISM 和原有岩石碰撞配置。路线实例从 7981 增至 8205。未改地形高度表。
- ThreeBodyYanyunArt.inl 调整 Megaplant Library 的银杏、巨竹、桧柏、柳、蕨类。为进门视线疏林，按宫门坐标与旋转剔除建筑内植被。PN 草甸从 352969 降为 343496 簇，仍为 72 组。宫殿布局若调整需同步 InsidePalace。
- M_Palace_Core、M_Palace_Basalt 使用已有 T_Palace_Outcrop_BC 的两次不同尺度采样，保留原法线和粗糙度。重建脚本在 Stage/World/PalaceArt/Scripts/weather_palace_ue.py。旧材质和源码备份位于 Saved/ArtReview/ridge。
- 本轮使用同一编辑器内的 Selected Viewport PIE 自由相机，实拍 1280 × 772。B、F 与上轮对比，G 与本轮修正遮挡或剔除草甸之前对比。未执行全程跑图、逐石碰撞或 GPU 帧时基准。高处俯视仍可见部分规则坡面，远处塔身有重复石纹。

## 快速检查

在编辑器内试玩，按 F7 或输入控制台指令。自由相机与角色默认视角不同。每次传送后用 `gm back` 返回，已访问标记会变化，建议独立试玩且不存档。

| 指令 | 观察目标 |
|---|---|
| `gm tp b` | 枯树火场的火把、转弯与山脚 |
| `gm tp f` | 巨摆外环的树冠亮度 |
| `gm tp 610 -115 -37` | 由林间向王宫洞门看 |
| `gm tp gate` | 正门旗帜和阶前铺地，向前走进火廊查看石板 |

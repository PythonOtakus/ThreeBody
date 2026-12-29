# 朝歌之路场景复查

在 ThreeBody 常驻编辑器里用 Selected Viewport PIE 运行。下列图来自游戏运行时，部分使用调试相机近看。截图只覆盖取景点。动态组件另按可见标记和网格路径核对，不能据此判断所有角度的穿插或所有支线状态。

| 区域 | 检查内容 | 视口 |
| --- | --- | --- |
| A 灰白曙光 | 五层流沙木箱的活动部件、木料、金属、皮带 | [解扣](ChaogeValley/ABox4.png) · [开箱](ChaogeValley/ABox5.png) |
| B 枯树火场 | 枯树、焦地、枝束与扫描草簇 | [火场](ChaogeValley/B_Fire.png) |
| C 缩影岩 | 岩檐与阴影、足迹及石堆 | [岩檐](ChaogeValley/C_Shelter.png) |
| D 石窗营地 | 皮帐开口、绳结和毡垫，湖岸透射与远山倒影 | [皮帐](ChaogeValley/D_Hide.png) · [避热湖](ChaogeValley/D_Lake.png) |
| E 双星台地 | 观测桌、刻度盘、石碑 | [双星台地](ChaogeValley/E_Dial.png) |
| F 巨摆阵 | 七组拉绳队，四人错开发力、双手握绳，头部共用身体骨骼姿势 | [侧面](ChaogeValley/CrewLine.png) · [近景](ChaogeValley/CrewHands.png) |
| G 王宫 | 门前两类开口崖壁换成独立岩块 | [门前](ChaogeValley/GateNew.png) |
| H 干仓 | 干仓卫士、坡面火塘、浮冰 | [卫士](ChaogeValley/H_Store.png) · [火塘](ChaogeValley/HFlame.png) · [浸泡湖](ChaogeValley/H_Water.png) |

## P1 样板镜头复验（2026-12-25）

- **同机位前后对照**：[C 缩影岩](ChaogeValley/P1/compare_c_shelter.png) · [分岔回望](ChaogeValley/P1/compare_d_junction.png) · [皮帐入口](ChaogeValley/P1/compare_d_tent.png) · [湖岸逆光](ChaogeValley/P1/compare_d_lake.png)。改前基线在本轮改动前用同一机位、同一烈日天象实拍（非只引用历史图）。
- **C 调试四视图**：[普通着色](ChaogeValley/P1/after_c_shelter.png) · [WorldNormal](ChaogeValley/P1/c_debug_normals.png) · [线框](ChaogeValley/P1/c_debug_wireframe.png) · [无光](ChaogeValley/P1/c_debug_unlit.png) · [碰撞](ChaogeValley/P1/c_debug_collision.png)。原左坡/岩板三角暗斑经对照确认为扫描岩板重叠壳层自遮，现由可见面关闭投影 + 下游 0.42m 隐藏投影副本解决；两处阴影站位碰撞射线仍为 3/3 遮挡。
- **连续实走**：C 入口绕前进入旧/新影站位、分岔下层路线到营前、皮帐门槛毡垫、湖岸浅滩入水与退回均用真实 W 输入连续通过；采样与截图见 [P1 验收](P1_VALLEY_ART.md)。
- **未改变**：地形/分区仍为原单套地表；未新增第二套地表或可绕行单面扫描片；P1 文档明确列出未验证范围（全天气/全路线通关/性能预算等）。

## 湖岸与巨摆复测

- [落水飞溅](ChaogeValley/EntryGuard.png) 随入水速度变化。浅水采样脚掌，深水根据回划产生泡沫和尾迹。仅主角有水面反馈。前游与[踩水](ChaogeValley/TreadGuard.png)使用 [Guard 重定向动画](../../Stage/World/ValleyArt/Swimming/README.md)，按水平速度混合。一次松键测试中，水平速度从约 228 cm/s 降至零，前移约 31 cm。
- 按 F7 搜索“游泳”或输入 `gm tp lake`。朝湖按 W 前游，松开踩水，转身上岸，再跑跳落水。用 `gm time 0.25` 慢放，`gm time 1` 恢复，`gm back` 返回。
- 上坡复测记录了 40 个地面移动采样。根据左右踝骨与前脚掌骨骼估算鞋底到可见地表的最小间距，34 个采样在 3 厘米内。速度超过 5 米每秒时 22 个采样中有 19 个在该范围，最大瞬时间距 17.5 厘米。地面移动状态也包含跑步腾空阶段，未用动作接触标记区分支撑期。该估算无法代表所有坡度或逐顶点鞋底距离。

- [湖岸原机位](ChaogeValley/Shore.png) 和 [修正后](ChaogeValley/ShoreFix.png) 使用相同的调试相机位置。关闭可见地形的自投影后，黑三角消失。远处地形改由下沉的 6 米网格投影。该网格没有碰撞。
- 在避热湖连续跑入浅水、游向深水、转身上岸。移动模式由步行切换到受水面高度控制的 MOVE_Flying，再回到步行。进入深水需要水深超过 159 厘米，返回浅于 146 厘米的水域后退出。测试末帧已离水，水花组件隐藏。[划水](ChaogeValley/SwimGuard.png)
- 第一座摆球读到的局部半径为 88.4 厘米，按模型缩放后约 128.7 厘米。加上玩家胶囊半径 34 厘米，球心到胶囊轴的接触距离约 162.7 厘米。在侧向偏移 175 厘米处，球经过时角色没有被击退。移动到中心线后触发击退。测试覆盖第一座，全部摆球共用判定。

## 性能与资产

两湖各使用 56 圈、每圈 192 点。顶点色记录 3 米内相对水深、岸边权重和噪声。水面使用 UE Single Layer Water 和四层风浪法线。屏幕空间反射只包含当前画面中可用的信息，离屏物体和遮挡边缘可能缺失。未增加逐帧场景捕捉。

皮帐、旗帜、火盆、皮卷和刻度盘各有四档 LOD。拉绳队源自项目内的 Chinese Ancient Guard，使用 [VanillaLoop 双手拉绳循环](../../Stage/World/ValleyArt/Hauling/README.md) 重定向到 Guard，头巾跟随头骨，脚部 IK 适应坡度。纣王与卫士共用头部和动画资源，纣王使用独立衣料配色。生成文件和 Blender 源工程位于 Stage/World/ValleyArt。模型资产受原素材许可约束。

本次试玩末次扫描只发现一个标为可见的引擎基础形体组件，用于火星实例。该检查无法识别导入模型自身的低精度细节。开箱近看时五层内格仍显平直。

调试时编辑器后台帧间隔曾固定为 333 毫秒。没有用这个结果推算前台帧率。

## 拉绳与远景复查

七组初始握点均落在各自绳段轴线上。第一组 5.37 秒、115 帧采样中，左右手握点到绳轴的最大距离在 0.01 厘米采样精度下均为零，绳轴距骨盆与脊柱采样点最小 27.96 厘米。握点是指骨中点，不能代表全部衣服顶点。数据见 Stage/World/ValleyArt/Hauling/gripcycle.json。

[远景修复前](ChaogeValley/OldFar.png) · [远景修复后](ChaogeValley/FarFixed.png)。周文王和 Bo 保留完整身体骨架，脸和毛发按屏幕占比选择精度。

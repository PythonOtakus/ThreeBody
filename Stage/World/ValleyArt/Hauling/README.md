# 拉绳队

[VanillaLoop Free Sample Animation Set](https://www.fab.com/listings/5b737d10-b4cd-4294-8f6b-757b9088039d) 的 UE 版由 Epic 启动器安装到 Stage/Fab/MotionSample。主工程仅引入 FreeSampleAnimationSet 内的 A_Pull_Rope_2H_01_Loop 和 SK_Mannequin。运行时使用 Guard 骨架的 A_Guard_HaulGrip。素材及派生资产遵循原许可。

- 在 UE Python 中运行 crewbake.py 可重建动作。按 30 fps 采样 125 帧，加首帧副本封闭循环。保留目标骨长、源动作的手指和身体旋转，按骨盆高度调整重心，固定根骨。
- 在 Blender 运行上一级目录中的 crew_wrap.py 单独导出原有头巾。wrapimp.py 在 UE 内导入缺失的头巾资产。头巾挂在 head 骨骼上，抵消头骨参考旋转。
- 试玩中输入 gm tp crew 检查近处四人的握绳、头身和双手收绳。按 gm time 0.25 慢放，gm time 1 恢复，gm back 返回。

## 双手握绳

在 UE 内用 haulraw.py 从 A_Guard_Haul 导出组件空间姿势。在 Blender 中用 fit_grip.py 按身体外侧绳路求解两侧肘腕，用源动作中的握拳帧固定手指。最后在 UE 内用 haulimport.py 保存 A_Guard_HaulGrip。手指沿绳收放，两手前后错开约 28 厘米。

twotest.py 在 PIE 中跟踪第一组四人的左右握点，运行前先传送到工位。用中指第一、三节的中点近似掌心，计算到可见绳段中心线的距离。躯干距离是骨盆和五个脊柱骨点到绳轴的最短距离，不能代替逐三角形的衣物穿插检测。twostats.py 从项目根目录读取结果。allpull.py 可检查全部七组的当前姿势。

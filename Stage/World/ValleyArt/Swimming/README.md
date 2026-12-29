# 主角游泳动作与水花

动作取自 [Quaternius Universal Animation Library](https://quaternius.com/packs/universalanimationlibrary.html) 的 CC0 版本。[使用的 GLB](https://github.com/tilakpatell/tilakverse-assets/blob/main/quaternius/universal-animation-library/Unreal-Godot/UAL1.glb) 的 Git blob SHA-1 为 df3d91e3ec69cd2ac61a91f83c8cf81f1bd44c22。只需要两个游泳片段。项目运行使用已烘焙的 AnimSequence。

| 源片段 | Guard 资产 | 30 fps 循环 |
| --- | --- | --- |
| Swim_Fwd_Loop | /Game/Guard/GaitStudio/A_Guard_Swim | 40 帧 |
| Swim_Idle_Loop | /Game/Guard/GaitStudio/A_Guard_Tread | 100 帧 |

重新制作时将 UAL1.glb 放在项目 Saved/Stride 下。在 UE Python 中运行 skexport.py 获取 Guard 参考姿势。用 Blender 后台运行 ret.py，按参考姿势校正四肢轴向、分配额外的脊柱和颈部骨骼，输出 swimtracks.json。最后在 UE Python 里执行 swimport.py，覆盖以上两段动画。脚本使用本机 E 盘工程路径。

swfoam.py 用 UE Water 的 T_WaterFlow_01_Foam_Tiled 重建 M_ShoreWake。该材质只供 ThreeBodyShore 的动态水花使用。保留原有 M_ShoreSpray。重建会覆盖新材质的节点。

验收时按 F7 搜索“游泳”或执行 gm tp lake。走进浅水、继续向前、停下、转身上岸，再从岸边跑跳。使用 gm time 0.25 检查手脚和水花，gm time 1 恢复，gm back 返回。

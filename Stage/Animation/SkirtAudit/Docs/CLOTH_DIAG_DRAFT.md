# 可选诊断草案：导出真实布料粒子位置（与核心修复分离，未编译/未应用）

> **重要**：本文件只是离线设计草案，**不属于核心修复，未应用到 `Source/`，未编译，未 Live Coding，未在 PIE 验证**。核心修复仍是纯数据 `performance.disable_cloth=false`，不需要任何 C++ 改动。
> 目的：官方 UE Python 只能读取 `UClothingSimulationInteractor` 的计数/耗时（`GetNumCloths/GetNumDynamicParticles/GetNumKinematicParticles/GetNumIterations/GetNumSubsteps/GetSimulationTime`）和骨骼变换，**无法直接读取 ChaosCloth 模拟后的 2,352 个布料粒子位置**。若后续需要“真实模拟布粒子对腿胶囊穿透”的逐帧定量数据，可另案在常驻编辑器通过 Live Coding 启用下述极简诊断输出，再用 `gait_probe.py --analyze-frames` 离线分析。

## 1. 可用官方只读接口（已查 UE5.9 源码）
- `USkeletalMeshComponent::GetCurrentClothingData_GameThread()`（`SkeletalMeshComponent.h` L1687-1691）返回 `const TMap<int32, FClothSimulData>&`；`FClothSimulData::Positions` 为模拟物理粒子位置（世界空间，按 `Wuxia_Clothing` 物理网格 2,352 点排列；`Transform`/`ComponentRelativeTransform` 字段见 `ClothingSystemRuntimeTypes.h`）。
- 需要 `bWaitForParallelClothTask = true`（`SkeletalMeshComponent.h` L977-978）才能从 game thread 读取最新结果，否则首次调用只返回空并警告。该属性是现有 UPROPERTY，可在 `Body` 创建后设置。
- `USkeletalMeshComponent::GetClothingSimulationInteractor(FName)`（BlueprintCallable）与 `UChaosClothingInteractor::ResetAndTeleport/SetCollision/SetDamping/...`（`ChaosClothingSimulationInteractor.h`）可用于**每实例**调参而不改共享资产；不要写回 `SK_Guard/Wuxia_Clothing/PHYS_Guard/ChaosClothConfig`。
- 现有 `LogThreeBody` 类别 / `UE_LOG` 已在 `ThreeBodyHeroGuardPass.inl` 使用；不新增 UCLASS/UPROPERTY/UFUNCTION/持久结构体字段，不引入文件级 static/析构状态。

## 2. 最小 C++ 诊断草案（仅供参考，未编译）
思路：仅在显式配置开关下（默认关闭，不影响正式构建与性能）开启 `bWaitForParallelClothTask`，并在现有 `FHeroPassImpl::Update` 平台期/步态期间每帧或每 0.05s 把布料粒子 + 骨骼世界变换追加写成一个 NDJSON 文件（`Saved/SkirtAudit/cloth_diag_<timestamp>.ndjson`），由离线 `gait_probe.py` 读取分析。**注意：修改 `ThreeBodyHeroGuardPass.inl` 后本项目无法在离线阶段验证，必须由后续会话在常驻编辑器通过 Live Coding 编译并退出/重进 PIE 验证；若不接受任何 C++ 改动风险，直接跳过本节，用截图与交互器遥测验收。**

```cpp
// 草案（未应用/未编译；不要直接复制到现用 Source，除非后续会话明确要做真实粒子诊断）
// 1) 配置结构（仅本 inl 内非反射局部结构）：
//    bool bDebugClothParticles = false; // 默认 false，仅诊断时 JSON "debug_cloth_particles": true
//    ReadBool(*PerfObj, TEXT("debug_cloth_particles"), Out.Perf.bDebugClothParticles);
// 2) Build() 中 Body->RegisterComponent() 之后（仅诊断开关为 true 时）：
//    if (Config.Perf.bDebugClothParticles) { Body->bWaitForParallelClothTask = true; }
// 3) Impl 内增加非反射诊断成员（无需 UPROPERTY；离开 PIE 随 Impl 销毁）：
//    float ClothDiagAccum = 0.0f;
//    float ClothDiagDuration = 0.0f; // 0 表示本阶段持续写；或按 JSON 配置时长
//    FString ClothDiagPath;         // 首次写入时用 FPaths::ProjectSavedDir()/TEXT("SkirtAudit") 生成唯一文件名
// 4) Update() 每帧末尾（bLoadDone && Body && Config.Perf.bDebugClothParticles）：
//    ClothDiagAccum += DeltaSeconds;
//    if (ClothDiagAccum >= 0.033f) {
//        ClothDiagAccum = 0.0f;
//        const TMap<int32, FClothSimulData>& Data = Body->GetCurrentClothingData_GameThread();
//        const FClothSimulData* Mesh = Data.Find(0); // 唯一 cloth 资产 Wuxia_Clothing (AssetIndex 0)
//        if (Mesh && Mesh->Positions.Num() == 2352) {
//            // 手工拼一行 JSON：time, world_time, hero_speed, body_world(t/quat), legs 骨世界变换,
//            // cloth_positions_world=[x,y,z,...扁平数组 7056 个数]；用 FFileHelper::SaveStringToFile(Line, *Path, FFileHelper::EEncodingOptions::ForceUTF8WithoutBOM, &IFileManager::Get(), FILEWRITE_Append)
//        }
//    }
```

> 备注：草案使用 `FFileHelper::SaveStringToFile` 追加写文件；每帧全量 2,352 点 JSON（约 100KB/帧）会明显影响帧时，**只应用于短时诊断**，正式版本不要开启。另一个更轻量的做法是仅在 C++ 里每 0.1s 把 2,352 点与 4 条腿胶囊做距离计算并输出一行汇总统计（需要复用 `FMath::PointDistToSegment` 和 PHYS_Guard 胶囊变换，代码更长，此处不展开）。若只想人工目视，可优先使用官方 `review_hero_next.py` 连拍/现有截图和 ChaosCloth 调试绘制 CVar（如 `p.ChaosCloth.DebugDrawCollision 1` 等，仅 PIE 控制台/可视化，不改资产）。

## 3. `gait_probe.py` 接受的帧格式（真实布料粒子 ingest）
`gait_probe.py --analyze-frames <file.json> --out-dir <dir>` 接受：
- `{"samples": [frame, ...], ...}`（单 phase raw）；或
- `{"phases": {"walk": [frame, ...], "jog": [frame, ...]}, ...}`；或
- 直接 `[frame, ...]`。

`frame` 至少包含与实机 Python 捕获相同的字段：
```json
{
  "dt": 0.0167,
  "world_time": 12.345,
  "hero_speed": 170.0,
  "body_world": {"t": [x, y, z], "rotator": [pitch, yaw, roll]},
  "bones": {
    "thigh_l": [tx, ty, tz, qx, qy, qz, qw],
    "calf_l":  [tx, ty, tz, qx, qy, qz, qw],
    "thigh_r": [tx, ty, tz, qx, qy, qz, qw],
    "calf_r":  [tx, ty, tz, qx, qy, qz, qw],
    "...": "..."
  },
  "cloth_positions_world": [[x, y, z], "... 2352 points ..."]
}
```
- `cloth_positions_world` 也可放在 `frame["cloth"]["cloth_positions_world"]`；坐标须为**世界空间**（与 `GetCurrentClothingData_GameThread()` 的 `FClothSimulData::Positions` 一致；若诊断自行转成组件空间，请先转回世界或扩展分析器）。
- 只做真实布料粒子分析时，`bones` 至少要有 4 条腿骨（`thigh_l/calf_l/thigh_r/calf_r`）的世界变换和 `body_world`（当前分析器会读取）；如果同时想算蒙皮基线，需提供 Section0 所用的完整 78+ 骨。
- 输出报告 `gait_report_offline.json` 的每个 phase 下会出现 `cloth_particles`：`penetrating_particles_per_frame`、`max_depth_cm_per_frame`、`min_clearance_cm_per_frame`、`penetrating_frames`、`penetration_frame_ratio`、`longest_penetrating_run_frames`、`continuous_gait_window` 等（对 4 条腿胶囊表面有符号距离，负值=在碰撞胶囊内；注意 ChaosCloth 实际碰撞厚度为 3cm，若粒子正常避让，静止/步态下应保持非负间距）。
- `gait_probe.py --self-test` 已用真实资产的静止布料点 + 7 个已知深度（0.5..3.5cm）的合成粒子验证该 ingest 分析路径（离线单元自测，不代表实机已导出）。

## 4. 风险与边界
- 诊断代码会改变 `Source/`，需编译/Live Coding，且改动 `inl` 可能影响常驻编辑器稳定性；**不建议与本次最小数据修复一起合并**。
- 诊断写文件路径应限定在 `Saved/SkirtAudit/`（不覆盖项目资产/配置）；离开 PIE 时清空/关闭文件句柄或使用无状态追加写；不保留静态/全局状态。
- `bWaitForParallelClothTask=true` 会让 game thread 等待布料并行任务完成，增加帧内同步开销；仅诊断期间启用，验证完立即关闭/移除。
- 若核心修复后通过连续截图与交互器遥测已确认视觉和性能达标，无需实施本草案。

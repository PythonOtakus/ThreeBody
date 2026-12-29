#pragma once

#include "CoreMinimal.h"
#include "UObject/Object.h"
#include "ChaogeHeroAppearance.generated.h"

class AChaogeCharacter;
class UActorComponent;
class USceneComponent;
class UMaterialInterface;
class UMaterialInstanceDynamic;

/**
 * 行旅者（海人）外观。
 *
 * 只负责视觉：所有刚性/布料网格都由运行时 ProceduralMesh + BasicShapeMaterial 动态实例生成，
 * 不创建碰撞、不修改胶囊/移动组件/相机/探针。由 AChaogeCharacter 私有持有并送入每帧运动状态。
 *
 * 形象：束发髻、朱红发带、赭红披肩、深青分层袍摆、赭金腰封、朱红垂带、斜挎皮革行囊与卷毯。
 * 性能：全部刚性+双面布料几何约 1 万三角形、64 个可见微绘制段（1 个 MID/配色）；每帧仅重算
 * 5 块可见布料（披肩/袍摆/衬袍/腰封垂带/发带，共约 384 顶点；遮头时约 450 顶点）的顶点与法线，
 * 使用固定拓扑的 UpdateMeshSection；不使用异步烘焙、不产生运行时碰撞、无骨骼/蒙皮/额外灯光。
 */
UCLASS()
class CHAOGEUE5_API UChaogeHeroAppearance : public UObject
{
	GENERATED_BODY()

public:
	UChaogeHeroAppearance();

	/** 在角色 BeginPlay 中调用一次。 */
	void Build(AChaogeCharacter* InOwner);

	/** 每帧由角色 Tick 调用；内部自行平滑速度/重心/步态/布料，外部只需给原始状态。 */
	void Update(float DeltaSeconds, float TimeSeconds, bool bCrouched, bool bAirborne, float VerticalVelocity, bool bCarryingScroll, bool bHeadCovered);

	/** 传送/重生后清空步态、惯性、落脚与布料滞后，不改变对外状态开关。 */
	void ResetMotion();

	void SetHeadCovered(bool bCovered);
	void SetCarryingScroll(bool bCarry);
	void SetShown(bool bShown);

	bool IsBuilt() const { return bBuilt; }
	bool IsShown() const { return bShown; }
	int32 GetVisualTriangleCount() const;
	int32 GetVisualSectionCount() const;

	/** 供内部外观实现（独立命名空间的 FHeroImpl）登记 GC 引用与取配色材质。 */
	void RegisterOwnedVisual(UActorComponent* Comp);
	UMaterialInstanceDynamic* GetMaterial(uint32 HexRGB);

	virtual void BeginDestroy() override;

private:
	UPROPERTY() TObjectPtr<AChaogeCharacter> Owner;
	UPROPERTY() TObjectPtr<USceneComponent> VisualRoot;
	UPROPERTY() TArray<TObjectPtr<UActorComponent>> OwnedVisuals;
	UPROPERTY() TArray<TObjectPtr<UMaterialInstanceDynamic>> MaterialInstances;
	UPROPERTY() TObjectPtr<UMaterialInterface> BaseMaterial;

	struct FImpl;
	FImpl* Impl = nullptr;

	bool bBuilt = false;
	bool bShown = true;
	bool bDesiredHeadCovered = false;
	bool bDesiredCarrying = false;

	void ApplyExternalVisibility();
};

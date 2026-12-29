#pragma once

#include "CoreMinimal.h"
#include "Math/RandomStream.h"
#include "GameFramework/Actor.h"
#include "ThreeBodyFireInteraction.generated.h"

class UStaticMeshComponent;
class UPointLightComponent;
class UMaterialInstanceDynamic;
class USceneComponent;

/**
 * A–B 枯树火场 · 一次性火星 / 点燃辉光表现（低配友好）。
 * 只用引擎内置 /Engine/BasicShapes/Sphere 与 BasicShapeMaterial（动态实例改 Color）。
 *  - 16 个无碰撞、无阴影的小球（空闲隐藏）+ 1 盏无阴影点光（仅点燃瞬间短暂亮起）；
 *  - 空闲时整个 Actor 的 Tick 关闭，不参与每帧更新；
 *  - 不创建任何新材质资产或贴图，不联网。
 * 规则与进度仍由 AThreeBodyGameMode + FFirePlayState 唯一持有，本 Actor 纯表现、可随时销毁/重置。
 */
UCLASS()
class THREEBODY_API AThreeBodyFireFXActor : public AActor
{
	GENERATED_BODY()

public:
	AThreeBodyFireFXActor();

	virtual void BeginPlay() override;
	virtual void Tick(float DeltaSeconds) override;

	/** 幂等初始化（GameMode::StartPlay 中调用；未调用时 Trigger* 也会自动补建）。 */
	void Init();

	/** 第 1/2 次打火：短促（约 0.46s）的一小簇火星，不产生新火源。 */
	void TriggerSparks(const FVector& OriginCm, int32 StrikeIndex, float Strength = 1.0f);

	/** 第 3 次打火：更密火星 + 暖色点光快速上冲后衰减（约 1.0s），与导演层火焰同步形成点燃过渡。 */
	void TriggerIgnition(const FVector& OriginCm, float Strength = 1.0f);

	/** 立即停止并隐藏所有表现（传送 / 自检 / 重开时调用）。 */
	void StopAll();

	bool IsEffectActive() const { return EffectTime > 0.0f || BloomTime > 0.0f; }

private:
	static constexpr int32 MaxSparks = 16;

	struct FSparkParticle
	{
		FVector Pos = FVector::ZeroVector;
		FVector Vel = FVector::ZeroVector;
		float Age = 0.0f;
		float Life = 0.0f;
		float Size = 0.04f;
		bool bActive = false;
	};

	UPROPERTY() TObjectPtr<USceneComponent> SceneRoot;
	UPROPERTY() TArray<TObjectPtr<UStaticMeshComponent>> SparkMeshes;
	UPROPERTY() TObjectPtr<UPointLightComponent> BloomLight;
	UPROPERTY() TObjectPtr<UMaterialInstanceDynamic> SparkMID;

	FSparkParticle Sparks[MaxSparks];
	float BloomTime = 0.0f;
	float BloomDuration = 1.0f;
	float BloomPeak = 0.0f;
	float EffectTime = 0.0f;
	FRandomStream Rng;
	bool bBuilt = false;

	void BuildIfNeeded();
	void SpawnSpark(int32 Index, const FVector& Origin, float SpeedMin, float SpeedMax, float SizeMin, float SizeMax, float LifeMin, float LifeMax);
	void SetEffectTicking(bool bEnable);
};

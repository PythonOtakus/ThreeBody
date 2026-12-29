#include "ThreeBodyFireInteraction.h"
#include "ThreeBody.h"

#include "Components/SceneComponent.h"
#include "Components/StaticMeshComponent.h"
#include "Components/PointLightComponent.h"
#include "Engine/StaticMesh.h"
#include "Engine/World.h"
#include "Materials/MaterialInterface.h"
#include "Materials/MaterialInstanceDynamic.h"

AThreeBodyFireFXActor::AThreeBodyFireFXActor()
{
	PrimaryActorTick.bCanEverTick = true;
	PrimaryActorTick.bStartWithTickEnabled = false;
	SetCanBeDamaged(false);

	SceneRoot = CreateDefaultSubobject<USceneComponent>(TEXT("Root"));
	RootComponent = SceneRoot;
}

void AThreeBodyFireFXActor::BeginPlay()
{
	Super::BeginPlay();
	BuildIfNeeded();
	StopAll();
}

void AThreeBodyFireFXActor::Init()
{
	BuildIfNeeded();
	StopAll();
}

void AThreeBodyFireFXActor::BuildIfNeeded()
{
	if (bBuilt) return;
	bBuilt = true;

	UStaticMesh* SphereMesh = LoadObject<UStaticMesh>(nullptr, TEXT("/Engine/BasicShapes/Sphere.Sphere"));
	UMaterialInterface* BaseMat = LoadObject<UMaterialInterface>(nullptr, TEXT("/Engine/BasicShapes/BasicShapeMaterial.BasicShapeMaterial"));
	if (!SphereMesh)
	{
		UE_LOG(LogThreeBody, Warning, TEXT("[FireFX] 未找到内置 Sphere，火星表现将降级为无。"));
		return;
	}
	if (BaseMat)
	{
		SparkMID = UMaterialInstanceDynamic::Create(BaseMat, this);
		if (SparkMID)
		{
			// 炽热火星色（暖橙黄），与 BasicShapeMaterial 的 Color 参数一致（同 WorldDirector::GetMaterialHex）。
			SparkMID->SetVectorParameterValue(FName(TEXT("Color")), FLinearColor(1.0f, 0.56f, 0.14f, 1.0f));
		}
	}

	SparkMeshes.Reserve(MaxSparks);
	for (int32 I = 0; I < MaxSparks; ++I)
	{
		UStaticMeshComponent* M = NewObject<UStaticMeshComponent>(this);
		M->SetMobility(EComponentMobility::Movable);
		M->SetupAttachment(SceneRoot);
		M->RegisterComponent();
		M->SetStaticMesh(SphereMesh);
		if (SparkMID) M->SetMaterial(0, SparkMID.Get());
		M->SetCollisionEnabled(ECollisionEnabled::NoCollision);
		M->SetGenerateOverlapEvents(false);
		M->SetCastShadow(false);
		M->SetReceivesDecals(false);
		M->SetVisibility(false);
		SparkMeshes.Add(M);
	}

	BloomLight = NewObject<UPointLightComponent>(this);
	BloomLight->SetMobility(EComponentMobility::Movable);
	BloomLight->SetupAttachment(SceneRoot);
	BloomLight->RegisterComponent();
	BloomLight->SetCastShadows(false);
	BloomLight->SetAttenuationRadius(1250.0f);
	BloomLight->SetLightColor(FLinearColor(1.0f, 0.46f, 0.14f));
	BloomLight->SetIntensity(0.0f);
	BloomLight->SetVisibility(false);
}

void AThreeBodyFireFXActor::SetEffectTicking(bool bEnable)
{
	SetActorTickEnabled(bEnable);
}

void AThreeBodyFireFXActor::SpawnSpark(int32 Index, const FVector& Origin, float SpeedMin, float SpeedMax, float SizeMin, float SizeMax, float LifeMin, float LifeMax)
{
	if (!SparkMeshes.IsValidIndex(Index)) return;
	FSparkParticle& P = Sparks[Index];
	const float Azimuth = Rng.FRandRange(0.0f, 2.0f * PI);
	const float Elevation = Rng.FRandRange(0.45f, 1.35f); // 约 26°–77°，向上迸溅
	const float Speed = Rng.FRandRange(SpeedMin, SpeedMax);
	const float CosE = FMath::Cos(Elevation);
	P.Vel = FVector(FMath::Cos(Azimuth) * CosE * Speed, FMath::Sin(Azimuth) * CosE * Speed, FMath::Sin(Elevation) * Speed);
	P.Pos = Origin + FVector(Rng.FRandRange(-6.0f, 6.0f), Rng.FRandRange(-6.0f, 6.0f), Rng.FRandRange(-4.0f, 8.0f));
	P.Age = 0.0f;
	P.Life = Rng.FRandRange(LifeMin, LifeMax);
	P.Size = Rng.FRandRange(SizeMin, SizeMax);
	P.bActive = true;

	UStaticMeshComponent* M = SparkMeshes[Index];
	M->SetWorldLocationAndRotation(P.Pos, FRotator::ZeroRotator);
	M->SetWorldScale3D(FVector(P.Size, P.Size, P.Size * 1.7f));
	M->SetVisibility(true);
}

void AThreeBodyFireFXActor::TriggerSparks(const FVector& OriginCm, int32 StrikeIndex, float Strength)
{
	BuildIfNeeded();
	if (SparkMeshes.Num() == 0) return;

	// 确定性种子：便于回放与验收；同一击内不依赖全局随机。
	Rng.Initialize(0x51A7u + static_cast<int32>(FMath::Clamp(StrikeIndex, 0, 7)) * 977 + static_cast<int32>(OriginCm.X) / 100);
	const int32 Count = FMath::Clamp(StrikeIndex >= 2 ? 9 : 6, 0, MaxSparks);
	const float S = FMath::Clamp(Strength, 0.5f, 1.5f);
	for (int32 I = 0; I < Count; ++I)
	{
		const float SpeedScale = S * (StrikeIndex >= 2 ? 1.12f : 1.0f);
		SpawnSpark(I, OriginCm, 170.0f * SpeedScale, 360.0f * SpeedScale, 0.020f, 0.042f, 0.24f, 0.42f);
	}
	EffectTime = FMath::Max(EffectTime, 0.42f);
	SetEffectTicking(true);
}

void AThreeBodyFireFXActor::TriggerIgnition(const FVector& OriginCm, float Strength)
{
	BuildIfNeeded();
	if (SparkMeshes.Num() == 0) return;

	Rng.Initialize(0x1A9E7u + static_cast<int32>(OriginCm.X) / 100);
	const float S = FMath::Clamp(Strength, 0.5f, 1.5f);
	for (int32 I = 0; I < MaxSparks; ++I)
	{
		SpawnSpark(I, OriginCm, 210.0f * S, 560.0f * S, 0.026f, 0.066f, 0.34f, 0.78f);
	}
	EffectTime = FMath::Max(EffectTime, 0.80f);

	// 点燃辉光：比火星更长，快速上冲后缓慢回落，把“未燃 → 已燃”的跳变包成约 1 秒的过渡。
	BloomTime = 1.0f;
	BloomDuration = 1.0f;
	BloomPeak = 900.0f * S;
	if (BloomLight)
	{
		BloomLight->SetWorldLocation(OriginCm + FVector(0.0f, 0.0f, 26.0f));
		BloomLight->SetVisibility(true);
		BloomLight->SetIntensity(0.0f);
	}
	SetEffectTicking(true);
}

void AThreeBodyFireFXActor::StopAll()
{
	for (int32 I = 0; I < MaxSparks; ++I)
	{
		Sparks[I].bActive = false;
		if (SparkMeshes.IsValidIndex(I) && SparkMeshes[I]) SparkMeshes[I]->SetVisibility(false);
	}
	BloomTime = 0.0f;
	EffectTime = 0.0f;
	if (BloomLight)
	{
		BloomLight->SetIntensity(0.0f);
		BloomLight->SetVisibility(false);
	}
	SetEffectTicking(false);
}

void AThreeBodyFireFXActor::Tick(float DeltaSeconds)
{
	Super::Tick(DeltaSeconds);
	const float Dt = FMath::Clamp(DeltaSeconds, 0.0f, 0.25f);
	if (EffectTime > 0.0f) EffectTime = FMath::Max(0.0f, EffectTime - Dt);

	int32 ActiveCount = 0;
	for (int32 I = 0; I < MaxSparks; ++I)
	{
		FSparkParticle& P = Sparks[I];
		if (!P.bActive) continue;
		P.Age += Dt;
		if (P.Age >= P.Life)
		{
			P.bActive = false;
			if (SparkMeshes.IsValidIndex(I) && SparkMeshes[I]) SparkMeshes[I]->SetVisibility(false);
			continue;
		}
		P.Vel.Z -= 760.0f * Dt;              // 轻微重力，火星短促抛物线下坠
		P.Vel *= FMath::Max(0.0f, 1.0f - 2.4f * Dt); // 简化空气阻力
		P.Pos += P.Vel * Dt;
		const float A = P.Age / FMath::Max(0.01f, P.Life);
		const float Scale = P.Size * (1.0f - 0.74f * A * A);
		if (SparkMeshes.IsValidIndex(I) && SparkMeshes[I])
		{
			SparkMeshes[I]->SetWorldLocationAndRotation(P.Pos, FRotator::ZeroRotator);
			SparkMeshes[I]->SetWorldScale3D(FVector(Scale, Scale, Scale * 1.7f));
		}
		ActiveCount++;
	}

	if (BloomTime > 0.0f)
	{
		BloomTime = FMath::Max(0.0f, BloomTime - Dt);
		const float A = BloomDuration > 0.0f ? FMath::Clamp(1.0f - BloomTime / BloomDuration, 0.0f, 1.0f) : 1.0f;
		const float Rise = FMath::Clamp(A / 0.16f, 0.0f, 1.0f);
		const float Fall = FMath::Clamp((1.0f - A) / 0.84f, 0.0f, 1.0f);
		const float Envelope = (A < 0.16f) ? FMath::Sin(Rise * HALF_PI) : FMath::Square(Fall);
		if (BloomLight) BloomLight->SetIntensity(BloomPeak * FMath::Max(0.0f, Envelope));
		if (BloomTime <= 0.0f && BloomLight)
		{
			BloomLight->SetIntensity(0.0f);
			BloomLight->SetVisibility(false);
		}
	}

	if (ActiveCount == 0 && BloomTime <= 0.0f && EffectTime <= 0.0f)
	{
		SetEffectTicking(false);
	}
}

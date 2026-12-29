#pragma once

#include "CoreMinimal.h"
#include "GameFramework/HUD.h"
#include "ThreeBodyHUD.generated.h"

class AThreeBodyGameMode;
class AThreeBodyCharacter;
class AThreeBodyPlayerController;
class UTexture2D;

/**
 * 朝歌之路 · 电影化 Canvas HUD（Stage/UI 视觉重制版）。
 * 仍为纯 C++ AHUD Canvas 绘制，不依赖 UMG 资产、外部字体或新增模块。
 * 普通界面：日晷天象、地标揭示与紧凑地名、当前目标与履迹、体温刻度盘 / 热暴露 / 行囊、
 * 情境交互与观星进度、巨摆节律、失温求援、轮播键位提示与自然淡入淡出的 Toast。
 * 全屏舆图：地形底图 + 双湖 / 裂谷 / 金字塔 / 巨摆 / 路线 / 地标 / 玩家指针，
 * 青铜星轨边框、行路索引与地点详情；HitTestMap 与绘制共用同一布局函数。
 */
UCLASS()
class THREEBODY_API AThreeBodyHUD : public AHUD
{
	GENERATED_BODY()

public:
	AThreeBodyHUD();

	virtual void DrawHUD() override;

	/** 鼠标坐标是否命中地图上的地标或右侧行路索引；命中则输出 0-7 的地标序号。 */
	bool HitTestMap(const FVector2D& MousePos, int32& OutRegion) const;

private:
	UPROPERTY() TObjectPtr<UTexture2D> MapTexture;
	bool bTriedMapTexture = false;

	// ---- 呈现动画状态（只影响视觉过渡，不改玩法规则）----
	double LastFrameSeconds = 0.0;
	float LastDeltaSeconds = 0.016f;
	float AnimTime = 0.0f;
	float NormalAlpha = 0.0f;
	float MapAlpha = 0.0f;
	float ToastAge = 0.0f;
	float ToastAlpha = 0.0f;
	float LastToastRemaining = -1.0f;
	FString LastToastText;
	float RegionBannerAge = 9.0f;
	int32 LastRegion = -2;
	float PromptAlpha = 0.0f;
	float ObserveAlpha = 0.0f;
	float PendulumAlpha = 0.0f;
	float RescueAlpha = 0.0f;
	float ObjectivePulse = 0.0f;
	float JournalPulse = 0.0f;
	FString LastObjectiveText;
	FString LastJournalLine;
	FString ShownPromptText;
	float RegionHover[8] = { 0.0f, 0.0f, 0.0f, 0.0f, 0.0f, 0.0f, 0.0f, 0.0f };
	TMap<FString, TArray<FString>> WrapCache;

	void EnsureMapTexture();
	void ComputeMapLayout(float& OutX, float& OutY, float& OutW, float& OutH) const;
	FVector2D MapPoint(float WorldX, float WorldZ, float Mx, float My, float Mw, float Mh) const;

	void DrawNormalHud(AThreeBodyGameMode* GM, AThreeBodyCharacter* Hero, AThreeBodyPlayerController* PC);
	void DrawMap(AThreeBodyGameMode* GM, AThreeBodyCharacter* Hero, AThreeBodyPlayerController* PC);
};

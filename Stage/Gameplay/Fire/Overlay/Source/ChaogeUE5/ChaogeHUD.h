#pragma once

#include "CoreMinimal.h"
#include "GameFramework/HUD.h"
#include "ChaogeHUD.generated.h"

class AChaogeGameMode;
class AChaogeCharacter;
class AChaogePlayerController;
class UTexture2D;

/**
 * 纯 C++ Canvas HUD（不依赖 UMG 资产 / 中文字体文件）。
 * 普通界面：地标卡、目标与日志、体温 / 热暴露、携带物、巨摆相位、交互提示、Toast。
 * 全屏路线图：用导出高程生成的地形底图 + 双湖 / 裂谷 / 金字塔 / 巨摆 / 路线 / 地标 / 玩家指针；
 * 支持鼠标点击地标或右侧列表、1–8 快捷键传送。
 */
UCLASS()
class CHAOGEUE5_API AChaogeHUD : public AHUD
{
	GENERATED_BODY()

public:
	AChaogeHUD();

	virtual void DrawHUD() override;

	/** 鼠标坐标是否命中地图上的地标或右侧地标列表；命中则输出 0–7 的地标序号。 */
	bool HitTestMap(const FVector2D& MousePos, int32& OutRegion) const;

private:
	UPROPERTY() TObjectPtr<UTexture2D> MapTexture;
	bool bTriedMapTexture = false;

	void EnsureMapTexture();
	void ComputeMapLayout(float& OutX, float& OutY, float& OutW, float& OutH) const;
	FVector2D MapPoint(float WorldX, float WorldZ, float Mx, float My, float Mw, float Mh) const;

	void DrawPanel(float X, float Y, float W, float H, const FLinearColor& Fill, const FLinearColor& Border, float BorderThickness = 1.5f);
	void DrawBar(float X, float Y, float W, float H, float Fraction, const FLinearColor& Fill, const FLinearColor& Back);
	void DrawLabel(const FString& Text, float X, float Y, const FLinearColor& Color, float Scale = 1.0f, bool bSmall = false, bool bCenter = false);
	float DrawWrapped(const FString& Text, float X, float Y, float MaxWidth, const FLinearColor& Color, float Scale = 1.0f, float LineGap = 2.0f);
	void DrawRing(float Cx, float Cy, float Radius, const FLinearColor& Color, float Thickness, int32 Segments = 20);
	void DrawDashedLine(const FVector2D& A, const FVector2D& B, const FLinearColor& Color, float Thickness, float Dash, float Gap);

	void DrawNormalHud(AChaogeGameMode* GM, AChaogeCharacter* Hero, AChaogePlayerController* PC);
	void DrawFirePanel(AChaogeGameMode* GM, float Px, float Py, float Pw);
	void DrawMap(AChaogeGameMode* GM, AChaogeCharacter* Hero, AChaogePlayerController* PC);
};

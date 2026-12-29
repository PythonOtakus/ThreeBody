#include "ChaogeHUD.h"
#include "ChaogeGameMode.h"
#include "ChaogeCharacter.h"
#include "ChaogePlayerController.h"
#include "ChaogeMath.h"
#include "Generated/ChaogeWorldData.h"
#include "ChaogeUE5.h"

#include "Engine/Canvas.h"
#include "Engine/Engine.h"
#include "Engine/Font.h"
#include "Engine/Texture.h"
#include "Engine/Texture2D.h"
#include "TextureResource.h"
#include "Engine/World.h"

namespace
{
	const FLinearColor ColPanel(0.014f, 0.028f, 0.044f, 0.86f);
	const FLinearColor ColPanelSoft(0.03f, 0.055f, 0.08f, 0.9f);
	const FLinearColor ColInk(0.88f, 0.93f, 0.95f, 1.0f);
	const FLinearColor ColMuted(0.56f, 0.68f, 0.73f, 1.0f);
	const FLinearColor ColDim(0.32f, 0.42f, 0.47f, 1.0f);
	const FLinearColor ColGold = Chaoge::FromHex(0xE9C37B);
	const FLinearColor ColAccent = Chaoge::FromHex(0x9FE3F2);
	const FLinearColor ColGood = Chaoge::FromHex(0x7AD6A0);
	const FLinearColor ColWarn = Chaoge::FromHex(0xF2BC5C);
	const FLinearColor ColDanger = Chaoge::FromHex(0xF26B4A);

	FString LetterOf(TCHAR C)
	{
		FString S;
		S.AppendChar(C);
		return S;
	}
}

AChaogeHUD::AChaogeHUD()
{
	PrimaryActorTick.bCanEverTick = false;
}

void AChaogeHUD::EnsureMapTexture()
{
	if (bTriedMapTexture) return;
	bTriedMapTexture = true;
	using namespace ChaogeWorldData;
	UTexture2D* Tex = UTexture2D::CreateTransient(MapCols, MapRows, PF_B8G8R8A8);
	if (!Tex) return;
	Tex->SRGB = true;
	TArray<FColor> Pixels;
	Pixels.SetNumUninitialized(MapCols * MapRows);
	for (int32 I = 0; I < MapCols * MapRows; ++I)
	{
		Pixels[I] = FColor(MapColors[I * 3], MapColors[I * 3 + 1], MapColors[I * 3 + 2], 255);
	}
	if (Tex->GetPlatformData() && Tex->GetPlatformData()->Mips.Num() > 0)
	{
		FTexture2DMipMap& Mip = Tex->GetPlatformData()->Mips[0];
		void* Dest = Mip.BulkData.Lock(LOCK_READ_WRITE);
		if (Dest)
		{
			FMemory::Memcpy(Dest, Pixels.GetData(), Pixels.Num() * sizeof(FColor));
		}
		Mip.BulkData.Unlock();
		Tex->UpdateResource();
	}
	MapTexture = Tex;
}

void AChaogeHUD::DrawPanel(float X, float Y, float W, float H, const FLinearColor& Fill, const FLinearColor& Border, float BorderThickness)
{
	DrawRect(Fill, X, Y, W, H);
	DrawLine(X, Y, X + W, Y, Border, BorderThickness);
	DrawLine(X + W, Y, X + W, Y + H, Border, BorderThickness);
	DrawLine(X + W, Y + H, X, Y + H, Border, BorderThickness);
	DrawLine(X, Y + H, X, Y, Border, BorderThickness);
}

void AChaogeHUD::DrawBar(float X, float Y, float W, float H, float Fraction, const FLinearColor& Fill, const FLinearColor& Back)
{
	DrawRect(Back, X, Y, W, H);
	const float F = FMath::Clamp(Fraction, 0.0f, 1.0f);
	if (F > 0.001f) DrawRect(Fill, X + 1.0f, Y + 1.0f, FMath::Max(0.0f, (W - 2.0f) * F), FMath::Max(0.0f, H - 2.0f));
	DrawLine(X, Y, X + W, Y, ColDim, 1.0f);
	DrawLine(X, Y + H, X + W, Y + H, ColDim, 1.0f);
}

void AChaogeHUD::DrawLabel(const FString& Text, float X, float Y, const FLinearColor& Color, float Scale, bool bSmall, bool bCenter)
{
	if (!GEngine || Text.IsEmpty()) return;
	UFont* Font = bSmall ? GEngine->GetSmallFont() : GEngine->GetMediumFont();
	if (!Font) return;
	if (bCenter)
	{
		float W = 0.0f, H = 0.0f;
		GetTextSize(Text, W, H, Font, Scale);
		X -= W * 0.5f;
	}
	DrawText(Text, Color, X, Y, Font, Scale, false);
}

float AChaogeHUD::DrawWrapped(const FString& Text, float X, float Y, float MaxWidth, const FLinearColor& Color, float Scale, float LineGap)
{
	if (!GEngine || Text.IsEmpty()) return Y;
	UFont* Font = GEngine->GetSmallFont();
	if (!Font) return Y;
	const FString Sample = TEXT("朝歌之路地形路线朝歌之路地形路线");
	float SampleW = 0.0f, SampleH = 0.0f;
	GetTextSize(Sample, SampleW, SampleH, Font, Scale);
	const float UnitW = FMath::Max(1.0f, SampleW / 16.0f);
	const int32 MaxChars = FMath::Max(6, FMath::FloorToInt(MaxWidth / (UnitW * 0.95f)));
	const float LineH = FMath::Max(13.0f, SampleH + LineGap);
	TArray<FString> Paragraphs;
	Text.ParseIntoArrayLines(Paragraphs, false);
	float CurY = Y;
	for (const FString& Para : Paragraphs)
	{
		if (Para.IsEmpty())
		{
			CurY += LineH;
			continue;
		}
		int32 Start = 0;
		while (Start < Para.Len())
		{
			const int32 Take = FMath::Min(MaxChars, Para.Len() - Start);
			DrawText(Para.Mid(Start, Take), Color, X, CurY, Font, Scale, false);
			CurY += LineH;
			Start += Take;
		}
	}
	return CurY;
}

void AChaogeHUD::DrawRing(float Cx, float Cy, float Radius, const FLinearColor& Color, float Thickness, int32 Segments)
{
	FVector2D Prev(Cx + Radius, Cy);
	for (int32 I = 1; I <= Segments; ++I)
	{
		const float A = 2.0f * PI * static_cast<float>(I) / static_cast<float>(FMath::Max(1, Segments));
		const FVector2D P(Cx + FMath::Cos(A) * Radius, Cy + FMath::Sin(A) * Radius);
		DrawLine(Prev.X, Prev.Y, P.X, P.Y, Color, Thickness);
		Prev = P;
	}
}

void AChaogeHUD::DrawDashedLine(const FVector2D& A, const FVector2D& B, const FLinearColor& Color, float Thickness, float Dash, float Gap)
{
	const float L = FVector2D::Distance(A, B);
	if (L < 0.5f) return;
	const FVector2D Dir = (B - A) / L;
	const float Period = Dash + Gap;
	for (float S = 0.0f; S < L; S += Period)
	{
		const float E = FMath::Min(S + Dash, L);
		const FVector2D P0 = A + Dir * S;
		const FVector2D P1 = A + Dir * E;
		DrawLine(P0.X, P0.Y, P1.X, P1.Y, Color, Thickness);
	}
}

void AChaogeHUD::ComputeMapLayout(float& OutX, float& OutY, float& OutW, float& OutH) const
{
	const float SW = Canvas ? static_cast<float>(Canvas->SizeX) : 1280.0f;
	const float SH = Canvas ? static_cast<float>(Canvas->SizeY) : 720.0f;
	const float SideW = FMath::Clamp(SW * 0.275f, 330.0f, 430.0f);
	OutW = FMath::Clamp(FMath::Min(SW - SideW - 90.0f, (SH - 200.0f) * 2.0f), 520.0f, 1500.0f);
	OutH = OutW * 0.5f;
	const float Total = OutW + 16.0f + SideW;
	OutX = FMath::Max(20.0f, (SW - Total) * 0.5f);
	OutY = FMath::Max(92.0f, (SH - OutH) * 0.5f + 18.0f);
	if (OutY + OutH > SH - 66.0f) OutY = FMath::Max(76.0f, SH - 66.0f - OutH);
}

FVector2D AChaogeHUD::MapPoint(float WorldX, float WorldZ, float Mx, float My, float Mw, float Mh) const
{
	return FVector2D(Mx + (WorldX + 768.0f) / 1536.0f * Mw, My + (WorldZ + 384.0f) / 768.0f * Mh);
}

// ============================================================================
// 入口
// ============================================================================

void AChaogeHUD::DrawHUD()
{
	Super::DrawHUD();
	if (!Canvas || !GEngine) return;
	AChaogePlayerController* PC = Cast<AChaogePlayerController>(GetOwningPlayerController());
	if (!PC) return;
	AChaogeGameMode* GM = GetWorld() ? Cast<AChaogeGameMode>(GetWorld()->GetAuthGameMode()) : nullptr;
	AChaogeCharacter* Hero = Cast<AChaogeCharacter>(PC->GetPawn());
	if (!GM || !Hero) return;
	if (GM->IsHudHidden()) return;
	if (PC->IsMapOpen()) DrawMap(GM, Hero, PC);
	else DrawNormalHud(GM, Hero, PC);
}

// ============================================================================
// 普通 HUD
// ============================================================================

void AChaogeHUD::DrawNormalHud(AChaogeGameMode* GM, AChaogeCharacter* Hero, AChaogePlayerController* PC)
{
	using namespace ChaogeWorldData;
	const float SW = static_cast<float>(Canvas->SizeX);
	const float SH = static_cast<float>(Canvas->SizeY);

	// ---- 左上：当前地标卡 ----
	const float Lx = 22.0f, Ly = 20.0f, Lw = FMath::Clamp(SW * 0.37f, 400.0f, 470.0f), Lh = 236.0f;
	DrawPanel(Lx, Ly, Lw, Lh, ColPanel, ColGold, 1.4f);
	DrawLabel(TEXT("三体 · 朝歌之路  /  CH0 · UE5"), Lx + 16.0f, Ly + 12.0f, ColGold, 0.95f, true);
	const int32 Reg = GM->GetCurrentRegion();
	if (Reg >= 0)
	{
		const FRegionDef& R = Regions[FMath::Clamp(Reg, 0, NumRegions - 1)];
		DrawLabel(LetterOf(R.Id) + TEXT("  ") + R.Name, Lx + 16.0f, Ly + 36.0f, ColInk, 1.45f, false);
		DrawLabel(R.Sub, Lx + 16.0f, Ly + 70.0f, ColAccent, 0.9f, true);
		DrawWrapped(R.Desc, Lx + 16.0f, Ly + 94.0f, Lw - 32.0f, ColMuted, 0.95f, 2.0f);
	}
	else
	{
		DrawLabel(TEXT("朝歌荒原"), Lx + 16.0f, Ly + 36.0f, ColInk, 1.45f, false);
		DrawLabel(TEXT("沿金线土路前往下一处地标"), Lx + 16.0f, Ly + 70.0f, ColAccent, 0.9f, true);
		DrawWrapped(TEXT("从西南灰白曙光出发，经枯树火场、缩影岩、石窗营地、双星台地、巨摆外环，抵达王宫洞门与干仓湖岸。"), Lx + 16.0f, Ly + 94.0f, Lw - 32.0f, ColMuted, 0.95f, 2.0f);
	}
	const FVector Loc = Hero->GetActorLocation();
	const float Xm = static_cast<float>(Loc.X * 0.01), Zm = static_cast<float>(Loc.Y * 0.01);
	const float Ym = Chaoge::TerrainHeightM(Xm, Zm);
	DrawLabel(FString::Printf(TEXT("E %d   N %d   标高 %.0f m"), FMath::RoundToInt(Xm + 768.0f), FMath::RoundToInt(384.0f - Zm), Ym), Lx + 16.0f, Ly + 196.0f, ColMuted, 0.9f, true);
	DrawLabel(FString::Printf(TEXT("天象：%s%s"), *GM->GetSkyLabel(), Hero->IsFlying() ? TEXT("  ·  飞行观景") : TEXT("")), Lx + 16.0f, Ly + 214.0f, ColInk, 0.9f, true);

	// ---- 左中：A–B 枯树火塘面板（靠近火场或身处 B 时显示，不叠加永久状态栏） ----
	{
		const FVector FireHeroLoc = Hero->GetActorLocation();
		const float FDx = static_cast<float>(FireHeroLoc.X * 0.01) - Fires[0].X;
		const float FDz = static_cast<float>(FireHeroLoc.Y * 0.01) - Fires[0].Z;
		const bool bFireArea = (FDx * FDx + FDz * FDz) < 65.0f * 65.0f;
		if (!Hero->IsFlying() && (bFireArea || GM->GetFireWarmthBreakdown().bNearB))
		{
			// 常规 720p：放在地标卡下方（302..424）；矮分辨率（如 576p 冒烟窗口）自动上移，避免压住底部生存面板。
			float FirePy = Ly + Lh + 46.0f;
			const float BottomPanelTop = SH - 164.0f - 18.0f;
			if (FirePy + 122.0f > BottomPanelTop - 8.0f)
			{
				FirePy = FMath::Max(Ly + Lh + 6.0f, BottomPanelTop - 8.0f - 122.0f);
			}
			DrawFirePanel(GM, Lx, FirePy, Lw);
		}
	}

	// ---- 右上：目标 / 日志 ----
	const float Rw = FMath::Clamp(SW * 0.36f, 380.0f, 520.0f);
	const float Rx = SW - Rw - 22.0f, Ry = 20.0f, Rh = 214.0f;
	DrawPanel(Rx, Ry, Rw, Rh, ColPanel, ColGold, 1.4f);
	DrawLabel(TEXT("当前目标"), Rx + 16.0f, Ry + 12.0f, ColGold, 0.95f, true);
	float Cy = DrawWrapped(GM->GetObjectiveText(), Rx + 16.0f, Ry + 36.0f, Rw - 32.0f, ColInk, 1.0f, 2.5f);
	Cy = FMath::Min(Cy + 4.0f, Ry + Rh - 62.0f);
	DrawLine(Rx + 16.0f, Cy, Rx + Rw - 16.0f, Cy, FLinearColor(0.35f, 0.45f, 0.5f, 0.5f), 1.0f);
	DrawLabel(TEXT("日志 · 最近"), Rx + 16.0f, Cy + 6.0f, ColMuted, 0.82f, true);
	const FString LastLog = GM->GetJournalLine(0);
	if (!LastLog.IsEmpty()) DrawWrapped(LastLog, Rx + 16.0f, Cy + 26.0f, Rw - 32.0f, ColMuted, 0.88f, 1.5f);
	if (GM->IsEndingSeen())
	{
		DrawLabel(TEXT("结局已触发：第 137 号文明 · 长夜四十八年"), Rx + 16.0f, Ry + Rh - 20.0f, ColGold, 0.8f, true);
	}

	// ---- 左下：生存 / 携带 / 地标 ----
	const float BlW = FMath::Clamp(SW * 0.38f, 430.0f, 560.0f);
	const float BlH = 164.0f;
	const float BlX = 22.0f, BlY = SH - BlH - 18.0f;
	DrawPanel(BlX, BlY, BlW, BlH, ColPanel, FLinearColor(0.45f, 0.58f, 0.64f, 0.8f), 1.2f);
	const float BarW = (BlW - 50.0f) * 0.5f;
	DrawLabel(FString::Printf(TEXT("体温  %d / 100"), FMath::RoundToInt(GM->GetWarmth())), BlX + 16.0f, BlY + 10.0f, ColMuted, 0.84f, true);
	const FLinearColor WarmCol = GM->GetWarmth() < 25.0f ? ColDanger : (GM->GetWarmth() < 55.0f ? ColWarn : ColGood);
	DrawBar(BlX + 16.0f, BlY + 30.0f, BarW, 10.0f, GM->GetWarmth() / 100.0f, WarmCol, FLinearColor(0.08f, 0.11f, 0.14f, 0.9f));
	const float HeatX = BlX + 32.0f + BarW;
	const FString HeatLabel = (GM->GetSky() == EChaogeSky::Heat && GM->IsInShade()) ? TEXT("热暴露 · 岩影中") : TEXT("热暴露");
	DrawLabel(FString::Printf(TEXT("%s  %d / 100"), *HeatLabel, FMath::RoundToInt(GM->GetHeat())), HeatX, BlY + 10.0f, (GM->GetHeat() > 65.0f ? ColDanger : ColMuted), 0.84f, true);
	const FLinearColor HeatCol = GM->GetHeat() > 65.0f ? ColDanger : (GM->GetHeat() > 30.0f ? ColWarn : ColAccent);
	DrawBar(HeatX, BlY + 30.0f, BarW, 10.0f, GM->GetHeat() / 100.0f, HeatCol, FLinearColor(0.08f, 0.11f, 0.14f, 0.9f));

	const TCHAR* CarryState = GM->IsCarryingScroll() ? TEXT("搬运中") : TEXT("未持");
	DrawLabel(FString::Printf(TEXT("碎柴 %d/3   打火 %d/3   鱼干 %d (R)   皮卷 %s   入仓 %d/10"), GM->GetWoodCount(), GM->GetFireStrikeCount(), GM->GetRationCount(), CarryState, GM->GetDeliveredScrolls()), BlX + 16.0f, BlY + 54.0f, ColInk, 0.84f, true);
	DrawLabel(FString::Printf(TEXT("双星观测 %d/2   占卜 %d/6   浸泡湖解冻 %d%%   同行 %s"), GM->GetObserveCount(), GM->GetProphecyStage(), FMath::RoundToInt(GM->GetThaw() * 100.0f), GM->IsCompanionsFollowing() ? TEXT("是") : TEXT("否")), BlX + 16.0f, BlY + 78.0f, ColMuted, 0.86f, true);

	const float BoxY = BlY + 106.0f;
	for (int32 I = 0; I < NumRegions; ++I)
	{
		const float Bx = BlX + 16.0f + I * 34.0f;
		const bool bVisited = (GM->GetVisitedMask() & (1 << I)) != 0;
		const bool bCurrent = (GM->GetCurrentRegion() == I);
		const FLinearColor Fill = bCurrent ? FLinearColor(0.42f, 0.31f, 0.14f, 0.95f) : (bVisited ? FLinearColor(0.10f, 0.22f, 0.27f, 0.92f) : FLinearColor(0.05f, 0.08f, 0.11f, 0.92f));
		const FLinearColor Border = bCurrent ? ColGold : (bVisited ? ColAccent : ColDim);
		DrawPanel(Bx, BoxY, 26.0f, 24.0f, Fill, Border, 1.2f);
		DrawLabel(LetterOf(Regions[I].Id), Bx + 13.0f, BoxY + 5.0f, (bVisited || bCurrent) ? ColInk : ColMuted, 0.86f, true, true);
	}
	FString StatusLine;
	FLinearColor StatusCol = ColMuted;
	if (GM->GetRescueRemaining() > 0.0f)
	{
		StatusLine = FString::Printf(TEXT("失温求援：%.1f 秒内靠近火源或按 R 进食"), GM->GetRescueRemaining());
		StatusCol = ColDanger;
	}
	else if (GM->IsObserving())
	{
		StatusLine = TEXT("观测中：保持站立，不要移动。");
		StatusCol = ColAccent;
	}
	else if (GM->GetSky() == EChaogeSky::Heat && GM->IsInShade())
	{
		StatusLine = TEXT("处于岩影：热暴露每秒 −16，连续 2 秒完成换影。");
		StatusCol = ColGood;
	}
	else if (GM->GetFireWarmthBreakdown().bNearB && GM->IsFireLit() && GM->GetFireWarmthRate() > 0.05f)
	{
		// B 枯树火塘：把“为什么暖得快/慢”直接摊开给玩家看（朝向 / 蹲下 / 背风）。
		const FFireWarmthBreakdown& FB = GM->GetFireWarmthBreakdown();
		StatusLine = FString::Printf(TEXT("火塘回暖 %s · 背火:%s 蹲下:%s 背风:%s"),
			*DescribeFireWarmthRate(FB.RatePerSec),
			FB.bBackToFire ? TEXT("是") : TEXT("否"),
			FB.bCrouched ? TEXT("是") : TEXT("否"),
			FB.bLeeward ? TEXT("是") : TEXT("否"));
		StatusCol = FB.Tier == EFireWarmthTier::ChestOnly ? ColWarn : ColGood;
	}
	else if (GM->IsHeadCovered())
	{
		StatusLine = TEXT("蒙皮遮头中：热暴露 +3/s；岩影中仍会下降。");
		StatusCol = ColWarn;
	}
	else if (Hero->IsCrouchActive())
	{
		StatusLine = TEXT("蹲伏中：可穿过王宫矮门，移动速度降低。");
		StatusCol = ColAccent;
	}
	else
	{
		StatusLine = TEXT("T 切换天象 · V 飞行观景 · R 吃鱼干恢复体温 45");
	}
	DrawLabel(StatusLine, BlX + 16.0f, BlY + 138.0f, StatusCol, 0.84f, true);

	// ---- 右下：操作提示 ----
	const float Cw = FMath::Clamp(SW * 0.35f, 370.0f, 460.0f);
	const float Ch = 164.0f;
	const float Cx = SW - Cw - 22.0f, Cy2 = SH - Ch - 18.0f;
	DrawPanel(Cx, Cy2, Cw, Ch, ColPanel, FLinearColor(0.45f, 0.58f, 0.64f, 0.8f), 1.2f);
	DrawLabel(TEXT("操作"), Cx + 16.0f, Cy2 + 10.0f, ColGold, 0.95f, true);
	DrawLabel(TEXT("WASD / 方向键 移动 · Shift 奔跑 · 空格 跳跃"), Cx + 16.0f, Cy2 + 34.0f, ColInk, 0.82f, true);
	DrawLabel(TEXT("鼠标 视角 · 滚轮 缩放 · C 俯身 / 蹲下"), Cx + 16.0f, Cy2 + 56.0f, ColInk, 0.82f, true);
	DrawLabel(TEXT("E 交互 · R 鱼干 · T 天象 · V 飞行观景"), Cx + 16.0f, Cy2 + 78.0f, ColInk, 0.82f, true);
	DrawLabel(TEXT("M / Tab 路线图 · 1–8 地标传送 · H 隐藏 HUD"), Cx + 16.0f, Cy2 + 100.0f, ColInk, 0.82f, true);
	if (PC && PC->IsMapOpen()) DrawLabel(TEXT("地图已打开"), Cx + 16.0f, Cy2 + 128.0f, ColAccent, 0.86f, true);
	else DrawLabel(TEXT("F 区域：留意巨摆相位与摆球落点"), Cx + 16.0f, Cy2 + 128.0f, ColMuted, 0.82f, true);

	// ---- 巨摆相位条（靠近 F 巨摆阵时显示） ----
	const FVector HeroLoc = Hero->GetActorLocation();
	const float DistF = FVector::Dist2D(HeroLoc, FVector(510.0f * 100.0f, -148.0f * 100.0f, 0.0f));
	if (!Hero->IsFlying() && (GM->GetCurrentRegion() == 5 || DistF < 10500.0f))
	{
		const float Pw = FMath::Min(430.0f, SW - 80.0f);
		const float Px = (SW - Pw) * 0.5f;
		const float Py = BlY - 124.0f;
		DrawPanel(Px, Py, Pw, 52.0f, ColPanelSoft, ColGold, 1.2f);
		const float Danger = GM->GetPendulumDanger01();
		const FLinearColor DC = Danger > 0.55f ? ColDanger : ColGood;
		DrawLabel(TEXT("巨摆同步相位 · 13 座同相 · 8.0 秒/轮"), Px + 14.0f, Py + 8.0f, ColGold, 0.86f, true);
		DrawLabel(FString::Printf(TEXT("距中线 %.1f s · %s · 安全窗目标 ≥2.2 s"), GM->GetPendulumTimeToCenter(), Danger > 0.55f ? TEXT("危险（摆球过中线）") : TEXT("安全间隙")), Px + 14.0f, Py + 28.0f, DC, 0.82f, true);
		DrawBar(Px + Pw - 138.0f, Py + 13.0f, 124.0f, 9.0f, Danger, DC, FLinearColor(0.07f, 0.10f, 0.13f, 0.9f));
	}

	// ---- 交互提示 + 观测进度 ----
	const FString Prompt = GM->GetInteractPrompt();
	const bool bObs = GM->IsObserving();
	if (!Prompt.IsEmpty() || bObs)
	{
		const float Pw = FMath::Min(700.0f, SW - 80.0f);
		const float Ph = bObs ? 66.0f : 44.0f;
		const float Px = (SW - Pw) * 0.5f;
		const float Py = BlY - 64.0f - (bObs ? 20.0f : 0.0f);
		const FLinearColor PromptBorder = (GM->IsFireStriking() || GM->IsFireSparking()) ? ColWarn : ColGold;
		DrawPanel(Px, Py, Pw, Ph, FLinearColor(0.035f, 0.05f, 0.065f, 0.92f), PromptBorder, 1.4f);
		DrawLabel(Prompt, SW * 0.5f, Py + (bObs ? 10.0f : 11.0f), ColInk, 1.0f, false, true);
		if (GM->IsFireSparking() && !bObs)
		{
			// 短促火星进度（0.46 s）：视觉反馈与表现层迸溅同源。
			DrawBar(Px + 18.0f, Py + Ph - 5.0f, Pw - 36.0f, 3.0f, GM->GetFireSpark01(), FLinearColor(1.0f, 0.56f, 0.14f, 0.95f), FLinearColor(0.07f, 0.10f, 0.13f, 0.9f));
		}
		if (bObs) DrawBar(Px + 28.0f, Py + 42.0f, Pw - 56.0f, 10.0f, GM->GetObserveProgress01(), ColAccent, FLinearColor(0.07f, 0.10f, 0.13f, 0.9f));
	}

	// ---- Toast ----
	if (GM->GetToastRemaining() > 0.0f && !GM->GetToastText().IsEmpty())
	{
		const FString& T = GM->GetToastText();
		UFont* Font = GEngine->GetMediumFont();
		float Tw = 0.0f, Th = 0.0f;
		GetTextSize(T, Tw, Th, Font, 1.0f);
		float Sc = 1.0f;
		if (Tw > SW - 140.0f) Sc = (SW - 140.0f) / FMath::Max(1.0f, Tw);
		const float Pw = FMath::Min(SW - 60.0f, Tw * Sc + 44.0f);
		const float Px = (SW - Pw) * 0.5f;
		const float Py = 248.0f;
		const float Alpha = FMath::Clamp(GM->GetToastRemaining() / 0.45f, 0.0f, 1.0f);
		DrawPanel(Px, Py, Pw, 40.0f, FLinearColor(0.035f, 0.045f, 0.055f, 0.88f * Alpha), FLinearColor(ColGold.R, ColGold.G, ColGold.B, Alpha), 1.2f);
		DrawLabel(T, SW * 0.5f, Py + 9.0f, FLinearColor(ColInk.R, ColInk.G, ColInk.B, Alpha), Sc, false, true);
	}
}

// ============================================================================
// A–B 枯树火塘面板（Fire 分工新增）
// ============================================================================

void AChaogeHUD::DrawFirePanel(AChaogeGameMode* GM, float Px, float Py, float Pw)
{
	if (!GM) return;
	const float Ph = 122.0f;
	const bool bLit = GM->IsFireLit();
	const int32 Strikes = GM->GetFireStrikeCount();
	const int32 Needed = GM->GetFireStrikesNeeded();
	const bool bLock = GM->IsFireStriking();
	const bool bSpark = GM->IsFireSparking();
	const bool bIgniting = GM->IsFireIgniteTransition();
	const float InnerX = Px + 14.0f;

	DrawPanel(Px, Py, Pw, Ph, ColPanelSoft, bLit ? ColGold : FLinearColor(0.52f, 0.43f, 0.30f, 0.9f), 1.2f);
	DrawLabel(TEXT("B 枯树火塘"), InnerX, Py + 8.0f, ColGold, 0.96f, false);

	// 标题右侧的总体状态
	FString HeadText;
	FLinearColor HeadCol = ColWarn;
	if (bLit)
	{
		HeadText = bIgniting ? TEXT("营火已燃 · 火势渐旺") : TEXT("营火已燃 · 回暖中");
		HeadCol = ColGood;
	}
	else if (bLock)
	{
		HeadText = TEXT("火星刚溅起 · 引火物未燃");
		HeadCol = ColWarn;
	}
	else
	{
		HeadText = FString::Printf(TEXT("引火物未燃 · 打火 %d/%d"), Strikes, Needed);
		HeadCol = Strikes > 0 ? ColWarn : ColMuted;
	}
	DrawLabel(HeadText, Px + 136.0f, Py + 10.0f, HeadCol, 0.84f, true);

	// 打火次数小格：第 1、2 格只代表“火星”，第 3 格代表“点燃”
	for (int32 I = 0; I < Needed; ++I)
	{
		const float Sx = InnerX + I * 19.0f;
		const float Sy = Py + 39.0f;
		const bool bDone = I < Strikes;
		const FLinearColor Fill = bDone ? FLinearColor(1.0f, 0.50f, 0.12f, 0.96f) : FLinearColor(0.07f, 0.10f, 0.13f, 0.92f);
		const FLinearColor Border = bDone ? ColWarn : ColDim;
		DrawPanel(Sx, Sy, 14.0f, 9.0f, Fill, Border, 1.0f);
	}
	DrawLabel(FString::Printf(TEXT("%d/%d"), Strikes, Needed), InnerX + 62.0f, Py + 34.5f, ColMuted, 0.80f, true);

	// 主提示行
	FString MainText;
	FLinearColor MainCol = ColInk;
	if (bLit)
	{
		const FFireWarmthBreakdown& B = GM->GetFireWarmthBreakdown();
		MainText = FString::Printf(TEXT("%s %s"), *DescribeFireWarmthTier(B.Tier), *DescribeFireWarmthRate(B.RatePerSec));
		MainCol = B.Tier == EFireWarmthTier::ChestOnly ? ColWarn : ColGood;
	}
	else if (GM->GetWoodCount() < FFirePlayState::RequiredWood)
	{
		MainText = TEXT("碎柴不足：先在枯树下拾满三捆");
		MainCol = ColInk;
	}
	else if (bLock)
	{
		MainText = TEXT("火星迸溅中… 落下后再擦火镰");
		MainCol = ColWarn;
	}
	else
	{
		MainText = TEXT("按 E 打火：前两次只溅火星，第 3 次点燃");
		MainCol = ColInk;
	}
	DrawLabel(MainText, InnerX + 98.0f, Py + 34.0f, MainCol, 0.82f, true);

	// 第 3 行：状态构成 / 打火收益说明
	FString Line2, Line3;
	FLinearColor Line2Col = ColMuted;
	if (bLit)
	{
		const FFireWarmthBreakdown& B = GM->GetFireWarmthBreakdown();
		Line2 = FString::Printf(TEXT("背火:%s  蹲下:%s  背风:%s · 风向：西北风（吹向东南）"),
			B.bBackToFire ? TEXT("是") : TEXT("否"),
			B.bCrouched ? TEXT("是") : TEXT("否"),
			B.bLeeward ? TEXT("是") : TEXT("否"));
		Line2Col = B.bBackToFire ? ColInk : ColWarn;
		TArray<FString> Next;
		if (!B.bBackToFire) Next.Add(TEXT("挪步转身背对火堆"));
		if (!B.bCrouched) Next.Add(TEXT("按 C 蹲下"));
		if (!B.bLeeward) Next.Add(TEXT("移到火堆东南侧背风"));
		Line3 = (Next.Num() == 0)
			? FString(TEXT("已达最佳回暖：背火 + 蹲下 + 背风"))
			: (FString(TEXT("再加速：")) + FString::Join(Next, TEXT(" / ")));
	}
	else
	{
		Line2 = TEXT("打火后：面向火堆只暖胸口，背火/蹲下/背风回暖更快");
		Line3 = TEXT("风向：西北风 → 吹向东南 · 背风面在火堆东南侧");
	}
	DrawLabel(Line2, InnerX, Py + 58.0f, Line2Col, 0.80f, true);
	DrawLabel(Line3, InnerX, Py + 79.0f, bLit && bIgniting ? ColGold : ColMuted, 0.80f, true);

	// 底部细进度条：仅在火星 / 输入锁 / 点燃过渡期间出现
	const float BarY = Py + Ph - 15.0f;
	if (bSpark)
	{
		DrawBar(InnerX, BarY, Pw - 28.0f, 6.0f, GM->GetFireSpark01(), FLinearColor(1.0f, 0.56f, 0.14f, 0.96f), FLinearColor(0.07f, 0.10f, 0.13f, 0.92f));
	}
	else if (bLit && bIgniting)
	{
		DrawBar(InnerX, BarY, Pw - 28.0f, 6.0f, GM->GetFireIgniteBlend01(), ColGold, FLinearColor(0.07f, 0.10f, 0.13f, 0.92f));
	}
	else if (bLock)
	{
		DrawBar(InnerX, BarY, Pw - 28.0f, 6.0f, 1.0f - GM->GetFireStrikeLock01(), FLinearColor(0.80f, 0.42f, 0.14f, 0.9f), FLinearColor(0.07f, 0.10f, 0.13f, 0.92f));
	}
}

// ============================================================================
// 全屏路线图
// ============================================================================

bool AChaogeHUD::HitTestMap(const FVector2D& MousePos, int32& OutRegion) const
{
	if (!Canvas) return false;
	AChaogePlayerController* PC = Cast<AChaogePlayerController>(GetOwningPlayerController());
	if (!PC || !PC->IsMapOpen()) return false;
	AChaogeGameMode* GM = GetWorld() ? Cast<AChaogeGameMode>(GetWorld()->GetAuthGameMode()) : nullptr;
	if (GM && GM->IsHudHidden()) return false;
	using namespace ChaogeWorldData;
	float Mx, My, Mw, Mh;
	ComputeMapLayout(Mx, My, Mw, Mh);
	const float SW = static_cast<float>(Canvas->SizeX);
	const float SideW = FMath::Clamp(SW * 0.275f, 330.0f, 430.0f);
	const float Sx = Mx + Mw + 16.0f, Sy = My;

	// 1) 地图上的地标圆圈
	for (int32 I = 0; I < NumRegions; ++I)
	{
		const FVector2D P = MapPoint(Regions[I].X, Regions[I].Z, Mx, My, Mw, Mh);
		if (FVector2D::DistSquared(MousePos, P) <= 19.0f * 19.0f)
		{
			OutRegion = I;
			return true;
		}
	}
	// 2) 右侧地标列表
	if (MousePos.X >= Sx && MousePos.X <= Sx + SideW)
	{
		const float RowStart = Sy + 48.0f;
		const float RowH = FMath::Clamp((Mh - 172.0f) / 8.0f, 28.0f, 46.0f);
		const int32 Row = FMath::FloorToInt((MousePos.Y - RowStart) / RowH);
		if (Row >= 0 && Row < NumRegions)
		{
			OutRegion = Row;
			return true;
		}
	}
	return false;
}

void AChaogeHUD::DrawMap(AChaogeGameMode* GM, AChaogeCharacter* Hero, AChaogePlayerController* PC)
{
	using namespace ChaogeWorldData;
	const float SW = static_cast<float>(Canvas->SizeX);
	const float SH = static_cast<float>(Canvas->SizeY);
	float Mx, My, Mw, Mh;
	ComputeMapLayout(Mx, My, Mw, Mh);
	const float SideW = FMath::Clamp(SW * 0.275f, 330.0f, 430.0f);
	const float Sx = Mx + Mw + 16.0f, Sy = My;

	// 背景与标题
	DrawRect(FLinearColor(0.010f, 0.017f, 0.027f, 0.94f), 0.0f, 0.0f, SW, SH);
	DrawLabel(TEXT("朝歌之路 · 地形与路线图"), Mx, My - 56.0f, ColGold, 1.35f, false);
	DrawLabel(TEXT("1536 × 768 m · 3 m 高程网格 · 72 个 128 m 逻辑格 · 导出自 js/chaoge-data.js"), Mx + 2.0f, My - 26.0f, ColMuted, 0.86f, true);
	{
		const FString SkyInfo = FString::Printf(TEXT("天象：%s  ·  浸泡湖解冻 %d%%"), *GM->GetSkyLabel(), FMath::RoundToInt(GM->GetThaw() * 100.0f));
		float SkyW = 0.0f, SkyH = 0.0f;
		GetTextSize(SkyInfo, SkyW, SkyH, GEngine->GetSmallFont(), 0.86f);
		DrawLabel(SkyInfo, Sx + SideW - static_cast<float>(SkyW), My - 26.0f, ColMuted, 0.86f, true);
	}

	// 地形底图（优先使用运行时生成的 96×48 纹理，失败则退回矩形填充）
	DrawRect(FLinearColor(0.015f, 0.025f, 0.035f, 1.0f), Mx - 3.0f, My - 3.0f, Mw + 6.0f, Mh + 6.0f);
	EnsureMapTexture();
	if (MapTexture)
	{
		DrawTexture(MapTexture, Mx, My, Mw, Mh, 0.0f, 0.0f, 1.0f, 1.0f);
	}
	else
	{
		const float Tw = Mw / static_cast<float>(MapCols);
		const float Th = Mh / static_cast<float>(MapRows);
		for (int32 Iy = 0; Iy < MapRows; ++Iy)
		{
			for (int32 Ix = 0; Ix < MapCols; ++Ix)
			{
				const int32 O = (Iy * MapCols + Ix) * 3;
				const FLinearColor C = FLinearColor::FromSRGBColor(FColor(MapColors[O], MapColors[O + 1], MapColors[O + 2], 255));
				DrawRect(C, Mx + Ix * Tw, My + Iy * Th, Tw + 0.6f, Th + 0.6f);
			}
		}
	}
	// 128 m 逻辑格网
	for (int32 I = 0; I <= 12; ++I)
	{
		const float X = Mx + Mw * static_cast<float>(I) / 12.0f;
		DrawLine(X, My, X, My + Mh, FLinearColor(0.55f, 0.68f, 0.70f, 0.14f), 1.0f);
	}
	for (int32 J = 0; J <= 6; ++J)
	{
		const float Y = My + Mh * static_cast<float>(J) / 6.0f;
		DrawLine(Mx, Y, Mx + Mw, Y, FLinearColor(0.55f, 0.68f, 0.70f, 0.14f), 1.0f);
	}
	DrawPanel(Mx, My, Mw, Mh, FLinearColor(0.0f, 0.0f, 0.0f, 0.0f), FLinearColor(0.84f, 0.70f, 0.45f, 0.75f), 1.6f);

	// 双湖（把 q=1.19 的外轮廓按 1/1.19 缩到 q=1.0 水面边界）
	auto DrawLake = [&](const FWaterDef& W, const FColoredPoint* Outline, const TCHAR* Label, float LabelDx, float LabelDy)
	{
		FVector2D Prev;
		for (int32 I = 0; I <= LakeOutlineCount; ++I)
		{
			const FColoredPoint& P = Outline[I % LakeOutlineCount];
			const float X = W.X + (P.X - W.X) / 1.19f;
			const float Z = W.Z + (P.Z - W.Z) / 1.19f;
			const FVector2D S = MapPoint(X, Z, Mx, My, Mw, Mh);
			if (I > 0) DrawLine(Prev.X, Prev.Y, S.X, S.Y, FLinearColor(0.60f, 0.86f, 0.94f, 0.95f), 2.2f);
			Prev = S;
		}
		const FVector2D LP = MapPoint(W.X, W.Z, Mx, My, Mw, Mh);
		DrawLabel(Label, LP.X + LabelDx, LP.Y + LabelDy, FLinearColor(0.82f, 0.94f, 0.98f, 1.0f), 0.88f, true, true);
	};
	DrawLake(HotWater, LakeHotOutline, TEXT("避热湖"), 0.0f, -2.0f);
	DrawLake(SoakWater, LakeSoakOutline, TEXT("浸泡湖"), 0.0f, -2.0f);

	// 裂谷
	{
		FVector2D Prev = MapPoint(RiftLine[0].X, RiftLine[0].Z, Mx, My, Mw, Mh);
		for (int32 I = 1; I < 7; ++I)
		{
			const FVector2D P = MapPoint(RiftLine[I].X, RiftLine[I].Z, Mx, My, Mw, Mh);
			DrawLine(Prev.X, Prev.Y, P.X, P.Y, FLinearColor(0.03f, 0.04f, 0.06f, 0.92f), 6.0f);
			DrawDashedLine(Prev, P, FLinearColor(0.70f, 0.84f, 0.90f, 0.95f), 2.0f, 8.0f, 6.0f);
			Prev = P;
		}
		const FVector2D RP = MapPoint(-198.0f, 112.0f, Mx, My, Mw, Mh);
		DrawLabel(TEXT("裂谷 · 上层贴壁 / 下层冰沟"), RP.X, RP.Y, FLinearColor(0.80f, 0.90f, 0.94f, 1.0f), 0.82f, true, true);
	}

	// 金字塔与王宫洞门
	{
		const FVector2D Center = MapPoint(PyramidCenterX, PyramidCenterZ, Mx, My, Mw, Mh);
		FVector2D Corners[4];
		for (int32 I = 0; I < 4; ++I)
		{
			Corners[I] = MapPoint(PyramidCorners[I].X, PyramidCorners[I].Z, Mx, My, Mw, Mh);
			DrawLine(Center.X, Center.Y, Corners[I].X, Corners[I].Y, FLinearColor(0.62f, 0.68f, 0.72f, 0.8f), 1.2f);
		}
		for (int32 I = 0; I < 4; ++I)
		{
			const FVector2D& A = Corners[I];
			const FVector2D& B = Corners[(I + 1) % 4];
			DrawLine(A.X, A.Y, B.X, B.Y, FLinearColor(0.88f, 0.91f, 0.93f, 0.95f), 2.0f);
			const FVector2D A2 = Center + (A - Center) * 0.55f;
			const FVector2D B2 = Center + (B - Center) * 0.55f;
			DrawLine(A2.X, A2.Y, B2.X, B2.Y, FLinearColor(0.55f, 0.62f, 0.68f, 0.7f), 1.0f);
		}
		DrawLabel(TEXT("王宫金字塔"), Center.X, Center.Y + 46.0f, FLinearColor(0.90f, 0.92f, 0.94f, 1.0f), 0.86f, true, true);
	}

	// 13 座巨摆
	for (int32 I = 0; I < NumPendulums; ++I)
	{
		const FVector2D P = MapPoint(Pendulums[I].X, Pendulums[I].Z, Mx, My, Mw, Mh);
		DrawRect(FLinearColor(0.04f, 0.08f, 0.11f, 0.9f), P.X - 3.2f, P.Y - 3.2f, 6.4f, 6.4f);
		DrawRing(P.X, P.Y, 5.0f, FLinearColor(0.85f, 0.90f, 0.93f, 0.95f), 1.3f, 12);
		DrawLine(P.X, P.Y - 8.0f, P.X, P.Y + 4.0f, FLinearColor(0.86f, 0.92f, 0.95f, 0.9f), 1.2f);
	}
	{
		const FVector2D FP = MapPoint(520.0f, -170.0f, Mx, My, Mw, Mh);
		DrawLabel(TEXT("巨摆阵 · 13 座同步"), FP.X, FP.Y + 12.0f, FLinearColor(0.86f, 0.92f, 0.96f, 1.0f), 0.82f, true, true);
	}

	// 路线
	for (int32 R = 0; R < NumRoutes; ++R)
	{
		const FRouteDef& Def = Routes[R];
		const FString Key(Def.Key);
		FLinearColor LineCol = ColGold;
		float Thick = 2.6f;
		bool bDashed = Def.bDash;
		float Dash = 8.0f, Gap = 6.0f;
		if (Key == TEXT("gold")) { LineCol = Chaoge::FromHex(0xF6BF66); Thick = 3.4f; bDashed = false; }
		else if (Key == TEXT("altLower")) { LineCol = Chaoge::FromHex(0x83D5E5); Thick = 2.4f; Dash = 8.0f; Gap = 6.0f; }
		else if (Key == TEXT("altRidge") || Key == TEXT("altPatrol")) { LineCol = Chaoge::FromHex(0x7FB5C8); Thick = 2.2f; Dash = 8.0f; Gap = 6.0f; }
		else if (Def.bUnlockable) { LineCol = Chaoge::FromHex(0xF2ECDC, Key == TEXT("unlockTransport") && !GM->IsTransportUnlocked() ? 0.55f : 0.95f); Thick = 2.0f; Dash = 2.0f; Gap = 6.0f; }
		for (int32 I = 0; I < Def.NumPoints - 1; ++I)
		{
			const FColoredPoint& A = RoutePoints[Def.FirstPoint + I];
			const FColoredPoint& B = RoutePoints[Def.FirstPoint + I + 1];
			const FVector2D SA = MapPoint(A.X, A.Z, Mx, My, Mw, Mh);
			const FVector2D SB = MapPoint(B.X, B.Z, Mx, My, Mw, Mh);
			if (bDashed)
			{
				DrawDashedLine(SA, SB, LineCol, Thick, Dash, Gap);
			}
			else
			{
				DrawLine(SA.X + 1.2f, SA.Y + 1.6f, SB.X + 1.2f, SB.Y + 1.6f, FLinearColor(0.03f, 0.05f, 0.07f, 0.6f), Thick + 2.0f);
				DrawLine(SA.X, SA.Y, SB.X, SB.Y, LineCol, Thick);
			}
		}
	}

	// 地标
	const int32 CurReg = GM->GetCurrentRegion();
	for (int32 I = 0; I < NumRegions; ++I)
	{
		const FVector2D P = MapPoint(Regions[I].X, Regions[I].Z, Mx, My, Mw, Mh);
		const bool bVisited = (GM->GetVisitedMask() & (1 << I)) != 0;
		const bool bCurrent = (I == CurReg);
		const FLinearColor RingCol = bCurrent ? ColAccent : (bVisited ? ColGold : FLinearColor(0.68f, 0.62f, 0.50f, 0.9f));
		DrawRect(FLinearColor(0.04f, 0.08f, 0.11f, 0.95f), P.X - 13.0f, P.Y - 13.0f, 26.0f, 26.0f);
		DrawRing(P.X, P.Y, 13.0f, RingCol, 2.2f, 20);
		DrawLabel(LetterOf(Regions[I].Id), P.X, P.Y - 8.0f, RingCol, 1.15f, false, true);
		const float LabelDy = (I == 6) ? -34.0f : 18.0f; // G 靠近地图右缘，名称放到上方
		const FString NameLine = FString::Printf(TEXT("%s +%.0fm"), Regions[I].Name, Regions[I].Elev);
		DrawLabel(NameLine, FMath::Clamp(static_cast<float>(P.X), Mx + 46.0f, Mx + Mw - 46.0f), static_cast<float>(P.Y) + LabelDy, ColInk, 0.82f, true, true);
	}

	// 玩家指针（朝向为镜头 yaw）
	{
		const FVector Loc = Hero->GetActorLocation();
		const FVector2D P = MapPoint(static_cast<float>(Loc.X * 0.01), static_cast<float>(Loc.Y * 0.01), Mx, My, Mw, Mh);
		const float YawRad = FMath::DegreesToRadians(PC->GetControlRotation().Yaw);
		const FVector2D Dir(FMath::Cos(YawRad), FMath::Sin(YawRad));
		const FVector2D Perp(-Dir.Y, Dir.X);
		const FVector2D Tip = P + Dir * 14.0f;
		const FVector2D Left = P - Dir * 8.0f + Perp * 6.5f;
		const FVector2D Right = P - Dir * 8.0f - Perp * 6.5f;
		DrawLine(Tip.X, Tip.Y, Left.X, Left.Y, FLinearColor(0.03f, 0.10f, 0.14f, 0.95f), 4.5f);
		DrawLine(Tip.X, Tip.Y, Right.X, Right.Y, FLinearColor(0.03f, 0.10f, 0.14f, 0.95f), 4.5f);
		DrawLine(Left.X, Left.Y, Right.X, Right.Y, FLinearColor(0.03f, 0.10f, 0.14f, 0.95f), 4.5f);
		DrawLine(Tip.X, Tip.Y, Left.X, Left.Y, ColAccent, 2.4f);
		DrawLine(Tip.X, Tip.Y, Right.X, Right.Y, ColAccent, 2.4f);
		DrawLine(Left.X, Left.Y, Right.X, Right.Y, ColAccent, 2.4f);
		DrawLabel(TEXT("你的位置"), P.X, P.Y + 16.0f, ColAccent, 0.8f, true, true);
	}

	// 指北、比例尺
	{
		const float Nx = Mx + Mw - 26.0f, Ny = My + 26.0f;
		DrawLine(Nx, Ny + 18.0f, Nx, Ny - 10.0f, FLinearColor(0.96f, 0.92f, 0.82f, 0.95f), 2.6f);
		DrawLine(Nx, Ny - 10.0f, Nx - 5.0f, Ny + 1.0f, FLinearColor(0.96f, 0.92f, 0.82f, 0.95f), 2.6f);
		DrawLine(Nx, Ny - 10.0f, Nx + 5.0f, Ny + 1.0f, FLinearColor(0.96f, 0.92f, 0.82f, 0.95f), 2.6f);
		DrawLabel(TEXT("北"), Nx, Ny + 20.0f, FLinearColor(0.96f, 0.92f, 0.82f, 0.95f), 0.82f, true, true);

		const float Sx0 = Mx + 18.0f, Sy0 = My + Mh - 22.0f;
		const float Len = Mw * (128.0f / 1536.0f);
		DrawLine(Sx0, Sy0, Sx0 + Len, Sy0, FLinearColor(0.96f, 0.92f, 0.82f, 0.95f), 2.4f);
		DrawLine(Sx0, Sy0 - 4.0f, Sx0, Sy0 + 4.0f, FLinearColor(0.96f, 0.92f, 0.82f, 0.95f), 2.0f);
		DrawLine(Sx0 + Len, Sy0 - 4.0f, Sx0 + Len, Sy0 + 4.0f, FLinearColor(0.96f, 0.92f, 0.82f, 0.95f), 2.0f);
		DrawLabel(TEXT("128 m"), Sx0 + Len * 0.5f, Sy0 - 17.0f, FLinearColor(0.96f, 0.92f, 0.82f, 0.95f), 0.8f, true, true);
	}

	// 图例
	{
		const float Ly = My + Mh + 14.0f;
		float Lx = Mx + 4.0f;
		auto Legend = [&](const FLinearColor& C, bool bDashed, const TCHAR* Label)
		{
			if (bDashed) DrawDashedLine(FVector2D(Lx, Ly + 7.0f), FVector2D(Lx + 30.0f, Ly + 7.0f), C, 2.5f, 6.0f, 4.0f);
			else DrawLine(Lx, Ly + 7.0f, Lx + 30.0f, Ly + 7.0f, C, 2.8f);
			Lx += 36.0f;
			DrawLabel(Label, Lx, Ly, ColInk, 0.84f, true);
			float Tw = 0.0f, Th = 0.0f;
			GetTextSize(Label, Tw, Th, GEngine->GetSmallFont(), 0.84f);
			Lx += Tw + 22.0f;
		};
		Legend(Chaoge::FromHex(0xF6BF66), false, TEXT("建议首通 1946 m"));
		Legend(Chaoge::FromHex(0x83D5E5), true, TEXT("替代路线"));
		Legend(Chaoge::FromHex(0xF2ECDC), true, TEXT("解锁捷径（绳梯为垂直崖梯）"));
		Legend(Chaoge::FromHex(0x9FD0DF), false, TEXT("双湖 / 裂谷崖线"));
	}

	// 右侧地标面板
	DrawPanel(Sx, Sy, SideW, Mh, ColPanel, ColGold, 1.4f);
	DrawLabel(TEXT("地标列表 · 点击或按 1–8 传送"), Sx + 14.0f, Sy + 12.0f, ColGold, 0.95f, true);
	const float RowStart = Sy + 48.0f;
	const float RowH = FMath::Clamp((Mh - 172.0f) / 8.0f, 28.0f, 46.0f);
	for (int32 I = 0; I < NumRegions; ++I)
	{
		const float Y = RowStart + I * RowH;
		const bool bVisited = (GM->GetVisitedMask() & (1 << I)) != 0;
		const bool bCurrent = (I == CurReg);
		if (bCurrent) DrawRect(FLinearColor(0.25f, 0.20f, 0.11f, 0.75f), Sx + 6.0f, Y + 1.0f, SideW - 12.0f, RowH - 2.0f);
		else if (bVisited) DrawRect(FLinearColor(0.06f, 0.13f, 0.16f, 0.6f), Sx + 6.0f, Y + 1.0f, SideW - 12.0f, RowH - 2.0f);
		DrawLine(Sx + 8.0f, Y + RowH, Sx + SideW - 8.0f, Y + RowH, FLinearColor(0.3f, 0.4f, 0.45f, 0.35f), 1.0f);
		const FLinearColor LC = bCurrent ? ColGold : (bVisited ? ColAccent : ColMuted);
		DrawLabel(LetterOf(Regions[I].Id), Sx + 22.0f, Y + RowH * 0.5f - 9.0f, LC, 1.05f, false, true);
		DrawLabel(Regions[I].Name, Sx + 44.0f, Y + RowH * 0.5f - 9.0f, bCurrent || bVisited ? ColInk : ColMuted, 0.92f, true);
		const FString RightText = FString::Printf(TEXT("%s  +%.0fm"), bVisited ? TEXT("已访") : TEXT("未访"), Regions[I].Elev);
		float Rw2 = 0.0f, Rh2 = 0.0f;
		GetTextSize(RightText, Rw2, Rh2, GEngine->GetSmallFont(), 0.82f);
		DrawLabel(RightText, Sx + SideW - 14.0f - Rw2, Y + RowH * 0.5f - 9.0f, bVisited ? ColGood : ColDim, 0.82f, true);
	}

	const int32 DescIdx = (CurReg >= 0) ? CurReg : 0;
	const float DescY = RowStart + RowH * 8.0f + 10.0f;
	const FString DescTitle = LetterOf(Regions[DescIdx].Id) + TEXT(" · ") + Regions[DescIdx].Name + TEXT("  ") + Regions[DescIdx].Sub;
	DrawLabel(DescTitle, Sx + 14.0f, DescY, ColGold, 0.9f, true);
	float Dy = DrawWrapped(Regions[DescIdx].Desc, Sx + 14.0f, DescY + 22.0f, SideW - 28.0f, ColMuted, 0.9f, 2.0f);
	const float LimitY = Sy + Mh - 50.0f;
	if (Dy < LimitY - 22.0f)
	{
		const FString Log = GM->GetJournalLine(0);
		if (!Log.IsEmpty()) DrawWrapped(Log, Sx + 14.0f, FMath::Min(Dy + 6.0f, LimitY - 22.0f), SideW - 28.0f, ColAccent, 0.86f, 1.5f);
	}
	DrawLine(Sx + 12.0f, Sy + Mh - 44.0f, Sx + SideW - 12.0f, Sy + Mh - 44.0f, FLinearColor(0.4f, 0.5f, 0.55f, 0.5f), 1.0f);
	DrawLabel(TEXT("M / Tab / Esc 关闭地图 · 点击圆圈或列表传送"), Sx + 14.0f, Sy + Mh - 36.0f, ColInk, 0.82f, true);
	DrawLabel(TEXT("金线：A→B→C→D→E→F→G→H；白点线为可解锁捷径"), Sx + 14.0f, Sy + Mh - 20.0f, ColMuted, 0.8f, true);
}

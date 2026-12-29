#include "ThreeBodyHUD.h"
#include "ThreeBodyGameMode.h"
#include "ThreeBodyCharacter.h"
#include "ThreeBodyPlayerController.h"
#include "ThreeBodyMath.h"
#include "Generated/ThreeBodyWorldData.h"
#include "ThreeBody.h"

#include "Engine/Canvas.h"
#include "Engine/Engine.h"
#include "Engine/Font.h"
#include "Engine/Texture.h"
#include "Engine/Texture2D.h"
#include "TextureResource.h"
#include "Engine/World.h"
#include "HAL/PlatformTime.h"
#include "HAL/FileManager.h"
#include "HAL/PlatformProcess.h"
#include "Misc/Paths.h"
#include "UObject/Package.h"
#include "UObject/UObjectGlobals.h"
#include "CanvasItem.h"

// 朝歌之路 · Canvas HUD（HUDNext 电影化细节重制）。
// 普通 HUD 与共享绘制层（既有中文字体、程序化形状贴图、行内键帽、宽字距标题、图标）位于私有
// ThreeBodyHUDLook.inl，仍只在 ThreeBodyHUD.cpp 编译单元内；不改 ThreeBodyHUD.h 的类布局、
// 反射声明、构建配置或资源资产，便于同一常驻编辑器 Live Coding 热更新。
// HUDNext 要点：
//  - 轻量化局部羽化墨晕替代厚重圆角面板；顶左紧凑地点 / 顶中日晷与行路针 / 顶右当前目标 /
//    底左体温·热暴露·行囊与“行记”对话履迹 / 底中行内键帽交互·观星·字幕·巨摆·求援 / 底右 M·H 键位。
//  - 探索导航：日晷下方行路针指出下一处未访地标方向与距离；危机氛围只做低透明四角暗涌。
//  - 字幕连续过渡：ToastAge < 0 表示上一条 → 当前条交叉淡入；重复抵达 Toast 仍与揭示卡去重。
namespace
{
#include "ThreeBodyHUDLook.inl"

	// ========================================================================
	// 全屏舆图：布局、坐标换算与绘制辅助。HitTestMap 与 DrawMap 共用 MakeMapLayout / RegionAtMouse。
	// ========================================================================
	struct FMapLayout
	{
		float SW = 1280.0f;
		float SH = 720.0f;
		float U = 1.0f;
		float MarginX = 36.0f;
		float TopY = 23.0f;
		float HeaderH = 52.0f;
		float FooterH = 22.0f;
		float LegendH = 26.0f;
		float Gap = 16.0f;
		float SideW = 392.0f;
		float SheetX = 36.0f;
		float SheetY = 83.0f;
		float SheetW = 800.0f;
		float SheetH = 400.0f;
		float SideX = 852.0f;
		float SideY = 83.0f;
		float SideH = 546.0f;
		float SideHeaderH = 38.0f;
		float SideFooterH = 44.0f;
		float RowStart = 121.0f;
		float RowH = 40.0f;
		float DetailY = 447.0f;
		float DetailBottom = 586.0f;
		float LegendY = 488.0f;
		float FooterY = 700.0f;
		float MarkerR = 14.0f;
		float MarkerHitR = 21.0f;
	};

	FMapLayout MakeMapLayout(float SW, float SH)
	{
		FMapLayout L;
		L.SW = SW;
		L.SH = SH;
		L.U = ComputeUiScale(SH);
		const float U = L.U;
		L.MarginX = FMath::Clamp(SW * 0.028f, 18.0f * U, 44.0f * U);
		L.TopY = FMath::Clamp(SH * 0.032f, 14.0f * U, 34.0f * U);
		L.HeaderH = 52.0f * U;
		L.FooterH = 22.0f * U;
		L.LegendH = 26.0f * U;
		L.Gap = FMath::Clamp(16.0f * U, 12.0f, 26.0f * U);
		L.SideW = FMath::Clamp(SW * 0.305f, 290.0f * U, 430.0f * U);
		const float ContentBottom = SH - 30.0f * U;
		L.SheetY = L.TopY + L.HeaderH + 8.0f * U;
		const float AvailW = SW - 2.0f * L.MarginX - L.SideW - L.Gap;
		const float AvailH = ContentBottom - L.SheetY - L.LegendH - 6.0f * U;
		L.SheetW = FMath::Max(260.0f * U, FMath::Min(AvailW, AvailH * 2.0f));
		L.SheetH = L.SheetW * 0.5f;
		L.SheetX = L.MarginX;
		L.LegendY = L.SheetY + L.SheetH + 5.0f * U;

		L.SideX = L.SheetX + L.SheetW + L.Gap;
		L.SideY = L.SheetY;
		const float MaxSideH = FMath::Max(300.0f * U, ContentBottom - L.SideY);
		L.SideH = FMath::Clamp(L.SheetH + L.LegendH + 120.0f * U, 470.0f * U, MaxSideH);
		L.SideHeaderH = 38.0f * U;
		L.SideFooterH = 44.0f * U;
		const float DetailMin = 112.0f * U;
		const float RowAvail = L.SideH - L.SideHeaderH - L.SideFooterH - DetailMin - 14.0f * U;
		L.RowH = FMath::Clamp(RowAvail / 8.0f, 25.0f * U, 40.0f * U);
		L.RowStart = L.SideY + L.SideHeaderH;
		L.DetailY = L.RowStart + 8.0f * L.RowH + 6.0f * U;
		L.DetailBottom = L.SideY + L.SideH - L.SideFooterH;
		L.MarkerR = 14.0f * U;
		L.MarkerHitR = 21.0f * U;
		L.FooterY = SH - 20.0f * U;
		return L;
	}

	FVector2D MapToSheet(float WorldX, float WorldZ, const FMapLayout& L)
	{
		return FVector2D(
			L.SheetX + (WorldX + 768.0f) / 1536.0f * L.SheetW,
			L.SheetY + (WorldZ + 384.0f) / 768.0f * L.SheetH);
	}

	bool RegionAtMouse(float MouseX, float MouseY, const FMapLayout& L, int32& OutRegion)
	{
		using namespace ThreeBodyWorldData;
		for (int32 I = 0; I < NumRegions; ++I)
		{
			const FVector2D P = MapToSheet(Regions[I].X, Regions[I].Z, L);
			const float Dx = MouseX - static_cast<float>(P.X);
			const float Dy = MouseY - static_cast<float>(P.Y);
			if (Dx * Dx + Dy * Dy <= L.MarkerHitR * L.MarkerHitR)
			{
				OutRegion = I;
				return true;
			}
		}
		if (MouseX >= L.SideX && MouseX <= L.SideX + L.SideW
			&& MouseY >= L.RowStart && MouseY < L.RowStart + static_cast<float>(NumRegions) * L.RowH)
		{
			const int32 Row = FMath::Clamp(FMath::FloorToInt((MouseY - L.RowStart) / FMath::Max(1.0f, L.RowH)), 0, NumRegions - 1);
			OutRegion = Row;
			return true;
		}
		return false;
	}

	void DrawLakeOutline(FUI& Ui, const FMapLayout& L, const ThreeBodyWorldData::FWaterDef& W, const ThreeBodyWorldData::FColoredPoint* Outline, const FLinearColor& Tone, float Alpha)
	{
		using namespace ThreeBodyWorldData;
		// 96 点导出轮廓：主轮廓每 2 点取 1（48 段），柔光每 4 点取 1（24 段），
		// 在 640-1200px 图面上仍平滑，并把双湖总线段数从 384 降至 144。
		for (int32 Pass = 0; Pass < 2; ++Pass)
		{
			const bool bGlow = Pass == 0;
			const int32 Step = bGlow ? 4 : 2;
			for (int32 I = 0; I < LakeOutlineCount; I += Step)
			{
				const FColoredPoint& P0 = Outline[I];
				const FColoredPoint& P1 = Outline[(I + Step) % LakeOutlineCount];
				// 导出轮廓为 q=1.19，这里缩至 q=1.0 水面边界，与旧版地图坐标保持一致
				const FVector2D S0 = MapToSheet(W.X + (P0.X - W.X) / 1.19f, W.Z + (P0.Z - W.Z) / 1.19f, L);
				const FVector2D S1 = MapToSheet(W.X + (P1.X - W.X) / 1.19f, W.Z + (P1.Z - W.Z) / 1.19f, L);
				if (bGlow) Ui.Line(static_cast<float>(S0.X), static_cast<float>(S0.Y), static_cast<float>(S1.X), static_cast<float>(S1.Y), Tone, 2.8f, Alpha * 0.22f);
				else Ui.Line(static_cast<float>(S0.X), static_cast<float>(S0.Y), static_cast<float>(S1.X), static_cast<float>(S1.Y), Tone, 1.25f, Alpha);
			}
		}
	}

	void DrawMapRoute(FUI& Ui, const AThreeBodyGameMode* GM, const FMapLayout& L, int32 R, float AnimTime)
	{
		using namespace ThreeBodyWorldData;
		const FRouteDef& Def = Routes[R];
		const FString Key(Def.Key);
		const float U = Ui.U;
		const bool bUnlock = Def.bUnlockable;
		const bool bGold = Key == TEXT("gold");
		const bool bTransport = Key == TEXT("unlockTransport");

		if (bUnlock)
		{
			if (bTransport)
			{
				const bool bOn = GM->IsTransportUnlocked();
				const FLinearColor C = bOn ? ColGoldBright : ColIvoryDim;
				const float A = bOn ? 0.94f : 0.30f;
				for (int32 I = 0; I < Def.NumPoints - 1; ++I)
				{
					const FColoredPoint& A0 = RoutePoints[Def.FirstPoint + I];
					const FColoredPoint& B0 = RoutePoints[Def.FirstPoint + I + 1];
					const FVector2D SA = MapToSheet(A0.X, A0.Z, L);
					const FVector2D SB = MapToSheet(B0.X, B0.Z, L);
					Ui.Dashed(static_cast<float>(SA.X), static_cast<float>(SA.Y), static_cast<float>(SB.X), static_cast<float>(SB.Y), C, bOn ? 1.5f : 1.1f, (bOn ? 3.2f : 1.8f) * U, (bOn ? 4.0f : 5.0f) * U, A);
				}
			}
			else
			{
				const FLinearColor C = Key == TEXT("unlockLadder") ? ColCyan : ColIvoryDim;
				const float A = Key == TEXT("unlockLadder") ? 0.42f : 0.28f;
				for (int32 I = 0; I < Def.NumPoints - 1; ++I)
				{
					const FColoredPoint& A0 = RoutePoints[Def.FirstPoint + I];
					const FColoredPoint& B0 = RoutePoints[Def.FirstPoint + I + 1];
					const FVector2D SA = MapToSheet(A0.X, A0.Z, L);
					const FVector2D SB = MapToSheet(B0.X, B0.Z, L);
					Ui.Dashed(static_cast<float>(SA.X), static_cast<float>(SA.Y), static_cast<float>(SB.X), static_cast<float>(SB.Y), C, 1.0f, 1.8f * U, 5.0f * U, A);
				}
			}
			return;
		}

		if (bGold)
		{
			for (int32 I = 0; I < Def.NumPoints - 1; ++I)
			{
				const FColoredPoint& A0 = RoutePoints[Def.FirstPoint + I];
				const FColoredPoint& B0 = RoutePoints[Def.FirstPoint + I + 1];
				const FVector2D SA = MapToSheet(A0.X, A0.Z, L);
				const FVector2D SB = MapToSheet(B0.X, B0.Z, L);
				Ui.Line(static_cast<float>(SA.X), static_cast<float>(SA.Y), static_cast<float>(SB.X), static_cast<float>(SB.Y), ColInkDeep, 3.8f, 0.55f);
			}
			for (int32 I = 0; I < Def.NumPoints - 1; ++I)
			{
				const FColoredPoint& A0 = RoutePoints[Def.FirstPoint + I];
				const FColoredPoint& B0 = RoutePoints[Def.FirstPoint + I + 1];
				const FVector2D SA = MapToSheet(A0.X, A0.Z, L);
				const FVector2D SB = MapToSheet(B0.X, B0.Z, L);
				Ui.Line(static_cast<float>(SA.X), static_cast<float>(SA.Y), static_cast<float>(SB.X), static_cast<float>(SB.Y), ColGoldBright, 2.0f, 0.95f);
			}
			for (int32 I = 0; I < Def.NumPoints - 1; ++I)
			{
				// 金线中央细高光（单独循环，不改变路径）
				const FColoredPoint& A0 = RoutePoints[Def.FirstPoint + I];
				const FColoredPoint& B1 = RoutePoints[Def.FirstPoint + I + 1];
				const FVector2D SA = MapToSheet(A0.X, A0.Z, L);
				const FVector2D SB = MapToSheet(B1.X, B1.Z, L);
				Ui.Line(static_cast<float>(SA.X), static_cast<float>(SA.Y), static_cast<float>(SB.X), static_cast<float>(SB.Y), ColIvory, 0.65f, 0.42f);
			}
			// 沿主线缓慢移动的两枚星芒，提示“路在延伸”
			for (int32 G = 0; G < 2; ++G)
			{
				const float T = FMath::Fmod(AnimTime * 0.028f + static_cast<float>(G) * 0.5f, 1.0f);
				const float F = T * static_cast<float>(Def.NumPoints - 1);
				const int32 I0 = FMath::Clamp(FMath::FloorToInt(F), 0, Def.NumPoints - 2);
				const float Frac = F - static_cast<float>(I0);
				const FColoredPoint& A0 = RoutePoints[Def.FirstPoint + I0];
				const FColoredPoint& B0 = RoutePoints[Def.FirstPoint + I0 + 1];
				const FVector2D P = MapToSheet(FMath::Lerp(A0.X, B0.X, Frac), FMath::Lerp(A0.Z, B0.Z, Frac), L);
				const float Tw = 0.65f + 0.35f * FMath::Sin(AnimTime * 2.2f + static_cast<float>(G) * 2.1f);
				Ui.Disc(static_cast<float>(P.X), static_cast<float>(P.Y), 5.4f * U, ColInkDeep, 0.58f);
				IconStar4(Ui, static_cast<float>(P.X), static_cast<float>(P.Y), 4.3f * U, ColGoldBright, 0.92f * Tw);
			}
			return;
		}

		// 侧径、冰沟、旧仓脊线与避摆巡道：统一虚线，冷青 / 灰青区分
		FLinearColor C = ColIvoryDim;
		float A = 0.55f;
		if (Key == TEXT("altLower")) { C = ColCyan; A = 0.86f; }
		else if (Key == TEXT("altRidge")) { C = ThreeBody::FromHex(0x8FA6B4); A = 0.8f; }
		else if (Key == TEXT("altPatrol")) { C = ColPatina; A = 0.84f; }
		for (int32 I = 0; I < Def.NumPoints - 1; ++I)
		{
			const FColoredPoint& A0 = RoutePoints[Def.FirstPoint + I];
			const FColoredPoint& B0 = RoutePoints[Def.FirstPoint + I + 1];
			const FVector2D SA = MapToSheet(A0.X, A0.Z, L);
			const FVector2D SB = MapToSheet(B0.X, B0.Z, L);
			Ui.Dashed(static_cast<float>(SA.X), static_cast<float>(SA.Y), static_cast<float>(SB.X), static_cast<float>(SB.Y), C, 1.2f, 6.5f * U, 4.6f * U, A);
		}
	}

	void DrawMapBackdrop(FUI& Ui)
	{
		const float SW = Ui.SW;
		const float SH = Ui.SH;
		Ui.Rect(ColInkDeep, 0.0f, 0.0f, SW, SH, 0.97f);
		const FLinearColor TopC = ThreeBody::FromHex(0x0C1C1E);
		const FLinearColor BotC = ThreeBody::FromHex(0x050C0E);
		for (int32 I = 0; I < 8; ++I)
		{
			const float T = (static_cast<float>(I) + 0.5f) / 8.0f;
			Ui.Rect(MixColor(TopC, BotC, T), 0.0f, SH * static_cast<float>(I) / 8.0f, SW, SH / 8.0f + 0.5f, 0.92f);
		}
		Ui.SoftBand(SW * 0.04f, -SH * 0.06f, SW * 0.55f, SH * 0.62f, 0.15f, ColCyanDeep);
		Ui.SoftBand(SW * 0.96f, SH * 0.64f, SW * 0.42f, SH * 0.40f, 0.12f, ColWarmBronze);
		DrawStarTrail(Ui, SW * 0.88f, SH * 0.01f, SH * 0.24f, SH * 0.36f, Deg(112.0f), Deg(174.0f), 10, 1, ColIvory, 0.24f);
		DrawStarTrail(Ui, SW * 0.07f, SH * 1.02f, SH * 0.26f, SH * 0.39f, Deg(205.0f), Deg(268.0f), 9, 2, ColCyan, 0.20f);
	}

	void DrawMapHeader(FUI& Ui, const FMapLayout& L, const AThreeBodyGameMode* GM)
	{
		using namespace ThreeBodyWorldData;
		const float U = L.U;
		const float SW = Ui.SW;
		const float TitleScale = 1.86f * U;
		const float TX = L.MarginX + 9.0f * U;
		const float TH = Ui.LineHeight(TitleScale);
		const float TitleY = L.TopY - 4.0f * U;

		Ui.Arc(SW - L.MarginX - 28.0f * U, L.TopY + 10.0f * U, 62.0f * U, Deg(184.0f), Deg(266.0f), ColGold, 0.8f, 0.24f, 16);
		Ui.Diamond(SW - L.MarginX - 28.0f * U, L.TopY + 10.0f * U, 2.2f * U, ColGoldBright, 0.8f, 0.7f);

		Ui.Line(L.MarginX, L.TopY + 2.0f * U, L.MarginX, L.TopY + 2.0f * U + TH * 0.86f, ColGold, 1.6f, 0.9f);
		Ui.Diamond(L.MarginX, L.TopY + 2.0f * U - 2.6f * U, 2.2f * U, ColGoldBright, 0.8f, 0.9f);
		Ui.DrawTracked(TEXT("朝歌舆图"), TX, TitleY, ColIvory, TitleScale, 2.6f * U, 0, false, 0.98f, true);
		const float SubScale = 0.86f * U;
		Ui.Text(TEXT("山河行路录 · 八处地标"), TX, TitleY + TH - 1.5f * U, ColCyan, SubScale, 0, false, 0.86f);

		int32 VisitedCount = 0;
		const int32 Visited = GM->GetVisitedMask();
		for (int32 I = 0; I < NumRegions; ++I)
		{
			if ((Visited & (1 << I)) != 0) ++VisitedCount;
		}
		const FString Info = FString::Printf(TEXT("天象 · %s   |   浸泡湖 解冻 %d%%   |   已访 %d / %d"),
			*GM->GetSkyLabel(), FMath::RoundToInt(GM->GetThaw() * 100.0f), VisitedCount, NumRegions);
		const float IS = Ui.FitScale(Info, 0.96f * U, SW * 0.46f, 0.78f * U);
		const float InfoY = L.TopY + 6.0f * U;
		Ui.Text(Info, SW - L.MarginX, InfoY, ColIvory, IS, 2, false, 0.92f);
		Ui.Text(TEXT("星轨为引 · 步履为墨"), SW - L.MarginX, InfoY + Ui.LineHeight(IS) + 2.0f * U, ColGold, 0.86f * U, 2, false, 0.74f);

		const float HY = L.TopY + L.HeaderH - 4.0f * U;
		const float Cx = SW * 0.5f;
		Ui.Line(L.MarginX, HY, Cx - 12.0f * U, HY, ColGold, 0.85f, 0.34f);
		Ui.Line(Cx + 12.0f * U, HY, SW - L.MarginX, HY, ColGold, 0.85f, 0.34f);
		Ui.Diamond(Cx, HY, 2.6f * U, ColGoldBright, 0.8f, 0.74f);
	}

	void DrawMapFrame(FUI& Ui, const FMapLayout& L)
	{
		const float U = L.U;
		const float Mx = L.SheetX;
		const float My = L.SheetY;
		const float Mw = L.SheetW;
		const float Mh = L.SheetH;
		const float O = 4.5f * U;
		const float X0 = Mx - O;
		const float Y0 = My - O;
		const float X1 = Mx + Mw + O;
		const float Y1 = My + Mh + O;

		Ui.Line(X0, Y0, X1, Y0, ColGold, 1.2f, 0.8f);
		Ui.Line(X1, Y0, X1, Y1, ColGold, 1.2f, 0.8f);
		Ui.Line(X1, Y1, X0, Y1, ColGold, 1.2f, 0.8f);
		Ui.Line(X0, Y1, X0, Y0, ColGold, 1.2f, 0.8f);
		Ui.Line(Mx, My, Mx + Mw, My, ColGoldBright, 0.75f, 0.4f);
		Ui.Line(Mx + Mw, My, Mx + Mw, My + Mh, ColGoldBright, 0.75f, 0.4f);
		Ui.Line(Mx + Mw, My + Mh, Mx, My + Mh, ColGoldBright, 0.75f, 0.4f);
		Ui.Line(Mx, My + Mh, Mx, My, ColGoldBright, 0.75f, 0.4f);

		auto Corner = [&](float Cx, float Cy, float Sx, float Sy)
		{
			Ui.Line(Cx, Cy, Cx + Sx * 22.0f * U, Cy, ColGoldBright, 1.0f, 0.62f);
			Ui.Line(Cx, Cy, Cx, Cy + Sy * 22.0f * U, ColGoldBright, 1.0f, 0.62f);
			Ui.Diamond(Cx + Sx * 7.5f * U, Cy + Sy * 7.5f * U, 2.4f * U, ColGoldBright, 0.8f, 0.82f);
			Ui.Arc(Cx + Sx * 15.0f * U, Cy + Sy * 4.6f * U, 2.6f * U, 0.0f, 2.0f * PI, ColPatina, 0.8f, 0.58f, 8);
		};
		Corner(X0, Y0, 1.0f, 1.0f);
		Corner(X1, Y0, -1.0f, 1.0f);
		Corner(X0, Y1, 1.0f, -1.0f);
		Corner(X1, Y1, -1.0f, -1.0f);

		DrawWindEtch(Ui, Mx + Mw * 0.60f, Y0 - 1.2f * U, 64.0f * U, Deg(-1.2f), 31, ColGold, 0.45f);
		DrawWindEtch(Ui, Mx + Mw * 0.22f, Y1 + 1.4f * U, 54.0f * U, Deg(-1.6f), 37, ColPatina, 0.42f);
		DrawWindEtch(Ui, X0 - 1.5f * U, My + Mh * 0.34f, 44.0f * U, Deg(88.0f), 41, ColGold, 0.38f);
	}

	void DrawMapLegend(FUI& Ui, const FMapLayout& L, const AThreeBodyGameMode* GM)
	{
		const float U = L.U;
		float LX = L.SheetX + 2.0f * U;
		float LY = L.LegendY;
		const float TxtS = 0.9f * U;
		const float RowStep = Ui.LineHeight(TxtS) + 3.0f * U;
		const float SwW = 26.0f * U;

		auto Item = [&](int32 Kind, const FLinearColor& C, const FString& Txt)
		{
			const float TW = static_cast<float>(Ui.Measure(Txt, TxtS).X);
			const float Need = SwW + 6.0f * U + TW;
			if (LX + Need > L.SheetX + L.SheetW && LX > L.SheetX + 2.0f * U)
			{
				LX = L.SheetX + 2.0f * U;
				LY += RowStep;
			}
			const float SY = LY + Ui.LineHeight(TxtS) * 0.52f;
			if (Kind == 0)
			{
				Ui.Line(LX, SY, LX + SwW, SY, C, 2.4f, 0.95f);
			}
			else if (Kind == 1)
			{
				Ui.Dashed(LX, SY, LX + SwW, SY, C, 1.35f, 6.5f * U, 4.2f * U, 0.9f);
			}
			else if (Kind == 2)
			{
				Ui.Dashed(LX, SY, LX + SwW, SY, C, 1.35f, 2.6f * U, 4.0f * U, 0.9f);
				Ui.Disc(LX + 3.0f * U, SY, 1.7f * U, C, 0.95f);
			}
			else
			{
				Ui.Line(LX, SY, LX + SwW, SY, ColCyan, 2.2f, 0.95f);
				Ui.Line(LX + 3.0f * U, SY - 2.0f * U, LX + SwW - 3.0f * U, SY - 2.0f * U, ColPatina, 0.7f, 0.6f);
			}
			Ui.Text(Txt, LX + SwW + 6.0f * U, LY, ColIvory, TxtS, 0, true, 0.86f);
			LX += Need + 14.0f * U;
		};

		Item(0, ColGoldBright, TEXT("朝歌主线 1946 m"));
		Item(1, ColCyan, TEXT("侧径与巡道"));
		const bool bTrans = GM->IsTransportUnlocked();
		Item(2, bTrans ? ColGoldBright : ColIvoryDim, bTrans ? FString(TEXT("运卷道 已启 / 崖梯")) : FString(TEXT("运卷道 未启 / 崖梯")));
		Item(3, ColCyan, TEXT("双湖 / 裂谷"));
	}

	void DrawMapEnvironmentLabels(FUI& Ui, const FMapLayout& L, const AThreeBodyGameMode* GM)
	{
		using namespace ThreeBodyWorldData;
		const float U = L.U;

		// 裂谷（锚点略上移 2 m，文字 0.84U，夹在 D 标注与 C 圆标之间不碰撞）
		{
			const FVector2D RP = MapToSheet(-198.0f, 110.0f, L);
			const float Rx = static_cast<float>(RP.X);
			const float Ry = static_cast<float>(RP.Y);
			const FString T = TEXT("裂谷 · 上层贴壁 / 下层冰沟");
			const float S = Ui.FitScale(T, 0.84f * U, L.SheetW * 0.30f, 0.66f * U);
			Ui.Text(T, Rx, Ry - Ui.LineHeight(S) * 0.5f, ColIvoryDim, S, 1, true, 0.86f);
		}

		// 双湖
		{
			const FVector2D PH = MapToSheet(HotWater.X, HotWater.Z, L);
			const float Phx = static_cast<float>(PH.X);
			const float Phy = static_cast<float>(PH.Y);
			const float S = 0.96f * U;
			const float LH = Ui.LineHeight(S);
			const FString T = TEXT("避热湖");
			const float TW = static_cast<float>(Ui.Measure(T, S).X);
			const float StartX = Phx - (TW + 16.0f * U) * 0.5f;
			IconWave(Ui, StartX + 6.0f * U, Phy, 12.0f * U, ColCyan, 0.92f);
			Ui.Text(T, StartX + 17.0f * U, Phy - LH * 0.5f, ColCyan, S, 0, true, 0.95f);

			const FVector2D PS = MapToSheet(SoakWater.X, SoakWater.Z, L);
			const float Psx = static_cast<float>(PS.X);
			const float Psy = static_cast<float>(PS.Y);
			const bool bThawed = GM->GetThaw() >= 0.5f;
			const FLinearColor LC = bThawed ? MixColor(ColCyan, ColGood, 0.55f) : ColCyan;
			const FString T2 = TEXT("浸泡湖");
			const float TW2 = static_cast<float>(Ui.Measure(T2, S).X);
			const float StartX2 = Psx - (TW2 + 16.0f * U) * 0.5f;
			const float Y2 = Psy - 5.0f * U;
			IconWave(Ui, StartX2 + 6.0f * U, Y2, 12.0f * U, LC, 0.92f);
			Ui.Text(T2, StartX2 + 17.0f * U, Y2 - LH * 0.5f, LC, S, 0, true, 0.95f);
			const FString ST = bThawed ? TEXT("已解冻") : TEXT("冰封");
			Ui.Text(ST, Psx, Y2 + LH * 0.5f + 1.0f * U, bThawed ? ColGood : ColIvoryDim, 0.78f * U, 1, true, 0.86f);
		}

		// 王宫金字塔：标注置于塔尖上方，避开 G 与 H 的标注
		{
			float MinCY = 1.0e9f;
			for (int32 I = 0; I < 4; ++I)
			{
				MinCY = FMath::Min(MinCY, static_cast<float>(MapToSheet(PyramidCorners[I].X, PyramidCorners[I].Z, L).Y));
			}
			const FVector2D PCtr = MapToSheet(PyramidCenterX, PyramidCenterZ, L);
			const float S = 0.9f * U;
			const FString T = TEXT("王宫金字塔");
			const float TW = static_cast<float>(Ui.Measure(T, S).X);
			const float CX = FMath::Clamp(static_cast<float>(PCtr.X), L.SheetX + TW * 0.5f + 6.0f * U, L.SheetX + L.SheetW - TW * 0.5f - 6.0f * U);
			const float LY = FMath::Max(L.SheetY + 5.0f * U, MinCY - Ui.LineHeight(S) - 7.0f * U);
			Ui.Text(T, CX, LY, ColGoldBright, S, 1, true, 0.92f);
		}
	}

	void DrawMapLandmarks(FUI& Ui, const FMapLayout& L, const AThreeBodyGameMode* GM, float AnimTime, const float* RegionHover, int32 NextReg)
	{
		using namespace ThreeBodyWorldData;
		const float U = L.U;
		const int32 Cur = GM->GetCurrentRegion();
		const int32 Vis = GM->GetVisitedMask();
		const float R = L.MarkerR;

		// 圆标：当前冷青呼吸环 / 已访矿金环 / 未访虚线环
		for (int32 I = 0; I < NumRegions; ++I)
		{
			const FVector2D P = MapToSheet(Regions[I].X, Regions[I].Z, L);
			const float Px = static_cast<float>(P.X);
			const float Py = static_cast<float>(P.Y);
			const bool bCur = I == Cur;
			const bool bVis = (Vis & (1 << I)) != 0;
			const float Hov = Clamp01(RegionHover[I]);

			if (bCur)
			{
				const float Pr = R + 4.4f * U + 2.0f * U * FMath::Sin(AnimTime * 2.7f);
				Ui.Ring(Px, Py, Pr, ColCyan, 1.0f, 0.42f, 22);
				Ui.Arc(Px, Py, R + 3.2f * U, Deg(200.0f), Deg(250.0f), ColGoldBright, 1.0f, 0.75f, 8);
				Ui.Arc(Px, Py, R + 3.2f * U, Deg(20.0f), Deg(70.0f), ColGoldBright, 1.0f, 0.75f, 8);
			}
			if (Hov > 0.01f)
			{
				Ui.Ring(Px, Py, R + 5.0f * U, ColGoldBright, 1.2f, 0.72f * Hov, 22);
			}
			if (I == NextReg && !bCur)
			{
				// “下一处”未访地标：两段缓转金弧，与行路针呼应
				const float Rot = FMath::Fmod(AnimTime * 26.0f, 360.0f);
				Ui.Arc(Px, Py, R + 5.4f * U, Deg(Rot), Deg(Rot + 68.0f), ColGoldBright, 1.25f, 0.88f, 10);
				Ui.Arc(Px, Py, R + 5.4f * U, Deg(Rot + 180.0f), Deg(Rot + 248.0f), ColGoldBright, 1.25f, 0.88f, 10);
			}
			Ui.Disc(Px, Py, R, ColInkDeep, bCur ? 0.66f : (bVis ? 0.54f : 0.38f));
			if (bCur)
			{
				Ui.Ring(Px, Py, R, ColCyan, 1.8f, 0.98f, 22);
			}
			else if (bVis)
			{
				Ui.Ring(Px, Py, R, ColGold, 1.35f + 0.3f * Hov, 0.92f, 22);
			}
			else
			{
				for (int32 K = 0; K < 12; ++K)
				{
					const float Ang = static_cast<float>(K) * (PI / 6.0f);
					Ui.Arc(Px, Py, R, Ang + Deg(4.0f), Ang + Deg(22.0f), ColIvoryDim, 1.0f, 0.72f, 2);
				}
			}
			if (bVis || bCur)
			{
				Ui.Diamond(Px, Py - R - 2.3f * U, 1.7f * U, bCur ? ColCyan : ColGoldBright, 0.8f, 0.9f);
			}
			const float LS = 1.2f * U;
			FLinearColor LC = bCur ? ColIvory : (bVis ? ColIvory : ColIvoryDim);
			LC = MixColor(LC, ColGoldBright, Hov);
			Ui.Text(LetterOf(Regions[I].Id), Px, Py - Ui.LineHeight(LS) * 0.5f, LC, LS, 1, true, 0.98f);

			if (Hov > 0.25f)
			{
				const FString KeyS = FString::Printf(TEXT("%d"), I + 1);
				const float KS = 0.74f * U;
				const float KH = Ui.KeyCapHeight(KS);
				const float KW = Ui.KeyCapWidth(KeyS, KS);
				Ui.KeyCap(Px - KW * 0.5f, Py - R - KH - 6.0f * U, KeyS, ColGoldBright, KS, Hov);
			}
		}

		// 标注：第二个循环绘制，保证文字压在圆标与路线之上
		const float LabelS = 0.95f * U;
		for (int32 I = 0; I < NumRegions; ++I)
		{
			const FVector2D P = MapToSheet(Regions[I].X, Regions[I].Z, L);
			const float Px = static_cast<float>(P.X);
			const float Py = static_cast<float>(P.Y);
			const bool bCur = I == Cur;
			const bool bVis = (Vis & (1 << I)) != 0;
			const float Hov = Clamp01(RegionHover[I]);
			FLinearColor LC = bCur ? ColCyan : (bVis ? ColIvory : ColIvoryDim);
			LC = MixColor(LC, ColGoldBright, Hov);
			const float LA = 0.8f + 0.16f * (bVis || bCur ? 1.0f : 0.5f) + 0.04f * Hov;
			const FString L1 = FString::Printf(TEXT("%s +%.0fm"), Regions[I].Name, Regions[I].Elev);

			if (I == 6)
			{
				// G 靠右且压在金字塔南角：标注放左侧并用短引线相连
				const float MaxW = FMath::Max(60.0f * U, Px - R - 10.0f * U - (L.SheetX + 6.0f * U));
				const float S = Ui.FitScale(L1, LabelS, MaxW, 0.74f * U);
				const float TX = Px - R - 10.0f * U;
				const float TY = Py - Ui.LineHeight(S) * 0.5f;
				Ui.Line(TX + 2.0f * U, Py, Px - R - 2.0f * U, Py, LC, 0.8f, 0.42f);
				Ui.Diamond(Px - R - 1.5f * U, Py, 1.5f * U, LC, 0.75f, 0.72f);
				Ui.Text(L1, TX, TY, LC, S, 2, true, LA);
			}
			else
			{
				const float MaxLabelW = L.SheetW * 0.23f;
				const float S = Ui.FitScale(L1, LabelS, MaxLabelW, 0.74f * U);
				const float TW = static_cast<float>(Ui.Measure(L1, S).X);
				const float CX = FMath::Clamp(Px, L.SheetX + TW * 0.5f + 6.0f * U, L.SheetX + L.SheetW - TW * 0.5f - 6.0f * U);
				const float TY = Py + R + 4.5f * U;
				Ui.Text(L1, CX, TY, LC, S, 1, true, LA);
				if (I == 5)
				{
					Ui.Text(TEXT("十三座同相"), CX, TY + Ui.LineHeight(S) + 0.6f * U, ColCyan, 0.8f * U, 1, true, 0.84f);
				}
			}
		}
	}

	void DrawMapPlayerMarker(FUI& Ui, const FMapLayout& L, const AThreeBodyCharacter* Hero, const AThreeBodyPlayerController* PC, float AnimTime)
	{
		using namespace ThreeBodyWorldData;
		const float U = L.U;
		const FVector Loc = Hero->GetActorLocation();
		const FVector2D P = MapToSheet(static_cast<float>(Loc.X * 0.01), static_cast<float>(Loc.Y * 0.01), L);
		const float Px = static_cast<float>(P.X);
		const float Py = static_cast<float>(P.Y);
		const float YawRad = FMath::DegreesToRadians(static_cast<float>(PC->GetControlRotation().Yaw));
		const FVector2D Dir(FMath::Cos(YawRad), FMath::Sin(YawRad));
		const FVector2D Perp(-Dir.Y, Dir.X);
		const FVector2D Tip = P + Dir * 15.5f * U;
		const FVector2D Left = P - Dir * 6.5f * U + Perp * 7.0f * U;
		const FVector2D Right = P - Dir * 6.5f * U - Perp * 7.0f * U;
		const FVector2D Tail = P - Dir * 10.5f * U;
		const float Pr = 15.5f * U + 2.0f * U * FMath::Sin(AnimTime * 3.0f);

		Ui.Ring(Px, Py, Pr, ColCyan, 1.0f, 0.30f, 20);
		auto Seg = [&](const FVector2D& A, const FVector2D& B, float Thick, const FLinearColor& C, float Alpha)
		{
			Ui.Line(static_cast<float>(A.X), static_cast<float>(A.Y), static_cast<float>(B.X), static_cast<float>(B.Y), C, Thick, Alpha);
		};
		Seg(Tip, Left, 3.8f, ColInkDeep, 0.84f);
		Seg(Left, Tail, 3.8f, ColInkDeep, 0.84f);
		Seg(Tail, Right, 3.8f, ColInkDeep, 0.84f);
		Seg(Right, Tip, 3.8f, ColInkDeep, 0.84f);
		Seg(Tip, Left, 1.8f, ColCyan, 0.98f);
		Seg(Left, Tail, 1.8f, ColCyan, 0.98f);
		Seg(Tail, Right, 1.8f, ColCyan, 0.98f);
		Seg(Right, Tip, 1.8f, ColCyan, 0.98f);
		Seg(P, Tail, 1.1f, ColCyanDeep, 0.85f);
		Ui.Disc(Px, Py, 4.6f * U, ColInkDeep, 0.9f);
		Ui.Disc(Px, Py, 3.0f * U, ColCyan, 0.98f);
		Ui.Disc(Px, Py, 1.4f * U, ColIvory, 0.98f);

		// 不在已有圆标上重复压字；离开地标后再显示“旅人”
		float MinD = 1.0e9f;
		for (int32 I = 0; I < NumRegions; ++I)
		{
			const FVector2D Q = MapToSheet(Regions[I].X, Regions[I].Z, L);
			const float Dx = Px - static_cast<float>(Q.X);
			const float Dy = Py - static_cast<float>(Q.Y);
			MinD = FMath::Min(MinD, FMath::Sqrt(Dx * Dx + Dy * Dy));
		}
		if (MinD > L.MarkerR * 2.6f)
		{
			Ui.Text(TEXT("旅人"), Px, Py + 12.5f * U, ColCyan, 0.84f * U, 1, true, 0.88f);
		}
	}

	void DrawMapOrientation(FUI& Ui, const FMapLayout& L)
	{
		const float U = L.U;
		const float Mx = L.SheetX;
		const float My = L.SheetY;
		const float Mw = L.SheetW;
		const float Mh = L.SheetH;

		// 指北针放在右下留白处，避免与王宫金字塔和 G 标注重叠
		const float Nx = Mx + Mw - 25.0f * U;
		const float Ny = My + Mh - 26.0f * U;
		const float NR = 11.0f * U;
		Ui.Ring(Nx, Ny, NR, ColGold, 1.0f, 0.72f, 18);
		Ui.Line(Nx, Ny + NR * 0.72f, Nx, Ny - NR * 0.72f, ColIvory, 1.5f, 0.95f);
		Ui.Line(Nx, Ny - NR * 0.72f, Nx - NR * 0.36f, Ny - NR * 0.28f, ColIvory, 1.2f, 0.95f);
		Ui.Line(Nx, Ny - NR * 0.72f, Nx + NR * 0.36f, Ny - NR * 0.28f, ColIvory, 1.2f, 0.95f);
		Ui.Line(Nx - NR * 0.62f, Ny + NR * 0.14f, Nx + NR * 0.62f, Ny + NR * 0.14f, ColGold, 0.9f, 0.7f);
		Ui.Diamond(Nx, Ny - NR * 0.72f - 2.4f * U, 1.5f * U, ColGoldBright, 0.75f, 0.95f);
		Ui.Text(TEXT("北"), Nx, Ny - NR - Ui.LineHeight(0.82f * U) - 1.5f * U, ColIvory, 0.82f * U, 1, true, 0.9f);

		// 比例尺
		const float X0 = Mx + 16.0f * U;
		const float Y0 = My + Mh - 15.0f * U;
		const float Len = Mw * (128.0f / 1536.0f);
		Ui.Line(X0, Y0, X0 + Len, Y0, ColIvory, 1.5f, 0.9f);
		Ui.Line(X0, Y0 - 3.2f * U, X0, Y0 + 3.2f * U, ColIvory, 1.2f, 0.9f);
		Ui.Line(X0 + Len, Y0 - 3.2f * U, X0 + Len, Y0 + 3.2f * U, ColIvory, 1.2f, 0.9f);
		Ui.Line(X0 + Len * 0.5f, Y0 - 2.2f * U, X0 + Len * 0.5f, Y0 + 2.2f * U, ColIvoryDim, 0.9f, 0.7f);
		Ui.Text(TEXT("128 m"), X0 + Len * 0.5f, Y0 - Ui.LineHeight(0.82f * U) - 3.5f * U, ColIvory, 0.82f * U, 1, true, 0.9f);
	}

}

// ============================================================================
// AThreeBodyHUD
// ============================================================================

AThreeBodyHUD::AThreeBodyHUD()
{
	PrimaryActorTick.bCanEverTick = false;
}

void AThreeBodyHUD::EnsureMapTexture()
{
	if (bTriedMapTexture) return;
	bTriedMapTexture = true;
	using namespace ThreeBodyWorldData;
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

void AThreeBodyHUD::ComputeMapLayout(float& OutX, float& OutY, float& OutW, float& OutH) const
{
	const float SW = Canvas ? static_cast<float>(Canvas->SizeX) : 1280.0f;
	const float SH = Canvas ? static_cast<float>(Canvas->SizeY) : 720.0f;
	const FMapLayout L = MakeMapLayout(SW, SH);
	OutX = L.SheetX;
	OutY = L.SheetY;
	OutW = L.SheetW;
	OutH = L.SheetH;
}

FVector2D AThreeBodyHUD::MapPoint(float WorldX, float WorldZ, float Mx, float My, float Mw, float Mh) const
{
	return FVector2D(Mx + (WorldX + 768.0f) / 1536.0f * Mw, My + (WorldZ + 384.0f) / 768.0f * Mh);
}

// ============================================================================
// 入口与呈现状态推进
// ============================================================================

void AThreeBodyHUD::DrawHUD()
{
	Super::DrawHUD();
	if (!Canvas || !GEngine) return;
	AThreeBodyPlayerController* PC = Cast<AThreeBodyPlayerController>(GetOwningPlayerController());
	if (!PC) return;
	AThreeBodyGameMode* GM = GetWorld() ? Cast<AThreeBodyGameMode>(GetWorld()->GetAuthGameMode()) : nullptr;
	AThreeBodyCharacter* Hero = Cast<AThreeBodyCharacter>(PC->GetPawn());
	if (!GM || !Hero) return;

	const double Now = FPlatformTime::Seconds();
	float Dt = LastFrameSeconds > 0.0 ? static_cast<float>(Now - LastFrameSeconds) : (1.0f / 60.0f);
	Dt = FMath::Clamp(Dt, 0.0f, 0.1f);
	LastFrameSeconds = Now;
	LastDeltaSeconds = Dt;

	if (GM->IsHudHidden())
	{
		NormalAlpha = 0.0f;
		MapAlpha = 0.0f;
		return;
	}
	AnimTime += Dt;

	const bool bMap = PC->IsMapOpen();
	NormalAlpha = FMath::FInterpTo(NormalAlpha, bMap ? 0.0f : 1.0f, Dt, bMap ? 11.0f : 5.5f);
	MapAlpha = FMath::FInterpTo(MapAlpha, bMap ? 1.0f : 0.0f, Dt, 10.0f);
	if (NormalAlpha < 0.004f) NormalAlpha = 0.0f;
	if (MapAlpha < 0.004f) MapAlpha = 0.0f;
	if (NormalAlpha > 0.996f) NormalAlpha = 1.0f;
	if (MapAlpha > 0.996f) MapAlpha = 1.0f;

	// 地标揭示：首次进入与重访均触发约 5 秒的淡入淡出
	const int32 Reg = GM->GetCurrentRegion();
	if (Reg != LastRegion)
	{
		if (Reg >= 0) RegionBannerAge = 0.0f;
		LastRegion = Reg;
	}
	RegionBannerAge = FMath::Min(RegionBannerAge + Dt, 30.0f);

	// 当前目标与履迹更新脉冲
	const FString ObjNow = GM->GetObjectiveText();
	if (ObjNow != LastObjectiveText)
	{
		if (!LastObjectiveText.IsEmpty()) ObjectivePulse = 1.0f;
		LastObjectiveText = ObjNow;
	}
	ObjectivePulse = FMath::Max(0.0f, ObjectivePulse - Dt * 0.55f);
	const FString JrnNow = GM->GetJournalLine(0);
	if (JrnNow != LastJournalLine)
	{
		if (!LastJournalLine.IsEmpty()) JournalPulse = 1.0f;
		LastJournalLine = JrnNow;
	}
	JournalPulse = FMath::Max(0.0f, JournalPulse - Dt * 0.42f);

	// 情境交互提示与观星进度
	const FString PromptNow = GM->GetInteractPrompt();
	const bool bObsNow = GM->IsObserving();
	if (!PromptNow.IsEmpty()) ShownPromptText = PromptNow;
	PromptAlpha = FMath::FInterpTo(PromptAlpha, (!PromptNow.IsEmpty() || bObsNow) ? 1.0f : 0.0f, Dt, 10.0f);
	ObserveAlpha = FMath::FInterpTo(ObserveAlpha, bObsNow ? 1.0f : 0.0f, Dt, 10.0f);
	if (PromptNow.IsEmpty() && !bObsNow && PromptAlpha < 0.025f)
	{
		PromptAlpha = 0.0f;
		ShownPromptText.Reset();
	}
	if (!bObsNow && ObserveAlpha < 0.02f) ObserveAlpha = 0.0f;

	// 巨摆节律：仅在 F 区域或 105 m 内且非飞行时出现
	const FVector HeroLoc = Hero->GetActorLocation();
	const double DistF = FVector::Dist2D(HeroLoc, FVector(510.0 * 100.0, -148.0 * 100.0, 0.0));
	const bool bPendTarget = !Hero->IsFlying() && (Reg == 5 || DistF < 10500.0);
	PendulumAlpha = FMath::FInterpTo(PendulumAlpha, bPendTarget ? 1.0f : 0.0f, Dt, 4.0f);
	if (!bPendTarget && PendulumAlpha < 0.02f) PendulumAlpha = 0.0f;

	// 失温求援
	const bool bRescue = GM->GetRescueRemaining() > 0.0f;
	RescueAlpha = FMath::FInterpTo(RescueAlpha, bRescue ? 1.0f : 0.0f, Dt, 9.0f);
	if (!bRescue && RescueAlpha < 0.02f) RescueAlpha = 0.0f;

	// Toast：按真实剩余时间淡入淡出；新消息与上一条交叉过渡（LastToastText 在过渡期间保留上一条）。
	// ToastAge >= 0 为当前字幕年龄；ToastAge < 0 表示正在从 LastToastText 过渡到 GM 当前字幕，-ToastAge 为已过渡时长。
	ToastAlpha = 0.0f;
	const FString& ToastNow = GM->GetToastText();
	const float ToastRem = GM->GetToastRemaining();
	if (ToastRem > 0.0f && !ToastNow.IsEmpty())
	{
		const bool bBurst = LastToastRemaining >= 0.0f && ToastRem > LastToastRemaining + 0.25f;
		if (ToastNow != LastToastText)
		{
			if (LastToastText.IsEmpty())
			{
				LastToastText = ToastNow;
				ToastAge = 0.0f;
			}
			else if (ToastAge >= 0.0f || bBurst)
			{
				ToastAge = -0.00001f;
			}
		}
		else if (bBurst)
		{
			ToastAge = 0.0f;
		}
		if (ToastAge < 0.0f)
		{
			ToastAge -= Dt;
			if (-ToastAge >= ToastCrossSeconds)
			{
				LastToastText = ToastNow;
				ToastAge = ToastInSeconds;
			}
		}
		else
		{
			ToastAge += Dt;
		}
		LastToastRemaining = ToastRem;
		ToastAlpha = 1.0f;
		// 地标揭示卡已显示“抵达 X · 地名”时，不重复绘制同文的抵达 Toast；其他关键 Toast 不受影响
		if (Reg >= 0 && RegionBannerAge < 3.5f)
		{
			using namespace ThreeBodyWorldData;
			const FRegionDef& RR = Regions[FMath::Clamp(Reg, 0, NumRegions - 1)];
			const FString Arrival = FString::Printf(TEXT("抵达 %s · %s"), *LetterOf(RR.Id), RR.Name);
			if (ToastNow == Arrival) ToastAlpha = 0.0f;
		}
	}
	else
	{
		LastToastRemaining = -1.0f;
		ToastAge = 0.0f;
		LastToastText.Reset();
	}

	// 普通 HUD 与舆图交叉淡入淡出；退出地图输入模式后仍让舆图自然收束
	if (NormalAlpha > 0.004f) DrawNormalHud(GM, Hero, PC);
	if (MapAlpha > 0.004f) DrawMap(GM, Hero, PC);
}

// ============================================================================
// 普通 HUD 编排
// ============================================================================

void AThreeBodyHUD::DrawNormalHud(AThreeBodyGameMode* GM, AThreeBodyCharacter* Hero, AThreeBodyPlayerController* PC)
{
	using namespace ThreeBodyWorldData;
	const float SW = static_cast<float>(Canvas->SizeX);
	const float SH = static_cast<float>(Canvas->SizeY);
	const float U = ComputeUiScale(SH);

	FUI Ui;
	Ui.Init(this, Canvas, NormalAlpha, U, AnimTime, &WrapCache);

	// 危机边缘氛围（最底层）：失温 / 低体温 / 高热时的低透明四周暗涌，不挡角色
	DrawCrisisAtmosphere(Ui, GM);

	// 地标揭示卡：约 4 秒后淡出，常驻回落为紧凑地点块
	const int32 Reg = GM->GetCurrentRegion();
	float BannerAlpha = 0.0f;
	if (Reg >= 0 && RegionBannerAge < 5.0f)
	{
		const float In = EaseOutCubic(Clamp01(RegionBannerAge / 0.42f));
		const float Out = 1.0f - EaseInOut(Clamp01((RegionBannerAge - 4.0f) / 0.95f));
		BannerAlpha = FMath::Min(In, Out);
	}
	const float IdentityBottom = DrawRegionIdentity(Ui, GM, BannerAlpha, RegionBannerAge);

	// A–B 枯树火塘面板：顺延在左上地点信息之后（随揭示卡淡出平滑上移），与左上列同宽
	{
		const FVector FireHeroLoc = Hero->GetActorLocation();
		const float FDx = static_cast<float>(FireHeroLoc.X * 0.01) - Fires[0].X;
		const float FDz = static_cast<float>(FireHeroLoc.Y * 0.01) - Fires[0].Z;
		const bool bFireArea = (FDx * FDx + FDz * FDz) < 65.0f * 65.0f;
		if (!Hero->IsFlying() && (bFireArea || GM->GetFireWarmthBreakdown().bNearB))
		{
			const float FireX = HudSideMargin * U;
			const float FireW = HudLeftColumnW(SW, U);
			const float FireY = IdentityBottom + 10.0f * U;
			DrawFirePanel(Ui, GM, FireX, FireY, FireW, 1.0f);
		}
	}

	// 顶部：日晷天象 + 探索行路针（下一处未访地标方向与距离）
	const float SundialBottom = DrawSundial(Ui, GM, Hero);
	DrawWayfinder(Ui, GM, Hero, PC, SundialBottom + 3.5f * U);

	// 右上当前目标；左下生存与“行记”对话履迹；右下常驻键位
	DrawObjective(Ui, GM, ObjectivePulse);
	const float VitalsTop = DrawVitals(Ui, GM, Hero);
	DrawChronicle(Ui, GM, VitalsTop - 10.0f * U, JournalPulse, 1.0f - Clamp01(RescueAlpha));
	DrawKeyHints(Ui);

	// 正下堆叠（自下而上）：交互/观星 → 电影字幕 → 巨摆节律 → 失温求援
	float StackTop = DrawPromptAndObserve(Ui, GM, ShownPromptText, PromptAlpha, ObserveAlpha, SH - HudBottomMargin * U);
	if (ToastAlpha > 0.01f && !GM->GetToastText().IsEmpty())
	{
		StackTop = DrawToast(Ui, StackTop - 8.0f * U, ToastAlpha, ToastAge, GM->GetToastRemaining(), LastToastText, GM->GetToastText());
	}
	if (PendulumAlpha > 0.01f)
	{
		StackTop = DrawPendulum(Ui, GM, StackTop - 8.0f * U, PendulumAlpha);
	}
	if (RescueAlpha > 0.01f)
	{
		StackTop = DrawRescue(Ui, GM, StackTop - 8.0f * U, RescueAlpha);
	}
}

// ============================================================================
// 全屏舆图命中测试：与 DrawMap 共用 MakeMapLayout / RegionAtMouse
// ============================================================================

bool AThreeBodyHUD::HitTestMap(const FVector2D& MousePos, int32& OutRegion) const
{
	if (!Canvas) return false;
	AThreeBodyPlayerController* PC = Cast<AThreeBodyPlayerController>(GetOwningPlayerController());
	if (!PC || !PC->IsMapOpen()) return false;
	AThreeBodyGameMode* GM = GetWorld() ? Cast<AThreeBodyGameMode>(GetWorld()->GetAuthGameMode()) : nullptr;
	if (GM && GM->IsHudHidden()) return false;
	const FMapLayout L = MakeMapLayout(static_cast<float>(Canvas->SizeX), static_cast<float>(Canvas->SizeY));
	int32 Region = -1;
	if (!RegionAtMouse(static_cast<float>(MousePos.X), static_cast<float>(MousePos.Y), L, Region)) return false;
	OutRegion = Region;
	return true;
}

// ============================================================================
// 全屏舆图主绘制
// ============================================================================

void AThreeBodyHUD::DrawMap(AThreeBodyGameMode* GM, AThreeBodyCharacter* Hero, AThreeBodyPlayerController* PC)
{
	using namespace ThreeBodyWorldData;
	const float SW = static_cast<float>(Canvas->SizeX);
	const float SH = static_cast<float>(Canvas->SizeY);
	const FMapLayout L = MakeMapLayout(SW, SH);
	const float U = L.U;
	const float Mx = L.SheetX;
	const float My = L.SheetY;
	const float Mw = L.SheetW;
	const float Mh = L.SheetH;
	FUI Ui;
	Ui.Init(this, Canvas, MapAlpha, U, AnimTime, &WrapCache);

	// 鼠标悬停：地标圆标与行路索引共用几何命中
	float MouseX = 0.0f;
	float MouseY = 0.0f;
	int32 Hover = -1;
	if (PC && PC->GetMousePosition(MouseX, MouseY))
	{
		int32 R = -1;
		if (RegionAtMouse(MouseX, MouseY, L, R)) Hover = R;
	}
	for (int32 I = 0; I < NumRegions; ++I)
	{
		RegionHover[I] = FMath::FInterpTo(RegionHover[I], I == Hover ? 1.0f : 0.0f, LastDeltaSeconds, 14.0f);
		if (RegionHover[I] < 0.01f) RegionHover[I] = 0.0f;
	}

	DrawMapBackdrop(Ui);
	DrawMapHeader(Ui, L, GM);

	// ---- 图纸底图 ----
	Ui.Rect(ColInkDeep, Mx - 5.5f * U, My - 5.5f * U, Mw + 11.0f * U, Mh + 11.0f * U, 0.95f);
	Ui.Rect(ColInk, Mx, My, Mw, Mh, 0.98f);
	EnsureMapTexture();
	if (MapTexture)
	{
		// 打开完成时使用标准 9 参数调用；过渡帧以顶点色 Alpha 平滑淡入淡出
		if (MapAlpha >= 0.995f)
		{
			DrawTexture(MapTexture, Mx, My, Mw, Mh, 0.0f, 0.0f, 1.0f, 1.0f);
		}
		else
		{
			DrawTexture(MapTexture, Mx, My, Mw, Mh, 0.0f, 0.0f, 1.0f, 1.0f, FLinearColor(1.0f, 1.0f, 1.0f, MapAlpha));
		}
	}
	else
	{
		// 纹理创建失败时的低开销降级：32x16 采样块，避免逐像素 4608 次绘制
		const int32 FallbackCols = 32;
		const int32 FallbackRows = 16;
		const float Bw = Mw / static_cast<float>(FallbackCols);
		const float Bh = Mh / static_cast<float>(FallbackRows);
		for (int32 Iy = 0; Iy < FallbackRows; ++Iy)
		{
			const int32 Sy = FMath::Clamp(FMath::FloorToInt((static_cast<float>(Iy) + 0.5f) * static_cast<float>(MapRows) / static_cast<float>(FallbackRows)), 0, MapRows - 1);
			for (int32 Ix = 0; Ix < FallbackCols; ++Ix)
			{
				const int32 Sx = FMath::Clamp(FMath::FloorToInt((static_cast<float>(Ix) + 0.5f) * static_cast<float>(MapCols) / static_cast<float>(FallbackCols)), 0, MapCols - 1);
				const int32 O = (Sy * MapCols + Sx) * 3;
				const FLinearColor C = FLinearColor::FromSRGBColor(FColor(MapColors[O], MapColors[O + 1], MapColors[O + 2], 255));
				Ui.Rect(C, Mx + static_cast<float>(Ix) * Bw, My + static_cast<float>(Iy) * Bh, Bw + 0.5f, Bh + 0.5f, 0.98f);
			}
		}
	}

	// 暖铜 / 青绿罩色，让导出底图融入象牙、矿金与冷青的舆图体系
	Ui.Rect(ColInk, Mx, My, Mw, Mh, 0.22f);
	Ui.Rect(ColWarmBronze, Mx, My, Mw, Mh, 0.10f);
	Ui.Rect(ColCyanDeep, Mx, My, Mw, Mh, 0.06f);

	// 72 个 128 m 逻辑格：仅作极淡坐标肌理
	for (int32 I = 0; I <= 12; ++I)
	{
		const float X = Mx + Mw * static_cast<float>(I) / 12.0f;
		Ui.Line(X, My, X, My + Mh, ColIvoryDim, 0.65f, 0.10f);
	}
	for (int32 J = 0; J <= 6; ++J)
	{
		const float Y = My + Mh * static_cast<float>(J) / 6.0f;
		Ui.Line(Mx, Y, Mx + Mw, Y, ColIvoryDim, 0.65f, 0.10f);
	}

	// 图面四周压暗，模拟旧图边缘
	{
		const float BW = Mw * 0.075f / 4.0f;
		const float BH = Mh * 0.10f / 4.0f;
		for (int32 I = 0; I < 4; ++I)
		{
			const float Fade = 1.0f - static_cast<float>(I) * 0.22f;
			Ui.Rect(ColInkDeep, Mx + static_cast<float>(I) * BW, My, BW, Mh, 0.26f * Fade);
			Ui.Rect(ColInkDeep, Mx + Mw - static_cast<float>(I + 1) * BW, My, BW, Mh, 0.26f * Fade);
			Ui.Rect(ColInkDeep, Mx, My + static_cast<float>(I) * BH, Mw, BH, 0.24f * Fade);
			Ui.Rect(ColInkDeep, Mx, My + Mh - static_cast<float>(I + 1) * BH, Mw, BH, 0.24f * Fade);
		}
	}

	// ---- 裂谷 ----
	for (int32 I = 0; I < 6; ++I)
	{
		const FVector2D A = MapToSheet(RiftLine[I].X, RiftLine[I].Z, L);
		const FVector2D B = MapToSheet(RiftLine[I + 1].X, RiftLine[I + 1].Z, L);
		const float Ax = static_cast<float>(A.X);
		const float Ay = static_cast<float>(A.Y);
		const float Bx = static_cast<float>(B.X);
		const float By = static_cast<float>(B.Y);
		Ui.Line(Ax, Ay, Bx, By, ColInkDeep, 4.8f, 0.55f);
		Ui.Dashed(Ax, Ay, Bx, By, ColCyan, 1.05f, 5.0f * U, 4.0f * U, 0.76f);
		const float Dx = Bx - Ax;
		const float Dy = By - Ay;
		const float Len = FMath::Max(1.0f, FMath::Sqrt(Dx * Dx + Dy * Dy));
		const float Ox = -Dy / Len * 2.6f * U;
		const float Oy = Dx / Len * 2.6f * U;
		Ui.Dashed(Ax + Ox, Ay + Oy, Bx + Ox, By + Oy, ColIvoryDim, 0.75f, 3.4f * U, 6.0f * U, 0.28f);
	}

	// ---- 双湖 ----
	const bool bThawed = GM->GetThaw() >= 0.5f;
	DrawLakeOutline(Ui, L, HotWater, LakeHotOutline, ColCyan, 0.95f);
	DrawLakeOutline(Ui, L, SoakWater, LakeSoakOutline, bThawed ? MixColor(ColCyan, ColGood, 0.5f) : ColCyan, bThawed ? 0.96f : 0.84f);

	// ---- 十三座同步巨摆 ----
	{
		const FVector2D Ctr = MapToSheet(520.0f, -140.0f, L);
		const float Rx = 125.0f / 1536.0f * Mw;
		const float Ry = 105.0f / 768.0f * Mh;
		for (int32 K = 0; K < 36; ++K)
		{
			if (K % 4 == 3) continue;
			const float A0 = static_cast<float>(K) * (2.0f * PI / 36.0f);
			const float A1 = static_cast<float>(K + 1) * (2.0f * PI / 36.0f);
			Ui.Line(
				static_cast<float>(Ctr.X) + FMath::Cos(A0) * Rx, static_cast<float>(Ctr.Y) + FMath::Sin(A0) * Ry,
				static_cast<float>(Ctr.X) + FMath::Cos(A1) * Rx, static_cast<float>(Ctr.Y) + FMath::Sin(A1) * Ry,
				ColCyanDeep, 0.95f, 0.34f);
		}
		for (int32 I = 0; I < NumPendulums; ++I)
		{
			const FVector2D P = MapToSheet(Pendulums[I].X, Pendulums[I].Z, L);
			const float Px = static_cast<float>(P.X);
			const float Py = static_cast<float>(P.Y);
			Ui.Line(Px, Py - 6.0f * U, Px, Py + 3.6f * U, ColIvoryDim, 0.95f, 0.62f);
			Ui.Line(Px - 3.0f * U, Py - 6.0f * U, Px + 3.0f * U, Py - 6.0f * U, ColGold, 0.9f, 0.72f);
			Ui.Disc(Px, Py + 3.8f * U, 2.2f * U, ColGoldBright, 0.92f);
		}
	}

	// ---- 路线：先捷径，再侧径，最后金线压在最上层 ----
	for (int32 R = 0; R < NumRoutes; ++R)
	{
		if (Routes[R].bUnlockable) DrawMapRoute(Ui, GM, L, R, AnimTime);
	}
	for (int32 R = 0; R < NumRoutes; ++R)
	{
		if (!Routes[R].bUnlockable && FString(Routes[R].Key) != TEXT("gold")) DrawMapRoute(Ui, GM, L, R, AnimTime);
	}
	for (int32 R = 0; R < NumRoutes; ++R)
	{
		if (FString(Routes[R].Key) == TEXT("gold")) DrawMapRoute(Ui, GM, L, R, AnimTime);
	}

	// ---- 王宫金字塔 ----
	{
		FVector2D Corners[4];
		for (int32 I = 0; I < 4; ++I)
		{
			Corners[I] = MapToSheet(PyramidCorners[I].X, PyramidCorners[I].Z, L);
		}
		const FVector2D Ctr = MapToSheet(PyramidCenterX, PyramidCenterZ, L);
		for (int32 I = 0; I < 4; ++I)
		{
			Ui.Line(static_cast<float>(Corners[I].X), static_cast<float>(Corners[I].Y), static_cast<float>(Ctr.X), static_cast<float>(Ctr.Y), ColIvoryDim, 0.8f, 0.26f);
		}
		const float Tier[3] = { 0.74f, 0.48f, 0.24f };
		const float TierA[3] = { 0.56f, 0.46f, 0.38f };
		for (int32 K = 0; K < 3; ++K)
		{
			for (int32 I = 0; I < 4; ++I)
			{
				const FVector2D A = Ctr + (Corners[I] - Ctr) * Tier[K];
				const FVector2D B = Ctr + (Corners[(I + 1) % 4] - Ctr) * Tier[K];
				Ui.Line(static_cast<float>(A.X), static_cast<float>(A.Y), static_cast<float>(B.X), static_cast<float>(B.Y), ColGold, 1.05f - static_cast<float>(K) * 0.1f, TierA[K]);
			}
		}
		for (int32 I = 0; I < 4; ++I)
		{
			const FVector2D& A = Corners[I];
			const FVector2D& B = Corners[(I + 1) % 4];
			Ui.Line(static_cast<float>(A.X), static_cast<float>(A.Y), static_cast<float>(B.X), static_cast<float>(B.Y), ColGoldBright, 1.35f, 0.92f);
		}
		Ui.Disc(static_cast<float>(Ctr.X), static_cast<float>(Ctr.Y), 4.8f * U, ColInkDeep, 0.82f);
		Ui.Ring(static_cast<float>(Ctr.X), static_cast<float>(Ctr.Y), 3.4f * U, ColGoldBright, 1.1f, 0.95f, 12);
		Ui.Disc(static_cast<float>(Ctr.X), static_cast<float>(Ctr.Y), 1.4f * U, ColGoldBright, 0.96f);
	}

	// ---- 图内标注、地标、旅人、指北与比例尺、青铜蚀刻边框 ----
	DrawMapEnvironmentLabels(Ui, L, GM);
	const int32 NextReg = NextRegionByOrder(GM);
	DrawMapLandmarks(Ui, L, GM, AnimTime, RegionHover, NextReg);
	DrawMapPlayerMarker(Ui, L, Hero, PC, AnimTime);
	DrawMapOrientation(Ui, L);
	DrawMapFrame(Ui, L);
	DrawMapLegend(Ui, L, GM);

	// ---- 右侧行路索引 ----
	const float Sx = L.SideX;
	const float Sy = L.SideY;
	const float SdW = L.SideW;
	const float SdH = L.SideH;
	const int32 CurReg = GM->GetCurrentRegion();
	const int32 VisMask = GM->GetVisitedMask();
	int32 VisCount = 0;
	for (int32 I = 0; I < NumRegions; ++I)
	{
		if ((VisMask & (1 << I)) != 0) ++VisCount;
	}

	Ui.SoftBand(Sx + SdW * 0.5f, Sy - 16.0f * U, SdW + 92.0f * U, SdH + 32.0f * U, 0.56f, ColInkDeep);
	const float SepX = Sx - L.Gap * 0.5f;
	Ui.Line(SepX, Sy, SepX, Sy + SdH, ColGold, 0.85f, 0.34f);
	Ui.Diamond(SepX, Sy, 2.2f * U, ColGoldBright, 0.8f, 0.7f);
	Ui.Diamond(SepX, Sy + SdH, 2.2f * U, ColGoldBright, 0.8f, 0.7f);

	const float HDX = Sx + 4.0f * U;
	const float HDY = Sy + 4.0f * U;
	const float HScale = 1.12f * U;
	Ui.Text(TEXT("行路索引"), HDX, HDY, ColGoldBright, HScale, 0, true, 0.95f);
	Ui.Text(FString::Printf(TEXT("已访 %d / %d"), VisCount, NumRegions), Sx + SdW - 4.0f * U, HDY + (Ui.LineHeight(HScale) - Ui.LineHeight(0.92f * U)) * 0.5f, ColCyan, 0.92f * U, 2, true, 0.88f);
	Ui.Line(Sx + 4.0f * U, Sy + L.SideHeaderH - 6.0f * U, Sx + SdW - 4.0f * U, Sy + L.SideHeaderH - 6.0f * U, ColGold, 0.8f, 0.28f);

	for (int32 I = 0; I < NumRegions; ++I)
	{
		const float RY = L.RowStart + static_cast<float>(I) * L.RowH;
		const float RH = L.RowH;
		const float MidY = RY + RH * 0.5f;
		const bool bCur = I == CurReg;
		const bool bVis = (VisMask & (1 << I)) != 0;
		const float Hov = Clamp01(RegionHover[I]);

		if (bCur) Ui.Rect(ColGold, Sx + 2.0f * U, RY + 1.0f, SdW - 4.0f * U, RH - 2.0f, 0.12f);
		if (Hov > 0.01f) Ui.Rect(ColGoldBright, Sx + 2.0f * U, RY + 1.0f, SdW - 4.0f * U, RH - 2.0f, 0.12f * Hov);
		const float BarA = bCur ? 0.95f : (Hov > 0.01f ? 0.86f * Hov : (bVis ? 0.44f : 0.0f));
		if (BarA > 0.01f)
		{
			Ui.Line(Sx + 3.5f * U, RY + 5.0f * U, Sx + 3.5f * U, RY + RH - 5.0f * U, bCur ? ColCyan : ColGoldBright, 1.6f, BarA);
		}
		Ui.Line(Sx + 4.0f * U, RY + RH, Sx + SdW - 4.0f * U, RY + RH, ColIvoryDim, 0.7f, 0.12f);

		// 右侧：数字键帽 + 海拔 + 访问状态，从右向左排布
		const FString KeyS = FString::Printf(TEXT("%d"), I + 1);
		const float KeyScale = 0.80f * U;
		const float KeyW = Ui.KeyCapWidth(KeyS, KeyScale);
		const float KeyH = Ui.KeyCapHeight(KeyScale);
		const float KeyX = Sx + SdW - 8.0f * U - KeyW;
		Ui.KeyCap(KeyX, MidY - KeyH * 0.5f, KeyS, bCur ? ColGoldBright : ColGold, KeyScale, bCur ? 1.0f : (0.78f + 0.2f * Hov));

		const float ElScale = 0.9f * U;
		const FString ElStr = FString::Printf(TEXT("+%.0fm"), Regions[I].Elev);
		const float ElW = static_cast<float>(Ui.Measure(ElStr, ElScale).X);
		const float ElX = KeyX - 8.0f * U - ElW;
		Ui.Text(ElStr, ElX, MidY - Ui.LineHeight(ElScale) * 0.5f, ColIvoryDim, ElScale, 0, true, 0.8f);

		const float StScale = 0.9f * U;
		const FString Status = bCur ? TEXT("在此") : (bVis ? TEXT("已访") : TEXT("未访"));
		const float StW = static_cast<float>(Ui.Measure(Status, StScale).X);
		const float StX = ElX - 10.0f * U - StW;
		Ui.Text(Status, StX, MidY - Ui.LineHeight(StScale) * 0.5f, bCur ? ColCyan : (bVis ? ColCyan : ColIvoryDim), StScale, 0, true, (bCur || bVis) ? 0.88f : 0.55f);

		// 左侧：地层圆徽 + 地名
		const float MR = 10.2f * U;
		const float Mx2 = Sx + 21.0f * U;
		Ui.Disc(Mx2, MidY, MR, ColInkDeep, bCur ? 0.64f : 0.42f);
		if (bCur)
		{
			Ui.Ring(Mx2, MidY, MR, ColCyan, 1.35f, 0.96f, 18);
		}
		else if (bVis)
		{
			Ui.Ring(Mx2, MidY, MR, ColGold, 1.15f, 0.86f, 18);
		}
		else
		{
			for (int32 K = 0; K < 8; ++K)
			{
				const float Ang = static_cast<float>(K) * (2.0f * PI / 8.0f);
				Ui.Arc(Mx2, MidY, MR, Ang, Ang + Deg(24.0f), ColIvoryDim, 0.95f, 0.66f, 2);
			}
		}
		const float LetS = 1.0f * U;
		const FLinearColor LetC = MixColor(bCur ? ColIvory : (bVis ? ColGoldBright : ColIvoryDim), ColGoldBright, Hov * 0.5f);
		Ui.Text(LetterOf(Regions[I].Id), Mx2, MidY - Ui.LineHeight(LetS) * 0.5f, LetC, LetS, 1, true, 0.98f);

		const float NameX = Sx + 39.0f * U;
		const float NameMaxW = FMath::Max(24.0f * U, StX - 8.0f * U - NameX);
		const float NScale = 1.02f * U;
		FString Name(Regions[I].Name);
		if (static_cast<float>(Ui.Measure(Name, NScale).X) > NameMaxW)
		{
			Name = Ui.Ellipsize(Name, NameMaxW, NScale);
		}
		FLinearColor NC = bCur ? ColIvory : (bVis ? ColIvory : ColIvoryDim);
		NC = MixColor(NC, ColGoldBright, Hov);
		Ui.Text(Name, NameX, MidY - Ui.LineHeight(NScale) * 0.5f, NC, NScale, 0, true, (bCur || bVis ? 0.96f : 0.76f) + 0.18f * Hov);
	}

	// ---- 地点详情（悬停地点优先，否则当前所在地）----
	{
		const int32 Focus = Hover >= 0 ? Hover : (CurReg >= 0 ? CurReg : 0);
		const FRegionDef& FR = Regions[FMath::Clamp(Focus, 0, NumRegions - 1)];
		const bool bFocusHover = Hover >= 0;
		Ui.Line(Sx + 4.0f * U, L.DetailY - 3.0f * U, Sx + SdW - 4.0f * U, L.DetailY - 3.0f * U, ColGold, 0.8f, 0.3f);
		Ui.Diamond(Sx + 7.5f * U, L.DetailY - 3.0f * U, 2.0f * U, ColGoldBright, 0.75f, 0.82f);

		const float DX = Sx + 4.0f * U;
		const float Wd = SdW - 24.0f * U;
		float Dy = L.DetailY + 2.5f * U;
		const FString FTitle = FString::Printf(TEXT("%s · %s"), *LetterOf(FR.Id), FR.Name);
		const FString Tag = bFocusHover ? FString(TEXT("点击传送")) : (Focus == CurReg ? FString(TEXT("身在此处")) : (Focus == NextReg ? FString(TEXT("下一处")) : ((VisMask & (1 << Focus)) != 0 ? FString(TEXT("已访")) : FString(TEXT("未访")))));
		const float TagS = 0.86f * U;
		const float TagW = static_cast<float>(Ui.Measure(Tag, TagS).X);
		const float TScale = Ui.FitScale(FTitle, 1.18f * U, Wd - TagW - 8.0f * U, 0.84f * U);
		Ui.Text(FTitle, DX, Dy, ColGoldBright, TScale, 0, true, 0.96f);
		const FLinearColor TagC = bFocusHover ? ColGoldBright : ((Focus == NextReg) ? ColGoldBright : (Focus == CurReg ? ColCyan : ((VisMask & (1 << Focus)) != 0 ? ColCyan : ColIvoryDim)));
		Ui.Text(Tag, Sx + SdW - 6.0f * U, Dy + (Ui.LineHeight(TScale) - Ui.LineHeight(TagS)) * 0.5f, TagC, TagS, 2, true, 0.86f);

		float CurY = Dy + Ui.LineHeight(TScale) + 2.0f * U;
		const float SubS = 0.9f * U;
		const TArray<FString> SubL = Ui.WrapLines(FString(FR.Sub), Wd, SubS, 1);
		CurY = Ui.TextBlock(SubL, DX, CurY, SubS, ColCyan, 1.5f * U, 0, true, 0.84f) + 4.5f * U;

		const float DescS = 0.92f * U;
		const float DescStep = Ui.LineHeight(DescS) + 1.5f * U;
		const float MinJournalH = Ui.LineHeight(0.85f * U) + 6.0f * U;
		const int32 MaxDesc = FMath::Clamp(FMath::FloorToInt((L.DetailBottom - CurY - MinJournalH - 1.0f * U) / FMath::Max(1.0f, DescStep)), 1, 4);
		const TArray<FString> DescL = Ui.WrapLines(FString(FR.Desc), Wd, DescS, MaxDesc);
		CurY = Ui.TextBlock(DescL, DX, CurY, DescS, ColIvoryDim, 1.5f * U, 0, true, 0.88f) + 5.0f * U;

		const FString Journal = GM->GetJournalLine(0);
		const float JScale = 0.85f * U;
		const float JStep = Ui.LineHeight(JScale) + 1.5f * U;
		int32 MaxJ = FMath::Clamp(FMath::FloorToInt((L.DetailBottom - CurY - 2.0f * U) / FMath::Max(1.0f, JStep)), 0, 2);
		if (!Journal.IsEmpty() && MaxJ > 0)
		{
			Ui.Line(DX, CurY - 2.5f * U, Sx + SdW - 4.0f * U, CurY - 2.5f * U, ColGold, 0.7f, 0.22f);
			TArray<FString> JL = Ui.WrapLines(Journal, Wd - 11.0f * U, JScale, MaxJ);
			const int32 FitJ = FMath::Clamp(FMath::FloorToInt((L.DetailBottom - CurY - 1.0f * U) / FMath::Max(1.0f, JStep)), 0, 2);
			if (JL.Num() > FitJ)
			{
				if (FitJ > 0) JL = Ui.WrapLines(Journal, Wd - 11.0f * U, JScale, FitJ);
				else JL.Reset();
			}
			if (JL.Num() > 0)
			{
				Ui.Diamond(DX + 3.5f * U, CurY + Ui.LineHeight(JScale) * 0.5f, 2.2f * U, ColCyan, 0.8f, 0.82f);
				Ui.TextBlock(JL, DX + 11.0f * U, CurY, JScale, ColCyan, 1.5f * U, 0, true, 0.84f);
			}
		}
	}

	// ---- 索引底部操作说明 ----
	{
		const float FY0 = Sy + SdH - L.SideFooterH + 5.0f * U;
		const float FS = 0.86f * U;
		Ui.Line(Sx + 4.0f * U, FY0 - 4.0f * U, Sx + SdW - 4.0f * U, FY0 - 4.0f * U, ColGold, 0.8f, 0.28f);
		const TArray<FString> Help1 = Ui.WrapLines(TEXT("M / Tab / Esc 合图 · 点击圆标或行路索引传送"), SdW - 8.0f * U, FS, 2);
		const float FB = Ui.TextBlock(Help1, Sx + 4.0f * U, FY0, FS, ColIvory, 1.5f * U, 0, true, 0.84f);
		const float FY2 = FB + 2.0f * U;
		if (FY2 + Ui.LineHeight(0.82f * U) <= Sy + SdH)
		{
			Ui.Text(TEXT("数字键 1-8 可直达地标 · 悬停查看地点"), Sx + 4.0f * U, FY2, ColIvoryDim, 0.82f * U, 0, true, 0.68f);
		}
	}

	// ---- 屏幕页脚：完整键位说明（原普通 HUD 的轮播键位收进舆图，常驻界面保持简洁） ----
	const float FootLineY = L.FooterY - 5.0f * U;
	Ui.Line(L.MarginX, FootLineY, SW - L.MarginX, FootLineY, ColGold, 0.75f, 0.24f);
	const FString HelpMove = TEXT("WASD 移步 · Shift 奔跑 · 空格 跳/升 · C 俯/降 · E 交互 · R 鱼干 · 鼠标 视角 · 滚轮 缩放 · T 天象 · V 飞行");
	const FString HelpUi = TEXT("M / Tab 舆图 · 1-8 传送 · 左键 点选 · H 隐界 · Esc 合图");
	const float FootScale0 = 0.76f * U;
	const float RightS = Ui.FitScale(HelpUi, FootScale0, SW * 0.34f, 0.58f * U);
	const float RightW = static_cast<float>(Ui.Measure(HelpUi, RightS).X);
	const float LeftAvail = FMath::Max(120.0f * U, SW - 2.0f * L.MarginX - RightW - 18.0f * U);
	const float LeftS = Ui.FitScale(HelpMove, FootScale0, LeftAvail, 0.56f * U);
	Ui.Text(HelpMove, L.MarginX, L.FooterY, ColIvoryDim, LeftS, 0, false, 0.86f);
	Ui.Text(HelpUi, SW - L.MarginX, L.FooterY, ColGoldText, RightS, 2, false, 0.90f);
}

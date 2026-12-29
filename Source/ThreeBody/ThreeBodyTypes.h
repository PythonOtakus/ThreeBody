#pragma once

#include "CoreMinimal.h"

/** 四套天象，顺序与 js/chaoge-world.js 的 CG_SKY_ORDER 及导出数据一致。 */
enum class EThreeBodySky : uint8
{
	Dusk = 0,   // 乱纪元 · 暮（默认）
	Night = 1,  // 寒夜
	Heat = 2,   // 大太阳 · 酷热
	Blue = 3,   // 恒纪元 · 蓝日
	Count = 4
};

/** 场景中的可对话 / 可见人物。追随者只有一名，占卜完成后从 A 处移至 H 湖岸。 */
enum class EThreeBodyFigure : uint8
{
	Wenwang = 0,
	Follower = 1,
	King = 2,
	Guard = 3
};

/** GameMode 可执行的交互类型（HUD 提示与 Interact 共用同一判定）。 */
enum class EThreeBodyInteract : uint8
{
	None,
	PickWood,
	IgniteCampfire,
	TalkWenwang,
	ToggleHeadCover,
	ObserveStars,
	OpenPortal,
	PickScroll,
	DeliverScroll,
	ReviveFollower
};

class UWorld;
// Shared direction for the shelter light and its three gameplay rays.
FVector ThreeBodyShadeSun(const UWorld* World, EThreeBodySky Sky);

#pragma once

#include "CoreMinimal.h"

/**
 * A–B 枯树火场 · 打火与回暖规则（纯逻辑，不依赖 UObject / World，便于无引擎自检）。
 * 由 AChaogeGameMode 持有唯一实例，HUD 只读其派生状态。
 *
 * 规则：
 *  - 拾满 3 捆碎柴后在 B 火塘旁按 E 擦火镰；
 *  - 第 1、2 次只迸短促火星（不消耗碎柴、不点燃），每次后有 0.62 s 输入锁，防连按重复触发；
 *  - 第 3 次才点燃并消耗 3 捆碎柴，之后任何 E 都不能再次触发；
 *  - 站着面向火堆只暖胸口 (+3.0/s)；背对火堆 +7.0/s；侧身 +4.5/s；
 *    蹲下额外 +2.0/s；位于火堆背风侧额外 +2.5/s；最高 +11.5/s。
 *  - 其他已点燃火源保持原规则 +8.0/s；若同时靠近 B 火塘与其他火源取较高值。
 *  - 传送只清输入锁与一次性表现（ResetTransient），不清已拾碎柴、打火次数或已点燃进度。
 */
enum class EFireStrikeOutcome : uint8
{
	Ignored,       // 冷却中 / 已点燃 / 无可打火状态
	NeedMoreWood,  // 碎柴不足 3 捆：不计数、不消耗
	SparkOnly,     // 第 1、2 次：只迸火星
	Ignited        // 第 3 次：点燃
};

enum class EFireWarmthTier : uint8
{
	None,               // 不在任何已点燃火源旁
	OtherFire,          // 其他已点燃火源（旧规则 +8/s）
	ChestOnly,          // B 火塘：面向火堆站着，只暖胸口
	SideOn,             // B 火塘：侧身
	BackToFire,         // B 火塘：背对火堆
	BackCrouchLeeward   // B 火塘：背对 + 蹲下 + 背风（最暖）
};

struct FFireWarmthBreakdown
{
	bool bNearB = false;
	bool bNearOtherLitFire = false;
	bool bFacingFire = false;
	bool bBackToFire = false;
	bool bCrouched = false;
	bool bLeeward = false;
	float FacingDot = 0.0f;      // 角色前向 · 指向火堆方向，[-1, 1]
	float RatePerSec = 0.0f;     // >0 表示回暖；0 表示不靠火，交回环境速率
	EFireWarmthTier Tier = EFireWarmthTier::None;
};

struct FFirePlayState
{
	static constexpr int32 RequiredWood = 3;
	static constexpr int32 StrikesToIgnite = 3;
	static constexpr float StrikeLockSeconds = 0.62f;  // 每次有效打火后的输入锁
	static constexpr float SparkSeconds = 0.46f;       // 火星表现时长（短促）
	static constexpr float IgniteSeconds = 1.15f;      // 点燃后火焰渐旺 / 暖光过渡
	static constexpr float IgniteWarmthBonus = 35.0f;  // 点燃瞬间一次性体温奖励（沿用旧版）

	static constexpr float ChestOnlyRate = 3.0f;
	static constexpr float SideOnRate = 4.5f;
	static constexpr float BackToFireRate = 7.0f;
	static constexpr float CrouchBonus = 2.0f;
	static constexpr float LeewardBonus = 2.5f;
	static constexpr float OtherFireRate = 8.0f;
	static constexpr float MaxWarmthRate = 12.0f;

	int32 WoodCarried = 0;       // 背包中已拾取的碎柴（0..3）
	int32 WoodCollected = 0;     // 本局累计拾取数量（仅统计 / 测试用）
	int32 StrikeCount = 0;       // 有效打火次数（0..3）
	bool bLit = false;           // 营火是否已点燃
	float StrikeCooldown = 0.0f; // >0 时拒绝再次打火
	float SparkTimer = 0.0f;     // >0 时火星仍在飞溅
	float IgniteTimer = 0.0f;    // >0 时处于点燃过渡
	float BurnTime = 0.0f;       // 点燃后累计燃烧时间
	int32 SparkBurstSerial = 0;  // 每次有效打火（火星或点燃）递增，表现层据此触发一次迸溅
	int32 FeedbackSerial = 0;    // 每次有效操作反馈递增（含不足提示不递增），测试用

	void ResetAll();
	/** 传送 / 清醒重置：仅清输入锁与一次性表现；保留碎柴、打火次数与已点燃状态，杜绝软锁。 */
	void ResetTransient();

	/** 返回是否真的放入了背包（满 3 捆后拒绝，避免重复拾取导致计数溢出）。 */
	bool AddWood(int32 Count = 1);

	bool CanStrike() const { return !bLit && StrikeCooldown <= 0.0f; }
	/** 打火核心：唯一允许推进 StrikeCount / 点燃的入口。 */
	EFireStrikeOutcome TryStrike(float* OutWarmthBonus = nullptr);
	void Tick(float DeltaSeconds);

	bool IsStriking() const { return StrikeCooldown > 0.0f; }
	bool IsSparking() const { return SparkTimer > 0.0f; }
	bool IsIgniteTransition() const { return IgniteTimer > 0.0f; }
	float GetSpark01() const { return SparkSeconds > 0.0f ? FMath::Clamp(SparkTimer / SparkSeconds, 0.0f, 1.0f) : 0.0f; }
	float GetIgniteBlend01() const { return IgniteSeconds > 0.0f ? 1.0f - FMath::Clamp(IgniteTimer / IgniteSeconds, 0.0f, 1.0f) : (bLit ? 1.0f : 0.0f); }
	float GetStrikeLock01() const { return StrikeLockSeconds > 0.0f ? FMath::Clamp(StrikeCooldown / StrikeLockSeconds, 0.0f, 1.0f) : 0.0f; }
	int32 GetStrikesRemaining() const { return FMath::Max(0, StrikesToIgnite - StrikeCount); }
};

// ---- 风向与靠火朝向（B 枯树火场；坐标单位厘米，X 东 / Y 南） ----

/** 单位向量：风吹向的方向。B 火场设定为西北风，吹向东南（+X, +Y）。 */
FVector2D FireWindDir2D();
/** 单位向量：风从哪个方向吹来（= -FireWindDir2D）。 */
FVector2D FireWindFromDir2D();

/** 角色是否处在火堆的背风侧（下风侧，热量被风带向的一侧）。 */
bool IsLeewardOfFire(const FVector& HeroCm, const FVector& FireCm, float MinDistCm = 70.0f);

float ComputeFacingFireDot(const FVector& HeroCm, float HeroYawDeg, const FVector& FireCm);
bool IsFacingFire(const FVector2D& ToFire2D, const FVector2D& HeroFwd2D);
bool IsBackToFire(const FVector2D& ToFire2D, const FVector2D& HeroFwd2D);

/** 综合得出靠火回暖档位与速率。ToFire2D / HeroFwd2D 均为 2D 方向（无需预先归一化）。 */
FFireWarmthBreakdown EvaluateFireWarmth(bool bBNear, bool bBLit, bool bOtherLitNear, const FVector2D& HeroToFire2D, const FVector2D& HeroFwd2D, bool bCrouched, bool bLeeward);

FString DescribeFireWarmthTier(EFireWarmthTier Tier);
FString DescribeFireWarmthRate(float RatePerSec);

/** 纯逻辑自检；所有用例结果写入 OutReport，返回是否全部通过。 */
bool RunFireLogicSelfTests(FString& OutReport);

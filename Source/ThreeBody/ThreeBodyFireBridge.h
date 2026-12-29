#pragma once

#include "CoreMinimal.h"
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

	

	

	bool CanStrike() const { return !bLit && StrikeCooldown <= 0.0f; }
	

	bool IsStriking() const { return StrikeCooldown > 0.0f; }
	bool IsSparking() const { return SparkTimer > 0.0f; }
	bool IsIgniteTransition() const { return IgniteTimer > 0.0f; }
	float GetSpark01() const { return SparkSeconds > 0.0f ? FMath::Clamp(SparkTimer / SparkSeconds, 0.0f, 1.0f) : 0.0f; }
	float GetIgniteBlend01() const { return IgniteSeconds > 0.0f ? 1.0f - FMath::Clamp(IgniteTimer / IgniteSeconds, 0.0f, 1.0f) : (bLit ? 1.0f : 0.0f); }
	float GetStrikeLock01() const { return StrikeLockSeconds > 0.0f ? FMath::Clamp(StrikeCooldown / StrikeLockSeconds, 0.0f, 1.0f) : 0.0f; }
	int32 GetStrikesRemaining() const { return FMath::Max(0, StrikesToIgnite - StrikeCount); }
};

#include "UObject/Object.h"
#include "UObject/StrongObjectPtr.h"

#include "Dom/JsonObject.h"
class UClass;
class UFunction;
enum class EThreeBodySky : uint8;

struct FThreeBodyClimateInput
{
	bool Hot, Shade, Covered;
	float AidScale, SoakSeconds, CoolPerSecond, WetSeconds, HoldSeconds;
	bool operator==(const FThreeBodyClimateInput&) const = default;
};

struct FThreeBodyClimateRates
{
	float Heat, Scale, SoakSeconds, CoolPerSecond, WetSeconds, DryRate, HoldSeconds;
};

/**
 * 朝歌营火规则 C++ ↔ UnrealSharp C# 反射桥接（运行期需要托管规则程序集）。
 *
 * 设计：
 *  - C# 按游戏会话持有营火状态。FFirePlayState 是供显示和托管重载恢复的副本。
 *  - 托管桥接类是 UnrealSharp 生成的 /Script/UnrealSharp.ThreeBodyFireRulesBridge_C，
 *    函数 ApplyCommand(string) -> string；C++ 只用标准 UE 反射 / ProcessEvent 调用，
 *    不包含 UnrealSharp 头文件、不在 ThreeBody.Build.cs 依赖 UnrealSharpCore；
 *  - 热重载期间拒绝不可用的调用，重载后的第一条命令用最近一次已提交副本恢复。
 *  - FallbackCallCount 为兼容旧日志保留，计数表示托管调用失败。
 */
class THREEBODY_API FThreeBodyFireRulesBridge
{
public:
	void BindSession(const FString& Id) { SessionId=Id; }
	static bool QueryGameplay(const TCHAR* Rule, TSharedRef<FJsonObject> Input, FString& Output);
	static int32 StepRule(const TCHAR* Rule, int32 Index, int32 Max, int32 Fallback);
	FThreeBodyFireRulesBridge();
	~FThreeBodyFireRulesBridge();

	FThreeBodyFireRulesBridge(const FThreeBodyFireRulesBridge&) = delete;
	FThreeBodyFireRulesBridge& operator=(const FThreeBodyFireRulesBridge&) = delete;

	void ResetAll(FFirePlayState& State);
	bool AddWood(FFirePlayState& State, int32 Count = 1);
	EFireStrikeOutcome TryStrike(FFirePlayState& State, float* OutWarmthBonus = nullptr);
	void Tick(FFirePlayState& State, float DeltaSeconds);
	void ResetTransient(FFirePlayState& State);
	float EvaluateBodyRate(EThreeBodySky Sky, float FireRate, float WetScale);
	FThreeBodyClimateRates EvaluateClimate(const FThreeBodyClimateInput& Input);

	FFireWarmthBreakdown EvaluateWarmthAtHero(
		bool bNearB,
		bool bBBLit,
		bool bOtherLitNear,
		const FVector& HeroCm,
		const FVector& FireCm,
		float HeroYawDeg,
		bool bCrouched);

	bool IsManagedClassPresent() const;
	bool IsManagedActive() const { return bManagedActive; }
	int32 GetManagedCallCount() const { return ManagedCallCount; }
	int32 GetFallbackCallCount() const { return FallbackCallCount; }
	const FString& GetLastBackendError() const { return LastBackendError; }
	FString GetBackendSummary() const;

	/** UnrealSharp 默认关闭 namespace support 时的托管桥 UClass 路径。 */
	static const TCHAR* GetBridgeClassPath();

private:
	FString SessionId;
	bool TryInvokeManaged(const FString& RequestJson, FString& OutResponseJson, FString& OutError);
	UClass* ResolveBridgeClass(FString& OutError) const;
	UObject* EnsureBridgeObject(UClass* InBridgeClass, UFunction* InFunction, FString& OutError);
	bool ExecuteStateRequest(
		const TSharedPtr<FJsonObject>& Request,
		FFirePlayState* OutState,
		TSharedPtr<FJsonObject>* OutRoot,
		FString& OutError);
	void RecordManagedSuccess();
	void RecordFallback(const FString& Error);

	/** 强引用托管 UObject 包装；热重载导致类/函数变化时重建。 */
	TStrongObjectPtr<UObject> BridgeObject;
	TWeakObjectPtr<UClass> CachedBridgeClass;
	TWeakObjectPtr<UFunction> CachedApplyFunction;

	bool bManagedActive = false;
	bool bLoggedFallback = false;
	int32 ManagedCallCount = 0;
	int32 FallbackCallCount = 0;
	FString LastBackendError;
};

// Parse a complete numeric response before committing any changes to the world.
namespace ThreeBodyRuleQuery
{
	float ReadSwingClock(float Time, int32 Field);
	template <int32 N>
	bool Read(const TCHAR* Key, TSharedRef<FJsonObject> Request, float (&Out)[N])
	{
		FString Response;
		TArray<FString> Fields;
		if (!FThreeBodyFireRulesBridge::QueryGameplay(Key, Request, Response)
			|| Response.ParseIntoArray(Fields, TEXT("|"), false) != N) return false;
		for (int32 I = 0; I < N; ++I)
		{
			if (!LexTryParseString(Out[I], *Fields[I]) || !FMath::IsFinite(Out[I])) return false;
		}
		return true;
	}
}

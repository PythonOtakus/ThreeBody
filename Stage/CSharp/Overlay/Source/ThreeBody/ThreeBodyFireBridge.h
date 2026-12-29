#pragma once

#include "CoreMinimal.h"
#include "ThreeBodyFireLogic.h"
#include "UObject/Object.h"
#include "UObject/StrongObjectPtr.h"

class UClass;
class UFunction;
class FJsonObject;

/**
 * 朝歌营火规则 C++ ↔ UnrealSharp C# 反射桥接（可选增强，不是编译期依赖）。
 *
 * 设计：
 *  - 权威规则状态始终保存在 AThreeBodyGameMode 的 FFirePlayState（并由本类同步）；
 *  - 每次操作把完整状态作为 JSON 交给 C# 无状态处理器，C# 返回新状态与结果；
 *  - 托管桥接类是 UnrealSharp 生成的 /Script/UnrealSharp.ThreeBodyFireRulesBridge_C，
 *    函数 ApplyCommand(string) -> string；C++ 只用标准 UE 反射 / ProcessEvent 调用，
 *    不包含 UnrealSharp 头文件、不在 ThreeBody.Build.cs 依赖 UnrealSharpCore；
 *  - 热重载：C# 侧不保存持久玩法状态。重载期间若类/函数/UObject 暂不可用或调用失败，
 *    立即在同一状态上执行原生回退；重载完成后下一次调用自动恢复 C# 路径，进度不丢失；
 *  - 性能：不靠火时回暖返回默认值、营火无活动计时器时不跨语言（仅 C++ 累加被动 BurnTime）；
 *  - C++ 回退与 C# 主路径共享同一 FFirePlayState 与 ThreeBodyFireLogic.cpp 数值。
 */
class THREEBODY_API FThreeBodyFireRulesBridge
{
public:
	FThreeBodyFireRulesBridge();
	~FThreeBodyFireRulesBridge();

	FThreeBodyFireRulesBridge(const FThreeBodyFireRulesBridge&) = delete;
	FThreeBodyFireRulesBridge& operator=(const FThreeBodyFireRulesBridge&) = delete;

	void ResetAll(FFirePlayState& State);
	bool AddWood(FFirePlayState& State, int32 Count = 1);
	EFireStrikeOutcome TryStrike(FFirePlayState& State, float* OutWarmthBonus = nullptr);
	void Tick(FFirePlayState& State, float DeltaSeconds);
	void ResetTransient(FFirePlayState& State);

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

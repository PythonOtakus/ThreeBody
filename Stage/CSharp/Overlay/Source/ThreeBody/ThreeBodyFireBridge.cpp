#include "ThreeBodyFireBridge.h"
#include "ThreeBody.h"

#include "Dom/JsonObject.h"
#include "Policies/CondensedJsonPrintPolicy.h"
#include "Serialization/JsonReader.h"
#include "Serialization/JsonSerializer.h"
#include "Serialization/JsonWriter.h"
#include "UObject/Class.h"
#include "UObject/Package.h"
#include "UObject/StrProperty.h"
#include "UObject/UObjectGlobals.h"
#include "UObject/UnrealType.h"

namespace
{
	const TCHAR* const BridgeClassPath = TEXT("/Script/UnrealSharp.ThreeBodyFireRulesBridge_C");
	const TCHAR* const BridgeFunctionName = TEXT("ApplyCommand");

	TSharedPtr<FJsonObject> MakeStateJson(const FFirePlayState& State)
	{
		TSharedPtr<FJsonObject> Obj = MakeShared<FJsonObject>();
		Obj->SetNumberField(TEXT("woodCarried"), State.WoodCarried);
		Obj->SetNumberField(TEXT("woodCollected"), State.WoodCollected);
		Obj->SetNumberField(TEXT("strikeCount"), State.StrikeCount);
		Obj->SetBoolField(TEXT("lit"), State.bLit);
		Obj->SetNumberField(TEXT("strikeCooldown"), State.StrikeCooldown);
		Obj->SetNumberField(TEXT("sparkTimer"), State.SparkTimer);
		Obj->SetNumberField(TEXT("igniteTimer"), State.IgniteTimer);
		Obj->SetNumberField(TEXT("burnTime"), State.BurnTime);
		Obj->SetNumberField(TEXT("sparkBurstSerial"), State.SparkBurstSerial);
		Obj->SetNumberField(TEXT("feedbackSerial"), State.FeedbackSerial);
		return Obj;
	}

	TSharedPtr<FJsonObject> MakeStateRequest(const TCHAR* Op, const FFirePlayState& State)
	{
		TSharedPtr<FJsonObject> Root = MakeShared<FJsonObject>();
		Root->SetNumberField(TEXT("protocol"), 1);
		Root->SetStringField(TEXT("op"), Op);
		Root->SetObjectField(TEXT("state"), MakeStateJson(State));
		return Root;
	}

	FString SerializeJson(const TSharedPtr<FJsonObject>& Root)
	{
		FString Output;
		if (!Root.IsValid()) return Output;
		TSharedRef<TJsonWriter<TCHAR, TCondensedJsonPrintPolicy<TCHAR>>> Writer =
			TJsonWriterFactory<TCHAR, TCondensedJsonPrintPolicy<TCHAR>>::Create(&Output);
		FJsonSerializer::Serialize(Root.ToSharedRef(), Writer);
		return Output;
	}

	bool ReadInt(const TSharedPtr<FJsonObject>& Obj, const TCHAR* Key, int32& OutValue)
	{
		return Obj.IsValid() && Obj->TryGetNumberField(Key, OutValue);
	}

	bool ReadFloat(const TSharedPtr<FJsonObject>& Obj, const TCHAR* Key, float& OutValue)
	{
		return Obj.IsValid() && Obj->TryGetNumberField(Key, OutValue);
	}

	bool ReadBool(const TSharedPtr<FJsonObject>& Obj, const TCHAR* Key, bool& OutValue)
	{
		return Obj.IsValid() && Obj->TryGetBoolField(Key, OutValue);
	}

	bool ParseState(const TSharedPtr<FJsonObject>& Obj, FFirePlayState& OutState)
	{
		if (!Obj.IsValid()) return false;

		FFirePlayState Parsed;
		if (!ReadInt(Obj, TEXT("woodCarried"), Parsed.WoodCarried)
			|| !ReadInt(Obj, TEXT("woodCollected"), Parsed.WoodCollected)
			|| !ReadInt(Obj, TEXT("strikeCount"), Parsed.StrikeCount)
			|| !ReadBool(Obj, TEXT("lit"), Parsed.bLit)
			|| !ReadFloat(Obj, TEXT("strikeCooldown"), Parsed.StrikeCooldown)
			|| !ReadFloat(Obj, TEXT("sparkTimer"), Parsed.SparkTimer)
			|| !ReadFloat(Obj, TEXT("igniteTimer"), Parsed.IgniteTimer)
			|| !ReadFloat(Obj, TEXT("burnTime"), Parsed.BurnTime)
			|| !ReadInt(Obj, TEXT("sparkBurstSerial"), Parsed.SparkBurstSerial)
			|| !ReadInt(Obj, TEXT("feedbackSerial"), Parsed.FeedbackSerial))
		{
			return false;
		}

		if (Parsed.WoodCarried < 0 || Parsed.WoodCarried > FFirePlayState::RequiredWood) return false;
		if (Parsed.WoodCollected < 0 || Parsed.StrikeCount < 0 || Parsed.StrikeCount > FFirePlayState::StrikesToIgnite) return false;
		if (Parsed.SparkBurstSerial < 0 || Parsed.FeedbackSerial < 0) return false;
		if (Parsed.bLit && Parsed.StrikeCount != FFirePlayState::StrikesToIgnite) return false;

		if (!FMath::IsFinite(Parsed.StrikeCooldown) || Parsed.StrikeCooldown < 0.0f) return false;
		if (!FMath::IsFinite(Parsed.SparkTimer) || Parsed.SparkTimer < 0.0f) return false;
		if (!FMath::IsFinite(Parsed.IgniteTimer) || Parsed.IgniteTimer < 0.0f) return false;
		if (!FMath::IsFinite(Parsed.BurnTime) || Parsed.BurnTime < 0.0f) return false;

		OutState = Parsed;
		return true;
	}

	bool ParseWarmth(const TSharedPtr<FJsonObject>& Obj, FFireWarmthBreakdown& OutWarmth)
	{
		if (!Obj.IsValid()) return false;

		FFireWarmthBreakdown Parsed;
		if (!ReadBool(Obj, TEXT("nearB"), Parsed.bNearB)
			|| !ReadBool(Obj, TEXT("nearOtherLitFire"), Parsed.bNearOtherLitFire)
			|| !ReadBool(Obj, TEXT("facingFire"), Parsed.bFacingFire)
			|| !ReadBool(Obj, TEXT("backToFire"), Parsed.bBackToFire)
			|| !ReadBool(Obj, TEXT("crouched"), Parsed.bCrouched)
			|| !ReadBool(Obj, TEXT("leeward"), Parsed.bLeeward)
			|| !ReadFloat(Obj, TEXT("facingDot"), Parsed.FacingDot)
			|| !ReadFloat(Obj, TEXT("ratePerSec"), Parsed.RatePerSec))
		{
			return false;
		}

		int32 TierCode = INDEX_NONE;
		if (!ReadInt(Obj, TEXT("tier"), TierCode)
			|| TierCode < static_cast<int32>(EFireWarmthTier::None)
			|| TierCode > static_cast<int32>(EFireWarmthTier::BackCrouchLeeward))
		{
			return false;
		}

		if (!FMath::IsFinite(Parsed.FacingDot) || !FMath::IsFinite(Parsed.RatePerSec)) return false;
		if (Parsed.RatePerSec < 0.0f || Parsed.RatePerSec > FFirePlayState::MaxWarmthRate + 0.01f) return false;

		Parsed.Tier = static_cast<EFireWarmthTier>(TierCode);
		OutWarmth = Parsed;
		return true;
	}

	FString ExtractError(const TSharedPtr<FJsonObject>& Root)
	{
		FString Error;
		if (Root.IsValid())
		{
			Root->TryGetStringField(TEXT("error"), Error);
		}
		return Error.IsEmpty() ? FString(TEXT("C# 响应 ok=false")) : Error;
	}
}

FThreeBodyFireRulesBridge::FThreeBodyFireRulesBridge() = default;
FThreeBodyFireRulesBridge::~FThreeBodyFireRulesBridge() = default;

const TCHAR* FThreeBodyFireRulesBridge::GetBridgeClassPath()
{
	return BridgeClassPath;
}

UClass* FThreeBodyFireRulesBridge::ResolveBridgeClass(FString& OutError) const
{
	if (!IsInGameThread())
	{
		OutError = TEXT("非游戏线程不允许调用 UnrealSharp 营火桥接");
		return nullptr;
	}

	// 不主动 LoadObject，避免未启用插件时每次启动都产生加载警告；类只会在 UnrealSharp 程序集加载后出现。
	UClass* FoundClass = FindObject<UClass>(nullptr, BridgeClassPath);
	if (!IsValid(FoundClass))
	{
		OutError = FString::Printf(TEXT("未找到托管桥接类 %s（UnrealSharp 插件/C# 程序集未加载或正在热重载）"), BridgeClassPath);
		return nullptr;
	}
	return FoundClass;
}

UObject* FThreeBodyFireRulesBridge::EnsureBridgeObject(UClass* InBridgeClass, UFunction* InFunction, FString& OutError)
{
	const bool bSameBindings =
		CachedBridgeClass.Get() == InBridgeClass
		&& CachedApplyFunction.Get() == InFunction
		&& BridgeObject.IsValid()
		&& BridgeObject->GetClass() == InBridgeClass;
	if (bSameBindings)
	{
		return BridgeObject.Get();
	}

	// 首次创建，或 C# 热重载导致 UClass / UFunction / 托管实例重建时，丢弃旧包装对象再新建。
	BridgeObject.Reset();
	CachedBridgeClass = InBridgeClass;
	CachedApplyFunction = InFunction;

	if (!IsValid(InBridgeClass) || InBridgeClass->HasAnyClassFlags(CLASS_Abstract) || !InBridgeClass->IsChildOf(UObject::StaticClass()))
	{
		OutError = FString::Printf(TEXT("%s 不是可实例化的 UObject 派生类"), BridgeClassPath);
		return nullptr;
	}

	UObject* NewBridgeObject = NewObject<UObject>(GetTransientPackage(), InBridgeClass, NAME_None, RF_Transient);
	if (!IsValid(NewBridgeObject))
	{
		OutError = TEXT("无法创建 UnrealSharp 营火桥接 UObject");
		return nullptr;
	}

	BridgeObject.Reset(NewBridgeObject);
	return BridgeObject.Get();
}

bool FThreeBodyFireRulesBridge::TryInvokeManaged(const FString& RequestJson, FString& OutResponseJson, FString& OutError)
{
	OutResponseJson.Reset();
	OutError.Reset();

	UClass* InBridgeClass = ResolveBridgeClass(OutError);
	if (!InBridgeClass) return false;

	UFunction* Function = InBridgeClass->FindFunctionByName(BridgeFunctionName);
	if (!IsValid(Function))
	{
		OutError = FString::Printf(TEXT("%s 缺少 UFunction %s"), BridgeClassPath, BridgeFunctionName);
		return false;
	}

	UObject* InBridgeObject = EnsureBridgeObject(InBridgeClass, Function, OutError);
	if (!InBridgeObject) return false;

	// 通过参数标志定位 string 输入与 string 返回值，不依赖 C# 参数名/属性布局。
	FStrProperty* RequestProperty = nullptr;
	FStrProperty* ReturnProperty = nullptr;
	int32 InputCount = 0;
	int32 ReturnCount = 0;
	for (TFieldIterator<FProperty> It(Function); It; ++It)
	{
		FProperty* Property = *It;
		if (!Property || !Property->HasAnyPropertyFlags(CPF_Parm)) continue;

		if (Property->HasAnyPropertyFlags(CPF_ReturnParm))
		{
			++ReturnCount;
			ReturnProperty = CastField<FStrProperty>(Property);
			if (!ReturnProperty || ReturnCount > 1)
			{
				OutError = TEXT("ApplyCommand 返回值必须是单个 FString");
				return false;
			}
			continue;
		}

		if (Property->HasAnyPropertyFlags(CPF_OutParm))
		{
			OutError = TEXT("ApplyCommand 不允许 out/ref 参数");
			return false;
		}

		++InputCount;
		RequestProperty = CastField<FStrProperty>(Property);
		if (!RequestProperty || InputCount > 1)
		{
			OutError = TEXT("ApplyCommand 仅允许一个 FString 输入参数");
			return false;
		}
	}

	if (InputCount != 1 || ReturnCount != 1 || !RequestProperty || !ReturnProperty)
	{
		OutError = TEXT("ApplyCommand 签名必须为 string ApplyCommand(string)");
		return false;
	}

	if (Function->ParmsSize == 0)
	{
		OutError = TEXT("ApplyCommand ParmsSize 非法");
		return false;
	}

	// 标准 UE 反射调用（UnrealSharp 的 UCSFunction_Params 明确支持 ProcessEvent 的非 Blueprint 帧）。
	TArray<uint8> Params;
	Params.SetNumZeroed(Function->ParmsSize);
	Function->InitializeStruct(Params.GetData());
	RequestProperty->SetPropertyValue_InContainer(Params.GetData(), RequestJson);
	InBridgeObject->ProcessEvent(Function, Params.GetData());
	OutResponseJson = ReturnProperty->GetPropertyValue_InContainer(Params.GetData());
	Function->DestroyStruct(Params.GetData());

	if (OutResponseJson.IsEmpty())
	{
		OutError = TEXT("ApplyCommand 返回空响应");
		return false;
	}
	return true;
}

bool FThreeBodyFireRulesBridge::ExecuteStateRequest(
	const TSharedPtr<FJsonObject>& Request,
	FFirePlayState* OutState,
	TSharedPtr<FJsonObject>* OutRoot,
	FString& OutError)
{
	if (!Request.IsValid())
	{
		OutError = TEXT("营火规则请求为空");
		return false;
	}

	const FString RequestJson = SerializeJson(Request);
	if (RequestJson.IsEmpty())
	{
		OutError = TEXT("营火规则请求 JSON 序列化失败");
		return false;
	}

	FString ResponseJson;
	if (!TryInvokeManaged(RequestJson, ResponseJson, OutError))
	{
		return false;
	}

	TSharedPtr<FJsonObject> Root;
	const TSharedRef<TJsonReader<>> Reader = TJsonReaderFactory<>::Create(ResponseJson);
	if (!FJsonSerializer::Deserialize(Reader, Root) || !Root.IsValid())
	{
		OutError = TEXT("C# 营火规则响应不是合法 JSON");
		return false;
	}

	bool bOk = false;
	if (!Root->TryGetBoolField(TEXT("ok"), bOk) || !bOk)
	{
		OutError = ExtractError(Root);
		return false;
	}

	if (OutState)
	{
		const TSharedPtr<FJsonObject>* StateObject = nullptr;
		if (!Root->TryGetObjectField(TEXT("state"), StateObject) || !StateObject || !StateObject->IsValid())
		{
			OutError = TEXT("C# 营火规则响应缺少 state 对象");
			return false;
		}

		FFirePlayState NewState;
		if (!ParseState(*StateObject, NewState))
		{
			OutError = TEXT("C# 营火规则响应 state 字段非法");
			return false;
		}
		*OutState = NewState;
	}

	if (OutRoot)
	{
		*OutRoot = Root;
	}
	return true;
}

void FThreeBodyFireRulesBridge::ResetAll(FFirePlayState& State)
{
	const TSharedPtr<FJsonObject> Request = MakeStateRequest(TEXT("resetAll"), State);
	FFirePlayState NewState;
	FString Error;
	if (ExecuteStateRequest(Request, &NewState, nullptr, Error))
	{
		State = NewState;
		RecordManagedSuccess();
		return;
	}

	RecordFallback(Error);
	State.ResetAll();
}

bool FThreeBodyFireRulesBridge::AddWood(FFirePlayState& State, int32 Count)
{
	TSharedPtr<FJsonObject> Request = MakeStateRequest(TEXT("addWood"), State);
	Request->SetNumberField(TEXT("count"), Count);

	FFirePlayState NewState;
	TSharedPtr<FJsonObject> Root;
	FString Error;
	if (ExecuteStateRequest(Request, &NewState, &Root, Error))
	{
		bool bAccepted = false;
		if (Root.IsValid() && Root->TryGetBoolField(TEXT("accepted"), bAccepted))
		{
			State = NewState;
			RecordManagedSuccess();
			return bAccepted;
		}
		Error = TEXT("C# addWood 响应缺少 accepted");
	}

	RecordFallback(Error);
	return State.AddWood(Count);
}

EFireStrikeOutcome FThreeBodyFireRulesBridge::TryStrike(FFirePlayState& State, float* OutWarmthBonus)
{
	if (OutWarmthBonus) *OutWarmthBonus = 0.0f;

	TSharedPtr<FJsonObject> Request = MakeStateRequest(TEXT("strike"), State);
	FFirePlayState NewState;
	TSharedPtr<FJsonObject> Root;
	FString Error;
	if (ExecuteStateRequest(Request, &NewState, &Root, Error))
	{
		int32 OutcomeCode = INDEX_NONE;
		double WarmthBonus = 0.0;
		const bool bHasOutcome = Root.IsValid() && Root->TryGetNumberField(TEXT("outcome"), OutcomeCode);
		const bool bHasBonus = Root.IsValid() && Root->TryGetNumberField(TEXT("warmthBonus"), WarmthBonus);
		if (bHasOutcome && bHasBonus
			&& OutcomeCode >= static_cast<int32>(EFireStrikeOutcome::Ignored)
			&& OutcomeCode <= static_cast<int32>(EFireStrikeOutcome::Ignited)
			&& FMath::IsFinite(WarmthBonus)
			&& WarmthBonus >= 0.0)
		{
			State = NewState;
			if (OutWarmthBonus) *OutWarmthBonus = static_cast<float>(WarmthBonus);
			RecordManagedSuccess();
			return static_cast<EFireStrikeOutcome>(OutcomeCode);
		}
		Error = TEXT("C# strike 响应字段非法");
	}

	RecordFallback(Error);
	return State.TryStrike(OutWarmthBonus);
}

void FThreeBodyFireRulesBridge::Tick(FFirePlayState& State, float DeltaSeconds)
{
	if (DeltaSeconds <= 0.0f) return;

	// 输入锁 / 火星 / 点燃过渡由 C# 规则推进。
	// 只有已点燃后的被动 BurnTime 在 C++ 权威状态直接累加，避免营火点燃后每帧跨语言开销。
	const bool bHasActiveTimer =
		State.StrikeCooldown > 0.0f || State.SparkTimer > 0.0f || State.IgniteTimer > 0.0f;
	if (!bHasActiveTimer)
	{
		if (State.bLit) State.BurnTime += DeltaSeconds;
		return;
	}

	TSharedPtr<FJsonObject> Request = MakeStateRequest(TEXT("tick"), State);
	Request->SetNumberField(TEXT("deltaSeconds"), DeltaSeconds);
	FFirePlayState NewState;
	FString Error;
	if (ExecuteStateRequest(Request, &NewState, nullptr, Error))
	{
		State = NewState;
		RecordManagedSuccess();
		return;
	}

	RecordFallback(Error);
	State.Tick(DeltaSeconds);
}

void FThreeBodyFireRulesBridge::ResetTransient(FFirePlayState& State)
{
	const TSharedPtr<FJsonObject> Request = MakeStateRequest(TEXT("resetTransient"), State);
	FFirePlayState NewState;
	FString Error;
	if (ExecuteStateRequest(Request, &NewState, nullptr, Error))
	{
		State = NewState;
		RecordManagedSuccess();
		return;
	}

	RecordFallback(Error);
	State.ResetTransient();
}

FFireWarmthBreakdown FThreeBodyFireRulesBridge::EvaluateWarmthAtHero(
	bool bNearB,
	bool bBBLit,
	bool bOtherLitNear,
	const FVector& HeroCm,
	const FVector& FireCm,
	float HeroYawDeg,
	bool bCrouched)
{
	if (!bNearB && !bOtherLitNear)
	{
		// 不靠近任何火源时结果必为 None / 0，无需跨语言调用；保留与 EvaluateFireWarmth 一致的蹲伏明细。
		FFireWarmthBreakdown NoneBreakdown;
		NoneBreakdown.bCrouched = bCrouched;
		return NoneBreakdown;
	}

	TSharedPtr<FJsonObject> Request = MakeShared<FJsonObject>();
	Request->SetNumberField(TEXT("protocol"), 1);
	Request->SetStringField(TEXT("op"), TEXT("warmth"));
	Request->SetBoolField(TEXT("nearB"), bNearB);
	Request->SetBoolField(TEXT("litB"), bBBLit);
	Request->SetBoolField(TEXT("otherLitNear"), bOtherLitNear);
	Request->SetNumberField(TEXT("heroX"), HeroCm.X);
	Request->SetNumberField(TEXT("heroY"), HeroCm.Y);
	Request->SetNumberField(TEXT("fireX"), FireCm.X);
	Request->SetNumberField(TEXT("fireY"), FireCm.Y);
	Request->SetNumberField(TEXT("heroYawDeg"), HeroYawDeg);
	Request->SetBoolField(TEXT("crouched"), bCrouched);

	const FString RequestJson = SerializeJson(Request);
	FString Error;
	FString ResponseJson;
	if (!RequestJson.IsEmpty() && TryInvokeManaged(RequestJson, ResponseJson, Error))
	{
		TSharedPtr<FJsonObject> Root;
		const TSharedRef<TJsonReader<>> Reader = TJsonReaderFactory<>::Create(ResponseJson);
		if (FJsonSerializer::Deserialize(Reader, Root) && Root.IsValid())
		{
			bool bOk = false;
			if (Root->TryGetBoolField(TEXT("ok"), bOk) && bOk)
			{
				const TSharedPtr<FJsonObject>* WarmthObject = nullptr;
				if (Root->TryGetObjectField(TEXT("warmth"), WarmthObject) && WarmthObject && WarmthObject->IsValid())
				{
					FFireWarmthBreakdown Parsed;
					if (ParseWarmth(*WarmthObject, Parsed))
					{
						RecordManagedSuccess();
						return Parsed;
					}
					Error = TEXT("C# warmth 响应字段非法");
				}
				else
				{
					Error = TEXT("C# warmth 响应缺少 warmth 对象");
				}
			}
			else
			{
				Error = ExtractError(Root);
			}
		}
		else
		{
			Error = TEXT("C# warmth 响应不是合法 JSON");
		}
	}
	else if (Error.IsEmpty())
	{
		Error = TEXT("营火回暖请求 JSON 序列化失败");
	}

	RecordFallback(Error);

	// C++ 回退：沿用现有 ThreeBodyFireLogic.cpp 的同一几何与 EvaluateFireWarmth。
	FVector2D ToFire2D(0.0f, 0.0f);
	FVector2D HeroFwd2D(1.0f, 0.0f);
	if (bNearB)
	{
		const FVector Delta = FireCm - HeroCm;
		ToFire2D = FVector2D(static_cast<float>(Delta.X), static_cast<float>(Delta.Y));
		const float ToFireLen = static_cast<float>(ToFire2D.Size());
		if (ToFireLen > 1.0f) ToFire2D = ToFire2D / ToFireLen;
		const float YawRad = FMath::DegreesToRadians(HeroYawDeg);
		HeroFwd2D = FVector2D(FMath::Cos(YawRad), FMath::Sin(YawRad));
	}
	const bool bLeeward = bNearB && IsLeewardOfFire(HeroCm, FireCm);
	return EvaluateFireWarmth(bNearB, bBBLit, bOtherLitNear, ToFire2D, HeroFwd2D, bCrouched, bLeeward);
}

bool FThreeBodyFireRulesBridge::IsManagedClassPresent() const
{
	return IsValid(FindObject<UClass>(nullptr, BridgeClassPath));
}

void FThreeBodyFireRulesBridge::RecordManagedSuccess()
{
	++ManagedCallCount;
	LastBackendError.Reset();
	bLoggedFallback = false;

	if (!bManagedActive)
	{
		bManagedActive = true;
		UE_LOG(LogThreeBody, Display, TEXT("[FireBridge] UnrealSharp C# 营火规则已接管（类 %s）。"), BridgeClassPath);
	}
}

void FThreeBodyFireRulesBridge::RecordFallback(const FString& Error)
{
	++FallbackCallCount;
	LastBackendError = Error.IsEmpty() ? FString(TEXT("未知错误")) : Error;

	const bool bWasActive = bManagedActive;
	bManagedActive = false;
	if (!bLoggedFallback || bWasActive)
	{
		bLoggedFallback = true;
		UE_LOG(LogThreeBody, Warning, TEXT("[FireBridge] C++ 营火规则回退生效：%s（%s）。"), *LastBackendError, BridgeClassPath);
	}
}

FString FThreeBodyFireRulesBridge::GetBackendSummary() const
{
	const TCHAR* Backend = bManagedActive ? TEXT("unrealSharp-csharp") : TEXT("cpp-fallback");
	FString Summary = FString::Printf(
		TEXT("fire-rules backend=%s class=%s managedCalls=%d fallbackCalls=%d"),
		Backend,
		BridgeClassPath,
		ManagedCallCount,
		FallbackCallCount);
	if (!LastBackendError.IsEmpty())
	{
		Summary += FString::Printf(TEXT(" lastError=%s"), *LastBackendError);
	}
	return Summary;
}

#include "ThreeBodyFireBridge.h"
#include "ThreeBody.h"
#include "ThreeBodyTypes.h"
#include "HAL/IConsoleManager.h"
#include "ThreeBodyMath.h"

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

	if (OutState && !SessionId.IsEmpty()) Request->SetStringField(TEXT("session"),SessionId);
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

bool FThreeBodyFireRulesBridge::QueryGameplay(const TCHAR* Rule, TSharedRef<FJsonObject> Input, FString& Output)
{
	check(IsInGameThread());
	Output.Reset();
	Input->SetStringField(TEXT("op"), TEXT("gameplay"));
	Input->SetStringField(TEXT("rule"), Rule);
	Input->SetNumberField(TEXT("protocol"), 1);
	// Share only a weak reference across calls. Never pin a managed assembly across reload or GC.
	static TWeakObjectPtr<UObject> LastObject;
	static TWeakObjectPtr<UFunction> LastFunction;
	FThreeBodyFireRulesBridge Bridge;
	if (LastObject.IsValid() && LastFunction.IsValid())
	{
		Bridge.BridgeObject.Reset(LastObject.Get());
		Bridge.CachedBridgeClass = LastObject->GetClass();
		Bridge.CachedApplyFunction = LastFunction;
	}
	TSharedPtr<FJsonObject> Reply;
	FString Error, Op;
	double Version = 0;
	const bool Ok = Bridge.ExecuteStateRequest(Input, nullptr, &Reply, Error) && Reply.IsValid()
		&& Reply->TryGetStringField(TEXT("op"), Op) && Op == TEXT("gameplay")
		&& Reply->TryGetNumberField(TEXT("protocol"), Version) && Version == 1
		&& Reply->TryGetStringField(TEXT("result"), Output);
	LastObject = Bridge.BridgeObject.Get();
	LastFunction = Bridge.CachedApplyFunction;
#if !UE_BUILD_SHIPPING
	static TMap<FString, bool> Last;
	const bool* Old = Last.Find(Rule);
	if (!Old || *Old != Ok)
	{
		UE_LOG(LogThreeBody, Display, TEXT("[Gameplay] %s %s %s"), Rule, Ok ? TEXT("C#") : TEXT("unavailable"), *Error);
		Last.Add(Rule, Ok);
	}
#endif
	return Ok;
}

int32 FThreeBodyFireRulesBridge::StepRule(const TCHAR* Rule, int32 Index, int32 Max, int32 Fallback)
{
	auto Input = MakeShared<FJsonObject>();
	Input->SetNumberField(TEXT("index"), Index);
	FString Output;
	int32 Result = 0;
	return QueryGameplay(Rule, Input, Output) && LexTryParseString(Result, *Output)
		&& Result >= 0 && Result <= Max ? Result : Fallback;
}

float FThreeBodyFireRulesBridge::EvaluateBodyRate(EThreeBodySky Sky, float FireRate, float WetScale)
{
	check(IsInGameThread());
	// Only cache the pure rate, never a world, UObject or mutable survival state.
	// The short expiry also picks up managed hot reloads without a weather change.
	struct FRateSample
	{
		EThreeBodySky Sky;
		float Fire, Wet, Rate;
		double Expires;
		bool Managed;
	};
	static FRateSample Last{};
	const double Now = FPlatformTime::Seconds();
	const bool bSame = Last.Expires > 0 && Last.Sky == Sky && Last.Fire == FireRate && Last.Wet == WetScale;
	if (bSame && Now < Last.Expires) return Last.Rate;

	const TCHAR* Key = TEXT("dusk");
	
	switch (Sky)
	{
	case EThreeBodySky::Night: Key = TEXT("night"); break;
	case EThreeBodySky::Heat: Key = TEXT("heat"); break;
	case EThreeBodySky::Blue: Key = TEXT("blue"); break;
	default: break;
	}

	const TSharedPtr<FJsonObject> Request = MakeShared<FJsonObject>();
	Request->SetNumberField(TEXT("protocol"), 1);
	Request->SetStringField(TEXT("op"), TEXT("bodyRate"));
	Request->SetStringField(TEXT("sky"), Key);
	Request->SetNumberField(TEXT("fire"), FireRate);
	Request->SetNumberField(TEXT("wetScale"), WetScale);
	TSharedPtr<FJsonObject> Reply;
	FString Error, Op;
	double Value = 0, Version = 0;
	const bool bManaged = ExecuteStateRequest(Request, nullptr, &Reply, Error) && Reply.IsValid()
		&& Reply->TryGetStringField(TEXT("op"), Op) && Op == TEXT("bodyRate")
		&& Reply->TryGetNumberField(TEXT("protocol"), Version) && Version == 1
		&& Reply->TryGetNumberField(TEXT("rate"), Value) && FMath::IsFinite(static_cast<float>(Value));
	const float Rate = bManaged ? static_cast<float>(Value) : (bSame ? Last.Rate : 0.f);
	if (bManaged) RecordManagedSuccess();
	else RecordFallback(Error.IsEmpty() ? FString(TEXT("Invalid bodyRate response")) : Error);
	if (!bSame || Last.Managed != bManaged || Last.Rate != Rate)
	{
		UE_LOG(LogThreeBody, Display, TEXT("[BodyRate] %s sky=%s fire=%.3f wet=%.3f rate=%.4f"),
			bManaged ? TEXT("C#") : TEXT("unavailable"), Key, FireRate, WetScale, Rate);
	}
	Last = {Sky, FireRate, WetScale, Rate, Now + 1.0, bManaged};
	return Rate;
}

FThreeBodyClimateRates FThreeBodyFireRulesBridge::EvaluateClimate(const FThreeBodyClimateInput& Input)
{
	check(IsInGameThread());
	// Only pure values, shared across identical inputs. Never retain a world or timer.
	static FThreeBodyClimateInput Previous{};
	static FThreeBodyClimateRates Rates{};
	static double Expires = 0;
	static bool WasManaged = false;
	const double Now = FPlatformTime::Seconds();
	const bool Same = Expires > 0 && Previous == Input;
	if (Same && Now < Expires) return Rates;

	const FThreeBodyClimateRates Paused{0.f, 1.f, MAX_flt, 0.f, 0.f, 0.f, MAX_flt};
	const auto Request = MakeShared<FJsonObject>();
	Request->SetNumberField(TEXT("protocol"), 1);
	Request->SetStringField(TEXT("op"), TEXT("climate"));
	Request->SetBoolField(TEXT("hot"), Input.Hot);
	Request->SetBoolField(TEXT("shade"), Input.Shade);
	Request->SetBoolField(TEXT("covered"), Input.Covered);
	Request->SetNumberField(TEXT("aid"), Input.AidScale);
	Request->SetNumberField(TEXT("soak"), Input.SoakSeconds);
	Request->SetNumberField(TEXT("cool"), Input.CoolPerSecond);
	Request->SetNumberField(TEXT("wet"), Input.WetSeconds);
	Request->SetNumberField(TEXT("hold"), Input.HoldSeconds);
	TSharedPtr<FJsonObject> Reply;
	FString Error, Op;
	double Version = 0;
	FThreeBodyClimateRates Parsed{};
	auto Read = [&Reply](const TCHAR* Field, float& Out, double Min, double Max)
	{
		double Value = 0;
		if (!Reply->TryGetNumberField(Field, Value) || !FMath::IsFinite(Value) || Value < Min || Value > Max) return false;
		Out = static_cast<float>(Value);
		return true;
	};
	const bool Managed = ExecuteStateRequest(Request, nullptr, &Reply, Error) && Reply.IsValid()
		&& Reply->TryGetStringField(TEXT("op"), Op) && Op == TEXT("climate")
		&& Reply->TryGetNumberField(TEXT("protocol"), Version) && Version == 1
		&& Read(TEXT("heat"), Parsed.Heat, -100, 100) && Read(TEXT("scale"), Parsed.Scale, 0, 10)
		&& Read(TEXT("soak"), Parsed.SoakSeconds, 0.1, 60) && Read(TEXT("cool"), Parsed.CoolPerSecond, 0, 100)
		&& Read(TEXT("wet"), Parsed.WetSeconds, 0, 3600) && Read(TEXT("dry"), Parsed.DryRate, 0.01, 100)
		&& Read(TEXT("hold"), Parsed.HoldSeconds, 0.1, 60);
	const auto Next = Managed ? Parsed : (Same ? Rates : Paused);
	if (Managed) RecordManagedSuccess();
	else if (!Same || WasManaged) RecordFallback(Error.IsEmpty() ? FString(TEXT("Invalid climate response")) : Error);
	if (!Same || WasManaged != Managed || Next.Heat != Rates.Heat || Next.DryRate != Rates.DryRate)
	{
		UE_LOG(LogThreeBody, Display, TEXT("[Climate] %s hot=%d shade=%d cover=%d heat=%.3f scale=%.3f wet=%.2f dry=%.2f"),
			Managed ? TEXT("C#") : TEXT("unavailable"), Input.Hot, Input.Shade, Input.Covered,
			Next.Heat, Next.Scale, Next.WetSeconds, Next.DryRate);
	}
	Previous = Input;
	Expires = Now + 1.0;
	WasManaged = Managed;
	Rates = Next;
	return Rates;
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
	State = FFirePlayState{};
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
	return false;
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
	return EFireStrikeOutcome::Ignored;
}

void FThreeBodyFireRulesBridge::Tick(FFirePlayState& State, float DeltaSeconds)
{
	if (DeltaSeconds <= 0.0f) return;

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
	return FFireWarmthBreakdown{};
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
		UE_LOG(LogThreeBody, Warning, TEXT("[FireBridge] 托管规则暂不可用，暂停本次结算：%s（%s）。"), *LastBackendError, BridgeClassPath);
	}
}

FString FThreeBodyFireRulesBridge::GetBackendSummary() const
{
	const TCHAR* Backend = bManagedActive ? TEXT("unrealSharp-csharp") : TEXT("unavailable");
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

namespace ThreeBodyRuleQuery
{
	float ReadSwingClock(float Time, int32 Field)
	{
		static uint64 Frame = MAX_uint64;
		static float SampleTime = 0.f;
		static float Values[4]{};
		if (Frame != GFrameCounter || SampleTime != Time)
		{
			auto Input = MakeShared<FJsonObject>();
			Input->SetNumberField(TEXT("time"), Time);
			Input->SetNumberField(TEXT("omega"), ThreeBodyWorldData::PendulumOmega);
			Input->SetNumberField(TEXT("amplitude"), ThreeBodyWorldData::PendulumAmplitude);
			Input->SetStringField(TEXT("mode"), TEXT("frame"));
			float Result[4];
			if (!ThreeBodyRuleQuery::Read(TEXT("swing"), Input, Result)) return Values[Field];
			FMemory::Memcpy(Values, Result, sizeof(Values));
			SampleTime = Time;
			Frame = GFrameCounter;
		}
		return Values[Field];
	}
}

#if WITH_EDITOR
// Synthetic inputs only. No interaction with the active player's inventory or checkpoint.
static FAutoConsoleCommand GThreeBodyManagedPerf(
	TEXT("tb.ManagedPerf"), TEXT("Compare native low-level math against managed bridge round trips"),
	FConsoleCommandDelegate::CreateLambda([]()
	{
		double Sink = 0.0;
		const int32 TerrainSamples = 20000;
		const double TerrainStart = FPlatformTime::Seconds();
		for (int32 I = 0; I < TerrainSamples; ++I)
		{
			const float X = -700.0f + static_cast<float>(I % 1000) * 1.4f;
			const float Z = 100.0f + static_cast<float>(I % 777) * 0.9f;
			Sink += ThreeBody::TerrainHeightM(X, Z);
		}
		const double TerrainSeconds = FPlatformTime::Seconds() - TerrainStart;

		const int32 MathSamples = 200000;
		const double MathStart = FPlatformTime::Seconds();
		for (int32 I = 0; I < MathSamples; ++I)
			Sink += FMath::Sin((static_cast<float>(I) * 0.017f) * ThreeBodyWorldData::PendulumOmega) * ThreeBodyWorldData::PendulumAmplitude;
		const double MathSeconds = FPlatformTime::Seconds() - MathStart;

		const int32 BridgeSamples = 200;
		const double BridgeStart = FPlatformTime::Seconds();
		int32 BridgeCalls = 0;
		for (int32 I = 0; I < BridgeSamples; ++I)
		{
			auto Input = MakeShared<FJsonObject>();
			Input->SetBoolField(TEXT("crouch"), false);
			Input->SetBoolField(TEXT("sprint"), false);
			Input->SetBoolField(TEXT("carry"), false);
			FString Reply;
			if (FThreeBodyFireRulesBridge::QueryGameplay(TEXT("motion"), Input, Reply) && !Reply.IsEmpty()) ++BridgeCalls;
		}
		const double BridgeSeconds = FPlatformTime::Seconds() - BridgeStart;
		UE_LOG(LogThreeBody, Display, TEXT("[ManagedPerf] terrain=%.3f us/call pendulum=%.3f us/call bridge=%.2f us/call bridgeCalls=%d/%d sink=%.1f"),
			TerrainSeconds * 1.0e6 / TerrainSamples,
			MathSeconds * 1.0e6 / MathSamples,
			BridgeSeconds * 1.0e6 / FMath::Max(1, BridgeSamples),
			BridgeCalls, BridgeSamples, Sink);
	}));
#endif

#if WITH_EDITOR
static FAutoConsoleCommand GThreeBodyClimateParity(
	TEXT("tb.ClimateParity"), TEXT("Compare the managed survival rules against native reference cases"),
	FConsoleCommandDelegate::CreateLambda([]()
	{
		FThreeBodyFireRulesBridge Probe;
		int32 Cases = 0, Failed = 0;
		auto Check = [&](bool Pass)
		{
			++Cases;
			if (!Pass)
			{
				++Failed;
				UE_LOG(LogThreeBody, Warning, TEXT("[ClimateParity] case %d failed"), Cases);
			}
		};
		for (int32 I = 0; I < 8; ++I)
		{
			const bool Lee = (I & 1) != 0, Crouch = (I & 2) != 0, Back = (I & 4) != 0;
			const FVector2D Offset = FVector2D(0.8, 0.6) * (Lee ? 1.0 : -1.0);
			const FVector2D Forward = Back ? Offset : -Offset;
			const float Yaw = static_cast<float>(FMath::RadiansToDegrees(FMath::Atan2(Forward.Y, Forward.X)));
			const auto Actual = Probe.EvaluateWarmthAtHero(true, true, false,
				FVector(Offset.X * 200., Offset.Y * 200., 0.), FVector::ZeroVector, Yaw, Crouch);
			static constexpr float ExpectedRates[] = {3.f, 5.5f, 5.f, 7.5f, 7.f, 9.5f, 9.f, 11.5f};
			static constexpr EFireWarmthTier ExpectedTiers[] = {
				EFireWarmthTier::ChestOnly, EFireWarmthTier::ChestOnly, EFireWarmthTier::ChestOnly, EFireWarmthTier::ChestOnly,
				EFireWarmthTier::BackToFire, EFireWarmthTier::BackToFire, EFireWarmthTier::BackToFire, EFireWarmthTier::BackCrouchLeeward};
			Check(Actual.Tier == ExpectedTiers[I] && Actual.bLeeward == Lee && Actual.bCrouched == Crouch
				&& FMath::IsNearlyEqual(Actual.RatePerSec, ExpectedRates[I]));
		}
		const auto Away = Probe.EvaluateWarmthAtHero(false, true, false, FVector::ZeroVector, FVector::ZeroVector, 0.f, false);
		Check(Away.RatePerSec == 0.f && Away.Tier == EFireWarmthTier::None);
		Check(Probe.EvaluateBodyRate(EThreeBodySky::Night, 0.f, 2.f) == -2.4f);
		Check(Probe.EvaluateBodyRate(EThreeBodySky::Night, 8.f, 2.f) == 8.f);
		Check(Probe.EvaluateBodyRate(EThreeBodySky::Blue, 0.f, 2.f) == 0.15f);
		for (int32 I = 0; I < 8; ++I)
		{
			const bool Hot = (I & 1) != 0, Shade = (I & 2) != 0, Covered = (I & 4) != 0;
			const auto R = Probe.EvaluateClimate({Hot, Shade, Covered, 0.75f, 2.8f, 14.f, 12.f, 2.f});
			const float Expected = !Hot ? -9.f : Shade ? -16.f : Covered ? 2.25f : 7.5f;
			Check(R.Heat * R.Scale == Expected && R.SoakSeconds == 2.8f && R.CoolPerSecond == 14.f
				&& R.WetSeconds == 12.f && R.DryRate == 1.f && R.HoldSeconds == 2.f);
		}
		Check(Probe.GetFallbackCallCount() == 0 && Probe.GetManagedCallCount() >= 17);
		UE_LOG(LogThreeBody, Display, TEXT("[ClimateParity] cases=%d failed=%d calls=%d fallback=%d"),
			Cases, Failed, Probe.GetManagedCallCount(), Probe.GetFallbackCallCount());
	}));
#endif

#include "ThreeBodyLocalization.h"
#include "Misc/FileHelper.h"
#include "Misc/Paths.h"

namespace TBLoc
{
    static TMap<FString,FString> Labels;
    static TArray<FCue> Captions;
    static uint32 Revision=0;
    static bool TitleArt=true;
    bool UseTitleArt(){ return TitleArt; }
    uint32 Generation() { return Revision; }
    const TArray<FCue>& Opening() { return Captions; }
    const TCHAR* Get(const TCHAR* Id)
    {
        const FString* S=Labels.Find(Id);
        return S ? **S : Id;
    }

    const TCHAR* World(const TCHAR* Group,const TCHAR* Key,const TCHAR* Field)
    {
        const FString Id=FString(Group)+TEXT(".")+Key+TEXT(".")+Field;
        const FString* Value=Labels.Find(Id);
        return Value ? **Value : Key;
    }
    void BeginSession()
    {
        FString Table, Language;
        TSharedPtr<FJsonObject> Rows;
        const FString File=FPaths::ProjectContentDir()/TEXT("Data/Localization/GameText.json");
        if (!FFileHelper::LoadFileToString(Table,*File) ||
            !FJsonSerializer::Deserialize(TJsonReaderFactory<>::Create(Table),Rows) || !Rows.IsValid())
        {
            UE_LOG(LogThreeBody,Error,TEXT("[Catalog] Cannot read %s"),*File);
            return;
        }
        auto Input=MakeShared<FJsonObject>();
        Input->SetStringField(TEXT("table"),Table);
        Input->SetStringField(TEXT("saved"),FPaths::ConvertRelativePathToFull(FPaths::ProjectSavedDir()));
        if (!FThreeBodyFireRulesBridge::QueryGameplay(TEXT("catalog"),Input,Language))
        {
            UE_LOG(LogThreeBody,Error,TEXT("[Catalog] Managed initialization failed"));
            return;
        }
        TitleArt=Language==TEXT("zh-Hans");
        Labels.Reset();
        Captions.Reset();
        ++Revision;
        for (const auto& Pair:Rows->Values)
        {
            FString Value;
            const auto& Row=Pair.Value->AsObject();
            if (!Row.IsValid()) continue;
            if (!Row->TryGetStringField(Language,Value) || Value.IsEmpty())
                Row->TryGetStringField(TEXT("zh-Hans"),Value);
            Labels.Add(FString(*Pair.Key),MoveTemp(Value));
        }
        for (const auto& Pair:Rows->Values)
        {
            if (!Pair.Key.ToView().StartsWith(TEXT("cg."))) continue;
            const auto& Row=Pair.Value->AsObject();
            double Start,End;
            FString Speaker;
            if (Row.IsValid() && Row->TryGetNumberField(TEXT("start"),Start) && Row->TryGetNumberField(TEXT("end"),End)
                && Row->TryGetStringField(TEXT("speaker"),Speaker))
                Captions.Add(FCue{Start,End,Get(*Speaker),Get(*Pair.Key)});
        }
        UE_LOG(LogThreeBody,Log,TEXT("[Catalog] %s rows=%d cues=%d"),*Language,Labels.Num(),Captions.Num());
    }
}


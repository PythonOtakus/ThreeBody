using ThreeBody.FireRules;
using ThreeBody.GameplayRules;
using UnrealSharp.Engine;
using UnrealSharp;
using UnrealSharp.Attributes;
using UnrealSharp.CoreUObject;

namespace ThreeBody.Gameplay;

/// <summary>
/// UE 反射入口。会话由托管程序集维护，重载后通过已提交的副本重新初始化。
/// </summary>
[UClass]
public partial class UThreeBodyFireRulesBridge : UObject
{
    [UFunction(FunctionFlags.BlueprintCallable)]
    public string ApplyCommand(string requestJson)
    {
        // FireRulesProtocol.Execute 内部捕获所有异常并返回 {"ok":false,...}，不会让托管异常越过 UnrealSharp。
        return FireRulesProtocol.Execute(requestJson);
    }

    // UE supplies the actual pawn from the input event. No global world search or saved actor handles.
    [UFunction(FunctionFlags.BlueprintCallable)]
    public float RoutePlayerInput(ACharacter pawn, string action, float amount, bool flying)
    {
        switch (action)
        {
            case "turn":
            case "look":
                if (pawn.Controller is { } controller)
                {
                    var rot=controller.ControlRotation;
                    var result=CameraInput.Look(action=="look",false,amount,rot.Pitch,rot.Yaw);
                    if (result.Apply)
                        controller.ControlRotation=new FRotator(result.Pitch,result.Yaw,0);
                }
                break;
            case "mapForward":
            case "mapRight":
            case "mapLook":
                return CameraInput.Axis(true,amount);
            case "jump": pawn.Jump(); break;
            case "release": pawn.StopJumping(); break;
            case "crouch":
                if (!flying)
                {
                    if (pawn.IsCrouched) pawn.UnCrouch();
                    else pawn.Crouch();
                }
                break;
            case "forward":
            case "right":
                string intent=PlayerIntent.Move(flying,pawn.Controller is not null,amount);
                if (intent=="free") return amount;
                if (intent=="walk")
                {
                    var (x,y)=PlayerIntent.Direction(pawn.ControlRotation.Yaw,action=="right");
                    pawn.AddMovementInput(new FVector(x,y,0),amount);
                }
                break;
        }
        return 0;
    }
}

using System.Text.Json;

namespace ThreeBody.GameplayRules;

internal static class Objectives
{
    internal static string Describe(JsonElement request)
    {
        var data = request.GetProperty("values");
        string BoxObjective = request.GetProperty("box").GetString() ?? "";
        bool LocalShade = data[0].GetInt32() != 0;
        bool HasAdventure = data[1].GetInt32() != 0;
        bool bBoxDone = data[2].GetInt32() != 0;
        bool bCompanionsFollowing = data[3].GetInt32() != 0;
        bool Lit = data[4].GetInt32() != 0;
        bool bShadeChallengePassed = data[5].GetInt32() != 0;
        bool bHeadCovered = data[6].GetInt32() != 0;
        int Wood = data[7].GetInt32();
        int Strike = data[8].GetInt32();
        int RequiredWood = data[9].GetInt32();
        bool Striking = data[10].GetInt32() != 0;
        int ObserveCount = data[11].GetInt32();
        int ObserveTarget = data[12].GetInt32();
        int VisitedMask = data[13].GetInt32();
        bool bProphecyComplete = data[14].GetInt32() != 0;
        int ProphecyStage = data[15].GetInt32();
        bool bFollowerRevived = data[16].GetInt32() != 0;
        int DeliveredScrolls = data[17].GetInt32();
        bool RiftDone = data[18].GetInt32() != 0;
        bool InTransit = data[19].GetInt32() != 0;
        bool InHall = data[20].GetInt32() != 0;
        bool GateIntro = data[21].GetInt32() != 0;
        int Required = data[22].GetInt32();
        bool bEndingSeen = data[23].GetInt32() != 0;
        int SoakTenths = data[24].GetInt32();
        int Progress = data[25].GetInt32();
        int CPhase = data[26].GetInt32();
        int RiftRoute = data[27].GetInt32();
        bool bLowerIceCleared = data[28].GetInt32() != 0;
        bool bUpperStepDone = data[29].GetInt32() != 0;
        bool bUpperClimbDone = data[30].GetInt32() != 0;
        int LakeStage = data[31].GetInt32();
        bool bFollowerOnShelf = data[32].GetInt32() != 0;
        bool bBoxOnShelf = data[33].GetInt32() != 0;
        bool bStarDialogDone = data[34].GetInt32() != 0;
        bool bPendulumPassed = data[35].GetInt32() != 0;
        bool bPatrolLowDone = data[36].GetInt32() != 0;
        bool bPatrolClimbDone = data[37].GetInt32() != 0;
        int PendulumCrossCount = data[38].GetInt32();
        bool bPendulumObserved = data[39].GetInt32() != 0;
        int GateStage = data[40].GetInt32();
        int HReviveStage = data[41].GetInt32();
        bool bCelebrationDone = data[42].GetInt32() != 0;

        // Region jumps can start the heat encounter before the opening story.
        if (LocalShade || (HasAdventure && bBoxDone && bCompanionsFollowing && Lit))
        {
            // C 缩影岩 · 两段换影（旧影 → 过顶 → 新影）与断粮交接。
            if (!bShadeChallengePassed)
            {
                if (CPhase == 0)
                {
                    return Loc.Get("Objectives.539");
                }
                if (CPhase == 1)
                {
                    return bHeadCovered
                        ? Loc.Get("Objectives.540")
                        : Loc.Get("Objectives.541");
                }
                if (CPhase == 2)
                {
                    return Loc.Get("Objectives.542");
                }
                if (CPhase == 3)
                {
                    return Loc.Get("Objectives.543");
                }
            }
            if (CPhase == 4)
            {
                return Loc.Get("Objectives.544");
            }
        }
        // A 开场：先看完五层流沙木箱，再与周文王交谈同行；避免玩家先去 B 后目标跳过木箱。
        if (!bBoxDone)
        {
            if (BoxObjective.Length > 0) return BoxObjective;
            return Loc.Get("Objectives.545");
        }
        if (!bCompanionsFollowing)
        {
            return Loc.Get("Objectives.546");
        }
        // B 枯树火场：完整保留既有拾柴/三次打火/靠火回暖目标。
        if (!Lit)
        {
            if (Wood < RequiredWood)
            {
                return Loc.Format("Objectives.547", Wood);
            }
            if (Striking)
            {
                return Loc.Get("Objectives.548");
            }
            return Loc.Format("Objectives.549", Strike);
        }
        if (!HasAdventure)
        {
            if (!bShadeChallengePassed) return Loc.Get("Objectives.550");
            if (ObserveCount < ObserveTarget) return Loc.Format("Objectives.551", ObserveCount);
            if ((VisitedMask & (1 << 6)) == 0) return Loc.Get("Objectives.552");
            if (!bProphecyComplete) return Loc.Format("Objectives.553", ProphecyStage);
            if (!bFollowerRevived) return Loc.Format("Objectives.554", DeliveredScrolls);
            return Loc.Get("Objectives.555");
        }
        // C→D 断层三路，绳梯仍为独立捷径。
        if (!RiftDone)
        {
            if (RiftRoute==4) return Loc.Get("Objectives.556");
            if (RiftRoute==5) return Loc.Get("Objectives.557");
            if (RiftRoute == 2)
            {
                if (!bLowerIceCleared)
                {
                    return Loc.Get("Objectives.558");
                }
            }
            else if (RiftRoute == 1)
            {
                if (!bUpperStepDone) return Loc.Get("Objectives.559");
                if (!bUpperClimbDone) return Loc.Get("Objectives.560");
            }
            return Loc.Get("Objectives.561");
        }
        // D 石窗营地 → E 避暑湖岸：卸下追随者/木箱/皮卷，浅水避热后再取回。
        if (LakeStage < 3)
        {
            if (LakeStage == 0)
            {
                return Loc.Get("Objectives.562");
            }
            if (LakeStage == 1)
            {
                if (!bFollowerOnShelf) return Loc.Get("Objectives.563");
                if (!bBoxOnShelf) return Loc.Get("Objectives.564");
                return Loc.Format("Objectives.565", (SoakTenths / 10.0), Progress);
            }
            if (LakeStage == 2)
            {
                return Loc.Get("Objectives.566");
            }
        }
        // E 双星台地：两次观测 + 原著飞星对话。
        if (ObserveCount < ObserveTarget)
        {
            return Loc.Format("Objectives.551", ObserveCount);
        }
        if (!bStarDialogDone)
        {
            return Loc.Get("Objectives.567");
        }
        // F 巨摆外环：直接穿两道摆线，或走南侧外围巡道（低洞 + 检修台）。
        if (!bPendulumPassed)
        {
            if (bPatrolLowDone && !bPatrolClimbDone)
            {
                return Loc.Get("Objectives.568");
            }
            if (bPatrolClimbDone && !bPatrolLowDone)
            {
                return Loc.Get("Objectives.569");
            }
            if (PendulumCrossCount >= 1)
            {
                return Loc.Get("Objectives.570");
            }
            if (!bPendulumObserved)
            {
                return Loc.Get("Objectives.571");
            }
            return Loc.Get("Objectives.572");
        }
        // G 王宫洞门：门卫通报 → 俯身入殿 → 六段占卜 → 原路退出。
        if (GateStage < 4)
        {
            if (GateStage == 0)
            {
                return Loc.Get("Objectives.573");
            }
            if (GateStage == 1)
            {
                return Loc.Get("Objectives.574");
            }
            if (GateStage == 2)
            {
                if (InTransit)
                {
                    return Loc.Get("Objectives.575");
                }
                if(!GateIntro && InHall)
                    return Loc.Get("Objectives.576");
                return Loc.Format("Objectives.577", ProphecyStage);
            }
            if (GateStage == 3)
            {
                return Loc.Get("Objectives.578");
            }
        }
        // H 干仓湖岸：搬运（八日观察）、复苏追随者、庆典、回殿复命并与长夜结局。
        if (!bFollowerRevived)
        {
            if (DeliveredScrolls < Required)
            {
                return Loc.Format("Objectives.579", DeliveredScrolls, Required);
            }
            if (HReviveStage == 0)
            {
                return Loc.Get("Objectives.580");
            }
            return Loc.Get("Objectives.581");
        }
        if (!bCelebrationDone)
        {
            return Loc.Get("Objectives.582");
        }
        if (!bEndingSeen)
        {
            return Loc.Get("Objectives.583");
        }
        return Loc.Get("Objectives.584");
    }
}

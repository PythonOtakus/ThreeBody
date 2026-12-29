using System;
using System.Text.Json;

namespace ThreeBody.GameplayRules;

// The first matching interaction wins. Both the HUD and the action use this decision.
// Distances are in cm except for the portal's local coordinates (metres).
internal static class InteractionRules
{
    internal static string Evaluate(JsonElement r)
    {
        bool Flag(string name) => r.GetProperty(name).GetBoolean();
        int Count(string name) => r.GetProperty(name).GetInt32();
        double Distance(string name) => r.GetProperty(name).GetDouble();
        static string Pick(string kind, string text, int index = -1) => $"{kind}|{index}|{text}";
        if (Flag("flying")) return Pick("None", Loc.Get("InteractionRules.490"));
        if (Flag("traversing")) return Pick("None", Loc.Get("ActionRules.249"));
        if (Flag("observing")) return Pick("None", Loc.Get("InteractionRules.491"));

        bool adv = Flag("adv");
        int gate = adv ? Count("GateStage") : 1;
        double king = Distance("king");
        if (adv && Flag("bCelebrationDone") && !Flag("bEndingSeen") && gate >= 4 && king < 1100)
            return Pick("TalkWenwang", Count("FinalAudienceStep") switch {
                0 => Loc.Get("InteractionRules.492"),
                1 => Loc.Get("InteractionRules.493"),
                _ => Loc.Get("InteractionRules.494")
            }, 9110);

        double forward = Distance("forward"), lateral = Math.Abs(Distance("lateral")), height = Distance("height");
        bool inRange = gate == 2 && Flag("hall")
            ? forward is > -58 and < -48 && lateral < 4.8f && height < 260
            : lateral < 2.2f && forward is > .3f and < 2.3f && height < 900;
        if (inRange && gate is >= 0 and <= 3)
        {
            bool low = Flag("low");
            int stage = Count("ProphecyStage");
            return Pick("OpenPortal", gate switch {
                0 => Loc.Get("InteractionRules.495"),
                1 => low ? Loc.Get("InteractionRules.496") : Loc.Get("InteractionRules.497"),
                2 when Flag("transit") => Loc.Get("InteractionRules.498"),
                2 when stage < 6 => Loc.Format("InteractionRules.499", stage+1),
                2 => Loc.Get("InteractionRules.500"),
                _ => low ? Loc.Get("InteractionRules.501") : Loc.Get("InteractionRules.502")
            });
        }
        if (gate == 0 && (king < 780 || forward is > 1.2f and < 12 && lateral < 4 && height < 900))
            return Pick("TalkWenwang", Flag("bPendulumPassed") ? Loc.Get("InteractionRules.503") :
                Loc.Get("InteractionRules.504"), 9108);

        int seen = Count("ObserveCount");
        bool shade = Flag("bShadeChallengePassed");
        if (seen < Count("ObserveTarget") && Distance("stars") < 1750)
            return Pick("ObserveStars", adv && Count("LakeStage") < 3 ? Loc.Get("InteractionRules.505") :
                !shade ? Loc.Get("InteractionRules.506") : seen == 0 ? Loc.Get("InteractionRules.507") : Loc.Get("InteractionRules.508"));

        bool plaza = Distance("plaza") < 720, carrying = Flag("bCarryingScroll");
        if (carrying && plaza) return Pick("DeliverScroll", Loc.Get("InteractionRules.509"));
        if (!carrying && Distance("scroll") < 350) return Pick("PickScroll", Loc.Get("InteractionRules.510"), Count("scrollIndex"));
        bool revived = Flag("bFollowerRevived");
        if (Flag("bProphecyComplete") && (!adv || gate >= 4) && !revived && Distance("follower") < 560)
        {
            if (adv && Count("DeliveredScrolls") < Count("needed"))
                return Pick("ReviveFollower", Loc.Format("InteractionRules.511", Count("needed"), Count("DeliveredScrolls")));
            return Pick("ReviveFollower", adv && Count("HReviveStage") == 0 ?
                Loc.Get("InteractionRules.512") : Loc.Get("InteractionRules.513"));
        }
        if (adv && revived && !Flag("bCelebrationDone") && !carrying && plaza)
            return Pick("TalkWenwang", Loc.Get("InteractionRules.514"), 9109);

        double wen = Distance("wen"), box = Distance("box");
        if (Flag("built") && box < Distance("radius") && box + 28 < wen)
            return Pick("TalkWenwang", "", Count("boxIndex"));
        if (Distance("wood") < 330) return Pick("PickWood", Loc.Get("InteractionRules.515"), Count("woodIndex"));
        if (!Flag("lit") && Distance("fire") < 580)
        {
            int next = Count("hits")+1, wood = Count("fuel");
            string text = Flag("striking") ? Loc.Format("InteractionRules.516", Math.Min(next,3)) :
                wood < Count("required") ? Loc.Format("InteractionRules.517", wood) :
                next >= Count("limit") ? Loc.Get("InteractionRules.518") :
                Loc.Format("InteractionRules.519", Math.Max(1,next));
            return Pick("IgniteCampfire", text, 0);
        }
        if (adv)
        {
            int phase = Count("CPhase");
            if (phase is >= 1 and <= 3 && !shade && Distance("shade") < 3400)
                return Pick("ToggleHeadCover", Flag("bHeadCovered") ? Loc.Get("InteractionRules.520") : Loc.Get("InteractionRules.521"));
            if (phase >= 4 && !Flag("bScrollWithPlayer") && Distance("CHandoffCm") < 1150)
            {
                if (phase == 4)
                {
                    int step = Count("CHandoffStep");
                    return Pick("TalkWenwang", step >= 3 ? Loc.Get("InteractionRules.522") :
                        Loc.Format("InteractionRules.523", Math.Max(1,step+1)), 9101);
                }
                if (shade && !Flag("bScrollStored")) return Pick("TalkWenwang", Loc.Get("InteractionRules.524"), 9101);
            }
            if (Distance("LakeShelfCm") < 520)
            {
                bool shelf = Flag("bFollowerOnShelf");
                if (Count("LakeStage") == 1 && !(shelf && Flag("bBoxOnShelf")))
                    return Pick("TalkWenwang", !shelf ? Loc.Get("InteractionRules.525") : Loc.Get("InteractionRules.526"), 9102);
                if (Count("LakeStage") == 2 && Flag("bBoxOnShelf")) return Pick("TalkWenwang", Loc.Get("InteractionRules.527"), 9102);
            }
            if (!Flag("bLowerKindlingTaken") && Distance("LowerKindlingCm") < 340)
                return Pick("TalkWenwang", Loc.Get("InteractionRules.528"), 9103);
            bool foot = Distance("LadderFootCm") < 380;
            if (foot || Distance("LadderTopCm") < 380)
                return Pick("TalkWenwang", Flag("bLadderUnlocked") ?
                    (foot ? Loc.Get("InteractionRules.529") : Loc.Get("InteractionRules.530")) :
                    (foot ? Loc.Get("InteractionRules.531") : Loc.Get("InteractionRules.532")), 9104);
            if (phase >= 5 && !Flag("rift"))
            {
                if (!Flag("bUpperStepDone") && Distance("UpperAnchor1Cm") < 360) return Pick("TalkWenwang", Loc.Get("InteractionRules.533"), 9105);
                if (!Flag("bUpperClimbDone") && Distance("UpperAnchor2Cm") < 360) return Pick("TalkWenwang", Loc.Get("InteractionRules.534"), 9105);
            }
            if (!Flag("bPendulumObserved") && Distance("FAlcove1Cm") < 460) return Pick("TalkWenwang", Loc.Get("InteractionRules.535"), 9106);
            if (!Flag("bPatrolClimbDone") && Distance("PatrolClimbCm") < 440) return Pick("TalkWenwang", Loc.Get("InteractionRules.536"), 9107);
        }
        if (wen < 650) return Pick("TalkWenwang", Flag("bCompanionsFollowing") ? Loc.Get("InteractionRules.537") : Loc.Get("InteractionRules.538"));
        return Pick("None", "");
    }
}

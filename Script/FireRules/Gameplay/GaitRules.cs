using System;
using System.Text.Json;

namespace ThreeBody.GameplayRules;

internal static class GaitRules
{
    private enum Overlay { None, Idle, Walk, Jump, Land }

    private static string Candidates(string role)
    {
        if (role=="turn")
        {
            string[] paths=new string[8];
            for(int i=0;i<paths.Length;i++)
            {
                string name=$"MT_M_Relaxed_Run_Turn_{(i<4?"L":"R")}_{((i&2)==0?"090":"180")}_{((i&1)==0?"L":"R")}foot";
                paths[i]="/Game/Guard/GaitStudio/Pivots/"+name+"."+name;
            }
            return string.Join('|',paths);
        }
        static string Asset(string name)=>"/Game/Guard/MotionTransfer/Anims/"+name+"."+name;
        // Keep the stationary crouch separate from the forward loop (232.44 cm/s).
        return role switch
        {
            "performance" => Asset("MT_M_Neutral_Crouch_Idle_Break_v05")+"|"+Asset("MT_LookAtPOI_test_relaxed_gesture_agree_v2"),
            "crouch_idle" => Asset("MT_M_Neutral_Crouch_Idle_Break_v01")+"|"+Asset("MT_M_Neutral_Crouch_Idle_Break_v04"),
            "crouch_walk" => Asset("MT_LookAtPOI_test_crouch_loop")+"|"+Asset("MT_M_Neutral_Crouch_Loop_F"),
            "jump_start" => Asset("MT_M_Relaxed_Jump_F_Start_Stand_Lfoot"),
            "land" => Asset("MT_M_Relaxed_Jump_F_Land_Stand_Light_Lfoot"),
            _ => ""
        };
    }

    private static string Tune(JsonElement r)
    {
        static JsonElement Group(JsonElement parent,string name) =>
            parent.ValueKind==JsonValueKind.Object && parent.TryGetProperty(name,out var element) ? element : default;
        static int Enabled(JsonElement group,bool fallback) => Group(group,"enabled").ValueKind switch
        {
            JsonValueKind.False => 0, JsonValueKind.True => 1, _ => fallback ? 1 : 0
        };
        static float Value(JsonElement group,string name,float fallback,float low,float high)
        {
            var field=Group(group,name);
            return field.ValueKind==JsonValueKind.Number && field.TryGetSingle(out float v) && float.IsFinite(v)
                ? Math.Clamp(v,low,high) : Math.Clamp(fallback,low,high);
        }
        JsonElement root = default;
        if (r.TryGetProperty("source", out var raw) && raw.ValueKind == JsonValueKind.String)
        {
            try
            {
                using var doc = JsonDocument.Parse(raw.GetString() ?? "");
                root = doc.RootElement.Clone();
            }
            catch (Exception)
            {
                root = default;
            }
        }
        else root = Group(r, "settings");
        var crouch=Group(root,"crouch");
        var jump=Group(root,"jump_overlay");
        var land=Group(root,"land_overlay");
        float enter=Value(crouch,"walk_enter_speed_cm_s",85,10,300);
        float min=Value(crouch,"walk_play_rate_min",.65f,.3f,1);
        float[] fields={
            Enabled(root,true),enter,Value(crouch,"walk_exit_speed_cm_s",55,0,enter-1),
            Value(crouch,"switch_debounce_sec",.12f,0,.5f),Value(crouch,"walk_natural_speed_cm_s",232.44f,40,600),
            min,Value(crouch,"walk_play_rate_max",1.35f,min,1.6f),
            Value(crouch,"blend_in_sec",.24f,.02f,.6f),Value(crouch,"blend_out_sec",.28f,.02f,.6f),
            Enabled(jump,false),Value(jump,"hold_sec",.45f,.1f,1.5f),Value(jump,"blend_out_sec",.14f,.02f,.5f),
            Enabled(land,false),Value(land,"hold_sec",.75f,.2f,2f),Value(land,"blend_out_sec",.25f,.02f,.6f)
        };
        return string.Join('|',Array.ConvertAll(fields,f=>f.ToString("R",System.Globalization.CultureInfo.InvariantCulture)));
    }

    private static string Plan(JsonElement r, Overlay active, int mask, float rate,float dt,float time,float pending)
    {
        bool Has(int bit)=>(mask&bit)!=0;
        float Number(string name)=>r.GetProperty(name).GetSingle();
        bool Available(string name)=>r.GetProperty(name).GetBoolean();
        Overlay play=Overlay.None;
        float stop=-1, elapsed=active==Overlay.None ? 0 : time+dt;
        if (Has(1) && Available("canLand")) play=Overlay.Land;
        else if (Has(2) && Available("canJump")) play=Overlay.Jump;
        else
        {
            if ((active==Overlay.Jump && Has(4)) || (active==Overlay.Land && Has(8)))
            {
                stop=Number(active==Overlay.Jump ? "jumpOut" : "landOut");
                active=Overlay.None;
                elapsed=pending=0;
            }
            if (Has(16) && active is not (Overlay.Jump or Overlay.Land))
            {
                Overlay desired=Has(32) ? Overlay.Walk : Overlay.Idle;
                if (active==Overlay.None)
                {
                    play=desired==Overlay.Walk || Available("canIdle") ? desired :
                        Available("canWalk") ? Overlay.Walk : Overlay.None;
                    pending=0;
                }
                else if (active!=desired)
                {
                    pending+=dt;
                    if (Has(64))
                    {
                        if (desired==Overlay.Walk || Available("canIdle")) play=desired;
                        pending=0;
                    }
                }
                else pending=0;
            }
            else if (active is Overlay.Idle or Overlay.Walk)
            {
                stop=Number("crouchOut");
                active=Overlay.None;
                elapsed=pending=0;
            }
        }
        float playRate=play==Overlay.Walk ? rate : 1;
        int loop=play is Overlay.Idle or Overlay.Walk ? 1 : 0;
        float adjust=active==Overlay.Walk && play==Overlay.None && MathF.Abs(rate-Number("lastRate"))>.02f ? rate : 0;
        string plan=FormattableString.Invariant($"{(int)play}|{playRate:R}|{loop}|{stop:R}|{elapsed:R}|{pending:R}|{adjust:R}");
        if (!r.TryGetProperty("turnYaw",out var yaw)) return plan;
        // Source frames spanning the heading change, in Candidates("turn") order.
        ReadOnlySpan<int> entry=[31,26,31,29,30,30,29,30];
        ReadOnlySpan<int> exit=[44,39,54,46,40,40,46,50];
        bool grounded=!Available("air") && !Available("previous") && !Available("crouch")
            && Available("onFloor") && active==Overlay.None && play==Overlay.None;
        int current=r.GetProperty("turnClip").GetInt32();
        if ((uint)current<8)
        {
            bool release=!grounded || !Available("movingInput") || Number("turnTime")*30>=exit[current];
            return plan+(release ? "|-1|0|0" : "|0|0|0");
        }
        float angle=yaw.GetSingle();
        if (!grounded || current!=-1 || !Available("movingInput") || Number("speed")<60 || MathF.Abs(angle)<55)
            return plan+"|0|0|0";
        bool reverse=MathF.Abs(angle)>120;
        int clip=(angle>0?4:0)+(reverse?2:0)+(Available("leftDown")?0:1);
        // Input has already turned the capsule one tick. Match the middle of
        // the recorded arc to the remaining time until the capsule faces across it.
        float tempo=reverse?1.45f:1.25f;
        float lead=Math.Clamp((MathF.Abs(angle)-(reverse?90:45))/620f,0,.15f);
        float start=(entry[clip]+exit[clip])/60f-lead*tempo;
        return plan+FormattableString.Invariant($"|{clip+1}|{start:R}|{tempo:R}");
    }

    internal static string Evaluate(JsonElement r)
    {
        if (r.TryGetProperty("mode",out var mode))
        {
            if (mode.GetString()=="performance")
            {
                int playing=r.GetProperty("playing").GetInt32();
                bool free=r.GetProperty("ground").GetBoolean() && !r.GetProperty("low").GetBoolean()
                    && r.GetProperty("pace").GetSingle()<65;
                if (playing>=0)
                {
                    float stop=playing==0 ? 4.48f : 1.68f;
                    return !free || r.GetProperty("position").GetSingle()>=stop
                        ? (free ? "-1|0|0.32|0" : "-1|0|0.14|0") : "0|0|0|0";
                }
                if (!free || playing!=-1) return "0|0|0|0";
                // Source times are seconds in the retargeted Manny clips.
                return r.GetProperty("event").GetString() switch
                {
                    "pick_wood" or "carry_scroll" => "1|3.04|0.35|1.24",
                    "talk" or "deliver_scroll" => "2|0.30|0.24|1.08",
                    _ => "0|0|0|0"
                };
            }
            if (mode.GetString()=="tune") return Tune(r);
            if (mode.GetString()=="assets") return Candidates(r.GetProperty("role").GetString()??"");
        }
        bool runtime=r.TryGetProperty("active",out var active);
        bool air = r.GetProperty("air").GetBoolean();
        bool previous = r.GetProperty("previous").GetBoolean();
        bool crouch = r.GetProperty("crouch").GetBoolean();
        bool landEnabled = r.GetProperty("landEnabled").GetBoolean();
        bool jumpEnabled = r.GetProperty("jumpEnabled").GetBoolean();
        bool landing = r.GetProperty("landing").GetBoolean();
        bool walking = r.GetProperty("walking").GetBoolean();
        bool canWalk = r.GetProperty("canWalk").GetBoolean();

        float speed = r.GetProperty("speed").GetSingle();
        float enter = r.GetProperty("enter").GetSingle();
        float exit = r.GetProperty("exit").GetSingle();
        float natural = r.GetProperty("natural").GetSingle();
        float minRate = r.GetProperty("minRate").GetSingle();
        float maxRate = r.GetProperty("maxRate").GetSingle();
        float time = r.GetProperty("time").GetSingle();
        float dt = r.GetProperty("dt").GetSingle();
        float jumpHold = r.GetProperty("jumpHold").GetSingle();
        float landHold = r.GetProperty("landHold").GetSingle();
        float vz = r.GetProperty("vz").GetSingle();
        float pending = r.GetProperty("pending").GetSingle();
        float debounce = r.GetProperty("debounce").GetSingle();

        if (runtime) dt=Math.Clamp(dt,0,.05f);
        int mask = 0;

        if (!air && previous && landEnabled && !crouch)
        {
            mask |= 1;
        }

        if (air && !previous && jumpEnabled && !crouch && !landing)
        {
            mask |= 2;
        }

        if (!air || time + dt >= jumpHold || vz < -95f)
        {
            mask |= 4;
        }

        if (air || time + dt >= landHold)
        {
            mask |= 8;
        }

        if (!air && crouch)
        {
            mask |= 16;
        }

        if (canWalk && (walking ? speed > exit : speed >= enter))
        {
            mask |= 32;
        }

        if (pending + dt >= debounce)
        {
            mask |= 64;
        }

        float rate = speed / MathF.Max(40f, natural);
        rate = MathF.Min(MathF.Max(rate, minRate), maxRate);

        if (runtime) return Plan(r,(Overlay)active.GetInt32(),mask,rate,dt,time,pending);
        return mask.ToString(System.Globalization.CultureInfo.InvariantCulture)
            + "|"
            + rate.ToString("R", System.Globalization.CultureInfo.InvariantCulture);
    }
}

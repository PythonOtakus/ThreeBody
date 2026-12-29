# -*- coding: utf-8 -*-
"""Offline mock-unreal test for Tools/ue_idle_rescue_apply.py (no UE touched).

Builds a tiny fake `unreal` module + sandbox copy under Stage/Animation/IdleRescue/_mock_sandbox and
executes the real apply script in probe -> apply -> idempotent apply -> rollback ->
concurrent-modification guard modes, asserting readbacks and ledger behavior.
Writes Reports/mock_apply_selftest.json and removes the sandbox afterwards.
"""
from __future__ import annotations

import json
import shutil
import sys
import types
from pathlib import Path

TOOLS = Path(__file__).resolve().parent
STAGE = TOOLS.parent
REPORTS = STAGE / "Reports"
SCRIPT = TOOLS / "ue_idle_rescue_apply.py"
SANDBOX = STAGE / "_mock_sandbox"

NATIVE_IDLE = "/Game/Guard/Demo/ThirdPerson/Characters/Mannequins/Anims/Unarmed/MM_Idle"
MT_IDLE = "/Game/Guard/MotionTransfer/Anims/MT_LookAtPOI_test_relaxed_idle_loop"
ABP_PKG = "/Game/Guard/GaitStudio/ABP_GuardGaitSource"
BS_PKG = "/Game/Guard/GaitStudio/BS_GuardGaitStand"
JUMP = "/Game/Guard/Demo/ThirdPerson/Characters/Mannequins/Anims/Unarmed/Jump/MM_Jump"
LAND = "/Game/Guard/Demo/ThirdPerson/Characters/Mannequins/Anims/Unarmed/Jump/MM_Land"
FALL = "/Game/Guard/MotionTransfer/Anims/MT_M_Relaxed_Jump_Loop_Fall"


def obj(pkg):
    return pkg + "." + pkg.rsplit("/", 1)[-1]


class FakeVec:
    def __init__(self, x=0.0, y=0.0, z=0.0):
        self.x, self.y, self.z = float(x), float(y), float(z)


class FakeObj:
    def __init__(self, pkg, cls="AnimSequence"):
        self.pkg = pkg
        self.path = obj(pkg)
        self.cls = cls

    def get_path_name(self):
        return self.path

    def get_name(self):
        return self.pkg.rsplit("/", 1)[-1]

    def get_class(self):
        return types.SimpleNamespace(get_name=lambda: self.cls)


class FakeSkeleton(FakeObj):
    pass


class FakeNativeIdle(FakeObj):
    def __init__(self):
        super().__init__(NATIVE_IDLE, "AnimSequence")
        self.sk = FakeSkeleton("/Game/Guard/Demo/ThirdPerson/Characters/Mannequins/Meshes/SK_Mannequin.SK_Mannequin", "Skeleton")

    def get_skeleton(self):
        return self.sk

    def get_play_length(self):
        return 7.5667


class FakeSample:
    def __init__(self, anim, x, y, rate=1.0, mirror=False, single=False, fidx=0):
        self.animation = anim
        self.sample_value = FakeVec(x, y, 0.0)
        self.rate_scale = rate
        self.mirror = mirror
        self.use_single_frame_for_blending = single
        self.frame_index_to_sample = fidx

    def get_editor_property(self, n):
        return getattr(self, n)


class FakeAxis:
    def __init__(self, name, mn, mx, grid, snap, wrap):
        self.display_name = name
        self.min, self.max = mn, mx
        self.grid_num = grid
        self.snap_to_grid = snap
        self.wrap_input = wrap

    def get_editor_property(self, n):
        return getattr(self, n)


class FakeBS(FakeObj):
    def __init__(self, samples):
        super().__init__(BS_PKG, "BlendSpace")
        self.samples = samples
        self.marker_index = 9
        self.allow_marker_based_sync = True
        self.loop = True
        self.axes = [FakeAxis("Direction", -180.0, 180.0, 8, True, False),
                     FakeAxis("Speed", 0.0, 900.0, 9, False, False)]
        self.controller = FakeController(self)

    def get_path_name(self):
        return self.path

    def get_num_samples(self):
        return len(self.samples)

    def get_sample(self, i):
        return self.samples[i]

    def get_sample_index_with_markers(self):
        return self.marker_index

    def is_runtime_data_valid_for_sample_count(self):
        return True

    def get_axis_parameter(self, i):
        return self.axes[i]

    def get_controller(self):
        return self.controller

    def get_editor_property(self, n):
        return getattr(self, n)


class FakeController:
    def __init__(self, bs):
        self.bs = bs

    def replace_sample_animation(self, sample_index, animation, b_setup_undo_redo=False, b_print_python_command=False):
        self.bs.samples[int(sample_index)].animation = animation
        return True


class FakeStruct:
    def __init__(self, **kw):
        self.__dict__.update(kw)

    def get_editor_property(self, n):
        return self.__dict__[n]

    def set_editor_property(self, n, v):
        self.__dict__[n] = v


class FakeNode(FakeObj):
    def __init__(self, node_struct, name):
        super().__init__("/Game/Tmp/" + name, "Node")
        self.node = node_struct
        self.name_short = name

    def get_name(self):
        return self.name_short

    def get_editor_property(self, n):
        return self.node if n == "node" else getattr(self, n)

    def set_editor_property(self, n, v):
        if n == "node":
            self.node = v
        else:
            setattr(self, n, v)


class FakeABP(FakeObj):
    def __init__(self, seq_nodes, cr_node, bs_node):
        super().__init__(ABP_PKG, "AnimBlueprint")
        self.seq_nodes = seq_nodes
        self.cr_node = cr_node
        self.bs_node = bs_node
        self.compile_count = 0


class FakeAnimLib:
    def __init__(self, env):
        self.env = env

    def get_nodes_of_class(self, abp, cls):
        env = self.env
        if cls is env.classes["AnimGraphNode_SequencePlayer"]:
            return list(abp.seq_nodes)
        if cls is env.classes["AnimGraphNode_ControlRig"]:
            return [abp.cr_node]
        if cls is env.classes["AnimGraphNode_BlendSpacePlayer"]:
            return [abp.bs_node]
        return []


class FakeBPLib:
    def __init__(self, env):
        self.env = env

    def compile_blueprint(self, abp):
        abp.compile_count += 1
        return True


class FakeEnv:
    def __init__(self):
        self.repo = SANDBOX
        self.assets = {}
        self.classes = {}
        self.loaded_assets = {}
        self.compile_history = []

    def add(self, a):
        self.assets[a.pkg] = a
        self.loaded_assets[a.path] = a
        return a

    def lib_root(self, pkg):
        leaf = pkg.rsplit("/", 1)[-1]
        return pkg.split(".", 1)[0] if "." in leaf else pkg


def build_fake_unreal(env: FakeEnv):
    u = types.ModuleType("unreal")

    class EditorAssetLibrary:
        @staticmethod
        def does_asset_exist(p):
            return env.lib_root(p) in env.assets

        @staticmethod
        def load_asset(p):
            return env.assets.get(env.lib_root(p))

        @staticmethod
        def save_loaded_asset(asset, only_if_is_dirty=False):
            # serialize a deterministic summary to the sandbox file so sha256 changes on save
            rec = {"pkg": asset.pkg, "kind": asset.cls, "compile_count": getattr(asset, "compile_count", 0)}
            if hasattr(asset, "samples"):
                rec["samples"] = [
                    {"anim": s.animation.get_path_name() if s.animation else None,
                     "x": s.sample_value.x, "y": s.sample_value.y, "rate": s.rate_scale}
                    for s in asset.samples]
            if hasattr(asset, "seq_nodes"):
                rec["seqs"] = [n.node.get_editor_property("sequence").get_path_name() for n in asset.seq_nodes]
                rec["alpha"] = asset.cr_node.node.get_editor_property("alpha")
                rec["compile_count"] = asset.compile_count
                env.compile_history.append(rec["seqs"])
            p = env.repo / "Content" / (env.lib_root(asset.pkg)[len("/Game/"):] + ".uasset")
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(json.dumps(rec, sort_keys=True), encoding="utf-8")
            return True

        @staticmethod
        def save_asset(pkg, only_if_is_dirty=False):
            return True

    def load_asset(p):
        return env.assets.get(env.lib_root(p))

    def get_editor_subsystem(cls):
        return types.SimpleNamespace(get_game_world=lambda: None)

    class AssetRegistry:
        def scan_paths_synchronous(self, *args):
            return True

    class AssetRegistryHelpers:
        @staticmethod
        def get_asset_registry():
            return AssetRegistry()

    u.EditorAssetLibrary = EditorAssetLibrary
    u.load_asset = load_asset
    u.get_editor_subsystem = get_editor_subsystem
    u.UnrealEditorSubsystem = object
    u.AssetRegistryHelpers = AssetRegistryHelpers
    u.AnimationLibrary = FakeAnimLib(env)
    u.AnimationBlueprintLibrary = u.AnimationLibrary
    u.BlueprintEditorLibrary = FakeBPLib(env)
    u.BlendSpaceScriptingLibrary = types.SimpleNamespace(get_controller=lambda bs: bs.get_controller())
    u.AnimGraphNode_SequencePlayer = type("AnimGraphNode_SequencePlayer", (), {})
    u.AnimGraphNode_ControlRig = type("AnimGraphNode_ControlRig", (), {})
    u.AnimGraphNode_BlendSpacePlayer = type("AnimGraphNode_BlendSpacePlayer", (), {})
    env.classes = {
        "AnimGraphNode_SequencePlayer": u.AnimGraphNode_SequencePlayer,
        "AnimGraphNode_ControlRig": u.AnimGraphNode_ControlRig,
        "AnimGraphNode_BlendSpacePlayer": u.AnimGraphNode_BlendSpacePlayer,
    }
    return u


def build_sandbox_env():
    if SANDBOX.exists():
        shutil.rmtree(SANDBOX)
    (SANDBOX / "Content/Guard/GaitStudio").mkdir(parents=True, exist_ok=True)
    env = FakeEnv()
    native = env.add(FakeNativeIdle())
    mt_idle = env.add(FakeObj(MT_IDLE))
    jump = env.add(FakeObj(JUMP))
    land = env.add(FakeObj(LAND))
    fall = env.add(FakeObj(FALL))
    spwalk = env.add(FakeObj("/Game/Guard/GaitStudio/Anims/LookAtPOI_test_walk_loop_SP"))
    spr = env.add(FakeObj("/Game/Guard/GaitStudio/Anims/LookAtPOI_test_sprint_loop_SP"))
    bl = env.add(FakeObj("/Game/Guard/GaitStudio/Anims/M_Relaxed_Run_Loop_BL_SP"))
    fl = env.add(FakeObj("/Game/Guard/GaitStudio/Anims/M_Relaxed_Run_Loop_FL_SP"))
    fr = env.add(FakeObj("/Game/Guard/GaitStudio/Anims/M_Relaxed_Run_Loop_FR_SP"))
    br = env.add(FakeObj("/Game/Guard/GaitStudio/Anims/M_Relaxed_Run_Loop_BR_SP"))
    samples = []
    for d in [-180, -135, -90, -45, 0, 45, 90, 135, 180]:
        samples.append(FakeSample(mt_idle, float(d), 0.0, 1.0))
    for d in [-135, -45, 0, 45, 135]:
        samples.append(FakeSample(spwalk, float(d), 230.0, 1.3494))
    for d, a, r in [(-135, bl, 1.1229), (-45, fl, 1.1229), (0, spr, 0.75), (45, fr, 1.1229), (135, br, 1.1229)]:
        samples.append(FakeSample(a, float(d), 435.0, r))
    for d in [-45, 0, 45]:
        samples.append(FakeSample(spr, float(d), 810.0, 1.1201))
    bs = env.add(FakeBS(samples))
    seq_nodes = [
        FakeNode(FakeStruct(sequence=mt_idle), "Seq_Idle"),
        FakeNode(FakeStruct(sequence=jump), "Seq_Jump"),
        FakeNode(FakeStruct(sequence=fall), "Seq_Fall"),
        FakeNode(FakeStruct(sequence=land), "Seq_Land"),
    ]
    cr_node = FakeNode(FakeStruct(alpha=0.0), "CR_FootIK")
    bs_node = FakeNode(FakeStruct(blend_space=bs), "BS_Player")
    abp = env.add(FakeABP(seq_nodes, cr_node, bs_node))
    (SANDBOX / "Content/Guard/GaitStudio/ABP_GuardGaitSource.uasset").write_text("ABP_V0", encoding="utf-8")
    (SANDBOX / "Content/Guard/GaitStudio/BS_GuardGaitStand.uasset").write_text("BS_V0", encoding="utf-8")
    return env


def run_script(env, mode, run_id, extra=None):
    ns = {"__name__": "__main__", "IDLE_RESCUE_MODE": mode, "IDLE_RESCUE_RUN_ID": run_id,
          "IDLE_RESCUE_REPO": env.repo.as_posix()}
    if extra:
        ns.update(extra)
    src = SCRIPT.read_text(encoding="utf-8")
    exec(compile(src, str(SCRIPT), "exec"), ns)
    return ns["RESULT"]


def main() -> int:
    checks = []

    def add(name, ok, detail=None):
        checks.append({"name": name, "pass": bool(ok), "detail": detail})

    import importlib
    env = build_sandbox_env()
    fake_u = build_fake_unreal(env)
    sys.modules["unreal"] = fake_u
    try:
        # probe
        r1 = run_script(env, "probe", "mock_probe")
        add("probe_ok", r1.get("ok") is True, r1.get("errors"))
        wc = r1.get("would_change") or {}
        add("probe_detects_9_idle_samples", wc.get("bs_idle_samples_not_native") == list(range(9)), wc)
        add("probe_detects_abp_idle_override",
            len(wc.get("abp_idle_player_not_native") or []) == 1 and "MT_LookAtPOI_test_relaxed_idle_loop" in wc["abp_idle_player_not_native"][0], wc)

        # apply
        r2 = run_script(env, "apply", "mock_apply")
        add("apply_ok", r2.get("ok") is True, r2.get("errors"))
        after = r2.get("after") or {}
        bs_a = after.get("bs") or {}
        abp_a = after.get("abp") or {}
        add("apply_bs_22_samples_9_idle_native", bs_a.get("num_samples") == 22 and len(bs_a.get("idle_indices", [])) == 9 and
            all(s["animation_pkg"].endswith("/Unarmed/MM_Idle") for s in bs_a.get("samples", []) if s["index"] < 9))
        add("apply_non_idle_untouched", all(
            s["animation_pkg"] == b["animation_pkg"] for s, b in
            zip(bs_a.get("samples", [])[9:], (r2.get("before") or {}).get("bs", {}).get("samples", [])[9:])))
        add("apply_abp_idle_native", (abp_a.get("idle_nodes") or [{}])[0].get("sequence_pkg", "").endswith("/Unarmed/MM_Idle"), abp_a.get("idle_nodes"))
        roles = {n["role"]: n["sequence_pkg"].rsplit("/", 1)[-1] for n in abp_a.get("sequence_players", [])}
        add("apply_abp_jump_land_fall_kept", roles.get("jump") == "MM_Jump" and roles.get("land") == "MM_Land" and roles.get("fall") == "MT_M_Relaxed_Jump_Loop_Fall", roles)
        add("apply_controlrig_alpha_kept_0", (abp_a.get("controlrig_nodes") or [{}])[0].get("alpha") == 0.0, abp_a.get("controlrig_nodes"))
        add("apply_marker_index_kept_9", bs_a.get("sample_index_with_markers") == 9)
        files_a = after.get("files") or {}
        files_b = (r2.get("before") or {}).get("files") or {}
        add("apply_file_hashes_changed", files_a["bs"]["sha256"] != files_b["bs"]["sha256"] and files_a["abp"]["sha256"] != files_b["abp"]["sha256"])
        ledger_path = STAGE / "Runs" / "mock_apply" / "ledger.json"
        sb_ledger = SANDBOX / "Stage" / "Animation" / "IdleRescue" / "Runs" / "mock_apply" / "ledger.json"
        add("apply_ledger_written", sb_ledger.exists() and json.loads(sb_ledger.read_text(encoding="utf-8")).get("status") == "applied")

        # probe after apply
        r3 = run_script(env, "probe", "mock_probe2")
        add("post_probe_no_changes_needed", r3.get("ok") is True and all(len(v) == 0 for v in (r3.get("would_change") or {}).values()), r3.get("would_change"))

        # idempotent apply
        sha_before = files_a["abp"]["sha256"]
        r4 = run_script(env, "apply", "mock_apply_noop")
        add("idempotent_apply_already_applied", r4.get("ok") is True and r4.get("already_applied") is True and not r4.get("changed", {}).get("bs") and not r4.get("changed", {}).get("abp"))

        # rollback
        r5 = run_script(env, "rollback", "mock_apply", {"IDLE_RESCUE_ROLLBACK_RUN_ID": "mock_apply"})
        add("rollback_ok", r5.get("ok") is True, r5.get("errors"))
        after_rb = r5.get("after") or {}
        bs_rb = after_rb.get("bs") or {}
        abp_rb = after_rb.get("abp") or {}
        add("rollback_bs_idle_restored_mt", all(s["animation_pkg"].endswith("MT_LookAtPOI_test_relaxed_idle_loop") for s in bs_rb.get("samples", []) if s["index"] < 9))
        add("rollback_abp_idle_restored_mt", (abp_rb.get("idle_nodes") or [{}])[0].get("sequence_pkg", "").endswith("MT_LookAtPOI_test_relaxed_idle_loop"))

        # concurrent modification guard
        r6 = run_script(env, "apply", "mock_apply2")
        add("reapply_ok", r6.get("ok") is True, r6.get("errors"))
        bs_file = SANDBOX / "Content/Guard/GaitStudio/BS_GuardGaitStand.uasset"
        bs_file.write_text("TAMPERED_BY_OTHER_SESSION", encoding="utf-8")
        r7 = run_script(env, "rollback", "mock_apply2", {"IDLE_RESCUE_ROLLBACK_RUN_ID": "mock_apply2"})
        add("rollback_refuses_on_concurrent_modification", r7.get("ok") is False and any("concurrent modification" in e for e in (r7.get("errors") or [])), r7.get("errors"))
        r8 = run_script(env, "rollback", "mock_apply2", {"IDLE_RESCUE_ROLLBACK_RUN_ID": "mock_apply2", "IDLE_RESCUE_FORCE_ROLLBACK": "1"})
        add("rollback_force_overrides_guard", r8.get("ok") is True, r8.get("errors"))
    except Exception as e:
        import traceback
        add("mock_test_exception", False, traceback.format_exc())
    finally:
        sys.modules.pop("unreal", None)
        # copy mock reports away before removing sandbox
        mock_reports = []
        sb_reports = SANDBOX / "Stage/Animation/IdleRescue/Reports"
        if sb_reports.exists():
            for p in sorted(sb_reports.glob("*.json")):
                mock_reports.append(p.name)
        if SANDBOX.exists():
            shutil.rmtree(SANDBOX, ignore_errors=True)

    result = {"schema": 1, "tool": "Stage/Animation/IdleRescue/Tools/test_apply_with_mock.py",
              "offline_only": True, "uses_fake_unreal_module": True, "real_assets_touched": False,
              "ok": all(c["pass"] for c in checks), "passed": sum(1 for c in checks if c["pass"]), "total": len(checks),
              "checks": checks}
    REPORTS.mkdir(parents=True, exist_ok=True)
    (REPORTS / "mock_apply_selftest.json").write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    # clean mock ledger created in real Stage/Animation/IdleRescue/Runs (test artifacts only)
    for d in ("mock_apply", "mock_apply2", "mock_apply_noop"):
        p = STAGE / "Runs" / d
        if p.exists():
            shutil.rmtree(p, ignore_errors=True)
    print("mock apply selftest ok=%s %d/%d" % (result["ok"], result["passed"], result["total"]))
    for c in checks:
        if not c["pass"]:
            print("FAIL:", c["name"], str(c["detail"])[:400])
    return 0 if result["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())

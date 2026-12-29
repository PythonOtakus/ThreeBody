# -*- coding: utf-8 -*-
"""FabScene 共享纯逻辑（不依赖 unreal）。

供离线扫描/验证脚本与 UE 编辑器内 Python 工具共同使用：
- 读取 manifest、真实地图数据（chaoge-world.json + chaoge-terrain.bin）
- 复算 A–B 岩组锚点与确定性摆放（相同输入永远得到相同结果）
- 资产候选筛选、4GB 显存/预算约束校验、状态文件路径安全校验

本模块只做本地只读计算，不联网、不读写凭据、不改 Source/Config/Content。
"""
from __future__ import annotations

import hashlib
import json
import math
import pathlib
import struct

SCHEMA = 1
TOOLS_REL = pathlib.Path("Tools") / "FabScene"
MANIFEST_NAME = "fab_scene_manifest.json"
INVENTORY_NAME = "fab_scene_inventory.json"
STATE_DIR_REL = pathlib.Path("Saved") / "FabScene"
STATE_FILE_NAME = "fab_scene_state.json"

TERRAIN_COLS = 513
TERRAIN_ROWS = 257


# ---------------------------------------------------------------------------
# 路径 / 文件辅助
# ---------------------------------------------------------------------------
def find_project_root(start=None) -> pathlib.Path:
    """从脚本位置或给定路径向上查找 UE 工程根（含 ThreeBody.uproject 与 Content）。"""
    base = pathlib.Path(start) if start is not None else pathlib.Path(__file__)
    base = base.resolve()
    if base.is_file():
        base = base.parent
    for cand in [base] + list(base.parents):
        if (cand / "ThreeBody.uproject").is_file() and (cand / "Content").is_dir():
            return cand
    raise RuntimeError("无法定位 ThreeBody 工程根（需要 ThreeBody.uproject 与 Content/）")


def load_json(path) -> dict:
    with open(path, "r", encoding="utf-8") as fh:
        return json.load(fh)


def write_json(path, payload) -> None:
    p = pathlib.Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def sha256_file(path, chunk_size: int = 1 << 20) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        while True:
            chunk = fh.read(chunk_size)
            if not chunk:
                break
            h.update(chunk)
    return h.hexdigest()


def manifest_path(root) -> pathlib.Path:
    return pathlib.Path(root) / TOOLS_REL / MANIFEST_NAME


def inventory_path(root) -> pathlib.Path:
    return pathlib.Path(root) / TOOLS_REL / INVENTORY_NAME


def state_file_path(root) -> pathlib.Path:
    return pathlib.Path(root) / STATE_DIR_REL / STATE_FILE_NAME


def ensure_safe_state_path(root, path) -> pathlib.Path:
    """状态文件必须严格位于 <root>/Saved/FabScene/fab_scene_state.json。"""
    root_p = pathlib.Path(root).resolve()
    expected = (root_p / STATE_DIR_REL / STATE_FILE_NAME).resolve()
    got = pathlib.Path(path).resolve()
    if got != expected:
        raise ValueError("拒绝写入非 FabScene 状态路径: %s" % got)
    try:
        got.relative_to(root_p / STATE_DIR_REL)
    except ValueError as exc:
        raise ValueError("状态路径越界: %s" % got) from exc
    return got


def load_manifest(root) -> dict:
    return load_json(manifest_path(root))


# ---------------------------------------------------------------------------
# 真实地图数据
# ---------------------------------------------------------------------------
class TerrainData:
    """只读加载根目录 Content/Data 下的真实世界数据与高程网格。"""

    def __init__(self, root):
        self.root = pathlib.Path(root)
        data_dir = self.root / "Content" / "Data"
        self.world_json_path = data_dir / "chaoge-world.json"
        self.terrain_bin_path = data_dir / "chaoge-terrain.bin"
        self.world = load_json(self.world_json_path)
        raw = self.terrain_bin_path.read_bytes()
        expected = TERRAIN_COLS * TERRAIN_ROWS
        if len(raw) != expected * 4:
            raise ValueError(
                "chaoge-terrain.bin 长度异常: %d 字节，期望 %d" % (len(raw), expected * 4)
            )
        self.heights = struct.unpack("<%df" % expected, raw)

    # -- 与 Source/ThreeBody/ThreeBodyMath.h::TerrainHeightM 一致 --
    def height_m(self, x: float, z: float) -> float:
        nx = TERRAIN_COLS - 1
        nz = TERRAIN_ROWS - 1
        step_x = 1536.0 / float(nx)
        step_z = 768.0 / float(nz)
        u = min(max((x + 768.0) / step_x, 0.0), float(nx) - 1e-4)
        v = min(max((z + 384.0) / step_z, 0.0), float(nz) - 1e-4)
        ix = min(max(int(math.floor(u)), 0), nx - 1)
        iz = min(max(int(math.floor(v)), 0), nz - 1)
        fx = u - ix
        fz = v - iz
        i0 = iz * TERRAIN_COLS + ix
        h00 = self.heights[i0]
        h10 = self.heights[i0 + 1]
        h01 = self.heights[i0 + TERRAIN_COLS]
        h11 = self.heights[i0 + TERRAIN_COLS + 1]
        if fx + fz <= 1.0:
            return h00 + (h10 - h00) * fx + (h01 - h00) * fz
        return h11 + (h01 - h11) * (1.0 - fx) + (h10 - h11) * (1.0 - fz)

    def slope(self, x: float, z: float, e: float = 1.5) -> float:
        gx = (self.height_m(x + e, z) - self.height_m(x - e, z)) / (2.0 * e)
        gz = (self.height_m(x, z + e) - self.height_m(x, z - e)) / (2.0 * e)
        return math.hypot(gx, gz)

    def fire(self, index: int):
        fires = self.world.get("fires", [])
        for f in fires:
            if int(f.get("index", -1)) == int(index):
                return f
        return None

    def _point_distance(self, x: float, z: float, points) -> float:
        if not points:
            return float("inf")
        return min(math.hypot(x - p[0], z - p[1]) for p in points)

    def route_distance(self, x: float, z: float, key: str = "gold") -> float:
        route = self.world.get("routes", {}).get(key, {})
        pts = route.get("points", [])
        best = float("inf")
        for i in range(len(pts) - 1):
            ax, az = float(pts[i]["x"]), float(pts[i]["z"])
            bx, bz = float(pts[i + 1]["x"]), float(pts[i + 1]["z"])
            dx, dz = bx - ax, bz - az
            l2 = dx * dx + dz * dz
            t = 0.0 if l2 <= 0.0 else max(0.0, min(1.0, ((x - ax) * dx + (z - az) * dz) / l2))
            cx, cz = ax + dx * t, az + dz * t
            best = min(best, math.hypot(x - cx, z - cz))
        return best

    def clearance(self, x: float, z: float, extra_fires=None, extra_boulders=None) -> dict:
        """返回给定世界米坐标到真实玩法/场景元素的最小距离。"""
        world = self.world
        spawns = [(float(v[0]), float(v[1])) for v in world.get("spawns", {}).values()]
        trees = [(float(t["x"]), float(t["z"])) for t in world.get("trees", [])]
        pickups = (
            [(float(t["x"]), float(t["z"])) for t in world.get("woodPickups", [])]
            + [(float(t["x"]), float(t["z"])) for t in world.get("scrollPickups", [])]
        )
        fires = [(float(f["x"]), float(f["z"])) for f in world.get("fires", [])]
        if extra_fires:
            fires.extend(extra_fires)
        boulders = [
            (float(b["x"]), float(b["z"]), float(b.get("radius", 0.0)))
            for b in world.get("boulders", [])
        ]
        if extra_boulders:
            boulders.extend(extra_boulders)
        fire0 = self.fire(0)
        burn_pit = (
            math.hypot(x - float(fire0["x"]), z - float(fire0["z"]))
            if fire0 is not None
            else float("inf")
        )
        boulder_surface = float("inf")
        for bx, bz, br in boulders:
            boulder_surface = min(boulder_surface, math.hypot(x - bx, z - bz) - br)
        return {
            "x_m": round(float(x), 4),
            "z_m": round(float(z), 4),
            "ground_m": round(self.height_m(x, z), 4),
            "slope": round(self.slope(x, z), 4),
            "route_gold": round(self.route_distance(x, z, "gold"), 4),
            "burn_pit": round(burn_pit, 4),
            "spawn": round(self._point_distance(x, z, spawns), 4),
            "tree": round(self._point_distance(x, z, trees), 4),
            "pickup": round(self._point_distance(x, z, pickups), 4),
            "fire": round(self._point_distance(x, z, fires), 4),
            "boulder_surface": round(boulder_surface, 4),
        }


# ---------------------------------------------------------------------------
# 确定性伪随机与岩组摆放
# ---------------------------------------------------------------------------
class DetRng:
    """固定 32 位 LCG，跨 Python 版本/平台结果一致。"""

    def __init__(self, seed: int):
        self.state = (int(seed) & 0xFFFFFFFF) or 0x6D2B79F5

    def next_u32(self) -> int:
        self.state = (1664525 * self.state + 1013904223) & 0xFFFFFFFF
        return self.state

    def rand(self) -> float:
        return self.next_u32() / 4294967296.0

    def uniform(self, a: float, b: float) -> float:
        return a + (b - a) * self.rand()

    def choice_index(self, n: int) -> int:
        return self.next_u32() % max(1, int(n))


def _group_seed(placement: dict, group_id: str) -> int:
    seed = int(placement.get("seed", 0))
    digest = hashlib.sha256(("%d:%s" % (seed, group_id)).encode("utf-8")).digest()
    return int.from_bytes(digest[:4], "big")


def compute_rock_pieces(manifest: dict, group: dict, terrain: TerrainData, uniform_scale: bool = False) -> list:
    """按 manifest 的 placement 规则为单个岩组生成确定性摆放（世界米）。

    uniform_scale=False 用于引擎内置 BasicShapes 回退（压扁/拉长成碎石）；
    uniform_scale=True 用于外部岩组网格（保持自然比例）。
    """
    placement = manifest["placement"]
    rng = DetRng(_group_seed(placement, str(group["id"])))
    count = int(group.get("piece_count", placement["pieces_per_group"]))
    spread = float(group.get("spread_m", placement["spread_m"]))
    scale_lo, scale_hi = placement["scale_range"]
    aspect_cfg = placement.get("fallback_aspect_range", [0.85, 1.25, 0.75, 1.10, 0.55, 0.92])
    tones = manifest.get("rock_tones", [])
    tone_count = max(1, len(tones))
    cx, cz = float(group["x_m"]), float(group["z_m"])
    pieces = []
    for i in range(count):
        # 前 6 个固定用黄金角展开；半径在 [0.22, 1.0]*spread 内
        angle = i * 2.399963229728653 + rng.uniform(-0.22, 0.22)
        r = spread * math.sqrt(rng.uniform(0.05, 1.0))
        x = cx + math.cos(angle) * r
        z = cz + math.sin(angle) * r
        if i == 0:
            scale = rng.uniform((scale_lo + scale_hi) * 0.5, scale_hi)
        else:
            scale = rng.uniform(scale_lo, scale_hi)
        yaw = rng.uniform(0.0, 360.0)
        slot = i % 2
        tone_index = rng.choice_index(tone_count)
        if uniform_scale:
            aspect = [1.0, 1.0, 1.0]
        else:
            ax = rng.uniform(aspect_cfg[0], aspect_cfg[1])
            ay = rng.uniform(aspect_cfg[2], aspect_cfg[3])
            az = rng.uniform(aspect_cfg[4], aspect_cfg[5])
            aspect = [round(ax, 4), round(ay, 4), round(az, 4)]
        pieces.append(
            {
                "id": "%s_p%02d" % (group["id"], i),
                "group_id": group["id"],
                "index": i,
                "x_m": round(x, 4),
                "z_m": round(z, 4),
                "ground_m": round(terrain.height_m(x, z), 4),
                "yaw_deg": round(yaw, 3),
                "scale": round(scale, 4),
                "aspect": aspect,
                "mesh_slot": slot,
                "tone_index": tone_index,
            }
        )
    return pieces


# ---------------------------------------------------------------------------
# 资产候选筛选
# ---------------------------------------------------------------------------
def _tokens_any(haystack: str, tokens) -> bool:
    low = haystack.lower()
    return any(str(t).lower() in low for t in tokens)


def select_rock_candidates(candidates: list, manifest: dict) -> list:
    """从候选 StaticMesh 中选最多 max_unique_rock_meshes 个轻量网格。

    candidates 每项: {object_path, asset_class, triangles, bytes}
    自动发现要求能确认 triangles 且不超过 max_triangles_per_rock_mesh；
    按 (三角数, 路径) 稳定排序，避免随机加载大网格。
    """
    budgets = manifest["budgets"]
    max_meshes = int(budgets["max_unique_rock_meshes"])
    max_tris = int(budgets["max_triangles_per_rock_mesh"])
    disc = manifest["target_packages"]["mountain_tops"]["discovery"]
    tokens = disc["path_or_name_tokens_any"]
    preferred = disc.get("prefer_name_tokens_any", [])
    feasible = []
    for cand in candidates or []:
        path = str(cand.get("object_path", ""))
        cls = str(cand.get("asset_class", ""))
        if "StaticMesh" not in cls:
            continue
        if not _tokens_any(path, tokens):
            continue
        tris = cand.get("triangles")
        if tris is None:
            continue
        try:
            tris_i = int(tris)
        except Exception:
            continue
        if tris_i <= 0 or tris_i > max_tris:
            continue
        pref_hit = 0 if _tokens_any(path, preferred) else 1
        feasible.append((pref_hit, tris_i, path.lower(), path, cand))
    feasible.sort(key=lambda row: (row[0], row[1], row[2]))
    chosen = []
    for _, _, _, path, cand in feasible[:max_meshes]:
        chosen.append(
            {
                "object_path": path,
                "asset_class": cand.get("asset_class", "StaticMesh"),
                "triangles": int(cand.get("triangles")),
                "bytes": cand.get("bytes"),
            }
        )
    return chosen


def select_fire_candidates(candidates: list, manifest: dict) -> list:
    """从候选 NiagaraSystem 中选 1 个适合营火的小/中型系统，避开 Big/Floor/爆炸类。"""
    budgets = manifest["budgets"]
    max_systems = int(budgets["max_fire_systems"])
    disc = manifest["target_packages"]["perfect_fire_vfx"]["discovery"]
    tokens = disc["path_or_name_tokens_any"]
    prefer = disc.get("prefer_name_tokens_any", [])
    avoid = disc.get("avoid_name_tokens_any", [])
    scored = []
    for cand in candidates or []:
        path = str(cand.get("object_path", ""))
        cls = str(cand.get("asset_class", ""))
        if "NiagaraSystem" not in cls:
            continue
        low = path.lower()
        if not _tokens_any(low, tokens):
            continue
        if _tokens_any(low, avoid):
            continue
        score = sum(1 for t in prefer if str(t).lower() in low)
        scored.append((-score, len(path), low, path, cand))
    scored.sort(key=lambda row: (row[0], row[1], row[2]))
    chosen = []
    for _, _, _, path, cand in scored[:max_systems]:
        chosen.append(
            {
                "object_path": path,
                "asset_class": cand.get("asset_class", "NiagaraSystem"),
                "bytes": cand.get("bytes"),
            }
        )
    return chosen


# ---------------------------------------------------------------------------
# manifest / 锚点 / 预算校验
# ---------------------------------------------------------------------------
def validate_manifest_structure(manifest: dict) -> list:
    errors = []
    if not isinstance(manifest, dict):
        return ["manifest 不是 JSON 对象"]
    if manifest.get("schema") != SCHEMA:
        errors.append("manifest.schema != %d" % SCHEMA)
    for key in (
        "runtime_map",
        "target_packages",
        "landed_assets",
        "anchors",
        "placement",
        "rock_tones",
        "campfire_overlay",
        "budgets",
        "safety",
    ):
        if key not in manifest:
            errors.append("manifest 缺少字段: %s" % key)
    if errors:
        return errors

    expected_packages = {
        "mountain_tops": (
            "[FREE] Mountain Tops for Unreal Engine 5+",
            "8cdfadfb-5fa6-4b4e-99db-1a02b01295c2",
        ),
        "perfect_fire_vfx": (
            "Perfect Fire VFX",
            "d2136c01-8d35-403f-a637-146e8173bdb3",
        ),
    }
    for pid, (title, uid) in expected_packages.items():
        pkg = manifest["target_packages"].get(pid)
        if not pkg:
            errors.append("target_packages 缺少 %s" % pid)
            continue
        if pkg.get("title") != title:
            errors.append("%s title 与 Stage/Fab 记录不一致" % pid)
        if pkg.get("fab_listing_uid") != uid:
            errors.append("%s fab_listing_uid 与 Stage/Fab 记录不一致" % pid)

    placement = manifest["placement"]
    if int(placement.get("max_total_rock_instances", -1)) != int(placement.get("max_rock_groups", -1)) * int(placement.get("pieces_per_group", -1)):
        errors.append("placement: max_rock_groups * pieces_per_group != max_total_rock_instances")

    safety = manifest["safety"]
    if safety.get("managed_tag") != "FabSceneManaged_v1":
        errors.append("safety.managed_tag 必须为 FabSceneManaged_v1")
    if safety.get("pie_only") is not True or safety.get("transient_only") is not True:
        errors.append("safety 必须有 pie_only=true, transient_only=true")
    for key in ("never_save_assets", "never_save_levels", "no_network", "no_credentials", "no_compile"):
        if safety.get(key) is not True:
            errors.append("safety.%s 必须为 true" % key)
    if safety.get("state_dir") != "Saved/FabScene":
        errors.append("safety.state_dir 必须为 Saved/FabScene")

    rm = manifest["runtime_map"]
    if rm.get("is_runtime_generated") is not True:
        errors.append("runtime_map.is_runtime_generated 必须为 true")
    if rm.get("default_map") != "/Engine/Maps/Entry":
        errors.append("runtime_map.default_map 应为 /Engine/Maps/Entry")
    if rm.get("pie_only_overlay") is not True:
        errors.append("runtime_map.pie_only_overlay 必须为 true")

    tones = manifest.get("rock_tones", [])
    if len(tones) != 3:
        errors.append("rock_tones 需要 3 个已从源码核对的染色档位")
    else:
        for tone in tones:
            tint = tone.get("tint", [])
            if len(tint) != 4:
                errors.append("rock_tones[%s].tint 长度应为 4" % tone.get("hex"))
            elif abs(float(tint[3]) - 1.0) > 1e-6:
                errors.append("rock_tones[%s].tint alpha 应为 1" % tone.get("hex"))
    return errors


def validate_budgets(manifest: dict) -> list:
    errors = []
    b = manifest["budgets"]
    p = manifest["placement"]
    if int(b.get("gpu_vram_gb", 0)) != 4:
        errors.append("budgets.gpu_vram_gb 应为 4（目标 RX5600 4GB）")
    pool = int(b.get("texture_streaming_pool_mb", 0))
    if pool <= 0 or pool > 1024:
        errors.append("budgets.texture_streaming_pool_mb 必须 <= 1024")
    inc = int(b.get("incremental_vram_budget_mb", 0))
    if inc <= 0 or inc >= int(b.get("gpu_vram_gb", 0)) * 1024:
        errors.append("budgets.incremental_vram_budget_mb 应在 (0, 4096) 内")
    if int(b.get("max_new_textures", -1)) != 0:
        errors.append("budgets.max_new_textures 必须为 0（不导入/不新建贴图）")
    if int(b.get("max_rock_instances", -1)) != int(p.get("max_total_rock_instances", -2)):
        errors.append("budgets.max_rock_instances 与 placement 不一致")
    if int(b.get("max_rock_groups", -1)) != int(p.get("max_rock_groups", -2)):
        errors.append("budgets.max_rock_groups 与 placement 不一致")
    groups = manifest.get("anchors", {}).get("rock_groups", [])
    if len(groups) != int(b.get("max_rock_groups", -1)):
        errors.append("anchors.rock_groups 数量与 max_rock_groups 不一致")
    total_pieces = sum(int(g.get("piece_count", 0)) for g in groups)
    if total_pieces > int(b.get("max_rock_instances", -1)):
        errors.append("岩组总件数 %d 超过 max_rock_instances %d" % (total_pieces, int(b.get("max_rock_instances", -1))))
    total_tris = int(b.get("max_rock_instances", 0)) * int(b.get("max_triangles_per_rock_mesh", 0))
    if int(b.get("max_total_rock_triangles_instanced", -1)) != total_tris:
        errors.append("max_total_rock_triangles_instanced 应等于 max_rock_instances * max_triangles_per_rock_mesh")
    if int(b.get("max_triangles_per_rock_mesh", 0)) <= 0:
        errors.append("max_triangles_per_rock_mesh 必须 > 0")
    worst_draw = int(b.get("max_rock_instances", 0)) + int(b.get("max_fire_systems", 0))
    if int(b.get("max_additional_draw_calls", 0)) < worst_draw:
        errors.append("max_additional_draw_calls 必须 >= 岩石实例数 + 火系统数")
    if int(b.get("max_fire_systems", 0)) != 1:
        errors.append("max_fire_systems 应为 1（不整包加载 15 个 Niagara 系统）")
    if b.get("shadows_for_overlay") is not False:
        errors.append("shadows_for_overlay 应为 false（低配保守）")
    if b.get("collision") not in ("none", "disabled", False):
        errors.append("budgets.collision 应为 none/disabled/false")
    return errors


def validate_anchors(manifest: dict, terrain: TerrainData) -> dict:
    """用真实 terrain/world 数据复核锚点与每个岩块位置；返回指标与错误列表。"""
    errors = []
    thresholds = manifest["placement"]["clearance_m"]

    # ---- B 营火锚点 ----
    cf = manifest["anchors"]["campfire"]
    fire0 = terrain.fire(int(cf.get("fire_index", 0)))
    if not fire0:
        errors.append("真实世界数据中不存在 fire index 0")
        fire0 = {}
    else:
        for key in ("x_m", "z_m"):
            wkey = "x" if key == "x_m" else "z"
            if abs(float(cf[key]) - float(fire0[wkey])) > 1e-6:
                errors.append("营火锚点 %s 与 chaoge-world.json fire0 不一致" % key)
        if abs(float(cf["ground_m"]) - float(fire0["ground"])) > 0.002:
            errors.append("营火锚点 ground_m 与真实数据不一致")
        if abs(float(cf["ground_m"]) - terrain.height_m(float(fire0["x"]), float(fire0["z"]))) > 0.002:
            errors.append("营火锚点 ground_m 与 terrain.bin 高程不一致")
        if bool(cf.get("initially_lit")) != bool(fire0.get("initiallyLit")):
            errors.append("营火锚点 initially_lit 与真实数据不一致")
        if bool(fire0.get("initiallyLit")) is not False:
            errors.append("B 营火应保持初始未点燃（不由视觉工具改玩法状态）")
        if str(fire0.get("region")) != "B" or int(fire0.get("styleId", -1)) != 0:
            errors.append("fire0 不是 B 区域营火（styleId=0）")

    # ---- 岩组 ----
    groups = manifest["anchors"]["rock_groups"]
    group_metrics = []
    piece_metrics = []
    seen_ids = set()
    for g in groups:
        gid = str(g.get("id", ""))
        if not gid or gid in seen_ids:
            errors.append("岩组 id 缺失或重复: %r" % gid)
        seen_ids.add(gid)
        x, z = float(g["x_m"]), float(g["z_m"])
        if not (-756.0 <= x <= 756.0 and -378.0 <= z <= 378.0):
            errors.append("岩组 %s 超出地形范围" % gid)
        exact_h = terrain.height_m(x, z)
        if abs(float(g["ground_m"]) - exact_h) > 0.002:
            errors.append("岩组 %s ground_m 与 terrain.bin 不一致（%.4f vs %.4f）" % (gid, float(g["ground_m"]), exact_h))
        center = terrain.clearance(x, z)
        group_metrics.append({"id": gid, "center": center, "yaw_deg": g.get("yaw_deg")})

        # 单组校验所有确定性岩块位置（不含岩块自身体积，留出保守中心点余量）
        for uniform in (False, True):
            pieces = compute_rock_pieces(manifest, g, terrain, uniform_scale=uniform)
            if len(pieces) != int(g.get("piece_count", 0)):
                errors.append("岩组 %s 件数与声明不一致" % gid)
            for pc in pieces:
                m = terrain.clearance(pc["x_m"], pc["z_m"])
                if uniform:
                    piece_metrics.append({"id": pc["id"], "uniform": True, "metrics": m})
                if m["route_gold"] < thresholds["route_gold"]:
                    errors.append("%s 距金线 %.2f < %.2f" % (pc["id"], m["route_gold"], thresholds["route_gold"]))
                if m["burn_pit"] < thresholds["burn_pit"]:
                    errors.append("%s 距 B 火塘 %.2f < %.2f" % (pc["id"], m["burn_pit"], thresholds["burn_pit"]))
                if m["spawn"] < thresholds["spawn"]:
                    errors.append("%s 距出生点 %.2f < %.2f" % (pc["id"], m["spawn"], thresholds["spawn"]))
                if m["tree"] < thresholds["tree"]:
                    errors.append("%s 距树 %.2f < %.2f" % (pc["id"], m["tree"], thresholds["tree"]))
                if m["pickup"] < thresholds["pickup"]:
                    errors.append("%s 距拾取物 %.2f < %.2f" % (pc["id"], m["pickup"], thresholds["pickup"]))
                if m["fire"] < thresholds["fire"]:
                    errors.append("%s 距任意火源 %.2f < %.2f" % (pc["id"], m["fire"], thresholds["fire"]))
                if m["boulder_surface"] < thresholds["boulder_surface"]:
                    errors.append("%s 距既有巨石表面 %.2f < %.2f" % (pc["id"], m["boulder_surface"], thresholds["boulder_surface"]))
                if m["x_m"] < -756.0 or m["x_m"] > 756.0 or m["z_m"] < -378.0 or m["z_m"] > 378.0:
                    errors.append("%s 超出地形范围" % pc["id"])
    # 只保留一组 piece 指标（两种摆放 x/z 相同）
    piece_metrics = [p for p in piece_metrics if p["uniform"]]
    return {
        "ok": not errors,
        "errors": errors,
        "fire": fire0,
        "groups": group_metrics,
        "pieces": piece_metrics,
        "piece_count": len(piece_metrics),
    }

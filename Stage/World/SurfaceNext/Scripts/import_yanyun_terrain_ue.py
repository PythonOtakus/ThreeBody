"""Build the A–B FrostPlain terrain variant in the resident UE editor.

Bake T_ChaogeTrailDistance first with bake_trail_field.py. Rebuilds only the
FrostPlain master, preserving Yanyun as fallback. The generated single-channel field and PN ground VI contribute
two additional samples. Existing scan textures are read only.

  * VertexColor = continuous linear masks written by ProceduralMesh with bSRGBConversion=false:
        R = cold / frost / snow index
        G = rock weight
        B = scorched weight
        A = rock strata tone (or burn/ash tone inside scorch)
    Interpolated per-pixel across shared vertices; no per-triangle material switching.
  * Three continuous world-space noise fields (macro ~38 m, mid ~6.9 m, fine ~0.95 m)
    perturb masks/palette so frost/rock/gravel/scorch transitions ignore mesh triangles.
  * One compact Custom HLSL palette node builds continuous linear soil/frost/snow,
    weathered rock and scorched char/ash ramps; snow uses soft highlight compression.
  * 12 base samples from the 6 existing uassets: Gravel/Rock x D/N/R x near/far
    (absolute world XY UVs, rotated dual scales to break tiling).
  * Real normal maps are sampled with SAMPLERTYPE_NORMAL (already decoded by the engine;
    no second *2-1 decode), blended, XY-scaled before renormalisation (fine grain kept).
  * Roughness from the real R maps with dry clamp [0.30, 0.96]; Specular 0.32 (dry dielectric).
"""
from __future__ import annotations

import datetime as dt
import json
import math
import traceback
from pathlib import Path

try:
    import unreal  # type: ignore
except Exception as exc:  # pragma: no cover - only runs inside UE
    raise SystemExit(
        "import_surface_next_ue.py must be executed by the Unreal Engine 5.9 Editor Python "
        "(unreal module not available in this interpreter)."
    ) from exc


TEX_DEST = "/Game/Chaoge/Surface/Textures"
MAT_DEST = "/Game/Chaoge/SurfaceNext/Materials"
MAT_NAME = "M_ChaogeTerrain_FrostPlain"
MAT_OBJECT_PATH = MAT_DEST + "/" + MAT_NAME + "." + MAT_NAME
# Rebuild only this generated master.
REBUILD_OWN_MATERIAL = True
# Enable after changing the route table and baking a new source field.
REIMPORT_TRAIL = False

# Calibrated from the existing diffuse textures (manifest statistics, linear Rec.709 luma).
GRAVEL_REF_LUMA = 0.198
ROCK_REF_LUMA = 0.345
LUMA_WEIGHTS = (0.2126, 0.7152, 0.0722)
MACRO_MIX = 0.28

SCALAR_PARAMS = {
    "NormalStrength": 0.36,
    "RoughnessScale": 0.96,
    "MaxAlbedoLuma": 0.42,
}
VECTOR_PARAMS = {}

# Existing texture uassets only; never imported or duplicated here.
TEXTURE_NAMES = {
    ("Gravel", "D"): "T_Chaoge_Gravel_D",
    ("Gravel", "N"): "T_Chaoge_Gravel_N",
    ("Gravel", "R"): "T_Chaoge_Gravel_R",
    ("Rock", "D"): "T_Chaoge_Rock_D",
    ("Rock", "N"): "T_Chaoge_Rock_N",
    ("Rock", "R"): "T_Chaoge_Rock_R",
}
EXPECTED_TEX_COUNT = 6

# UV = Rot(theta) * WorldXY_cm * scale + offset. Rotated near/far scales hide tiling.
UV_SPECS = {
    "Gravel": {"near_scale": 0.0052, "near_rotation_deg": 28.0,
               "far_scale": 0.00085, "far_rotation_deg": -34.0, "far_offset": (0.37, 0.61)},
    "Rock": {"near_scale": 0.0027, "near_rotation_deg": 17.0,
             "far_scale": 0.00063, "far_rotation_deg": -46.0, "far_offset": (0.19, 0.43)},
}

# (material parameter name, texture set key, map key, near/far)
TEX_PARAMS = [
    ("T_Gravel_D_Near", "Gravel", "D", "near"),
    ("T_Gravel_D_Far", "Gravel", "D", "far"),
    ("T_Gravel_N_Near", "Gravel", "N", "near"),
    ("T_Gravel_N_Far", "Gravel", "N", "far"),
    ("T_Gravel_R_Near", "Gravel", "R", "near"),
    ("T_Gravel_R_Far", "Gravel", "R", "far"),
    ("T_Rock_D_Near", "Rock", "D", "near"),
    ("T_Rock_D_Far", "Rock", "D", "far"),
    ("T_Rock_N_Near", "Rock", "N", "near"),
    ("T_Rock_N_Far", "Rock", "N", "far"),
    ("T_Rock_R_Near", "Rock", "R", "near"),
    ("T_Rock_R_Far", "Rock", "R", "far"),
]

# World-space continuous noise (position in cm, Noise uses Position * Scale).
NOISE_SPECS = {
    "macro": {"scale": 0.00026, "function": "NOISEFUNCTION_GRADIENT_ALU", "desc": "Macro world noise (~38 m)"},
    "mid": {"scale": 0.00145, "function": "NOISEFUNCTION_GRADIENT_ALU", "desc": "Mid world noise (~6.9 m)"},
    "fine": {"scale": 0.0105, "function": "NOISEFUNCTION_VALUE_ALU", "desc": "Fine world noise (~0.95 m) for ash/char flecks"},
}

# Continuous linear palette + mask logic in one compact Custom node.
# Inputs are all float1; main return is float3 linear palette; extra float1 outputs drive PBR blends.
# All colours are linear RGB converted from sRGB hex stops documented below.
#   Soil: 0.00 #3B2D25 / 0.18 #6B4A35 / 0.36 #98704B / 0.52 #B08C64 / 0.65 #918670
#         0.79 #747E84 / 0.90 #8E9EA8 / 0.965 #A6B3BC / 1.00 #B6C2C8 (muted snow)
#   Rock: 0.00 #2C3036 / 0.22 #47484B / 0.46 #6E685F / 0.68 #8E8679 / 0.86 #9BA2A5 / 1.00 #B0B7B9
#   Burn: 0.00 #171413 / 0.26 #2A221D / 0.50 #403A33 / 0.74 #575149 / 1.00 #6D665C
SURFACE_LOGIC_HLSL = r"""
float c = saturate(ColdIn + (NMacro - 0.5) * 0.12 + (NMid - 0.5) * 0.07);
float3 soil = float3(0.0482, 0.0423, 0.0273);
soil = lerp(soil, float3(0.1144, 0.0953, 0.0545), smoothstep(0.000, 0.120, c));
soil = lerp(soil, float3(0.2462, 0.1946, 0.0999), smoothstep(0.120, 0.220, c));
soil = lerp(soil, float3(0.2582, 0.2232, 0.1384), smoothstep(0.220, 0.320, c));
soil = lerp(soil, float3(0.2346, 0.2307, 0.1590), smoothstep(0.320, 0.420, c));
soil = lerp(soil, float3(0.2232, 0.2384, 0.2195), smoothstep(0.420, 0.540, c));
soil = lerp(soil, float3(0.2384, 0.2747, 0.2918), smoothstep(0.540, 0.660, c));
soil = lerp(soil, float3(0.3278, 0.3813, 0.4020), smoothstep(0.660, 0.780, c));
soil = lerp(soil, float3(0.4910, 0.5583, 0.5776), smoothstep(0.780, 0.880, c));
soil = lerp(soil, float3(0.6867, 0.7454, 0.7605), smoothstep(0.880, 0.960, c));
soil = lerp(soil, float3(0.8070, 0.8550, 0.8714), smoothstep(0.960, 1.000, c));
float frost = smoothstep(0.66, 0.97, c);
float rt = saturate(ToneIn + (NMid - 0.5) * 0.24 + (NMacro - 0.5) * 0.12);
float3 rock = float3(0.0232, 0.0273, 0.0331);
rock = lerp(rock, float3(0.0630, 0.0704, 0.0742), smoothstep(0.000, 0.220, rt));
rock = lerp(rock, float3(0.1470, 0.1470, 0.1248), smoothstep(0.220, 0.460, rt));
rock = lerp(rock, float3(0.2623, 0.2462, 0.1981), smoothstep(0.460, 0.680, rt));
rock = lerp(rock, float3(0.3564, 0.3864, 0.3712), smoothstep(0.680, 0.860, rt));
rock = lerp(rock, float3(0.5149, 0.5457, 0.5333), smoothstep(0.860, 1.000, rt));
rock = lerp(rock, soil, saturate(frost * 0.55 + ColdIn * 0.22));

float rockN = RockIn + (NMid - 0.5) * 0.34 + (NMacro - 0.5) * 0.16 + (NFine - 0.5) * 0.08;
float rockMask = smoothstep(0.24, 0.70, rockN);

float bt = saturate(ToneIn + (NMid - 0.5) * 0.42 + (NFine - 0.5) * 0.24 + (NMacro - 0.5) * 0.10);
float3 burn = float3(0.0086, 0.0070, 0.0065);
burn = lerp(burn, float3(0.0232, 0.0160, 0.0123), smoothstep(0.00, 0.26, bt));
burn = lerp(burn, float3(0.0513, 0.0423, 0.0331), smoothstep(0.26, 0.50, bt));
burn = lerp(burn, float3(0.0953, 0.0823, 0.0666), smoothstep(0.50, 0.74, bt));
burn = lerp(burn, float3(0.1529, 0.1329, 0.1070), smoothstep(0.74, 1.00, bt));
float ash = smoothstep(0.36, 0.82, bt);
float fleck = smoothstep(0.60, 0.80, NFine) * smoothstep(0.38, 0.62, NMid);
burn = lerp(burn, float3(0.0180, 0.0160, 0.0140), fleck * (1.0 - ash) * 0.62);
burn = lerp(burn, float3(0.1880, 0.1760, 0.1580), fleck * ash * 0.36);
burn = lerp(burn, float3(0.0300, 0.0260, 0.0230), smoothstep(0.66, 0.88, NMid) * smoothstep(0.50, 0.70, 1.0 - NFine) * 0.32);

float burnNoise = (NMid - 0.5) * 0.54 + (NFine - 0.5) * 0.34 + (NMacro - 0.5) * 0.14;
float burnField = BurnIn + burnNoise * saturate(BurnIn * 2.8);
float burnMask = smoothstep(0.20, 0.66, burnField) * smoothstep(0.05, 0.14, BurnIn);
float halo = smoothstep(0.03, 0.30, BurnIn) * (1.0 - burnMask);
float speck = smoothstep(0.58, 0.78, NFine) * smoothstep(0.40, 0.64, NMid);
burnMask = saturate(max(burnMask, halo * speck * 0.85 + halo * 0.06));

float3 palette = lerp(soil, rock, rockMask);
palette = lerp(palette, burn, burnMask);
// A single world-space distance texture encodes primary and secondary routes.
// Snow keeps a soft shoulder in shade. Dry exposed ground uses the same
// turf breakup as the margin so density fades before the grass culls.
float grain = dot(Meadow, float3(0.24,0.62,0.14));
float broken = lerp(saturate(.5 + .84*(NMid-.5) + .52*(NFine-.5)),saturate((grain - 0.055)*5.3),.79+.21*FineWeight);
float edge = Trail + (NMid-0.5)*0.17 + (NFine-0.5)*0.12 + (broken-0.5)*0.16;
float flat = (1-rockMask)*(1-burnMask)*(1-TrackOverlay);
float track = smoothstep(0.56,0.86,edge)*flat;
float fringe = 1-smoothstep(0.41,0.72,edge);
float field = saturate(0.45 + (NMid-0.5)*1.25 + (NMacro-0.5)*1.05 + (broken-0.5)*0.9);
float turf = flat * fringe * smoothstep(0.04,0.85,field);
float3 undergrowth = lerp(float3(0.072,0.066,0.036),float3(0.118,0.135,0.061),broken);
float3 scree = lerp(float3(0.136,0.099,0.058),float3(0.195,0.163,0.126),frost);
float frostCover = smoothstep(0.37,0.84,0.54 + (NMacro-0.5)*0.75 + (NFine-0.5)*0.5 + (broken-0.5)*0.56);
palette = lerp(palette, float3(0.33,0.36,0.385), frost*flat*0.83);
palette = lerp(palette, undergrowth, turf*(0.87-0.26*frostCover*frost));
palette = lerp(palette, scree, track*(0.52+0.36*broken));
palette *= (0.86+0.28*NMacro)*(0.88+0.24*NMid);
// Compensate for lost mip-scale contrast with aperiodic soil mottling.
palette *= 1. + (1.-FineWeight)*(.46*(broken-.64) + .22*(NFine-.5));
// A to B, metres. Preserve boot overlay, cliff faces and the ash around the fire.
float2 ab = float2(208.,-112.);
float2 local = PlainXY*.01 - float2(-704.,204.);
float2 radial = local - ab*saturate(dot(local,ab)/dot(ab,ab));
// Cover follows the interpolated lee/depression field. Fine grains only roughen its rim.
float margin = length(radial) + 33.*(NMacro-.5) + 9.*(NMid-.5);
float plain = 1.-smoothstep(52.,157.,margin);
float ridgeIce = .49*ColdIn + .31*NMacro + .20*NMid;
float scour = .17*track + .12*rockMask;
float drift = ridgeIce - scour;
float rim = saturate(1.-abs(drift-.52)*6.);
float rime = smoothstep(.375,.655,drift+rim*(.074*(NFine-.5)+.077*(broken-.5)));
float3 crust = lerp(float3(.036,.041,.049),float3(.158,.187,.214),rime);
crust *= 1. + lerp(.65,.32,rime)*(broken-.54) + .22*(NFine-.5);
crust = lerp(crust,float3(.071,.071,.074),track*.32);
float frozenWeight = plain*lerp(.85,1.,flat);
// Dry sedge and mineral soil between the ice and living meadow.
float shoulder = smoothstep(48.,112.,margin)*(1.-smoothstep(138.,244.,margin));
float3 duff = lerp(float3(.064,.060,.051),float3(.127,.115,.082),saturate(.58*NMacro+.42*broken));
palette = lerp(palette,duff,shoulder*flat*fringe*.93);
crust = lerp(float3(.045,.06,.084)*(.58+.88*broken),crust,flat);
// Resolve height on steep exposures where XY-only rock UVs stretch.
float3 posM = PlainPos.xyz*.01;
float bedding = .49*NMacro + .31*NMid + .20*broken;
float joint = smoothstep(.31,.64,bedding+.09*(NFine-.5));
float strata = (.63+.46*joint)*(.66+.29*NMid+.39*broken);
float cliff = plain*rockMask*smoothstep(19.,39.,posM.z)*(1.-burnMask)*(1.-TrackOverlay);
crust = lerp(crust,float3(.031,.042,.061)*strata,cliff);
palette = lerp(palette,crust,frozenWeight*(1.-burnMask)*(1.-TrackOverlay));
// Western face of the saddle in front of the pyramid. Retain the route and scorch masks.
float2 saddleUV = (posM.xy - float2(242.,-148.))/float2(88.,104.);
float saddle = (1.-smoothstep(.28,1.,dot(saddleUV,saddleUV)))*smoothstep(48.,76.,posM.z);
float outcrop = saddle*(1.-burnMask)*(1.-TrackOverlay)*(1.-track);
float3 shaleBed = lerp(float3(.061,.067,.081),float3(.166,.151,.127),joint);
palette = lerp(palette,shaleBed*(.76+.48*NMid),outcrop*.94);
// Wind shadows at the two A-B outcrops; do not cover the path or the fire scar.
float2 lip = (posM.xy - float2(-599.,128.))/float2(13.,6.5);
float2 wall = (posM.xy - float2(-439.,143.))/float2(23.,18.);
float apron = min(dot(lip,lip),dot(wall,wall));
float driftEdge = saturate(1.-apron*.56 + .69*(NMid-.5) + .21*(broken-.5));
float banks = smoothstep(.09,.8,driftEdge)*(1.-burnMask)*(1.-track)*(1.-TrackOverlay);
palette = lerp(palette,float3(.159,.195,.233)*(.68+.43*broken+.18*NFine),banks*.76);
// The existing footprint overlay encodes soles and displaced rims in red.
float rimCold = smoothstep(.14,.37,ColdIn);
float3 printSoil = lerp(float3(.052,.060,.069),float3(.087,.101,.117),rimCold);
printSoil *= .53+.55*broken+.33*NMid;
palette = lerp(palette,printSoil,plain*TrackOverlay*(1.-burnMask));
// Thin frost clears first. Dense lee deposits retain ice until late in the blend.
float depthAB = saturate(.58*rime+.33*banks+.09*NMid);
float clearAB = smoothstep(.47*depthAB,.53+.47*depthAB,PlainMelt);
float thawAB = plain*clearAB*(1.-burnMask);
float dampAB = 4.*PlainMelt*(1.-PlainMelt);
float3 exposedAB = lerp(float3(.093,.075,.057),float3(.081,.077,.073),rockMask);
exposedAB *= (.52+.57*broken+.29*NMid+.14*NFine)*(1.-.32*dampAB);
exposedAB = lerp(exposedAB,printSoil*float3(1.02,.91,.77),TrackOverlay);
palette = lerp(palette,exposedAB,thawAB);
// Relict snow above the B exit and on the high western face of the far saddle.
// Fade back to the original meadow below the C grove. Use the existing rock
// field as an exposure proxy so ledges hold snow longer than bare faces.
float2 spurUV = (posM.xy - float2(-337.,19.))/float2(193.,121.);
float spur = 1.-smoothstep(.30,1.,dot(spurUV,spurUV));
float2 highUV = (posM.xy - float2(253.,-147.))/float2(139.,121.);
float high = 1.-smoothstep(.22,1.,dot(highUV,highUV));
float leeHeight = posM.z + 21.*(NMacro-.5) + 7.*(NMid-.5);
float bench = spur*smoothstep(15.,34.,leeHeight) + high*smoothstep(54.,94.,leeHeight);
float ledge = saturate(1.-.78*RockIn);
// Break the exposed crest into wind-scoured patches at the 38 m scale.
float driftField = .31*bench+.20*ledge+.17*high+1.04*(NMacro-.5)+.48*(NMid-.5);
float pocket = smoothstep(.38,.72,driftField+.12*(broken-.5));
float snowPatch = pocket*ledge*(1.-smoothstep(.38,.98,PlainMelt));
float deposit = bench*(1.-burnMask)*(1.-TrackOverlay)*(1.-smoothstep(.38,.68,Trail));
float3 till = lerp(duff,float3(.068,.074,.084)*strata,saturate(.39+RockIn+.26*joint));
float3 granular = float3(.224,.258,.29)*(.74+.35*broken+.17*NFine);
palette = lerp(palette,lerp(till,granular,snowPatch),deposit*.88);
SurfaceWear = saturate(track*0.86 + turf*0.14 + thawAB*dampAB);
RockMask = saturate(rockMask * (1.0 - burnMask * 0.85));
BurnMask = burnMask;
ColdMask = max(lerp(c,max(c,rime),frozenWeight)*(1.-thawAB),deposit*snowPatch);
float soilMix = 1.0;
float rockMix = 0.94;
float pm = lerp(soilMix, rockMix, rockMask);
PaletteMix = saturate(lerp(pm, 1.0, burnMask));
return palette;
""".strip()


# ----------------------------------------------------------------------------
# Logging / helpers
# ----------------------------------------------------------------------------
def log(msg):
    unreal.log("[ChaogeSurfaceNext] " + str(msg))


def log_warn(msg):
    try:
        unreal.log_warning("[ChaogeSurfaceNext] " + str(msg))
    except Exception:
        unreal.log("[ChaogeSurfaceNext][WARN] " + str(msg))


def _try_set(obj, prop, value):
    try:
        obj.set_editor_property(prop, value)
        return True
    except Exception as first_exc:
        try:
            setattr(obj, prop, value)
            return True
        except Exception:
            pass
        try:
            oname = obj.get_name()
        except Exception:
            oname = type(obj).__name__
        log_warn("optional property %s not set on %s: %s" % (prop, oname, first_exc))
        return False


def _surface_next_dir() -> Path:
    here = Path(__file__).resolve()
    cand = here.parents[1]
    if (cand / "Scripts").is_dir():
        return cand
    try:
        proj = Path(unreal.Paths.project_dir()).resolve()
        cand = proj / "Stage" / "World" / "SurfaceNext"
        if (cand / "Scripts").is_dir():
            return cand
    except Exception:
        pass
    return here.parents[1]


# ----------------------------------------------------------------------------
# Existing textures (read-only; never import / modify / save)
# ----------------------------------------------------------------------------
def load_existing_textures(eal) -> tuple[dict, dict]:
    textures = {}
    info = {}
    errors = []
    expected_meta = {"D": ("TC_DEFAULT", True), "N": ("TC_NORMALMAP", False), "R": ("TC_MASKS", False)}
    for set_key in ("Gravel", "Rock"):
        for map_key in ("D", "N", "R"):
            name = TEXTURE_NAMES[(set_key, map_key)]
            path = TEX_DEST + "/" + name
            if not eal.does_asset_exist(path):
                errors.append("missing %s" % path)
                continue
            tex = eal.load_asset(path)
            if tex is None or not isinstance(tex, unreal.Texture):
                errors.append("not a Texture asset: %s" % path)
                continue
            meta = {"asset_path": path, "object_path": path + "." + name, "imported_or_saved_by_script": False}
            try:
                srgb = bool(tex.get_editor_property("srgb"))
                comp = str(tex.get_editor_property("compression_settings"))
                flip = None
                try:
                    flip = bool(tex.get_editor_property("flip_green_channel"))
                except Exception:
                    pass
                meta.update({"srgb": srgb, "compression_settings": comp, "flip_green_channel": flip})
                exp_comp, exp_srgb = expected_meta[map_key]
                if srgb != exp_srgb or exp_comp not in comp:
                    log_warn("%s has unexpected settings (srgb=%s comp=%s, expected %s/%s); left untouched"
                             % (path, srgb, comp, exp_srgb, exp_comp))
                if map_key == "N" and flip is True:
                    log_warn("%s has FlipGreenChannel=True; left untouched" % path)
            except Exception as exc:
                meta["readback_warning"] = str(exc)
            textures["%s_%s" % (set_key, map_key)] = tex
            info[name] = meta
    if errors:
        raise RuntimeError(
            "The six existing texture uassets under %s are required; refusing to import duplicates: %s"
            % (TEX_DEST, "; ".join(errors))
        )
    if len(textures) != EXPECTED_TEX_COUNT:
        raise RuntimeError("Expected 6 existing textures, loaded %d" % len(textures))
    log("read-only loaded %d existing texture uassets from %s (no import, no duplicate textures, no texture save)"
        % (len(textures), TEX_DEST))
    return textures, info


# ----------------------------------------------------------------------------
# Material graph builder
# ----------------------------------------------------------------------------
class GraphBuilder:
    """Thin wrapper around MaterialEditingLibrary with runtime pin-name resolution."""

    def __init__(self, mat):
        self.mat = mat
        self.mel = unreal.MaterialEditingLibrary
        self.row = 0
        self.fallback_pins = 0
        self.nodes = []

    def new_expr(self, expr_cls, col=0, **props):
        x = -3400 + int(col) * 360
        y = -2800 + self.row * 140
        self.row += 1
        expr = self.mel.create_material_expression(self.mat, expr_cls, x, y)
        if expr is None:
            raise RuntimeError("create_material_expression failed for %s" % expr_cls)
        for key, value in props.items():
            if value is None:
                continue
            try:
                expr.set_editor_property(key, value)
            except Exception as exc:
                raise RuntimeError("set_editor_property(%s) failed on %s: %s" % (key, expr_cls, exc))
        self.nodes.append(expr)
        return expr

    @staticmethod
    def _key(name):
        return str(name).strip().lower().replace(" ", "")

    def _input_names(self, expr):
        try:
            return [str(n) for n in self.mel.get_material_expression_input_names(expr)]
        except Exception:
            return []

    def _resolve_input(self, expr, candidates):
        names = self._input_names(expr)
        if not names:
            self.fallback_pins += 1
            return candidates[0]
        norm = {}
        for name in names:
            k = self._key(name)
            norm.setdefault(k, name)
            norm.setdefault(k.split("(")[0], name)
        for cand in candidates:
            if cand == "":
                return names[0]
            ck = self._key(cand)
            if ck in norm:
                return norm[ck]
        raise RuntimeError(
            "Cannot resolve input pin on %s: candidates=%s, actual=%s"
            % (type(expr).__name__, list(candidates), names)
        )

    def link(self, src, dst, dst_inputs, src_outputs=("",)):
        input_name = self._resolve_input(dst, dst_inputs)
        for out_name in src_outputs:
            try:
                ok = self.mel.connect_material_expressions(src, out_name, dst, input_name)
            except Exception:
                ok = False
            if ok:
                return True
        raise RuntimeError(
            "connect_material_expressions failed: %s%s -> %s[%s]"
            % (type(src).__name__, list(src_outputs), type(dst).__name__, input_name)
        )

    def prop(self, src, material_property, src_outputs=("",)):
        for out_name in src_outputs:
            try:
                ok = self.mel.connect_material_property(src, out_name, material_property)
            except Exception:
                ok = False
            if ok:
                return True
        raise RuntimeError(
            "connect_material_property failed: %s%s -> %s"
            % (type(src).__name__, list(src_outputs), material_property)
        )

    # ---- typed node helpers ----
    def const(self, value, col=1, desc=None):
        return self.new_expr(unreal.MaterialExpressionConstant, col, r=float(value), desc=desc)

    def const2(self, x, y, col=1, desc=None):
        return self.new_expr(unreal.MaterialExpressionConstant2Vector, col, r=float(x), g=float(y), desc=desc)

    def const3(self, x, y, z, col=1, desc=None):
        return self.new_expr(unreal.MaterialExpressionConstant3Vector, col,
                             constant=unreal.LinearColor(float(x), float(y), float(z), 1.0), desc=desc)

    def scalar_param(self, name, default, col=1, desc=None):
        return self.new_expr(unreal.MaterialExpressionScalarParameter, col,
                             parameter_name=name, default_value=float(default),
                             group="ChaogeSurfaceNext", sort_priority=0, desc=desc)

    def texture_param(self, name, texture, uv_node, sampler_type, sort_priority, col=5, desc=None):
        node = self.new_expr(unreal.MaterialExpressionTextureSampleParameter2D, col,
                             parameter_name=name, texture=texture, group="ChaogeSurfaceNextTextures",
                             sort_priority=int(sort_priority), desc=desc)
        if sampler_type is not None:
            try:
                node.set_editor_property("sampler_type", sampler_type)
            except Exception as exc:
                log_warn("could not set sampler_type on %s: %s" % (name, exc))
        self.link(uv_node, node, ("UVs", "UV", "Coordinates", ""), ("",))
        return node

    def _binary(self, expr_cls, a, b, col, out_a=("",), out_b=("",), desc=None):
        node = self.new_expr(expr_cls, col, desc=desc)
        self.link(a, node, ("A",), out_a)
        self.link(b, node, ("B",), out_b)
        return node

    def multiply(self, a, b, col, out_a=("",), out_b=("",), desc=None):
        return self._binary(unreal.MaterialExpressionMultiply, a, b, col, out_a, out_b, desc)

    def add(self, a, b, col, out_a=("",), out_b=("",), desc=None):
        return self._binary(unreal.MaterialExpressionAdd, a, b, col, out_a, out_b, desc)

    def subtract(self, a, b, col, out_a=("",), out_b=("",), desc=None):
        return self._binary(unreal.MaterialExpressionSubtract, a, b, col, out_a, out_b, desc)

    def divide(self, a, b, col, out_a=("",), out_b=("",), desc=None):
        return self._binary(unreal.MaterialExpressionDivide, a, b, col, out_a, out_b, desc)

    def max(self, a, b, col, out_a=("",), out_b=("",), desc=None):
        return self._binary(unreal.MaterialExpressionMax, a, b, col, out_a, out_b, desc)

    def min(self, a, b, col, out_a=("",), out_b=("",), desc=None):
        return self._binary(unreal.MaterialExpressionMin, a, b, col, out_a, out_b, desc)

    def dot(self, a, b, col, out_a=("",), out_b=("",), desc=None):
        return self._binary(unreal.MaterialExpressionDotProduct, a, b, col, out_a, out_b, desc)

    def append(self, a, b, col, desc=None):
        node = self.new_expr(unreal.MaterialExpressionAppendVector, col, desc=desc)
        self.link(a, node, ("A",), ("",))
        self.link(b, node, ("B",), ("",))
        return node

    def lerp(self, a, b, alpha, col, out_a=("",), out_b=("",), out_alpha=("",), desc=None):
        node = self.new_expr(unreal.MaterialExpressionLinearInterpolate, col, desc=desc)
        self.link(a, node, ("A",), out_a)
        self.link(b, node, ("B",), out_b)
        self.link(alpha, node, ("Alpha", "Alpha (S)"), out_alpha)
        return node

    def normalize(self, a, col, out_a=("",), desc=None):
        node = self.new_expr(unreal.MaterialExpressionNormalize, col, desc=desc)
        self.link(a, node, ("", "VectorInput", "Vector"), out_a)
        return node

    def saturate(self, a, col, out_a=("",), desc=None):
        node = self.new_expr(unreal.MaterialExpressionSaturate, col, desc=desc)
        self.link(a, node, ("",), out_a)
        return node

    def mask(self, a, r, g, b, alpha, col, out_a=("",), desc=None):
        node = self.new_expr(unreal.MaterialExpressionComponentMask, col,
                             r=bool(r), g=bool(g), b=bool(b), a=bool(alpha), desc=desc)
        self.link(a, node, ("",), out_a)
        return node

    def noise(self, position_node, scale, function_name, col, desc):
        fn = getattr(unreal.NoiseFunction, function_name)
        node = self.new_expr(unreal.MaterialExpressionNoise, col,
                             scale=float(scale), quality=1, noise_function=fn,
                             levels=1, output_min=0.0, output_max=1.0, turbulence=False, desc=desc)
        # Noise's first input is the world-position pin (shown as 'World Position'/'Position').
        self.link(position_node, node, ("World Position", "Position", "Coordinates", ""))
        return node

    def custom_node(self, code, output_type, inputs, extra_outputs, col, desc=None):
        node = self.new_expr(unreal.MaterialExpressionCustom, col,
                             code=code, output_type=output_type, desc=desc)
        for name, _src, _out in inputs:
            self.mel.add_custom_input(node, name)
        for name, out_type in extra_outputs:
            self.mel.add_custom_output(node, name, out_type)
        for name, src, out in inputs:
            self.link(src, node, (name,), out)
        return node


def _set_material_properties(mat):
    mat.set_editor_property("blend_mode", unreal.BlendMode.BLEND_OPAQUE)
    mat.set_editor_property("two_sided", False)
    mat.set_editor_property("tangent_space_normal", True)
    _try_set(mat, "material_domain", unreal.MaterialDomain.MD_SURFACE)
    _try_set(mat, "shading_model", unreal.MaterialShadingModel.MSM_DEFAULT_LIT)


def _validate_parameters(mat, mel) -> dict:
    actual_tex = set(str(n) for n in mel.get_texture_parameter_names(mat))
    actual_scalar = set(str(n) for n in mel.get_scalar_parameter_names(mat))
    try:
        actual_vector = set(str(n) for n in mel.get_vector_parameter_names(mat))
    except Exception:
        actual_vector = set()
    expected_tex = set(p[0] for p in TEX_PARAMS)
    if mel.get_num_material_expressions(mat) and REBUILD_OWN_MATERIAL is False:
        expected_tex.update(("RouteDistance","MeadowSoil"))
    expected_scalar = set(SCALAR_PARAMS.keys())
    expected_vector = set(VECTOR_PARAMS.keys())
    missing = []
    if expected_tex - actual_tex:
        missing.append("textures=%s" % sorted(expected_tex - actual_tex))
    if expected_scalar - actual_scalar:
        missing.append("scalars=%s" % sorted(expected_scalar - actual_scalar))
    if expected_vector - actual_vector:
        missing.append("vectors=%s" % sorted(expected_vector - actual_vector))
    if missing:
        raise RuntimeError("Material parameter validation failed: " + ", ".join(missing))
    return {
        "texture_parameters": sorted(actual_tex),
        "scalar_parameters": sorted(actual_scalar),
        "vector_parameters": sorted(actual_vector),
    }


def trail_asset(tools):
    eal = unreal.EditorAssetLibrary
    dest = "/Game/Chaoge/SurfaceNext/Textures"
    name = "T_ChaogeTrailDistance"
    path = dest + "/" + name
    if REIMPORT_TRAIL or not eal.does_asset_exist(path):
        job = unreal.AssetImportTask()
        job.set_editor_property("filename",str(_surface_next_dir() / "Trail" / (name+".png")))
        job.set_editor_property("destination_path",dest)
        job.set_editor_property("automated",True)
        job.set_editor_property("replace_existing",REIMPORT_TRAIL)
        job.set_editor_property("save",False)
        tools.import_asset_tasks([job])
        if not job.get_editor_property("imported_object_paths"):
            raise RuntimeError("Trail import returned no assets")
    t = eal.load_asset(path)
    if not t:
        raise RuntimeError("Missing route field")
    t.set_editor_property("compression_settings",unreal.TextureCompressionSettings.TC_GRAYSCALE)
    t.set_editor_property("srgb",False)
    t.set_editor_property("address_x",unreal.TextureAddress.TA_CLAMP)
    t.set_editor_property("address_y",unreal.TextureAddress.TA_CLAMP)
    if not eal.save_loaded_asset(t,False):
        raise RuntimeError("Unable to save distance field")
    return t


def build_or_reuse_material(asset_tools, textures):
    eal = unreal.EditorAssetLibrary
    mel = unreal.MaterialEditingLibrary
    field = trail_asset(asset_tools)
    meadow = eal.load_asset("/Game/PN_GrassLibrary/Textures/LandscapeTextures/ground_VI_albedo")
    if not meadow:
        raise RuntimeError("Missing PN meadow albedo")
    path_only = MAT_DEST + "/" + MAT_NAME

    if eal.does_asset_exist(path_only):
        mat = eal.load_asset(path_only)
        if mat is None or not isinstance(mat, unreal.Material):
            raise RuntimeError("Existing asset %s is not a Material; refusing to overwrite" % path_only)
        params = _validate_parameters(mat, mel)
        if not REBUILD_OWN_MATERIAL:
            info = {
                "asset_path": path_only,
                "object_path": MAT_OBJECT_PATH,
                "status": "reused_existing",
                "rebuilt": False,
                "reused_existing": True,
                "expression_count": int(mel.get_num_material_expressions(mat)),
                "texture_samples": 14,
                "noise_nodes": 3,
                "texture_parameters": params["texture_parameters"],
                "scalar_parameters": params["scalar_parameters"],
                "vector_parameters": params["vector_parameters"],
                "scalar_defaults": dict(SCALAR_PARAMS),
            }
            log("existing new material left untouched (not rebuilt): %s" % path_only)
            return mat, info
        # Only reachable when the integrator explicitly flips REBUILD_OWN_MATERIAL in a copy.
        mel.delete_all_material_expressions(mat)
        log("REBUILD_OWN_MATERIAL=True: clearing OWN new material graph only: %s (old M_ChaogeTerrain_PBR untouched)" % path_only)
    else:
        if not eal.does_directory_exist(MAT_DEST):
            eal.make_directory(MAT_DEST)
        mat = asset_tools.create_asset(MAT_NAME, MAT_DEST, unreal.Material, unreal.MaterialFactoryNew())
        if mat is None:
            raise RuntimeError("create_asset failed for %s" % path_only)

    _set_material_properties(mat)

    g = GraphBuilder(mat)
    MP = unreal.MaterialProperty
    CS = unreal.MaterialSamplerType
    CMOT = unreal.CustomMaterialOutputType
    sampler_for = {"D": CS.SAMPLERTYPE_COLOR, "N": CS.SAMPLERTYPE_NORMAL, "R": CS.SAMPLERTYPE_MASKS}

    # --- 1. Absolute world XY UVs (cm): rotated + scaled near/far sets ---
    wp = g.new_expr(unreal.MaterialExpressionWorldPosition, 0,
                    desc="Absolute world position (cm); also feeds world-space continuous noise")
    xy = g.mask(wp, True, True, False, False, 1, desc="World XY in cm")
    # The distance field must stay in true map space. Only warp the repeating
    # photo sets, identically for base, normal and roughness.
    map_xy = xy
    xy = g.custom_node("""
float2 a = XY * .01;
float2 q = float2(dot(a,float2(.37,.19)),dot(a,float2(-.22,.41)));
float2 bend = sin(q + .75*sin(q.yx*.61)) * 60.;
return XY + bend + sin(q.yx*2.17+q*.47)*13.;
""", CMOT.CMOT_FLOAT2, [("XY",map_xy,("",))], [], 2, "Continuous photo UV distortion")
    depth = g.new_expr(unreal.MaterialExpressionPixelDepth, 3)
    relief = g.custom_node("return 1.-.74*smoothstep(850.,4800.,DepthCm);",
        CMOT.CMOT_FLOAT1,[("DepthCm",depth,("",))],[],4,"Distance attenuation for periodic photo details")
    x_axis = g.mask(xy, True, False, False, False, 1, desc="World X (cm)")
    y_axis = g.mask(xy, False, True, False, False, 1, desc="World Y (cm)")
    neg_y = g.multiply(y_axis, g.const(-1.0, 2, desc="UV rotation helper: -1"), 2, desc="World -Y")
    swap_xy = g.append(neg_y, x_axis, 3, desc="Rotated basis vector (-Y, X)")

    def make_uv(scale, angle_deg, offset, label):
        theta = math.radians(angle_deg)
        cos_scale = scale * math.cos(theta)
        sin_scale = scale * math.sin(theta)
        c_const = g.const(cos_scale, 2, desc="%s scale*cos(%g deg)" % (label, angle_deg))
        s_const = g.const(sin_scale, 2, desc="%s scale*sin(%g deg)" % (label, angle_deg))
        part_x = g.multiply(xy, c_const, 3, desc="%s: WorldXY * scale*cos" % label)
        part_sw = g.multiply(swap_xy, s_const, 3, desc="%s: (-Y,X) * scale*sin" % label)
        uv = g.add(part_x, part_sw, 4, desc="%s: rot(%g deg) * WorldXY * scale" % (label, angle_deg))
        if offset is not None:
            uv = g.add(uv, g.const2(offset[0], offset[1], 2, desc="%s phase offset" % label), 5,
                       desc="%s + phase offset" % label)
        return uv

    uv_nodes = {}
    for set_key in ("Gravel", "Rock"):
        spec = UV_SPECS[set_key]
        uv_nodes[set_key] = {
            "near": make_uv(spec["near_scale"], spec["near_rotation_deg"], None, "%s near" % set_key),
            "far": make_uv(spec["far_scale"], spec["far_rotation_deg"], spec["far_offset"], "%s far" % set_key),
        }

    # --- 2. 12 base samples from the 6 EXISTING uassets (Gravel/Rock x D/N/R x near/far) ---
    tex_nodes = {}
    for idx, (pname, set_key, map_key, which) in enumerate(TEX_PARAMS):
        tex = textures["%s_%s" % (set_key, map_key)]
        node = g.texture_param(
            pname, tex, uv_nodes[set_key][which], sampler_for[map_key], idx, col=5,
            desc="%s %s %s sample (existing uasset)" % (set_key, map_key, which),
        )
        tex_nodes[(set_key, map_key, which)] = node

    # --- 3. Continuous linear vertex masks + continuous world-space noise ---
    vc = g.new_expr(unreal.MaterialExpressionVertexColor, 1,
                    desc="Linear masks (bSRGBConversion=false): R cold/frost/snow, G rock, B scorch, A tone")
    vc_r = g.mask(vc, True, False, False, False, 2, desc="Vertex R: cold / frost / snow")
    vc_g = g.mask(vc, False, True, False, False, 2, desc="Vertex G: rock weight")
    vc_b = g.mask(vc, False, False, True, False, 2, desc="Vertex B: scorch weight")
    vc_a = g.mask(vc, False, False, False, True, 2, out_a=("A",), desc="Vertex A: rock strata / burn tone")

    n_macro = g.noise(wp, NOISE_SPECS["macro"]["scale"], NOISE_SPECS["macro"]["function"], 3, NOISE_SPECS["macro"]["desc"])
    n_mid = g.noise(wp, NOISE_SPECS["mid"]["scale"], NOISE_SPECS["mid"]["function"], 3, NOISE_SPECS["mid"]["desc"])
    n_fine = g.noise(wp, NOISE_SPECS["fine"]["scale"], NOISE_SPECS["fine"]["function"], 3, NOISE_SPECS["fine"]["desc"])

    trail_uv = g.add(g.multiply(map_xy,g.const2(1/153600,1/76800,2),3),g.const2(.5,.5,2),4)
    trail = g.texture_param("RouteDistance",field,trail_uv,CS.SAMPLERTYPE_LINEAR_GRAYSCALE,12)
    turf = g.texture_param("MeadowSoil",meadow,make_uv(.00148,37,(.11,.69),"Meadow"),sampler_for["D"],13)
    for sample in [turf,*tex_nodes.values()]:
        sample.set_editor_property("sampler_source",unreal.SamplerSourceMode.SSM_WRAP_WORLD_GROUP_SETTINGS)
    logic_inputs = [
        ("PlainXY",map_xy,("",)),
        ("PlainPos",wp,("",)),
        ("PlainMelt",g.scalar_param("PlainMelt",0.0,5,desc="A-B thaw blend"),("",)),
        ("TrackOverlay",g.scalar_param("TrackOverlay",0.0,5,desc="Preserve boot and ash values"),("",)),
        ("FineWeight", relief, ("",)),
        ("Trail", trail, ("R",)),
        ("Meadow", turf, ("RGB",)),
        ("ColdIn", vc_r, ("",)),
        ("RockIn", vc_g, ("",)),
        ("BurnIn", vc_b, ("",)),
        ("ToneIn", vc_a, ("",)),
        ("NMacro", n_macro, ("",)),
        ("NMid", n_mid, ("",)),
        ("NFine", n_fine, ("",)),
    ]
    logic_outputs = [
        ("SurfaceWear", CMOT.CMOT_FLOAT1),
        ("RockMask", CMOT.CMOT_FLOAT1),
        ("BurnMask", CMOT.CMOT_FLOAT1),
        ("ColdMask", CMOT.CMOT_FLOAT1),
        ("PaletteMix", CMOT.CMOT_FLOAT1),
    ]
    logic = g.custom_node(SURFACE_LOGIC_HLSL, CMOT.CMOT_FLOAT3, logic_inputs, logic_outputs, 8,
                          "Continuous soil/frost/snow + weathered rock + scorched ash/char palette; outputs mix masks")
    rock_out = ("RockMask",)
    burn_out = ("BurnMask",)
    cold_out = ("ColdMask",)
    palette_out = ("PaletteMix",)

    # --- 4. Albedo: raw photo color <-> continuous linear palette * photo luma detail; luma cap ---
    mix_c = g.const(MACRO_MIX, 8, desc="Dual-scale far weight (0.28)")
    g_d = g.lerp(tex_nodes[("Gravel", "D", "near")], tex_nodes[("Gravel", "D", "far")], mix_c, 9,
                 out_a=("RGB",), out_b=("RGB",), out_alpha=("",), desc="Gravel D dual-scale")
    r_d = g.lerp(tex_nodes[("Rock", "D", "near")], tex_nodes[("Rock", "D", "far")], mix_c, 9,
                 out_a=("RGB",), out_b=("RGB",), out_alpha=("",), desc="Rock D dual-scale")
    raw_d = g.lerp(g_d, r_d, logic, 11, out_alpha=rock_out, desc="Raw photo albedo blended by continuous rock mask")

    luma_w = g.const3(LUMA_WEIGHTS[0], LUMA_WEIGHTS[1], LUMA_WEIGHTS[2], 9, desc="Rec.709 luma weights")
    g_luma = g.dot(g_d, luma_w, 10, out_a=("",), out_b=("RGB",), desc="Gravel D luma")
    g_luma_n = g.multiply(g_luma, g.const(1.0 / GRAVEL_REF_LUMA, 9, desc="1 / gravel ref luma (0.198)"), 11,
                          desc="Gravel luma normalised")
    r_luma = g.dot(r_d, luma_w, 10, out_a=("",), out_b=("RGB",), desc="Rock D luma")
    r_luma_n = g.multiply(r_luma, g.const(1.0 / ROCK_REF_LUMA, 9, desc="1 / rock ref luma (0.345)"), 11,
                          desc="Rock luma normalised")
    detail_n = g.lerp(g_luma_n, r_luma_n, logic, 11, out_alpha=rock_out, desc="Blended photographic luma detail")
    detail_c = g.min(g.max(detail_n, g.const(0.50, 10, desc="Detail lower clamp"), 12),
                     g.const(1.62, 10, desc="Detail upper clamp"), 13, desc="Stable photographic detail range")

    detail_c = g.lerp(g.const(1.,10),detail_c,g.lerp(g.const(.22,11),g.const(1.,11),relief,12),13,desc="Fade tiled luma, keep world noise")
    palette_detail = g.multiply(logic, detail_c, 12, out_a=("",), out_b=("",),
                                desc="Continuous linear palette * photographic luma detail")
    base_mix = g.lerp(raw_d, palette_detail, logic, 14, out_a=("",), out_b=("",), out_alpha=palette_out,
                      desc="Raw photo colour <-> continuous palette (cold/rock/scorch aware)")
    base_luma = g.dot(base_mix, luma_w, 14, out_a=("",), out_b=("RGB",), desc="Base colour luma before cap")
    luma_safe = g.max(base_luma, g.const(0.0001, 13, desc="Luma epsilon"), 15, desc="Safe luma")
    cap = g.scalar_param("MaxAlbedoLuma", SCALAR_PARAMS["MaxAlbedoLuma"], 13,
                         desc="Albedo luma ceiling; lowers snow/frost exposure (0.44)")
    # Soft highlight shoulder keeps detail on snow above the legacy hard cap.
    shoulder = g.max(g.subtract(luma_safe,g.multiply(cap,g.const(.72,13),14),15),g.const(0,14),16)
    cap_ratio = g.divide(cap,g.add(cap,g.multiply(shoulder,g.const(.76,14),15),16),17)
    cap_scale = g.min(cap_ratio, g.const(1.0, 14, desc="Never brighten"), 16, desc="Luma scale <= 1")
    capped = g.multiply(base_mix, cap_scale, 16, desc="Base colour with lowered snow exposure")
    base_final = g.saturate(capped, 17, desc="Final BaseColor")
    g.prop(base_final, MP.MP_BASE_COLOR, ("", "RGB"))

    # --- 5. Normal: real DX normal maps (sampler already decodes to -1..1; no second decode) ---
    def unit_normal(tex_node, label):
        # SAMPLERTYPE_NORMAL sample output is already the decoded tangent-space normal; normalise only.
        return g.normalize(tex_node, 9, out_a=("RGB",), desc=label)

    g_nt_near = unit_normal(tex_nodes[("Gravel", "N", "near")], "Gravel near normal (decoded by sampler)")
    g_nt_far = unit_normal(tex_nodes[("Gravel", "N", "far")], "Gravel far normal (decoded by sampler)")
    r_nt_near = unit_normal(tex_nodes[("Rock", "N", "near")], "Rock near normal (decoded by sampler)")
    r_nt_far = unit_normal(tex_nodes[("Rock", "N", "far")], "Rock far normal (decoded by sampler)")
    g_nt = g.normalize(g.lerp(g_nt_near, g_nt_far, mix_c, 11, desc="Gravel normal dual-scale"), 12,
                       desc="Gravel normal normalised")
    r_nt = g.normalize(g.lerp(r_nt_near, r_nt_far, mix_c, 11, desc="Rock normal dual-scale"), 12,
                       desc="Rock normal normalised")
    n_blend = g.normalize(g.lerp(g_nt, r_nt, logic, 13, out_alpha=rock_out, desc="Gravel/rock normal by continuous rock mask"),
                          14, desc="Blended tangent normal")

    cold_n = g.multiply(logic, g.const(0.16, 13), 14, out_a=cold_out, desc="Normal strength reduction on snow/frost")
    burn_n = g.multiply(logic, g.const(0.12, 13), 14, out_a=burn_out, desc="Normal strength reduction on ash/char")
    atten_sum = g.add(cold_n, burn_n, 15, desc="Normal attenuation sum")
    atten = g.subtract(g.const(1.0, 14, desc="Full normal strength"), atten_sum, 16, desc="Normal strength attenuation")
    n_param = g.scalar_param("NormalStrength", SCALAR_PARAMS["NormalStrength"], 14,
                             desc="Tangent XY scale before renormalisation (real fine-grain normals)")
    n_strength = g.multiply(g.multiply(n_param,g.const(1.92,14),15), atten, 17, desc="Effective normal strength")
    n_xy = g.mask(n_blend, True, True, False, False, 15, desc="Tangent XY")
    n_z = g.mask(n_blend, False, False, True, False, 15, desc="Tangent Z")
    n_strength = g.multiply(n_strength,g.lerp(g.const(.09,15),g.const(1.,15),relief,16),17)
    n_xy_s = g.multiply(n_xy, n_strength, 16, desc="Scaled tangent XY")
    n_vec = g.append(n_xy_s, n_z, 17, desc="Append scaled XY with original Z")
    n_final = g.normalize(n_vec, 18, desc="Final tangent normal")
    g.prop(n_final, MP.MP_NORMAL, ("",))

    # --- 6. Roughness from real R maps; dry clamp 0.30..0.96 ---
    g_r = g.lerp(tex_nodes[("Gravel", "R", "near")], tex_nodes[("Gravel", "R", "far")], mix_c, 9,
                 out_a=("R",), out_b=("R",), out_alpha=("",), desc="Gravel R dual-scale")
    r_r = g.lerp(tex_nodes[("Rock", "R", "near")], tex_nodes[("Rock", "R", "far")], mix_c, 9,
                 out_a=("R",), out_b=("R",), out_alpha=("",), desc="Rock R dual-scale")
    rough_raw = g.lerp(g_r, r_r, logic, 11, out_alpha=rock_out, desc="Roughness by continuous rock mask")
    rough_scale = g.scalar_param("RoughnessScale", SCALAR_PARAMS["RoughnessScale"], 10,
                                 desc="Roughness multiplier")
    rough_s = g.multiply(rough_raw, rough_scale, 12, desc="Scaled roughness")
    cold_r = g.multiply(logic, g.const(0.035, 13), 14, out_a=cold_out, desc="Dry frost/snow roughness add")
    burn_r = g.multiply(logic, g.const(0.045, 13), 14, out_a=burn_out, desc="Ash/char roughness add")
    rough_add = g.add(rough_s, g.add(cold_r, burn_r, 14, desc="Mask roughness adds"), 15, desc="Roughness + dry mask adds")
    wear = g.multiply(logic,g.const(.10,13),14,out_a=("SurfaceWear",))
    rough_add = g.subtract(rough_add,wear,15)
    rough_lo = g.max(rough_add, g.const(0.30, 14, desc="Roughness lower clamp"), 16, desc="Roughness >= 0.30")
    rough_final = g.min(rough_lo, g.const(0.96, 15, desc="Roughness upper clamp"), 17, desc="Roughness <= 0.96")
    g.prop(rough_final, MP.MP_ROUGHNESS, ("",))

    # --- 7. Dry dielectric specular ---
    spec = g.const(0.32, 15, desc="Dry ground dielectric specular (0.32)")
    g.prop(spec, MP.MP_SPECULAR, ("",))

    mel.layout_material_expressions(mat)
    mel.recompile_material(mat)
    try:
        mat.post_edit_change()
    except Exception:
        pass

    params = _validate_parameters(mat, mel)
    if not {"RouteDistance","MeadowSoil"}.issubset(params["texture_parameters"]):
        raise RuntimeError("Missing trail inputs")
    saved = eal.save_loaded_asset(mat, False)
    if saved is False:
        raise RuntimeError("save_loaded_asset failed for %s" % path_only)

    num_expr = int(mel.get_num_material_expressions(mat))
    log("material built: %s (%d expressions, 14 texture samples, 3 world noises, 1 custom palette, pin fallbacks=%d)"
        % (path_only, num_expr, g.fallback_pins))
    info = {
        "asset_path": path_only,
        "object_path": MAT_OBJECT_PATH,
        "status": "created",
        "rebuilt": False,
        "reused_existing": False,
        "expression_count": num_expr,
        "texture_samples": 14,
        "noise_nodes": 3,
        "custom_palette_nodes": 1,
        "pin_resolution_fallbacks": g.fallback_pins,
        "texture_parameters": params["texture_parameters"],
        "scalar_parameters": params["scalar_parameters"],
        "vector_parameters": params["vector_parameters"],
        "scalar_defaults": dict(SCALAR_PARAMS),
        "uv_specs": UV_SPECS,
        "macro_far_weight": MACRO_MIX,
        "noise_specs": NOISE_SPECS,
        "roughness_clamp": [0.30, 0.96],
        "specular": 0.32,
        "luma_cap_default": SCALAR_PARAMS["MaxAlbedoLuma"],
        "vertex_color_channels": {
            "R": "cold/frost/snow (0 warm soil .. 1 snow)",
            "G": "rock weight (0 gravel .. 1 rock)",
            "B": "scorch weight (0 none .. 1 scorched core)",
            "A": "rock strata tone / burn ash tone",
            "srgb_conversion": False,
        },
        "luma_reference": {"Gravel": GRAVEL_REF_LUMA, "Rock": ROCK_REF_LUMA},
    }
    return mat, info


# ----------------------------------------------------------------------------
# Entry
# ----------------------------------------------------------------------------
def run(report):
    surface_next_dir = _surface_next_dir()
    report["surface_next_dir"] = str(surface_next_dir)
    try:
        report["engine_version"] = unreal.SystemLibrary.get_engine_version()
    except Exception:
        report["engine_version"] = "unknown"

    eal = unreal.EditorAssetLibrary
    textures, tex_info = load_existing_textures(eal)
    report["textures"] = tex_info
    report["texture_policy"] = "existing PBR and PN assets read-only; one G8 route field"

    asset_tools = unreal.AssetToolsHelpers.get_asset_tools()
    mat, mat_info = build_or_reuse_material(asset_tools, textures)
    if mat is None:
        raise RuntimeError("Material creation/reuse failed for %s" % MAT_OBJECT_PATH)
    report["material"] = mat_info

    loaded = eal.load_asset(MAT_DEST + "/" + MAT_NAME)
    if loaded is None:
        raise RuntimeError("Material asset missing after save: %s" % (MAT_DEST + "/" + MAT_NAME))
    report["material_object_path"] = MAT_OBJECT_PATH
    old_mat_path = "/Game/Chaoge/Surface/Materials/M_ChaogeTerrain_PBR"
    report["existing_old_material_touched"] = False
    report["existing_old_material_present"] = bool(eal.does_asset_exist(old_mat_path))
    log("SUCCESS: %s ready (%s); old %s untouched; 6 textures untouched"
        % (MAT_OBJECT_PATH, mat_info.get("status", "ok"), old_mat_path))


def main():
    report = {
        "schema": 1,
        "generated_at_utc": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "script": "Scripts/import_yanyun_terrain_ue.py",
        "status": "running",
    }
    try:
        run(report)
        report["status"] = "ok"
    except Exception as exc:
        report["status"] = "failed"
        report["error"] = str(exc)
        report["traceback"] = traceback.format_exc()
        try:
            unreal.log_error("[ChaogeSurfaceNext] FAILED: " + str(exc))
            unreal.log_error(report["traceback"])
        except Exception:
            pass
        raise
    finally:
        try:
            out_dir = Path(report.get("surface_next_dir") or _surface_next_dir())
            (out_dir / "import_report_frost_plain.json").write_text(
                json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        except Exception as write_exc:
            try:
                unreal.log_warning("[ChaogeSurfaceNext] could not write import_report_frost_plain.json: %s" % write_exc)
            except Exception:
                pass


if __name__ == "__main__":
    main()

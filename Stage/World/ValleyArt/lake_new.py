# -*- coding: utf-8 -*-
# UE 5.9 常驻 Python：构建 M_ChaogeLakeDeep（不运行、不修改旧材质 M_ChaogeLakeWind）。
# 输入：/Game/Chaoge/SurfaceNext/Textures/T_LakeRipples_N（无缝切线空间水波法线）
# 顶点色：R = 水深 / 3m（饱和），G = 岸边权重（岸边为 1），B = 噪声，A = 1
# 动态参数：Color（Vector，冷水散射色/水面暗色基调）、RippleStrength（Scalar，风纹强度）

import unreal as u

ROOT = '/Game/Chaoge/SurfaceNext/Materials'
NAME = 'M_ChaogeLakeDeep'
RIPPLE_PATH = '/Game/Chaoge/SurfaceNext/Textures/T_LakeRipples_N'
DEFAULT_COLOR = u.LinearColor(0.020, 0.120, 0.170, 1.0)   # 冷山湖：深蓝绿
ABSORPTION = u.LinearColor(0.480, 0.140, 0.085, 1.0)     # 1/m：红光吸收最强
WATER_BASE_SCALE = 0.070                                 # 水面 BaseColor 保持很暗，靠 SLW 反射/散射显色
SPECULAR_F0_SCALE = 0.260                                # IOR 1.333 对应 F0≈0.021
ROUGHNESS_MIN = 0.050
ROUGHNESS_DEEP_ADD = 0.020
ROUGHNESS_NOISE_ADD = 0.042                              # 粗糙度范围约 0.050~0.112，抑制镜面大白斑
DEPTH_MIN_SCALE = 0.060                                  # R=0 时近岸几乎完全透明
SHORE_COEFF_SCALE = 0.720                                # G=1 时进一步降低近岸散射/吸收

# 四层同一张法线贴图，不同尺度、不同传播方向；权重和为 1。
# (标签, 每厘米 UV 缩放, 漂移方向 UV/s, 权重)
RIPPLE_LAYERS = (
    ('MacroSwell', 0.00085, (0.0100, -0.0045), 0.28),   # 约11.8m大涌，缓慢东南向
    ('CrossWind',  0.00225, (-0.0220, 0.0380), 0.34),   # 约4.4m风浪，与涌浪大角度交叉
    ('FineRipple', 0.00620, (0.0850, 0.0300), 0.25),    # 约1.6m细浪，与主风浪明显错向
    ('Capillary',  0.01450, (-0.1400, -0.0750), 0.13),  # 约0.7m毛细风纹，低权重防闪烁
)

me = u.MaterialEditingLibrary
eal = u.EditorAssetLibrary


def node(kind, x, y, **props):
    n = me.create_material_expression(
        material, getattr(u, 'MaterialExpression' + kind), x, y
    )
    if n is None:
        raise RuntimeError('无法创建材质节点: ' + kind)
    for key, value in props.items():
        n.set_editor_property(key, value)
    return n


def link(src, dst, dst_pin='', src_pin=''):
    ok = me.connect_material_expressions(src, src_pin, dst, dst_pin)
    if not ok:
        raise RuntimeError('节点连接失败: %s[%s] -> %s[%s]' % (src, src_pin, dst, dst_pin))


def pick_property(*names):
    for n in names:
        p = getattr(u.MaterialProperty, n, None)
        if p is not None:
            return p
    raise RuntimeError('当前引擎缺少材质属性: ' + ', '.join(names))


def output(expr, prop):
    ok = me.connect_material_property(expr, '', prop)
    if not ok:
        raise RuntimeError('材质输出连接失败: %s' % prop)


# 只创建/重建新资源；绝不加载或保存旧材质。
asset_path = ROOT + '/' + NAME
if eal.does_asset_exist(asset_path):
    material = eal.load_asset(asset_path)
else:
    material = u.AssetToolsHelpers.get_asset_tools().create_asset(
        NAME, ROOT, u.Material, u.MaterialFactoryNew()
    )
if not material or not isinstance(material, u.Material):
    raise RuntimeError('无法创建或载入新材质: ' + asset_path)

ripple_tex = u.load_asset(RIPPLE_PATH)
if ripple_tex is None:
    raise RuntimeError('缺少水波切线法线贴图: ' + RIPPLE_PATH)

# 原生 SingleLayerWater：必须是 Opaque，不使用 Translucent / SceneCapture / SceneColor 抓取。
me.delete_all_material_expressions(material)
material.set_editor_property('material_domain', u.MaterialDomain.MD_SURFACE)
material.set_editor_property('blend_mode', u.BlendMode.BLEND_OPAQUE)
material.set_editor_property('shading_model', u.MaterialShadingModel.MSM_SINGLE_LAYER_WATER)
material.set_editor_property('two_sided', False)

# ---------------------------------------------------------------------------
# 1) 世界空间 UV：四层不同尺度 + 不同方向风纹，全部使用同一张无缝法线
# ---------------------------------------------------------------------------
wp = node('WorldPosition', -3180, -300)
wp_xy = node('ComponentMask', -2980, -300, r=True, g=True, b=False, a=False)
link(wp, wp_xy)

weighted_layers = []
for i, (label, scale, (speed_x, speed_y), weight) in enumerate(RIPPLE_LAYERS):
    y = -520 + i * 215
    scale_uv = node('Multiply', -2780, y, const_b=scale)       # WorldPosition(cm XY) -> UV
    link(wp_xy, scale_uv, 'A')

    pan = node('Panner', -2580, y, speed_x=speed_x, speed_y=speed_y)
    link(scale_uv, pan, 'Coordinate')

    sample = node(
        'TextureSample', -2380, y,
        texture=ripple_tex,
        sampler_type=u.MaterialSamplerType.SAMPLERTYPE_NORMAL,
    )
    link(pan, sample, 'UVs')

    layer = node('Multiply', -2110, y, const_b=weight)
    link(sample, layer, 'A', 'RGB')
    weighted_layers.append(layer)

sum_01 = node('Add', -1870, -420)
link(weighted_layers[0], sum_01, 'A')
link(weighted_layers[1], sum_01, 'B')

sum_23 = node('Add', -1870, -255)
link(weighted_layers[2], sum_23, 'A')
link(weighted_layers[3], sum_23, 'B')

sum_all = node('Add', -1660, -340)
link(sum_01, sum_all, 'A')
link(sum_23, sum_all, 'B')

# Normal sampler returns signed XY. Scale slopes once and reconstruct Z.
avg_rg = node('ComponentMask', -1460, -340, r=True, g=True, b=False, a=False)
link(sum_all, avg_rg)

# 编码法线 RG 以 0.5 为中心；解码后乘 RippleStrength，Z 直接取 1 再归一化，
# 保证任何顶点/帧率下法线稳定，不出现平法线整片镜面高光。


ripple_strength = node(
    'ScalarParameter', -1250, -205,
    parameter_name='RippleStrength',
    default_value=0.64,
)
strength_mul = node('Multiply', -1030, -350)
link(avg_rg, strength_mul, 'A')
link(ripple_strength, strength_mul, 'B')



normal_z = node('Constant', -820, -200, r=1.0)
normal_xyz = node('AppendVector', -600, -300)
link(strength_mul, normal_xyz, 'A')
link(normal_z, normal_xyz, 'B')

normal_final = node('Normalize', -380, -300)
link(normal_xyz, normal_final)
output(normal_final, pick_property('MP_NORMAL'))

# ---------------------------------------------------------------------------
# 2) 顶点色：R 水深、G 岸边权重、B 噪声
# ---------------------------------------------------------------------------
vertex_color = node('VertexColor', -2220, 420)

depth_r = node('ComponentMask', -1980, 360, r=True, g=False, b=False, a=False)
link(vertex_color, depth_r)

shore_g = node('ComponentMask', -1980, 500, r=False, g=True, b=False, a=False)
link(vertex_color, shore_g)

noise_b = node('ComponentMask', -1980, 640, r=False, g=False, b=True, a=False)
link(vertex_color, noise_b)

# 浅水/近岸光学系数大幅降低：R 从 0→1 时系数 0.06→1.0；G=1 再额外衰减到 0.72。
# 这样既让近岸清透见底，又让深水区按真实吸收/散射呈冷蓝绿色。
depth_factor = node(
    'LinearInterpolate', -1720, 330,
    const_a=DEPTH_MIN_SCALE, const_b=1.0,
)
link(depth_r, depth_factor, 'Alpha')

shore_factor = node(
    'LinearInterpolate', -1720, 510,
    const_a=1.0, const_b=SHORE_COEFF_SCALE,
)
link(shore_g, shore_factor, 'Alpha')

coefficient_scale = node('Multiply', -1480, 420)
link(depth_factor, coefficient_scale, 'A')
link(shore_factor, coefficient_scale, 'B')

# ---------------------------------------------------------------------------
# 3) 水体：Color 动态参数决定冷水散射色；吸收偏红，深水自然转冷蓝绿
# ---------------------------------------------------------------------------
tint = node(
    'VectorParameter', -1720, -700,
    parameter_name='Color',
    default_value=DEFAULT_COLOR,
)

scatter = node('Multiply', -1160, -640)
link(tint, scatter, 'A')
link(coefficient_scale, scatter, 'B')

absorb_color = node('Constant3Vector', -1480, -560, constant=ABSORPTION)
absorb = node('Multiply', -1160, -480)
link(absorb_color, absorb, 'A')
link(coefficient_scale, absorb, 'B')

water=node('SingleLayerWaterMaterialOutput',-440,370)
for source,pin in [(scatter,'ScatteringCoefficients'),(absorb,'AbsorptionCoefficients')]:
    per_cm=node('Multiply',-760,320 if source==scatter else 450,const_b=.01)
    link(source,per_cm,'A')
    link(per_cm,water,pin)
link(node('Constant',-710,620,r=.12),water,'PhaseG')
output(node('Constant',-560,760,r=.035),pick_property('MP_OPACITY'))

base_color = node('Multiply', -380, -620, const_b=WATER_BASE_SCALE)
link(tint, base_color, 'A')
output(base_color, pick_property('MP_BASE_COLOR'))

metallic = node('Constant', -380, -470, r=0.0)
output(metallic, pick_property('MP_METALLIC'))

# 水的真实 F0≈0.021；不要抬高到 0.5，避免掠射时大片泛白。
specular = node('Constant', -380, -390, r=SPECULAR_F0_SCALE)
output(specular, pick_property('MP_SPECULAR'))

# 粗糙度：0.050 + (1-G)*0.020 + B*0.042，恒 >= 0.050。
# 岸边更平静，深水及噪声高频处稍粗糙；配合细碎法线打散反射，防大白斑。
one_minus_shore = node('OneMinus', -1720, 690)
link(shore_g, one_minus_shore)

deep_rough_add = node('Multiply', -1490, 690, const_b=ROUGHNESS_DEEP_ADD)
link(one_minus_shore, deep_rough_add, 'A')

noise_rough_add = node('Multiply', -1490, 820, const_b=ROUGHNESS_NOISE_ADD)
link(noise_b, noise_rough_add, 'A')

rough_base = node('Add', -1220, 740, const_b=ROUGHNESS_MIN)
link(deep_rough_add, rough_base, 'A')

roughness = node('Add', -1000, 760)
link(rough_base, roughness, 'A')
link(noise_rough_add, roughness, 'B')
output(roughness, pick_property('MP_ROUGHNESS'))

# Color Scale Behind Water 固定 1.0：近岸清透不压黑背景，SLW 按水体透射率自然混合。
behind_water = node('Constant', -660, 520, r=1.0)
link(behind_water,water,'ColorScaleBehindWater')

# 仅做编辑器自动排版；失败不影响材质连接。
try:
    me.layout_material_expressions(material)
except Exception:
    pass

me.recompile_material(material)
eal.save_loaded_asset(material, False)
print('[Chaoge] Built %s (old M_ChaogeLakeWind untouched)' % material.get_path_name())


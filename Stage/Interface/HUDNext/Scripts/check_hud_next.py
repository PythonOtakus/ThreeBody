#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Stage/Interface/HUDNext 可复现离线校验（只读工程；不启动 UE、不编译、不改 Source/Config/Content/Tools）。

用法（在工程根目录）：
  python Stage/Interface/HUDNext/Scripts/check_hud_next.py
  python Stage/Interface/HUDNext/Scripts/check_hud_next.py --report Stage/Interface/HUDNext/Docs/check_report.json
  python Stage/Interface/HUDNext/Scripts/check_hud_next.py --preview Stage/Interface/HUDNext/Docs/preview

检查分为：
  A 交付物 / 基线哈希 / 编码 / 补丁一致性（并在基线与现用 Source 一致时执行只读 git apply --check）
  B Live Coding 安全边界（不改头文件/反射/静态数据/形状图集/字体或贴图创建次数）
  C API 契约（只调用 GameMode/Character/Controller 既有只读接口；舆图命中几何函数逐字未改）
  D 键位与关键信息保留（原有操作、状态、火塘/巨摆/观星/求援/结局文案）
  E 字形覆盖（HUD 运行时实际加载的微软雅黑 + 引擎 DroidSansFallback/Roboto 回退）
  F 真实文案驱动：行内键帽分词、目标进度解析、字幕连续过渡状态机、字幕均衡换行
  G 版面审计：1024×576 → 2560×1080 等 7 种分辨率 × 多种极端状态的矩形不重叠/不越界/不溢字
  H 可选离线示意图（Pillow；图下明确标注非 UE 实机截图）

所有结果仅为离线校验；真实 UE 运行、编译、画面与性能仍需集成会话实测。
"""
import argparse
import difflib
import glob
import hashlib
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.dont_write_bytecode = True
sys.path.insert(0, HERE)
import hud_layout_model as LM  # noqa: E402

FILES = {
    'cpp': 'Source/ThreeBody/ThreeBodyHUD.cpp',
    'inl': 'Source/ThreeBody/ThreeBodyHUDLook.inl',
    'hdr': 'Source/ThreeBody/ThreeBodyHUD.h',
}
BASELINE_SHA = {
    'cpp': '20bb174c42886d16a368b8637c54e52c60d989968495deed6797e4563abce1cc',
    'inl': '9c495d9c92d866dad2f6ddb3c10b0f12bcb67f9087eaaa9346fc2c182efa6b23',
    'hdr': '9e6962540a5e0221e1cd849b01ae2c4f50bc63cd90d2da907dfaa5aa9b191f70',
}
EXPECTED_OVERLAY_FILES = [
    'Overlay/Source/ThreeBody/ThreeBodyHUD.cpp',
    'Overlay/Source/ThreeBody/ThreeBodyHUDLook.inl',
]
PATCH_REL = 'Patches/ThreeBodyHUD_HUDNext.patch'

# ---------------------------------------------------------------------------
# 真实文案测试集（取自 Source/ThreeBody/ThreeBodyGameMode.cpp、ThreeBodyGameModeBox.inl）
# ---------------------------------------------------------------------------
PROMPT_CASES = [
    ('与周文王交谈并同行（E）', ['E']),
    ('与周文王交谈（E）', ['E']),
    ('细看木箱 · 卸下肩带（E）', ['E']),
    ('卸下另一边肩带，木箱落稳（E）', ['E']),
    ('扳开箱门铜扣（E）', ['E']),
    ('掀开箱门，露出五层方格（E）', ['E']),
    ('观察五层流沙（E）', ['E']),
    ('对准五层流沙，记下此刻曙光的方向（E）', ['E']),
    ('对照箱沿旧方位与侧后新亮光（E）', ['E']),
    ('再引出侧后亮光，对照旧方位（E）', ['E']),
    ('听周文王与追随者谈五层流沙（E）', ['E']),
    ('回看日志里的旧曙光与新亮光（E）', ['E']),
    ('重看五层流沙与旧方位记录（E）', ['E']),
    ('正在卸下右肩带…', []),
    ('正在卸下另一边肩带，木箱落稳…', []),
    ('正在扳开铜扣…', []),
    ('正在掀开箱门…', []),
    ('五层流沙正逐层漏下…（可小幅转动视角，稍候再记曙光）', []),
    ('细沙正在流动…（可小幅转动视角）', []),
    ('稍候…', []),
    ('留意侧后方… 亮光正移向木箱', []),
    ('听同伴把话说完…', []),
    ('先听完最后一句…', []),
    ('飞行观景中 · 按 V 返回角色', ['V']),
    ('观测中… 保持站立', []),
    ('王宫矮门 · 按 C 俯身，再按 E 进入', ['C', 'E']),
    ('俯身进入洞门 · 占卜验证 1/6（E）', ['E']),
    ('俯身进入洞门 · 占卜验证 6/6（E）', ['E']),
    ('回望洞门内的火光（E）', ['E']),
    ('观测双星 · 第一次（E）', ['E']),
    ('观测双星 · 第二次（E）', ['E']),
    ('把皮卷卸入干仓广场（E）', ['E']),
    ('搬起皮卷（E）', ['E']),
    ('复苏浸泡湖岸的追随者（E）', ['E']),
    ('拾取碎柴（E）', ['E']),
    ('火星未落… 稍候再打第 1 次火（E）', ['E']),
    ('火星未落… 稍候再打第 3 次火（E）', ['E']),
    ('火镰第 1 次打火 · 只溅火星（E）', ['E']),
    ('火镰第 3 次打火 · 点燃引火物（E）', ['E']),
    ('营火需要 3 捆碎柴（当前 0/3）', []),
    ('营火需要 3 捆碎柴（当前 2/3）', []),
    ('放下蒙皮遮头（E）', ['E']),
    ('蒙皮遮头，减缓烈日灼晒（E）', ['E']),
]
OBJECTIVE_CASES = [
    ('A 灰白曙光：走近五层流沙木箱，按 E 细看并卸下右肩带。', (False, 0, 0)),
    ('A 灰白曙光：按 E 卸下另一边肩带，让木箱落稳。', (False, 0, 0)),
    ('A 灰白曙光：按 E 扳开木箱正面的铜扣。', (False, 0, 0)),
    ('A 灰白曙光：按 E 掀开箱门，露出五层方格。', (False, 0, 0)),
    ('A 灰白曙光：按 E 观察五层流沙逐层漏下。', (False, 0, 0)),
    ('A 灰白曙光：按 E 记下此刻第一次曙光的方向。', (False, 0, 0)),
    ('A 灰白曙光：按 E 对照箱沿旧方位与侧后新亮光。', (False, 0, 0)),
    ('A 灰白曙光：听周文王与追随者谈五层流沙，按 E 续句。', (False, 0, 0)),
    ('A 灰白曙光：五层流沙与两次光向已记入日志，可沿金线土路前往 B 枯树火场。', (False, 0, 0)),
    ('B 枯树火场：在枯树下拾取 3 捆碎柴（0/3，E），再到营火旁打火。', (True, 0, 3)),
    ('B 枯树火场：在枯树下拾取 3 捆碎柴（1/3，E），再到营火旁打火。', (True, 1, 3)),
    ('B 枯树火场：到营火旁按 E 打火（前两次只溅火星，第 3 次点燃；已打火 0/3）。', (False, 0, 0)),
    ('C 缩影岩：烈日下按 E 蒙皮遮头，进入岩影并停留 2 秒完成换影。', (False, 0, 0)),
    ('E 双星台地：在观测石台旁按 E 并保持静止，完成两次观测（0/2）。', (True, 0, 2)),
    ('E 双星台地：在观测石台旁按 E 并保持静止，完成两次观测（1/2）。', (True, 1, 2)),
    ('F–G：观察同步巨摆并穿过摆阵，抵达 G 王宫洞门。', (False, 0, 0)),
    ('G 王宫洞门：按 C 俯身靠近矮门，按 E 推进六段占卜验证（1/6）。', (True, 1, 6)),
    ('H 干仓湖岸：搬卷入仓（3/10），在湖边按 E 复苏追随者。', (True, 3, 10)),
    ('H 干仓湖岸：搬卷入仓（10/10），在湖边按 E 复苏追随者。', (True, 10, 10)),
    ('首章完成 · 可自由探索、继续搬完十捆皮卷、切天象或飞行观景。', (False, 0, 0)),
]
TOAST_CASES = [
    '朝歌之路 · 沿金线前往 B 枯树火场。M 地图 / T 天象 / V 飞行 / E 交互',
    '大太阳临空 · 热暴露上升：躲进缩影岩阴影，按 E 可蒙皮遮头。',
    '巨摆外环 · 13 座同步，8 秒一轮；留意摆球节律，按巡道绕行更安全。',
    '第 3 次打火点燃引火物！转身背火、按 C 蹲下或到背风侧（火堆东南）回暖更快',
    '占卜验证完成 · 浸泡湖解冻，前往 H 干仓湖岸复苏追随者。',
    '追随者已复苏 · 长夜降临（第 137 号文明，四十八年）',
    '飞行观景 · WASD 平移 / 空格上升 / C 下降 / Shift 加速 / V 返回',
    '皮卷已入仓 · 解锁 H↔F 运卷道（地图白点线）',
    '已用蒙皮遮头：烈日下热暴露 +3/s（阴影中仍会下降）',
]
CHRONICLE_CASES = [
    'A 灰白曙光：两串脚印伸向东北方的枯树，远处有雷声。',
    'A 灰白曙光：周文王身旁立着半人高的五层流沙木箱，走近按 E 可逐步卸带开箱。',
    '周文王：『沙漏每翻一次八小时，三次为一天。别把太阳当成方位。』',
    '追随者：『低岩只遮得住一面。太阳爬过岩顶前，先选好新的影子。』',
    '三捆碎柴已在手：回到营火旁按 E 打火（前两次只溅火星，第三次点燃）。',
    '火镰第 2 次打火：火星一闪即灭——只差最后一次！',
    '枯树下的营火重新燃起，暖意驱散了寒气。周文王摊开皮卷。',
    '占卜已验证：长恒纪元三年九个月；浸泡令已下。前往 H 湖岸。',
    '你扶起追随者。八夜之后，三颗飞星挂在没有日出的天空。',
    '第 137 号文明的长夜，将持续四十八年。',
    '石球擦过身体：号子、绳响与摆锤同相，冲击尘浪把你推了回来。',
]

REQUIRED_KEY_TEXTS = [
    'WASD 移步 · Shift 奔跑 · 空格 跳/升 · C 俯/降 · E 交互 · R 鱼干 · 鼠标 视角 · 滚轮 缩放 · T 天象 · V 飞行',
    'M / Tab 舆图 · 1-8 传送 · 左键 点选 · H 隐界 · Esc 合图',
    'M / Tab / Esc 合图 · 点击圆标或行路索引传送',
    '数字键 1-8 可直达地标 · 悬停查看地点',
    '飞行观景 · 按 V 落地',
    '按 E 打火 · 第 3 次点燃',
    '再加速：按 C 蹲下',
    'M',
    'Tab',
    'Esc',
]
REQUIRED_SEMANTIC_TEXTS = [
    '朝歌之路 · 地标 %d / %d',
    '朝歌之路 · 地标',
    '当前目标',
    '已访 %d/%d · 海拔 +%.0f m',
    '海拔 +%.0f m · 已访 %d / %d',
    '同伴同行',
    '体温',
    '热暴露',
    '失温求援 · 立即取暖',
    '灼热 · 速寻岩影',
    '岩影 · 热暴露下降',
    '蒙皮遮头 · 烈日 +3/s',
    '烈日 · 热暴露上升',
    '寒夜 · 留意体温',
    '蓝日 · 气候温和',
    '暮色 · 气候平稳',
    '鱼干 %d',
    '碎柴 %d/%d',
    '皮卷 搬运中',
    '皮卷 未持',
    'B 枯树火塘',
    '引火物未燃',
    '火星刚溅起 · 引火物未燃',
    '火星已起 · 引火物未燃',
    '营火已燃 · 火势渐旺',
    '营火已燃 · 回暖中',
    '打火 %d/%d',
    '碎柴不足 · 先拾满 3 捆',
    '火星未落 · 稍候再打',
    '西北风 → 东南',
    '前两次只溅火星，第 3 次点燃',
    '碎柴不足：先在枯树下按 E 拾柴（需 3 捆）',
    '打火后：背火 / 蹲下 / 背风可叠加回暖 · 背风面在东南侧',
    '再加速：挪步转身背对火堆',
    '再加速：移到火堆东南侧背风',
    '已达最佳回暖：背火 + 蹲下 + 背风',
    '失温求援',
    '近火源取暖，或按 R 进食',
    '观星定盘 · 保持伫立',
    '巨摆律 · 十三座同相',
    '距中线 %.1f 秒',
    '危险 · 摆球过中线，退至巡道',
    '安全间隙 · 目标至少 2.2 秒',
    '长夜纪事 · 第 137 号文明 · 四十八年',
    '下一处 · ',
    '八处已访 · 自由探索',
    '朝歌舆图',
    '行路索引',
    '点击传送',
    '下一处',
    '身在此处',
    '已访',
    '未访',
    '隐界',
]
# 文本会被拆分的旧单行（语义已保留在新分段中）
REQUIRED_SPLIT_EQUIVALENTS = [
    ('失温求援 %.1f 秒 · 近火源取暖或按 R 进食', ['失温求援', '近火源取暖，或按 R 进食', '%.1f', '秒']),
    ('观星定盘 · 保持伫立  %d%%', ['观星定盘 · 保持伫立', '%d%%']),
    ('朝歌之路 · 已访 %d/%d · 海拔 +%.0f m', ['已访 %d/%d · 海拔 +%.0f m', '朝歌之路 · 地标']),
]

UNCHANGED_FUNCTIONS = [
    'MakeMapLayout', 'MapToSheet', 'RegionAtMouse', 'DrawLakeOutline', 'DrawMapRoute',
    'DrawMapBackdrop', 'DrawMapFrame', 'DrawMapLegend', 'DrawMapEnvironmentLabels',
    'DrawMapPlayerMarker', 'DrawMapOrientation', 'ComputeMapLayout', 'MapPoint', 'HitTestMap',
]
NON_READONLY_GM = {'Interact', 'CycleSky', 'SetSky', 'UseRation', 'TeleportToRegion', 'ToggleHud', 'SetToast'}
HUD_MEMBERS = [
    'MapTexture', 'bTriedMapTexture', 'LastFrameSeconds', 'LastDeltaSeconds', 'AnimTime', 'NormalAlpha',
    'MapAlpha', 'ToastAge', 'ToastAlpha', 'LastToastRemaining', 'LastToastText', 'RegionBannerAge', 'LastRegion',
    'PromptAlpha', 'ObserveAlpha', 'PendulumAlpha', 'RescueAlpha', 'ObjectivePulse', 'JournalPulse',
    'LastObjectiveText', 'LastJournalLine', 'ShownPromptText', 'RegionHover', 'WrapCache',
]


# ---------------------------------------------------------------------------
# helpers
# ---------------------------------------------------------------------------
def sha256_bytes(data):
    return hashlib.sha256(data).hexdigest()


def read_bytes(path):
    with open(path, 'rb') as f:
        return f.read()


def read_text(path):
    return io.open(path, encoding='utf-8-sig').read()


def mask_cpp(src):
    """把注释与字符串/字符字面量替换为空格（保留长度与换行），便于括号匹配与关键字扫描。"""
    out = list(src)
    n = len(src)
    i = 0
    while i < n:
        c = src[i]
        if c == '/' and i + 1 < n and src[i + 1] == '/':
            while i < n and src[i] != '\n':
                out[i] = ' '
                i += 1
            continue
        if c == '/' and i + 1 < n and src[i + 1] == '*':
            out[i] = ' '
            out[i + 1] = ' '
            i += 2
            while i + 1 < n and not (src[i] == '*' and src[i + 1] == '/'):
                if src[i] != '\n':
                    out[i] = ' '
                i += 1
            if i + 1 < n:
                out[i] = ' '
                out[i + 1] = ' '
                i += 2
            continue
        if c == '"':
            out[i] = ' '
            i += 1
            while i < n:
                if src[i] == '\\' and i + 1 < n:
                    out[i] = ' '
                    if src[i + 1] != '\n':
                        out[i + 1] = ' '
                    i += 2
                    continue
                if src[i] == '"':
                    out[i] = ' '
                    i += 1
                    break
                if src[i] != '\n':
                    out[i] = ' '
                i += 1
            continue
        if c == "'":
            out[i] = ' '
            i += 1
            while i < n:
                if src[i] == '\\' and i + 1 < n:
                    out[i] = ' '
                    out[i + 1] = ' '
                    i += 2
                    continue
                if src[i] == "'":
                    out[i] = ' '
                    i += 1
                    break
                if src[i] != '\n':
                    out[i] = ' '
                i += 1
            continue
        i += 1
    return ''.join(out)


def balance_ok(src):
    m = mask_cpp(src)
    stack = []
    pairs = {')': '(', '}': '{', ']': '['}
    line = 1
    for ch in m:
        if ch == '\n':
            line += 1
        elif ch in '({[':
            stack.append((ch, line))
        elif ch in ')}]':
            if not stack or stack[-1][0] != pairs[ch]:
                return False, 'mismatch %r at line %d' % (ch, line)
            stack.pop()
    if stack:
        return False, 'unclosed %r at line %d' % stack[-1]
    return True, ''


def extract_function(src, name):
    """按括号匹配提取函数定义文本（含签名与函数体）；找不到返回 None。"""
    m = mask_cpp(src)
    for match in re.finditer(r'\b' + re.escape(name) + r'\s*\(', m):
        # 先找配对的参数表右括号，再找函数体 {
        i = match.end() - 1
        depth = 0
        j = i
        while j < len(m):
            if m[j] == '(':
                depth += 1
            elif m[j] == ')':
                depth -= 1
                if depth == 0:
                    break
            j += 1
        if j >= len(m):
            continue
        k = j + 1
        while k < len(m) and m[k] in ' \t\r\n':
            k += 1
        # 允许 const / override / 尾置返回等少量修饰
        tail = m[k:k + 40]
        if not (tail.startswith('{') or re.match(r'(const|override|noexcept|->[^\{]+)\s*\{', tail)):
            continue
        brace_pos = m.find('{', k)
        if brace_pos < 0 or brace_pos - k > 80:
            continue
        depth = 0
        e = brace_pos
        while e < len(m):
            if m[e] == '{':
                depth += 1
            elif m[e] == '}':
                depth -= 1
                if depth == 0:
                    e += 1
                    break
            e += 1
        raw = src[match.start():e]
        # 去除注释后比较更稳定
        return re.sub(r'\s+', ' ', raw).strip()
    return None


def static_decls(src):
    m = mask_cpp(src)
    out = []
    for match in re.finditer(r'\bstatic\b', m):
        seg = m[match.start():match.start() + 160]
        seg = re.split(r'[;{]', seg, maxsplit=1)[0]
        out.append(' '.join(seg.split()))
    return out


def extract_text_literals(src):
    return [m.group(1) for m in re.finditer(r'TEXT\("((?:[^"\\]|\\.)*)"\)', src)]


def load_cmap(path, font_number=0):
    try:
        from fontTools.ttLib import TTFont, TTCollection
    except Exception as e:
        return None, 'fontTools missing: %s' % e
    try:
        if path.lower().endswith('.ttc'):
            coll = TTCollection(path)
            font = coll.fonts[min(font_number, len(coll.fonts) - 1)]
        else:
            font = TTFont(path)
        cps = set()
        for table in font['cmap'].tables:
            if table.isUnicode():
                cps.update(table.cmap.keys())
        return cps, ''
    except Exception as e:
        return None, str(e)


def find_engine_fonts(root, explicit=None):
    cands = []
    if explicit:
        cands.append(explicit)
    env = os.environ.get('THREEBODY_UE_ROOT')
    if env:
        cands.append(env)
    cands += [r'E:\DevTools\UE_5.9', r'C:\Program Files\Epic Games\UE_5.9', r'D:\Epic Games\UE_5.9']
    # 从日志里找引擎根（只读）
    log_path = os.path.join(root, 'Saved', 'Logs', 'ThreeBody.log')
    if os.path.exists(log_path):
        try:
            txt = read_text(log_path) if False else io.open(log_path, encoding='utf-8', errors='ignore').read()
            m = re.search(r'([A-Za-z]:[/\\][^\s\'"]*?UE_5\.9)[/\\]Engine', txt)
            if m:
                cands.append(m.group(1).replace('/', os.sep))
        except Exception:
            pass
    for c in cands:
        p = os.path.join(c, 'Engine', 'Content', 'Slate', 'Fonts', 'DroidSansFallback.ttf')
        if os.path.exists(p):
            return c
    return None


class Audit:
    def __init__(self):
        self.rows = []
        self.counts = {'PASS': 0, 'FAIL': 0, 'WARN': 0, 'SKIP': 0}

    def add(self, section, name, ok, detail='', warn=False, skip=False):
        if skip:
            status = 'SKIP'
        elif ok:
            status = 'PASS'
        elif warn:
            status = 'WARN'
        else:
            status = 'FAIL'
        self.counts[status] += 1
        self.rows.append({'section': section, 'name': name, 'status': status, 'detail': str(detail)[:500]})
        return ok

    def check(self, section, name, cond, detail='', warn=False):
        return self.add(section, name, bool(cond), detail, warn=warn)

    def skip(self, section, name, detail=''):
        return self.add(section, name, False, detail, skip=True)

    def warn(self, section, name, detail=''):
        return self.add(section, name, False, detail, warn=True)

    def section_summary(self):
        out = []
        secs = []
        for r in self.rows:
            if r['section'] not in secs:
                secs.append(r['section'])
        for s in secs:
            rs = [r for r in self.rows if r['section'] == s]
            out.append({
                'section': s, 'total': len(rs),
                'pass': sum(1 for r in rs if r['status'] == 'PASS'),
                'fail': sum(1 for r in rs if r['status'] == 'FAIL'),
                'warn': sum(1 for r in rs if r['status'] == 'WARN'),
                'skip': sum(1 for r in rs if r['status'] == 'SKIP'),
            })
        return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--root', default=os.path.abspath(os.path.join(HERE, '..', '..', '..', '..')))
    ap.add_argument('--report', default='')
    ap.add_argument('--preview', default='')
    ap.add_argument('--ue-root', default='')
    args = ap.parse_args()
    root = os.path.abspath(args.root)
    stage = os.path.join(root, 'Stage', 'Interface', 'HUDNext')
    au = Audit()
    t0 = time.time()

    # =====================================================================
    # A. 交付物 / 基线 / 编码 / 补丁
    # =====================================================================
    S = 'A-deliverables'
    base = {}
    over = {}
    for key, rel in FILES.items():
        bp = os.path.join(stage, 'Baseline', rel)
        op = os.path.join(stage, 'Overlay', rel) if key != 'hdr' else os.path.join(stage, 'Baseline', rel)
        au.check(S, 'baseline_exists:' + key, os.path.exists(bp), bp)
        if os.path.exists(bp):
            base[key] = read_bytes(bp)
            au.check(S, 'baseline_sha256:' + key, sha256_bytes(base[key]) == BASELINE_SHA[key],
                     sha256_bytes(base[key]))
    for key in ('cpp', 'inl'):
        rel = FILES[key]
        op = os.path.join(stage, 'Overlay', rel)
        au.check(S, 'overlay_exists:' + key, os.path.exists(op), op)
        if os.path.exists(op):
            over[key] = read_bytes(op)
            au.check(S, 'overlay_bom:' + key, over[key].startswith(b'\xef\xbb\xbf'))
            decoded = ''
            try:
                decoded = over[key].decode('utf-8-sig')
                au.check(S, 'overlay_utf8:' + key, True)
            except Exception as e:
                au.check(S, 'overlay_utf8:' + key, False, str(e))
            if b'\r\n' in over[key]:
                au.add(S, 'overlay_lf:' + key, False, 'CRLF found (baseline uses LF)', warn=True)
            else:
                au.check(S, 'overlay_lf:' + key, True)
            bal_ok, bal_msg = balance_ok(decoded)
            au.check(S, 'overlay_balanced:' + key, bal_ok, bal_msg)
    # 现用 Source 头文件与基线一致（本次不允许改头文件）
    live_hdr = os.path.join(root, FILES['hdr'])
    if os.path.exists(live_hdr):
        au.check(S, 'live_header_equals_baseline', sha256_bytes(read_bytes(live_hdr)) == BASELINE_SHA['hdr'],
                 'ThreeBodyHUD.h 不得改动；若被并行会话改动请人工核对')
    # Overlay 只允许 2 个源文件，无新资产
    ov_root = os.path.join(stage, 'Overlay')
    found_ov = []
    for dp, dn, fn in os.walk(ov_root):
        for f in fn:
            found_ov.append(os.path.relpath(os.path.join(dp, f), stage).replace('\\', '/'))
    found_ov.sort()
    au.check(S, 'overlay_only_allowed_files', found_ov == sorted(EXPECTED_OVERLAY_FILES), found_ov)
    # manifest 一致性（若存在）
    man_path = os.path.join(stage, 'Docs', 'manifest.json')
    if os.path.exists(man_path):
        try:
            man = json.loads(read_text(man_path))
            ok_hashes = True
            for key in ('cpp', 'inl'):
                rel = FILES[key]
                exp = man.get('overlay_sha256', {}).get(rel)
                if exp and exp != (sha256_bytes(over[key]) if key in over else None):
                    ok_hashes = False
            au.check(S, 'manifest_overlay_hashes_current', ok_hashes)
            au.check(S, 'manifest_baseline_hashes', all(man.get('baseline_sha256', {}).get(FILES[k]) == BASELINE_SHA[k] for k in ('cpp', 'inl', 'hdr')))
        except Exception as e:
            au.check(S, 'manifest_parse', False, str(e))
    else:
        au.warn(S, 'manifest_missing', 'Docs/manifest.json 不存在')
    # 补丁内容 = baseline → overlay 的统一 diff
    patch_path = os.path.join(stage, PATCH_REL)
    if os.path.exists(patch_path) and 'cpp' in over and 'inl' in over:
        def gen_patch():
            chunks = []
            for key in ('cpp', 'inl'):
                rel = FILES[key]
                a = base[key].decode('utf-8').splitlines(keepends=True)
                b = over[key].decode('utf-8').splitlines(keepends=True)
                d = difflib.unified_diff(a, b, fromfile='a/' + rel, tofile='b/' + rel, n=3)
                chunks.extend(list(d))
            txt = ''.join(chunks)
            if txt and not txt.endswith('\n'):
                txt += '\n'
            return txt
        expected_patch = gen_patch()
        actual_patch = read_bytes(patch_path).decode('utf-8')
        au.check(S, 'patch_matches_baseline_to_overlay', actual_patch.replace('\r\n', '\n') == expected_patch,
                 'patch sha256=' + sha256_bytes(read_bytes(patch_path)))
        # 只读 git apply --check（仅当现用 Source 恰好等于基线；否则只校验补丁文本）
        live_match = all(os.path.exists(os.path.join(root, FILES[k])) and
                         sha256_bytes(read_bytes(os.path.join(root, FILES[k]))) == BASELINE_SHA[k]
                         for k in ('cpp', 'inl', 'hdr'))
        if live_match:
            try:
                r = subprocess.run(['git', '-C', root, 'apply', '--check', patch_path],
                                   stdout=subprocess.PIPE, stderr=subprocess.PIPE)
                au.check(S, 'git_apply_check_on_project', r.returncode == 0,
                         (r.stderr or r.stdout).decode('utf-8', 'ignore').strip()[:240])
            except Exception as e:
                au.add(S, 'git_apply_check_on_project', False, 'git unavailable: %s' % e, warn=True)
        else:
            au.add(S, 'git_apply_check_on_project', False, '现用 Source 与基线不同（可能已有并行改动），跳过对现用工程的 apply --check；请用 install_hud_next.py 核对适用条件', warn=True)
    else:
        au.check(S, 'patch_exists', os.path.exists(patch_path), patch_path)

    cpp_txt = over['cpp'].decode('utf-8-sig') if 'cpp' in over else ''
    inl_txt = over['inl'].decode('utf-8-sig') if 'inl' in over else ''
    cpp_base = base['cpp'].decode('utf-8-sig') if 'cpp' in base else ''
    inl_base = base['inl'].decode('utf-8-sig') if 'inl' in base else ''
    cpp_code = mask_cpp(cpp_txt)
    inl_code = mask_cpp(inl_txt)
    cpp_base_code = mask_cpp(cpp_base)
    inl_base_code = mask_cpp(inl_base)
    all_txt = cpp_txt + '\n' + inl_txt
    all_code = cpp_code + '\n' + inl_code

    # =====================================================================
    # B. Live Coding 安全边界
    # =====================================================================
    S = 'B-live-coding'
    for nm, code in (('cpp', cpp_code), ('inl', inl_code)):
        bad = []
        for tok in ('UCLASS', 'USTRUCT', 'UENUM', 'UPROPERTY', 'UFUNCTION', 'GENERATED_BODY', 'GENERATED_UCLASS_BODY'):
            if re.search(r'\b' + tok + r'\b', code):
                bad.append(tok)
        au.check(S, 'no_reflection_macros:' + nm, not bad, bad)
        bad2 = [t for t in ('TObjectPtr', 'TStrongObjectPtr', 'FGCObject', 'FSlate', 'UMG', 'CreateWidget', 'RenderTarget', 'DrawMaterial', 'SlateCore') if re.search(r'\b' + t + r'\b', code)]
        au.check(S, 'no_new_framework_or_objects:' + nm, not bad2, bad2)
        au.check(S, 'no_new_or_delete:' + nm, not re.search(r'\bnew\s+|\bdelete\s+', code))
    # includes 不变
    inc = lambda s: re.findall(r'^\s*#include\s+[<"]([^>"]+)[>"]', s, re.M)
    au.check(S, 'cpp_includes_unchanged', inc(cpp_txt) == inc(cpp_base), set(inc(cpp_txt)) ^ set(inc(cpp_base)))
    au.check(S, 'inl_no_includes', inc(inl_txt) == [], inc(inl_txt))
    # 静态数据不新增
    st_base = static_decls(cpp_base) + static_decls(inl_base)
    st_over = static_decls(cpp_txt) + static_decls(inl_txt)
    au.check(S, 'static_declarations_unchanged', sorted(st_base) == sorted(st_over),
             {'base': st_base, 'overlay': st_over})
    # FUiAssets 布局不变（Shape[3] / 字体重载方式 / AddToRoot 次数）
    def extract_struct(src, name):
        m = mask_cpp(src)
        mm = re.search(r'\bstruct\s+' + name + r'\s*\{', m)
        if not mm:
            return None
        i = m.find('{', mm.start())
        depth = 0
        j = i
        while j < len(m):
            if m[j] == '{':
                depth += 1
            elif m[j] == '}':
                depth -= 1
                if depth == 0:
                    return re.sub(r'\s+', ' ', src[mm.start():j + 1]).strip()
            j += 1
        return None
    for st_name in ('FUiAssets', 'EUiShape'):
        if st_name == 'FUiAssets':
            au.check(S, 'FUiAssets_unchanged', extract_struct(inl_base, st_name) == extract_struct(inl_txt, st_name))
        else:
            pat = lambda s: re.search(r'enum class EUiShape.*?\};', s, re.S)
            a = pat(inl_base)
            b = pat(inl_txt)
            au.check(S, 'EUiShape_unchanged', bool(a and b and re.sub(r'\s+', ' ', a.group(0)) == re.sub(r'\s+', ' ', b.group(0))))
    for tok in ('AddToRoot', 'CreateTransient', 'LoadObject', 'GetDllExport'):
        au.check(S, 'count_unchanged:' + tok, cpp_txt.count(tok) + inl_txt.count(tok) == cpp_base.count(tok) + inl_base.count(tok),
                 '%d vs %d' % (cpp_txt.count(tok) + inl_txt.count(tok), cpp_base.count(tok) + inl_base.count(tok)))
    # FUI 只加方法，不加数据成员：简单检查关键既有成员仍在且类型未变（FUI 无新增数据字段）
    fui_base = extract_struct(inl_base, 'FUI') or ''
    fui_over = extract_struct(inl_txt, 'FUI') or ''
    # 提出以 ';' 结尾且不是函数的字段行做对比
    def fui_fields(s):
        fields = []
        for mm in re.finditer(r'([A-Za-z_][\w:<>\s\*&]*?\s+[A-Za-z_]\w*(?:\s*\[[^\]]*\])?)\s*;', s):
            sig = mm.group(1)
            if '(' in sig or sig.strip().startswith('return') or ' UFont' in sig or 'UCanvas' in sig or 'AHUD' in sig:
                continue
            fields.append(' '.join(sig.split()))
        return fields
    # 方法内也有局部变量分号，以上过滤不可靠；改为检查原字段文本逐项仍在
    for field in ('AHUD* Hud', 'UCanvas* Canvas', 'UFont* Font', 'UFont* FontBold', 'float SW', 'float SH', 'float U', 'float GAlpha', 'float Time', 'TMap<FString, TArray<FString>>* WrapCache', 'FUiAssets* Assets'):
        au.check(S, 'FUI_field_present:' + field, field in fui_over)
    # 新函数只在匿名命名空间与既有方法内；无新文件/静态成员
    au.check(S, 'hud_header_sha256', 'hdr' in base and sha256_bytes(base['hdr']) == BASELINE_SHA['hdr'])
    # Live Coding：所有新增自由函数位于匿名命名空间（include 点位于 namespace { 内）
    ns_pos = cpp_txt.find('namespace\n{')
    inc_pos = cpp_txt.find('#include "ThreeBodyHUDLook.inl"')
    au.check(S, 'look_included_in_anonymous_namespace', 0 <= ns_pos < inc_pos, (ns_pos, inc_pos))
    au.check(S, 'class_methods_defined_outside_namespace', 'AThreeBodyHUD::DrawHUD' in cpp_txt and 'AThreeBodyHUD::DrawNormalHud' in cpp_txt)

    # =====================================================================
    # C. API 契约与舆图命中几何
    # =====================================================================
    S = 'C-api-contract'
    gm_hdr_path = os.path.join(root, 'Source', 'ThreeBody', 'ThreeBodyGameMode.h')
    ch_hdr_path = os.path.join(root, 'Source', 'ThreeBody', 'ThreeBodyCharacter.h')
    pc_hdr_path = os.path.join(root, 'Source', 'ThreeBody', 'ThreeBodyPlayerController.h')
    hud_hdr_path = os.path.join(root, FILES['hdr'])
    for p in (gm_hdr_path, ch_hdr_path, pc_hdr_path, hud_hdr_path):
        au.check(S, 'header_exists:' + os.path.basename(p), os.path.exists(p))
    gm_hdr = read_text(gm_hdr_path) if os.path.exists(gm_hdr_path) else ''
    ch_hdr = read_text(ch_hdr_path) if os.path.exists(ch_hdr_path) else ''
    pc_hdr = read_text(pc_hdr_path) if os.path.exists(pc_hdr_path) else ''
    hud_hdr = read_text(hud_hdr_path) if os.path.exists(hud_hdr_path) else ''
    gm_calls = sorted(set(re.findall(r'\bGM->(\w+)\s*\(', all_code)))
    ch_calls = sorted(set(re.findall(r'\b(?:Hero|Pawn)->(\w+)\s*\(', all_code)))
    pc_calls = sorted(set(re.findall(r'\bPC->(\w+)\s*\(', all_code)))
    for name in gm_calls:
        au.check(S, 'GameMode_call_exists:' + name, bool(re.search(r'\b' + re.escape(name) + r'\s*\(', gm_hdr)))
    au.check(S, 'GameMode_readonly_only', not (set(gm_calls) & NON_READONLY_GM), set(gm_calls) & NON_READONLY_GM)
    actor_allowed = {'GetActorLocation', 'GetVelocity', 'IsHidden', 'SetActorHiddenInGame', 'GetWorld', 'GetFeetLocation', 'IsFlying', 'IsCrouchActive'}
    for name in ch_calls:
        exists = bool(re.search(r'\b' + re.escape(name) + r'\s*\(', ch_hdr)) or name in actor_allowed
        au.check(S, 'Character_call_exists:' + name, exists)
        au.check(S, 'Character_call_readonly:' + name, not name.startswith('Set') and name not in ('ToggleFly', 'ToggleCrouchAction', 'Jump', 'MoveForwardAxis', 'MoveRightAxis', 'ZoomCamera', 'TeleportToGroundCm', 'ApplyKnockback'))
    pc_allowed_extra = {'GetControlRotation', 'GetMousePosition', 'GetPawn', 'GetWorld', 'GetHUD'}
    for name in pc_calls:
        exists = bool(re.search(r'\b' + re.escape(name) + r'\s*\(', pc_hdr)) or name in pc_allowed_extra
        au.check(S, 'Controller_call_exists:' + name, exists)
        au.check(S, 'Controller_call_readonly:' + name, name not in ('OpenMap', 'CloseMap', 'SetControlRotation', 'SetViewTarget', 'SetViewTargetWithBlend'))
    for name in HUD_MEMBERS:
        au.check(S, 'HUD_member_exists:' + name, bool(re.search(r'\b' + re.escape(name) + r'\b', hud_hdr)))
    # 舆图命中/几何函数逐字未改
    for fn in UNCHANGED_FUNCTIONS:
        target = cpp_base if fn in cpp_base else inl_base
        src_base = cpp_base if fn in cpp_base else inl_base
        src_over = cpp_txt if fn in cpp_txt else inl_txt
        a = extract_function(src_base, fn)
        b = extract_function(src_over, fn)
        au.check(S, 'unchanged_function:' + fn, a is not None and a == b)
    au.check(S, 'map_hittest_shares_layout', all(tok in cpp_txt for tok in ('HitTestMap', 'MakeMapLayout(', 'RegionAtMouse(')))

    # =====================================================================
    # D. 键位与关键信息保留
    # =====================================================================
    S = 'D-semantics'
    for t in REQUIRED_KEY_TEXTS:
        au.check(S, 'key_text:' + t[:26], t in all_txt)
    for t in REQUIRED_SEMANTIC_TEXTS:
        au.check(S, 'semantic_text:' + t[:26], t in all_txt)
    for old, parts in REQUIRED_SPLIT_EQUIVALENTS:
        au.check(S, 'split_equivalent_parts:' + old[:20], all(p in all_txt for p in parts))
    # 关键行为代码标记
    for tok in ('IsHudHidden', 'HitTestMap', 'IsMapOpen', 'GetRescueRemaining', 'IsEndingSeen',
                'GetFireSpark01', 'GetFireStrikeLock01', 'GetFireIgniteBlend01', 'GetPendulumDanger01',
                'GetObserveProgress01', 'GetWarmth', 'GetHeat', 'GetVisitedMask', 'GetCurrentRegion',
                'GetJournalLine', 'GetControlRotation', 'RegionAtMouse'):
        au.check(S, 'logic_hook:' + tok, tok in all_txt)
    # 不允许新增玩法写入
    for tok in ('TeleportHero', 'SetActorLocation', 'SetSky(', 'Interact()', 'AddJournal(', 'SetToast(', 'ToggleHud('):
        au.check(S, 'no_gameplay_write:' + tok, tok not in all_code)

    # =====================================================================
    # E. 字形覆盖
    # =====================================================================
    S = 'E-glyphs'
    non_ascii = sorted(set(ch for ch in all_txt if ord(ch) > 127))
    cjk = [ch for ch in non_ascii if 0x4E00 <= ord(ch) <= 0x9FFF]
    au.check(S, 'non_ascii_charset_not_empty', len(non_ascii) > 100, '%d chars (%d CJK)' % (len(non_ascii), len(cjk)))
    sys_fonts = [('msyh.ttc', LM.FONT_REG, 0), ('msyhbd.ttc', LM.FONT_BOLD, 0)]
    for label, path, idx in sys_fonts:
        if not os.path.exists(path):
            au.add(S, 'system_font_exists:' + label, False, path, warn=True)
            continue
        cmap, err = load_cmap(path, idx)
        if cmap is None:
            au.add(S, 'cmap_load:' + label, False, err, skip=True)
            continue
        missing = [ch for ch in non_ascii if ord(ch) not in cmap]
        au.check(S, 'glyph_coverage:' + label, not missing, ''.join(missing))
    ue_root = find_engine_fonts(root, args.ue_root)
    if ue_root:
        fonts_dir = os.path.join(ue_root, 'Engine', 'Content', 'Slate', 'Fonts')
        droid_path = os.path.join(fonts_dir, 'DroidSansFallback.ttf')
        robin_paths = [os.path.join(fonts_dir, 'Roboto-Regular.ttf'), os.path.join(fonts_dir, 'Roboto-Medium.ttf')]
        dc, err = load_cmap(droid_path, 0)
        if dc is not None:
            missing_cjk = [ch for ch in cjk if ord(ch) not in dc]
            au.check(S, 'engine_fallback_covers_cjk', not missing_cjk, ''.join(missing_cjk))
            missing_non = [ch for ch in non_ascii if ord(ch) not in dc]
            au.check(S, 'engine_fallback_covers_punct', not missing_non, ''.join(missing_non))
        else:
            au.check(S, 'engine_fallback_cmap', False, err)
        rc = set()
        for rp in robin_paths:
            if os.path.exists(rp):
                c, e = load_cmap(rp, 0)
                if c:
                    rc |= c
        # ASCII 检查
        ascii_chars = sorted(set(ch for ch in all_txt if 32 <= ord(ch) < 127))
        miss_ascii = [ch for ch in ascii_chars if rc and ord(ch) not in rc]
        au.check(S, 'engine_roboto_covers_ascii', not miss_ascii, ''.join(miss_ascii))
        # 引擎 Roboto.uasset 仍引用 DroidSansFallback
        roboto_uasset = os.path.join(ue_root, 'Engine', 'Content', 'EngineFonts', 'Roboto.uasset')
        if os.path.exists(roboto_uasset):
            raw = read_bytes(roboto_uasset)
            au.check(S, 'engine_roboto_uasset_has_cjk_fallback', b'DroidSansFallback' in raw)
    else:
        au.skip(S, 'engine_fonts', '未找到 UE 5.9 引擎字体目录；可传 --ue-root')

    # =====================================================================
    # F. 文案驱动逻辑测试（镜像 C++ 算法 + C++ 源锚点）
    # =====================================================================
    S = 'F-text-logic'
    for prompt, expected_keys in PROMPT_CASES:
        runs = LM.build_prompt_runs(prompt)
        keys = [r[0] for r in runs if r[1]]
        au.check(S, 'prompt_keys:' + prompt[:18], keys == expected_keys, 'got=%s expected=%s' % (keys, expected_keys))
        plain = ''.join(r[0] for r in runs if not r[1])
        au.check(S, 'prompt_no_dup_E:' + prompt[:18], ('（E）' not in plain and '(E)' not in plain))
    for sent, expected in OBJECTIVE_CASES:
        got = LM.extract_objective_progress(sent)
        au.check(S, 'objective_progress:' + sent[:18], got == expected, 'got=%s expected=%s' % (got, expected))
    # C++ 源锚点：分词/进度/字幕状态机关键语句
    for anchor in ('BuildPromptRuns', 'IsInlineKeyChar', 'ExtractObjectiveProgress', 'WrapSubtitleBalanced',
                   'ToastAge = -0.00001f', 'ToastAge = ToastInSeconds', 'ToastCrossSeconds', 'ToastInSeconds',
                   'bOutFits', 'HudKeyHintsWidth', 'DrawWayfinder', 'DrawChronicle', 'DrawCrisisAtmosphere',
                   'DrawTracked', 'FindDeltaAngleDegrees', 'NextRegionByOrder', 'PickWaypointRegion'):
        au.check(S, 'cpp_anchor:' + anchor, anchor in all_txt)

    # 字幕连续过渡状态机：镜像 DrawHUD 的 Toast 状态推进并断言无闪烁/硬切
    class ToastSim:
        def __init__(self):
            self.age = 0.0
            self.last_text = ''
            self.last_rem = -1.0
            self.alpha = 0.0
        def step(self, now_text, rem, dt):
            self.alpha = 0.0
            if rem > 0.0 and now_text:
                burst = self.last_rem >= 0.0 and rem > self.last_rem + 0.25
                if now_text != self.last_text:
                    if not self.last_text:
                        self.last_text = now_text
                        self.age = 0.0
                    elif self.age >= 0.0 or burst:
                        self.age = -0.00001
                elif burst:
                    self.age = 0.0
                if self.age < 0.0:
                    self.age -= dt
                    if -self.age >= LM.TOAST_CROSS_SECONDS:
                        self.last_text = now_text
                        self.age = LM.TOAST_IN_SECONDS
                else:
                    self.age += dt
                self.last_rem = rem
                self.alpha = 1.0
            else:
                self.last_rem = -1.0
                self.age = 0.0
                self.last_text = ''
            return self.age, self.last_text, self.alpha

    sim = ToastSim()
    dt = 1.0 / 60.0
    age, last, a = sim.step('第一条字幕', 3.0, dt)
    au.check(S, 'toast_sim_first_shows', last == '第一条字幕' and age >= 0 and abs(a - 1.0) < 1e-6)
    for _ in range(30):
        age, last, a = sim.step('第一条字幕', 2.5, dt)
    au.check(S, 'toast_sim_ages_positive', age > 0.4 and last == '第一条字幕')
    # 新字幕到来：应进入负年龄过渡（上一条保留为 last）
    age, last, a = sim.step('第二条字幕', 3.6, dt)
    au.check(S, 'toast_sim_transition_starts_negative', age < 0 and last == '第一条字幕', (age, last))
    # 过渡期间不得每帧重置年龄
    age2, last2, _ = sim.step('第二条字幕', 3.58, dt)
    au.check(S, 'toast_sim_transition_progresses', age2 < age and last2 == '第一条字幕', (age, age2))
    n_guard = 0
    while age < 0 and n_guard < 60:
        age, last, a = sim.step('第二条字幕', 3.5, dt)
        n_guard += 1
    au.check(S, 'toast_sim_transition_completes_with_fadein', age >= LM.TOAST_IN_SECONDS - 1e-6 and last == '第二条字幕', (age, last))
    # 同文重播：年龄归零重新淡入，不进入负过渡
    age, last, _ = sim.step('第二条字幕', 4.0, dt)
    au.check(S, 'toast_sim_reburst_resets', 0.0 <= age < 0.05 and last == '第二条字幕', age)
    # 到期清空
    age, last, a = sim.step('', 0.0, dt)
    au.check(S, 'toast_sim_expiry_resets', last == '' and a == 0.0 and age == 0.0)
    # 均衡换行：长串在最大安全宽度下应避免孤字行
    ui = LM.UIM(1280, 720)
    lines = LM.wrap_subtitle_balanced(ui, TOAST_CASES[1], 1.04 * ui.U, 408.0)
    au.check(S, 'toast_balance_no_orphan', len(lines) == 1 or (len(lines[-1]) >= 4), lines)
    for T in TOAST_CASES:
        ls = LM.wrap_lines(ui, T, 408.0, 1.04 * ui.U, 3)
        au.check(S, 'toast_wrap_3lines:' + T[:14], 1 <= len(ls) <= 3, len(ls))

    # =====================================================================
    # G. 版面审计（模型镜像 C++ 公式；Pillow + 微软雅黑度量）
    # =====================================================================
    S = 'G-layout'
    regions = LM.load_regions(root)
    au.check(S, 'regions_loaded', len(regions) == 8, len(regions))
    if not LM.HAS_PIL:
        au.skip(S, 'layout_audit', 'Pillow 不可用，跳过版面审计')
    else:
        def base_state(**kw):
            s = LM.SceneState(regions)
            s.region = 0
            s.objective = OBJECTIVE_CASES[9][0]
            s.waypoint = ('B', regions[1]['name'], 214.0)
            s.toast = TOAST_CASES[0]
            s.chronicle = CHRONICLE_CASES[1]
            s.chronicle_prev = CHRONICLE_CASES[0]
            for k, v in kw.items():
                setattr(s, k, v)
            return s

        def build_states():
            out = []
            # 探索：热环境 + 长提示 + 长字幕 + 行记回声
            s = base_state(region=2, visited_count=3, sky='heat', sky_label='乱纪元 · 酷热', heat=42,
                           state_line='烈日 · 热暴露上升', state_col=LM.COL_WARN,
                           objective=OBJECTIVE_CASES[12][0], prompt=PROMPT_CASES[42][0],
                           toast=TOAST_CASES[1], chronicle=CHRONICLE_CASES[2], chronicle_pulse=0.85,
                           waypoint=('E', regions[4]['name'], 380.0), bearing=12)
            out.append(('explore_heat', s))
            # B 抵达：揭示卡 + 火塘未燃 + 长字幕过渡 + 空行记
            s = base_state(region=1, visited_count=2, banner=True, banner_age=1.2, fire_panel=True, wood=0,
                           objective=OBJECTIVE_CASES[9][0], prompt=PROMPT_CASES[39][0],
                           toast=TOAST_CASES[0], toast_out=TOAST_CASES[5], toast_age=-0.05,
                           chronicle=regions[1]['name'] + '：' + regions[1]['desc'], chronicle_prev='', chronicle_pulse=0,
                           waypoint=('C', regions[2]['name'], 214.0), bearing=-30)
            out.append(('fire_arrival', s))
            # 火塘已燃 + 最佳回暖 + 同伴同行 + 3/3 碎柴
            s = base_state(region=1, visited_count=2, fire_panel=True, wood=3, fire_lit=True, fire_strikes=3,
                           flags=[True, True, True], fire_main='背风处暖 +8.0/s', sky='blue',
                           sky_label='恒纪元 · 蓝日', state_line='蓝日 · 气候温和', state_col=LM.COL_CYAN, warmth=100,
                           objective=OBJECTIVE_CASES[12][0], prompt=PROMPT_CASES[1][0], toast=TOAST_CASES[3],
                           chronicle=CHRONICLE_CASES[6], chronicle_prev=CHRONICLE_CASES[4], chronicle_pulse=0.55,
                           waypoint=('D', regions[3]['name'], 205.0), bearing=140)
            out.append(('fire_lit_best', s))
            # 火塘打火火星进度 + 输入锁文本
            s = base_state(region=1, visited_count=2, fire_panel=True, wood=3, fire_strikes=1, fire_busy=True,
                           fire_spark=0.65, fire_bar=0.65, objective=OBJECTIVE_CASES[11][0],
                           prompt=PROMPT_CASES[36][0], toast='火镰第 2 次打火：火星一闪即灭——只差最后一次！',
                           chronicle=CHRONICLE_CASES[5], chronicle_prev=CHRONICLE_CASES[4], chronicle_pulse=1.0)
            out.append(('fire_spark', s))
            # 观星（观星面板占据底部，不重复提示）
            s = base_state(region=4, visited_count=5, sky='night', sky_label='寒夜 · 极寒',
                           objective=OBJECTIVE_CASES[14][0], prompt=PROMPT_CASES[25][0], prompt_alpha=1.0,
                           observe_alpha=1.0, observe_frac=0.64, toast='观测中… 保持站立 2 秒（移动会中断）',
                           chronicle=CHRONICLE_CASES[10], chronicle_prev=CHRONICLE_CASES[1], chronicle_pulse=0.0,
                           state_line='寒夜 · 留意体温', state_col=LM.COL_CYAN, warmth=61, heat=0,
                           waypoint=('F', regions[5]['name'], 300.0), bearing=25)
            out.append(('observe_night', s))
            # 观星淡出/新提示叠放过渡
            s = base_state(region=4, visited_count=5, objective=OBJECTIVE_CASES[14][0],
                           prompt=PROMPT_CASES[31][0], observe_alpha=0.35, observe_frac=1.0,
                           toast='第一次观测完成 · 按 E 再观测一次，叠合两组记录。', chronicle=CHRONICLE_CASES[0],
                           chronicle_prev='', chronicle_pulse=0)
            out.append(('observe_transition', s))
            # 飞行 + 双按键提示
            s = base_state(region=5, visited_count=6, flying=True, sky='dusk',
                           objective=OBJECTIVE_CASES[15][0], prompt=PROMPT_CASES[23][0], toast=TOAST_CASES[6],
                           chronicle=CHRONICLE_CASES[10], chronicle_prev=CHRONICLE_CASES[6], chronicle_pulse=0.0,
                           heat=70, state_line='灼热 · 速寻岩影', state_col=LM.COL_DANGER,
                           waypoint=('G', regions[6]['name'], 118.0), bearing=-12)
            out.append(('flying_heat', s))
            # 王宫矮门：双按键 C+E，最长提示
            s = base_state(region=6, visited_count=7, sky='night', sky_label='乱纪元 · 寒夜',
                           objective=OBJECTIVE_CASES[16][0], prompt=PROMPT_CASES[26][0], toast=TOAST_CASES[4],
                           chronicle=CHRONICLE_CASES[7], chronicle_prev=CHRONICLE_CASES[1], chronicle_pulse=0.3,
                           waypoint=('H', regions[7]['name'], 95.0), bearing=172, warmth=38,
                           state_line='寒夜 · 留意体温', state_col=LM.COL_CYAN)
            out.append(('gate_crouch', s))
            # 巨摆 + 失温求援 + 长字幕 + 行记（行记在求援时淡出，模型仍计算几何须不重叠）
            s = base_state(region=5, visited_count=6, sky='night', sky_label='寒夜 · 极寒',
                           objective=OBJECTIVE_CASES[15][0], prompt=PROMPT_CASES[27][0], toast=TOAST_CASES[2],
                           chronicle=CHRONICLE_CASES[10], chronicle_prev=CHRONICLE_CASES[1], chronicle_pulse=0.1,
                           pendulum_alpha=1.0, pendulum_danger=0.8, ttc=0.3, pendulum_phase=0.48,
                           rescue=True, rescue_alpha=1.0, rescue_rem=3.4, warmth=8,
                           state_line='失温求援 · 立即取暖', state_col=LM.COL_DANGER,
                           waypoint=('G', regions[6]['name'], 118.0), bearing=-155)
            out.append(('crisis_rescue', s))
            # 巨摆安全间隙（无求援）
            s = base_state(region=5, visited_count=6, objective=OBJECTIVE_CASES[15][0],
                           prompt=PROMPT_CASES[27][0], toast=TOAST_CASES[2], pendulum_alpha=1.0,
                           pendulum_danger=0.1, ttc=2.4, pendulum_phase=0.25, chronicle=CHRONICLE_CASES[9],
                           chronicle_prev='', chronicle_pulse=0, danger=False)
            out.append(('pendulum_safe', s))
            # 结局：全部已访 + 三星结局行
            s = base_state(region=7, visited_count=8, sky='night', sky_label='乱纪元 · 寒夜',
                           objective=OBJECTIVE_CASES[19][0], ending=True, prompt='', prompt_alpha=0.0,
                           toast=TOAST_CASES[5], chronicle=CHRONICLE_CASES[9], chronicle_prev=CHRONICLE_CASES[8],
                           chronicle_pulse=0.4, waypoint=None, warmth=46, state_line='寒夜 · 留意体温',
                           state_col=LM.COL_CYAN)
            out.append(('ending_all_visited', s))
            # 极端：碎柴 0 无 R，鱼干 0，皮卷搬运中
            s = base_state(region=3, visited_count=4, ration=0, wood=0, carry=True,
                           objective=OBJECTIVE_CASES[18][0], prompt=PROMPT_CASES[34][0],
                           toast=TOAST_CASES[7], chronicle=CHRONICLE_CASES[4], chronicle_prev=CHRONICLE_CASES[1],
                           chronicle_pulse=0.2, waypoint=('E', regions[4]['name'], 9999.0), bearing=180,
                           heat=100, state_line='灼热 · 速寻岩影', state_col=LM.COL_DANGER)
            out.append(('extreme_values', s))
            return out

        states = build_states()
        total_checks = 0
        for sw, sh in LM.RESOLUTIONS:
            ui = LM.UIM(sw, sh)
            for name, st in states:
                p = LM.Painter(ui, None, regions)
                rects = LM.layout_scene(p, st)
                ov = LM.find_overlaps(rects)
                oob = [(n, r) for n, r in rects.items() if r[0] < -0.5 or r[1] < -0.5 or r[2] > sw + 0.5 or r[3] > sh + 0.5]
                au.check(S, 'no_overlap:%dx%d:%s' % (sw, sh, name), not ov, ov)
                au.check(S, 'in_bounds:%dx%d:%s' % (sw, sh, name), not oob, oob)
                au.check(S, 'no_text_overflow_or_trunc:%dx%d:%s' % (sw, sh, name), not p.notes, p.notes[:6])
                au.check(S, 'wayfinder_readable:%dx%d:%s' % (sw, sh, name), p.metrics.get('wayfinder_fit', 1.0) >= 0.72, p.metrics.get('wayfinder_fit'))
                au.check(S, 'prompt_readable:%dx%d:%s' % (sw, sh, name), p.metrics.get('prompt_fit', 1.0) >= 0.699, p.metrics.get('prompt_fit'))
                total_checks += 5
        # 全部 8 地标揭示卡 + 全部提示 + 全部目标 + 全部最长字幕逐项适配
        for sw, sh in LM.RESOLUTIONS:
            ui = LM.UIM(sw, sh)
            for idx, reg in enumerate(regions):
                s = base_state(region=idx, visited_count=idx + 1, banner=True, banner_age=1.0)
                p = LM.Painter(ui, None, regions)
                rects = LM.layout_scene(p, s)
                au.check(S, 'region_banner:%dx%d:%s' % (sw, sh, reg['id']), not LM.find_overlaps(rects) and not p.notes, p.notes[:4])
            for prompt, _ in PROMPT_CASES:
                s = base_state(prompt=prompt, observe_alpha=0.0, fire_busy=False)
                p = LM.Painter(ui, None, regions)
                LM.layout_scene(p, s)
                au.check(S, 'prompt_layout:%dx%d:%s' % (sw, sh, prompt[:12]), not p.notes, p.notes[:3])
            for sent, _ in OBJECTIVE_CASES:
                s = base_state(objective=sent)
                p = LM.Painter(ui, None, regions)
                rects = LM.layout_scene(p, s)
                au.check(S, 'objective_layout:%dx%d:%s' % (sw, sh, sent[:12]), not LM.find_overlaps(rects) and not p.notes, p.notes[:3])
            for toast in TOAST_CASES:
                s = base_state(toast=toast, toast_out=TOAST_CASES[0])
                p = LM.Painter(ui, None, regions)
                rects = LM.layout_scene(p, s)
                au.check(S, 'toast_layout:%dx%d:%s' % (sw, sh, toast[:12]), not LM.find_overlaps(rects) and not p.notes, p.notes[:3])
            for ch in CHRONICLE_CASES:
                s = base_state(chronicle=ch, chronicle_prev=CHRONICLE_CASES[0], chronicle_pulse=1.0)
                p = LM.Painter(ui, None, regions)
                rects = LM.layout_scene(p, s)
                au.check(S, 'chronicle_layout:%dx%d:%s' % (sw, sh, ch[:12]), not LM.find_overlaps(rects) and not p.notes, p.notes[:3])
            # 火塘全部状态组合
            for nm, kw in (
                ('unlit_no_wood', dict(fire_panel=True, wood=0, fire_lit=False)),
                ('unlit_wood_ready', dict(fire_panel=True, wood=3, fire_lit=False)),
                ('busy_lock', dict(fire_panel=True, wood=3, fire_lit=False, fire_busy=True, fire_bar=0.4)),
                ('lit_chest_only', dict(fire_panel=True, wood=3, fire_lit=True, fire_strikes=3, flags=[True, False, False], fire_main='仅胸口暖 +3.0/s')),
                ('lit_best', dict(fire_panel=True, wood=3, fire_lit=True, fire_strikes=3, flags=[True, True, True], fire_main='背风处暖 +8.0/s')),
                ('igniting', dict(fire_panel=True, wood=3, fire_lit=True, fire_strikes=3, fire_igniting=True, fire_busy=True, fire_bar=0.5, flags=[False, False, False], fire_main='仅胸口暖 +3.0/s')),
            ):
                opts = dict(banner=False)
                opts.update(kw)
                s = base_state(**opts)
                p = LM.Painter(ui, None, regions)
                rects = LM.layout_scene(p, s)
                au.check(S, 'fire_state:%dx%d:%s' % (sw, sh, nm), not LM.find_overlaps(rects) and not p.notes, p.notes[:4])
        au.check(S, 'layout_audit_cases_ran', total_checks >= 7 * 12 * 5, total_checks)

    # =====================================================================
    # H. 可选离线示意图
    # =====================================================================
    S = 'H-preview'
    if args.preview and LM.HAS_PIL:
        out_dir = os.path.abspath(args.preview)
        os.makedirs(out_dir, exist_ok=True)
        # 只生成关键 4 张：720p 探索/火场抵达/巨摆求援 + 576p 火场抵达
        s_explore = LM.SceneState(regions)
        s_explore.region = 2; s_explore.visited_count = 3; s_explore.sky = 'heat'; s_explore.sky_label = '乱纪元 · 酷热'
        s_explore.heat = 42; s_explore.state_line = '烈日 · 热暴露上升'; s_explore.state_col = LM.COL_WARN
        s_explore.objective = OBJECTIVE_CASES[12][0]; s_explore.prompt = PROMPT_CASES[42][0]
        s_explore.toast = TOAST_CASES[1]; s_explore.chronicle = CHRONICLE_CASES[2]
        s_explore.chronicle_prev = CHRONICLE_CASES[0]; s_explore.chronicle_pulse = 0.85
        s_explore.waypoint = ('E', regions[4]['name'], 380.0); s_explore.bearing = 12
        M_ = LM.render_preview(LM.UIM(1280, 720), s_explore, regions, os.path.join(out_dir, 'preview_1280x720_explore.png'), 'snow', '探索/热环境')
        au.check(S, 'preview_written:explore', os.path.exists(os.path.join(out_dir, 'preview_1280x720_explore.png')))

        s_fire = LM.SceneState(regions)
        s_fire.region = 1; s_fire.visited_count = 2; s_fire.banner = True; s_fire.banner_age = 1.2; s_fire.fire_panel = True
        s_fire.wood = 0; s_fire.objective = OBJECTIVE_CASES[9][0]; s_fire.prompt = PROMPT_CASES[39][0]
        s_fire.toast = TOAST_CASES[0]; s_fire.chronicle = regions[1]['name'] + '：' + regions[1]['desc']; s_fire.chronicle_prev = ''
        s_fire.waypoint = ('C', regions[2]['name'], 214.0); s_fire.bearing = -30
        LM.render_preview(LM.UIM(1280, 720), s_fire, regions, os.path.join(out_dir, 'preview_1280x720_fire_arrival.png'), 'ground', 'B 抵达/火塘未燃')
        LM.render_preview(LM.UIM(1024, 576), s_fire, regions, os.path.join(out_dir, 'preview_1024x576_fire_arrival.png'), 'ground', '1024×576 适配')
        au.check(S, 'preview_written:fire', os.path.exists(os.path.join(out_dir, 'preview_1024x576_fire_arrival.png')))

        s_lit = LM.SceneState(regions)
        s_lit.region = 1; s_lit.visited_count = 2; s_lit.fire_panel = True; s_lit.wood = 3; s_lit.fire_lit = True
        s_lit.fire_strikes = 3; s_lit.flags = [True, True, False]; s_lit.fire_main = '背风处暖 +8.0/s'
        s_lit.sky = 'blue'; s_lit.sky_label = '恒纪元 · 蓝日'; s_lit.state_line = '蓝日 · 气候温和'; s_lit.state_col = LM.COL_CYAN
        s_lit.warmth = 100; s_lit.objective = OBJECTIVE_CASES[12][0]; s_lit.prompt = PROMPT_CASES[1][0]
        s_lit.toast = TOAST_CASES[3]; s_lit.chronicle = CHRONICLE_CASES[6]; s_lit.chronicle_prev = CHRONICLE_CASES[4]; s_lit.chronicle_pulse = 0.55
        s_lit.waypoint = ('D', regions[3]['name'], 205.0); s_lit.bearing = 140
        LM.render_preview(LM.UIM(1280, 720), s_lit, regions, os.path.join(out_dir, 'preview_1280x720_fire_lit.png'), 'ground', '火塘已燃/最佳回暖')

        s_crisis = LM.SceneState(regions)
        s_crisis.region = 5; s_crisis.visited_count = 6; s_crisis.objective = OBJECTIVE_CASES[15][0]
        s_crisis.prompt = PROMPT_CASES[27][0]; s_crisis.toast = TOAST_CASES[2]; s_crisis.chronicle = CHRONICLE_CASES[10]
        s_crisis.chronicle_prev = CHRONICLE_CASES[1]; s_crisis.chronicle_pulse = 0.1
        s_crisis.pendulum_alpha = 1.0; s_crisis.pendulum_danger = 0.8; s_crisis.ttc = 0.3; s_crisis.pendulum_phase = 0.48
        s_crisis.rescue = True; s_crisis.rescue_alpha = 1.0; s_crisis.rescue_rem = 3.4; s_crisis.warmth = 8
        s_crisis.state_line = '失温求援 · 立即取暖'; s_crisis.state_col = LM.COL_DANGER; s_crisis.sky = 'night'; s_crisis.sky_label = '寒夜 · 极寒'
        s_crisis.waypoint = ('G', regions[6]['name'], 118.0); s_crisis.bearing = -155
        LM.render_preview(LM.UIM(1280, 720), s_crisis, regions, os.path.join(out_dir, 'preview_1280x720_crisis.png'), 'canyon', '巨摆危险/失温求援')
        au.check(S, 'preview_written:crisis', os.path.exists(os.path.join(out_dir, 'preview_1280x720_crisis.png')))
    elif args.preview:
        au.skip(S, 'preview', 'Pillow 不可用')

    # =====================================================================
    # I. 安装器/回滚沙箱自测（只在临时目录复制，绝不修改现用 Source）
    # =====================================================================
    S = 'I-installer-sandbox'
    inst_script = os.path.join(stage, 'Scripts', 'install_hud_next.py')
    if not (os.path.exists(inst_script) and os.path.exists(man_path) and os.path.exists(patch_path)):
        au.skip(S, 'installer_sandbox', '缺少 install_hud_next.py / manifest.json / patch，稍后生成后再跑')
    else:
        try:
            with tempfile.TemporaryDirectory(prefix='hudnext_sandbox_') as td:
                # 复制 Stage/Interface/HUDNext 必要子目录与 Source 基线文件
                dst_stage = os.path.join(td, 'Stage', 'Interface', 'HUDNext')
                for sub in ('Baseline', 'Overlay', 'Patches', 'Scripts', 'Docs'):
                    shutil.copytree(os.path.join(stage, sub), os.path.join(dst_stage, sub),
                                    ignore=shutil.ignore_patterns('Backups', 'preview', 'check_report*', 'last_install.json'))
                src_dir = os.path.join(td, 'Source', 'ThreeBody')
                os.makedirs(src_dir, exist_ok=True)
                for rel in (FILES['cpp'], FILES['inl'], FILES['hdr']):
                    shutil.copyfile(os.path.join(stage, 'Baseline', rel), os.path.join(td, rel.replace('/', os.sep)))
                inst_td = os.path.join(dst_stage, 'Scripts', 'install_hud_next.py')
                env = dict(os.environ)
                env['PYTHONIOENCODING'] = 'utf-8'

                def run_inst(*extra):
                    r = subprocess.run([sys.executable, inst_td, '--root', td] + list(extra),
                                       stdout=subprocess.PIPE, stderr=subprocess.STDOUT, env=env)
                    return r.returncode, r.stdout.decode('utf-8', 'ignore')

                def td_sha(rel):
                    p = os.path.join(td, rel.replace('/', os.sep))
                    return sha256_bytes(read_bytes(p)) if os.path.exists(p) else None

                rc, out = run_inst()
                au.check(S, 'dry_run_ready', rc == 0 and 'READY' in out, out[-240:])
                au.check(S, 'dry_run_wrote_nothing', all(td_sha(rel) == BASELINE_SHA[k] for k, rel in
                                                       (('cpp', FILES['cpp']), ('inl', FILES['inl']))))
                rc, out = run_inst('--apply')
                man_ov = json.loads(read_text(man_path)).get('overlay_sha256', {})
                au.check(S, 'apply_ok', rc == 0 and all(td_sha(rel) == man_ov.get(rel) for rel in (FILES['cpp'], FILES['inl'])), out[-240:])
                au.check(S, 'apply_backup_created', os.path.isdir(os.path.join(dst_stage, 'Backups')) and len(os.listdir(os.path.join(dst_stage, 'Backups'))) >= 1)
                rc, out = run_inst('--apply')
                au.check(S, 'second_apply_noop', rc == 0 and 'ALREADY INSTALLED' in out, out[-160:])
                backups = sorted(glob.glob(os.path.join(dst_stage, 'Backups', '*')))
                rel_backup = os.path.relpath(backups[0], td).replace('\\', '/')
                rc, out = run_inst('--revert', rel_backup)
                au.check(S, 'revert_ok', rc == 0 and all(td_sha(rel) == BASELINE_SHA[k] for k, rel in
                                                       (('cpp', FILES['cpp']), ('inl', FILES['inl']))), out[-200:])
                # 冲突：改写 cpp → 干跑/apply 应拒绝；--force 允许并保留备份
                p_cpp = os.path.join(td, FILES['cpp'].replace('/', os.sep))
                with open(p_cpp, 'ab') as f:
                    f.write(b'\n// parallel session edit marker\n')
                conflict_sha = td_sha(FILES['cpp'])
                rc, out = run_inst()
                au.check(S, 'conflict_dry_run_blocks', rc == 2 and 'CONFLICT' in out, out[-200:])
                rc, out = run_inst('--apply')
                au.check(S, 'conflict_apply_blocks_without_force', rc == 2 and td_sha(FILES['cpp']) == conflict_sha, out[-200:])
                rc, out = run_inst('--apply', '--force')
                au.check(S, 'conflict_force_apply_ok', rc == 0 and td_sha(FILES['cpp']) == man_ov.get(FILES['cpp']), out[-200:])
                # 头文件被改：强制也拦截
                hp = os.path.join(td, FILES['hdr'].replace('/', os.sep))
                with open(hp, 'ab') as f:
                    f.write(b'\n// header changed marker\n')
                hdr_sha = td_sha(FILES['hdr'])
                rc, out = run_inst('--apply', '--force')
                first_line = out.splitlines()[0] if out.splitlines() else ''
                au.check(S, 'header_change_blocks_even_force', rc == 2 and td_sha(FILES['hdr']) == hdr_sha, out[-200:])
        except Exception as e:
            au.check(S, 'installer_sandbox_exception', False, repr(e))

    # =====================================================================
    # 汇总
    # =====================================================================
    elapsed = round(time.time() - t0, 2)
    summary = au.section_summary()
    report = {
        'tool': 'Stage/Interface/HUDNext/Scripts/check_hud_next.py',
        'generated_utc': time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime()),
        'elapsed_seconds': elapsed,
        'root': root,
        'disclaimer': '仅离线静态校验与版面模型审计；未启动/编译 UE，不代表实机画面或性能已验收。',
        'counts': au.counts,
        'sections': summary,
        'failures': [r for r in au.rows if r['status'] == 'FAIL'],
        'warnings': [r for r in au.rows if r['status'] == 'WARN'],
        'skips': [r for r in au.rows if r['status'] == 'SKIP'],
        'checks': au.rows,
    }
    if args.report:
        rp = os.path.abspath(args.report)
        os.makedirs(os.path.dirname(rp), exist_ok=True)
        io.open(rp, 'w', encoding='utf-8').write(json.dumps(report, ensure_ascii=False, indent=2))
    # 控制台摘要（尽量 ASCII，避免 Windows 控制台编码问题；详情看 report）
    print('Stage/Interface/HUDNext offline checks: PASS=%d FAIL=%d WARN=%d SKIP=%d (%.2fs)' % (
        au.counts['PASS'], au.counts['FAIL'], au.counts['WARN'], au.counts['SKIP'], elapsed))
    for s in summary:
        print('  %-16s total=%3d pass=%3d fail=%d warn=%d skip=%d' % (s['section'], s['total'], s['pass'], s['fail'], s['warn'], s['skip']))
    for r in report['failures'][:30]:
        print('  [FAIL] %s / %s : %s' % (r['section'], r['name'], r['detail'][:200]))
    return 0 if au.counts['FAIL'] == 0 else 1


if __name__ == '__main__':
    sys.exit(main())

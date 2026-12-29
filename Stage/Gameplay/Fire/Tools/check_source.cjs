// Fire 分工静态自检（不编译、不启动 UE）：检查括号/花括号配平与禁止残留引用。
// 用法：node Stage/Gameplay/Fire/Tools/check_source.cjs
const fs = require('fs');
const path = require('path');
const root = path.resolve(__dirname, '..');
const files = [
  'New/ChaogeFireLogic.h',
  'New/ChaogeFireLogic.cpp',
  'New/ChaogeFireInteraction.h',
  'New/ChaogeFireInteraction.cpp',
  'Overlay/Source/ChaogeUE5/ChaogeGameMode.h',
  'Overlay/Source/ChaogeUE5/ChaogeGameMode.cpp',
  'Overlay/Source/ChaogeUE5/ChaogeHUD.h',
  'Overlay/Source/ChaogeUE5/ChaogeHUD.cpp',
];

function strip(src) {
  let out = '';
  let i = 0;
  let state = 'code';
  while (i < src.length) {
    const c = src[i];
    const n = src[i + 1];
    if (state === 'code') {
      if (c === '/' && n === '/') { state = 'line'; i += 2; continue; }
      if (c === '/' && n === '*') { state = 'block'; i += 2; continue; }
      if (c === '"') { state = 'str'; i += 1; continue; }
      if (c === "'") { state = 'chr'; i += 1; continue; }
      out += c; i += 1;
    } else if (state === 'line') {
      if (c === '\n') { state = 'code'; out += '\n'; }
      i += 1;
    } else if (state === 'block') {
      if (c === '*' && n === '/') { state = 'code'; i += 2; } else { if (c === '\n') out += '\n'; i += 1; }
    } else if (state === 'str') {
      if (c === '\\') { i += 2; } else if (c === '"') { state = 'code'; i += 1; } else { if (c === '\n') out += '\n'; i += 1; }
    } else if (state === 'chr') {
      if (c === '\\') { i += 2; } else if (c === "'") { state = 'code'; i += 1; } else { i += 1; }
    }
  }
  return out;
}

let bad = 0;
for (const rel of files) {
  const full = path.join(root, rel);
  const src = fs.readFileSync(full, 'utf8');
  const code = strip(src);
  const stack = [];
  const pairs = { ')': '(', ']': '[', '}': '{' };
  let line = 1;
  const errors = [];
  for (const ch of code) {
    if (ch === '\n') { line += 1; continue; }
    if ('([{'.includes(ch)) stack.push([ch, line]);
    else if (')]}'.includes(ch)) {
      const top = stack.pop();
      if (!top || top[0] !== pairs[ch]) errors.push(`line ${line}: unexpected '${ch}'`);
    }
  }
  for (const s of stack) errors.push(`line ${s[1]}: unclosed '${s[0]}'`);
  const name = path.basename(rel);
  const extra = [];
  if (rel.endsWith('ChaogeGameMode.cpp') || rel.endsWith('ChaogeGameMode.h')) {
    for (const banned of [/\bbFireLit\b/, /\bWoodCount\s*[+\-]?=/, /\bWoodCount\+\+/]) {
      if (banned.test(code)) extra.push(`stale token ${banned}`);
    }
  }
  const winNewlines = (src.match(/\r\n/g) || []).length;
  const lfOnly = (src.match(/(?<!\r)\n/g) || []).length;
  console.log(`${name}: errors=${errors.length}${errors.length ? ' :: ' + errors.slice(0, 4).join('; ') : ''}${extra.length ? ' :: ' + extra.join('; ') : ''} lines=${line} crlf=${winNewlines} lf=${lfOnly}`);
  bad += errors.length + extra.length;
}
process.exit(bad ? 1 : 0);

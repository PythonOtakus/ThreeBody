# 游戏文案与配音

## 编辑入口

所有玩家可见的文本在 `Content/Data/Localization/GameText.json` 维护，UTF-8。每个 ID 下填齐 `zh-Hans`、`zh-Hant`、`en` 三列。ID 用于定位内容，切勿随着翻译或排序改变。请保留格式参数的编号、类型、按键标识和协议分隔符。各语言可调整参数语序。调试日志、资源路径和控制台命令保持原样。

- 在 C# 中使用 Loc.Get、Loc.Format。原生绘制经 TBLoc 读取同一张表。修改文本后重新进入试玩。语言偏好单独保存在 Saved/SaveGames/ThreeBody.language，缺省简体中文。
- 剧情分组和顺序仍在 Content/Data/threebody-adventure-next.json。lines 只指定 id，台词行的 speaker 引用说话人 ID，正文不要再带说话人前缀。保留对白引号。浸泡日记录通过 @ 加 ID 引用。
- 录音前先填 voice，值为 Content/Data/P5Voice 下不带 .pcm 后缀的唯一文件名。现有文件沿用原名。改译文无需改文件名。普通话录音由 Tools/P5Breeze.py 读取简体文本和角色，Tools/P5Publish.py 按 voice 发布 24 kHz 单声道 16 位 PCM。重录前备份旧 take，合成器会跳过已有 wav。当前三个语言共用普通话原声。
- 开场字幕用 cg. 开头的行，start 和 end 是视频秒数，speaker 引用角色。视频中已烧录的画面不受字幕表控制。
- 旧存档按整句匹配日志、排队对白和播音字幕。原文有变时可把唯一的旧句放入该行 legacy 数组。无法匹配或有歧义则保留旧记录。读档转换只发生在内存。

## 验收

主菜单或 F10 → 设置 → 第六项语言，左右切换。下次进入游戏生效，PIE 停止后重进即可。切回简体中文也按此操作。

1. 新旅程检查 CG，41.25 秒开始出现第一句。Enter 跳过。
2. F7 → 传送 → A，或控制台输入 `gm tp -694.1 194.8 2`。检查开箱提示、任务目标、M 星图及 F7 列表。
3. 新旅程未开箱时输入 `gm tp -690.6 195 180`，等待人物站稳后按 E。核对周文王与追随者的配音、称呼和字幕。用 `gm back` 返回上次传送位置，剧情进度不会回滚。建议用不保存的独立试玩。
4. 维护 Stage/CSharp/Source/ThreeBodyFireRules.Tests 中的配表覆盖、格式参数、语音文件和跨语言读档用例。测试目录只写临时存档。

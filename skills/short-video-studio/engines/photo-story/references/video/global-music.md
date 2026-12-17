# 全局音乐、卡点与整幕转场

global.music包含soundtrack、tracks、beatMaps、transitions。按[曲库](../music-library.md)与[混音](music.md)取得实际音频，再由AI编排。换BGM或截取后重新获取落点，不把固定BPM格子当真实检测，不让每幕各选一首歌。

`analyze_music_beats.py 音频 --offset 起点 --seconds 时长 --start 时间线起点 --out 候选.json`从真实文件测瞬态候选。AI仍须试听/检查挑选，不声称是音乐学拍号识别。beatMaps记录id、trackId、audioSha256、offset/start、method、选定times（成片秒数）。文件或选段变化使旧映射失效。

每幕起点（含片头切入第一幕）在transitions恰好登记一次：frame、effect、frames、sync。effect为cut/crossfade/slide-left/slide-right/paper-wipe/shutter，作用于整个幕的背景、照片、局部、文字和包装。cut为0帧，其余1–18帧，通常5–12帧。选一个主转场语言贯穿全片，强调变化有表达依据。

sync:beat需beatMap、beatIndex，切点误差≤1.5帧。sync:free需reason，用于读文、动作或叙事需要；不为追拍吞掉句子或擅改冻结时长。幕内推近/相纸抽离属于该幕动作，段间闪白/退出由全局cue统一控制。

需要每次换照片都单独卡点时，把换图拆成独立幕并逐个登记cue。模块内部的逐层展开属于连续讲解动作，不能仅凭等分时间就标为已经卡点。

tracks每轨有稳定id；真实音效role:sfx、cueFrame、start，对齐实际切点。未取得音效就不标完成，不默认加无关快门/爆炸声。BGM/音效/口播统一混音，默认有声；用户明确静音才省略音轨。构建生成rhythm-report.json，实际编码检查AAC覆盖与响度并完整播放。

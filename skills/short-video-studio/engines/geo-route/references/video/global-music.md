# 全局：音乐特效

global.music共同管理soundtrack、tracks、beatMaps和transitions。它贯穿片头与所有幕，不让每幕各自猜一段BGM或转场。实际取曲与署名沿用[配乐](music.md)和[曲库](../music-library.md)，默认有声，用户明确要求才静音。

1. AI按内容气质选择实际本地音频及截取；音乐不绑定某个片头或视觉皮肤。
2. 可运行`analyze_music_beats.py 音频 --offset 截取起点 --seconds 片长 --start 时间线起点 --out 候选.json`，从真实信号测瞬态候选。它不是可靠的音乐学拍号识别；AI试听/检查后选择适合切换的落点，不把固定BPM网格当实际检测。
3. 在beatMaps记录音轨id、音频SHA256、offset/start、方法和选定times（成片时间线秒数）。转场cue用frame、effect、frames和sync登记；sync:beat指向beatMap/beatIndex，切点与选中落点误差不超过1.5帧。
4. 读文、动作或叙事需要非卡点切换时用sync:free并写reason。卡点不能吞掉原句的有效阅读时间。换BGM或改截取后旧beatMap失效，重新分析和编排；程序不会擅自重写内容/秒数去追音乐。

转场机制：none、soft-wipe、slide-left、slide-right、page-turn、crossfade、flash。它们是全局效果组件，不算整套模板。page-turn保留了旧透视翻页的投影机制，现作用于整幕；所有效果同时切换背景、摄影、地图、文字和装饰。正文内照片切换也登记全局cue，不暗中轮流套效果。

每个实际切点恰好一项cue：正文每幕from，以及route.media内部新照片的from。frames通常5–12，已确认的柔化拉幕至多18；相邻切点不能互相重叠。整片选一个主转场语言，少量强调变化有理由，不能每幕换一种制造杂乱。

音效同样是有来源的实际tracks，role:sfx，按start放到对应cueFrame。没有音效文件就不标已配音效，不默认生成爆炸声或快门声。口播/音效/音乐统一混音，配乐不盖过口播。只换音乐而不要求重新卡点时保持画面时序；若原有拍点关联已失效，应先解除/更新关联并说明，不伪称仍在卡点。

构建器验证真实音轨覆盖、beatMap对应当前音频、卡点误差和切点覆盖，输出rhythm-report.json；编码后检查AAC及实际RMS并完整播放，不能只检查数据字段。

# 剪贴手账：四部分计划的HTML呈现机制

使用本skill的完整文案、素材和设计流程，`presentation.primaryMechanism:"scrapbook"`选择HTML纸页讲解。适合原照举例、观点纸条与真实局部拆解；先按观看目的选择，不因缺抠图而把其他展示机制降级。窗口/纸面拼贴/街景相机/闪拍相纸四种Canvas机制继续使用原有四部分构建器；暂不把Canvas相机镜头直接嵌进HTML片。

## 统一入口

先按[视频文案](../video-copy.md)写并通读完整新稿，保存`copy.body`及有序`copy.sections:[{id,text}]`。保留已有定稿；新作不能把历史字幕当作已执行新提示词。每幕captions逐句引用sourceRefs，实际字幕/配音合起来须完整保留正文顺序。脚本只验证，不生成或改写文案。

顶层沿用version:2、title、copy、presentation、assets、opening、scenes、global；`canvas`默认1080×1920、30fps。opening与每幕给duration、readingSeconds/actionSeconds、design.elements及captions。幕数和动作由AI写定；一句过长先改稿或拆镜，新旁白超过原时段时才按实测延长画面。

```bash
python3 scripts/prepare_video.py 计划.json --out 新工程 --font-config 工作环境字体.json
# 已认可的同稿逐句录音可导入，不需要重生或更换声线：
python3 scripts/prepare_video.py 计划.json --out 新工程 --font-config 工作环境字体.json --voice-lines 录音清单.json
# 本地Qwen Base模型：使用安装requirements-voice-mlx.txt的Python，并加 --voice-model 模型目录。
# 新工程需要安装固定依赖时可加 --install；其他宿主按实际允许范围执行。
python3 scripts/html_pipeline.py check 新工程
python3 scripts/html_pipeline.py snapshot 新工程 --review
python3 scripts/html_pipeline.py preview 新工程
python3 scripts/html_pipeline.py render 新工程 --quality delivery
```

此分支实际输出独立HTML/CSS/可寻址GSAP工程并逐帧导出，不能用Seedance替代。Node22+、FFmpeg/ffprobe及Chromium需要宿主具备；安装与导出见[HTML流程](../html-production.md)。所有媒体为本地实际文件。

## 四部分配置

- `assets:[{id,src,source,credit}]`：真实原照。主体抠图可作为alpha图片；完整照片与同图真实局部均支持，素材职责不能混淆。
- `opening`及`scenes[]`：含id（片头固定opening）、function、duration、purpose、background（paper/stripes，推荐全片贯穿`stripes`做四周手账条纹画框）、`design:{mechanism:"scrapbook",elements:[...]}`。elements的photo（支持`frame:"full/sticker/paper/polaroid"`、`fit`、`object_position`）/cutout（支持`outline:"torn-paper/sticker/none"`）/detail/text、box、start/end、motion（含`snap`）、rotation、字体角色、align/valign与气泡/丝带字段见[可运行组件](../scrapbook-packaging.md)。时间为本幕秒数，坐标为本次画幅像素。
- `captions:[{id,text,sourceRefs,start,end,box?,font_size?}]`：本幕时间，有序引用copy.sections，台词与定稿相符。字幕自动按字宽紧凑包裹，推荐叠放于大照片下缘偏上（避开底部平台遮挡区），不要在相邻幕重复同一段正文。
- `global.music:{trackId,offset,reason,transitions,sfx}`：从原两首[配乐索引](../music-library.md)显式选ID与取段。transitions为`{style:"camera-roll/paper/page-turn/torn-paper/none"}`，后续每幕可给`transition:{style,duration}`覆盖。sfx含enabled、paper_gain、click_gain、typing；动作音效有独立WAV及trigger_event，重建不叠加。按阅读需要安排自由切点，不将生成的声音时序冒称实测音乐卡点。
- `global.visual:{palette?,palettePreset?,paletteSeed?,artReason}`：六种颜色职责 paper/pink/green/highlight/ink/caption-bg，贯穿全片纸张、条纹、字体、底板与气泡。默认推荐省略 `palette` 或设为 `"random"`，由 `scripts/curated_palettes.py` 从 **10 套精选高对比手账配色池**（抹茶蜜桃 `matcha-blush`、海盐杏橘 `sea-salt-apricot`、黄油鼠尾草 `butter-sage`、香芋薄荷 `taro-mint`、陶土亚麻 `terracotta-linen`、晴空柠檬 `sky-lemon`、树莓奶霜 `berry-cream`、橄榄沙丘 `olive-sand`、丹宁燕麦 `denim-oat`、珊瑚开心果 `coral-pistachio`）中随机挑选，并将抽中色值冻结写入产物 `authored-plan.json`、`recipe.json` 与 `receipt.json`，保证每次新作色彩不重样且重导稳定；也支持 `palettePreset` 指定名称或传 6 位 hex 自定义。
- `global.voice:{mode:"narrated",gender:"female"}`：默认跨平台直接调用免费 `edge-tts` 官方双音色（女声 `en-US-AvaMultilingualNeural` `+10% / +0Hz`，男声 `zh-CN-YunxiNeural` `+8% / +0Hz`，零私有服务器依赖），外网受限时可通过 `--voice-lines` 导入，详见[声音预设](../voice-preset.md)。用户明确无人声用 `music_only` 并记录 reason；明确静音用 `silent` 并记录 reason。

## 环境字体与设计

沿用[工作环境字体](fonts.md)，不向skill塞入固定字库。HTML机制需files模式及真实许可；可额外配置title/quote/note/bubble/caption五角色，缺省title/bubble继承heading，其余继承body。先用本期文字看实际字形，按需要分别选展示字、书写感字、清楚的阅读字；五种职责不要求五个字族。

构建只复制本次所选字体与许可到工程，支持同一角色的多个unicodeRange字库分片。`font-resolution.json`记录来源与SHA；`font-config.json`可随工程复用。原三角色配置仍用于原有机制。不要把字体名称、CSS声明或资源加载成功等同于实际中文无回退。

## 声音、检查与完整交付

包内有CC0翻纸/点击实录与选定声音的短参考/配置/试听，不包含模型权重。新句从完整定稿生成，实际声音长度用于延长画面；BGM保持原速并在人声下压低。生成器检查音色ID/速度、字幕正文一致性、真实音乐ID、HTML音轨与源信号；最终MP4还需解码核对。未回听不能宣称逐字无误或自然度已认可。

构建保留copy.txt、authored-plan.json、portable recipe、逐句voice-lines.json、字体与来源；输出成片、播放页、源码和可编辑ZIP。`index.html`是合成源码，`preview.html`播放真实MP4，不互相冒充。已有录音重建可用工程内authored-plan.json及voice-lines.json；仅重新出帧时直接用已有HTML，不重写文案、音乐或摄影。

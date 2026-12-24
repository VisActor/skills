# 豆包工作中的 HTML 执行

本技能负责 HTML/CSS/动画编排 → Chromium 逐帧捕获 → FFmpeg 编码。成片不是通过 text_to_video、image_to_video 或 media_to_video 生成。工程种子和 scripts/html_pipeline.py 提供实际 HTML 渲染链路；包内 prepare_audio.py 提供外接配音接入，服务端语音模型不随包分发。

## 只核对本路线

核对命令执行、文件读写、Node.js 22+、npm、FFmpeg、ffprobe、Chromium 及依赖安装是否可用且被允许。先运行 doctor，再初始化真实工程。不要先搜索视频生成工具，再因发现 Seedance 而加载其创作流程。

依赖是固定版本 npm 包，安装在用户授权的项目目录。无浏览器时按当前 HyperFrames CLI 的 browser ensure 处理。缺命令执行、安装能力，或宿主禁止这条路线时，明确缺口，保留已完成的 HTML 工程，不改成原生视频生成、云发布或改写用途来绕过限制。

用户明确改做原生视频时，说明照片/文字精度和源码可编辑性会如何变化，并遵守宿主相应流程；结果不能标成 HTML 渲染。

## 声音单独适配（豆包工作默认跨平台 `edge-tts` 双音色，零私有服务器依赖）

豆包工作运行在 Linux 云容器中，无需任何私有开发机或本地大模型权重，按以下顺序自动完成旁白：

1. **默认直接调用免费 `edge-tts` 官方双音色（自动按需安装）**：
   - 直接运行 `python3 scripts/prepare_video.py plan.json --out film --font-config fonts.json`（默认 `--tts auto` 会自动检测或安装 `edge-tts`），女声使用 **`en-US-AvaMultilingualNeural`（`+10% / +0Hz`）**，男声使用 **`zh-CN-YunxiNeural`（`+8% / +0Hz`）**，均按 `-18 LUFS` 归一、裁剪首尾静音、按实测语长延展镜头并自动 sidechain 压低内置 BGM。
2. **外网完全阻断时的宿主语音兜底**：
   - 若沙箱完全阻断外网访问微软 TTS，则仅用宿主语音能力按定稿 `captions` 逐句生成音频，整理为 `voice-lines.json` 后传给 `prepare_video.py --voice-lines voice-lines.json`。**严格边界**：宿主语音工具只负责生成旁白音频，**绝不**把画面渲染切去 Seedance / `text_to_video` / `image_to_video`。
3. **缺语音能力时的透明报告**：
   - 若以上链路均被宿主限制，如实说明原因；仅在用户明确授权时才改 `global.voice:{mode:"music_only",reason:"..."}` 交付纯配乐版，不得静默改 `audio_required:false` 冒充有声讲解完成片。

## 真实交付

交付 index.html、各幕 HTML、素材、时间轴与依赖声明；渲染成功后交付 MP4 和播放页。网页动画可播不等于导出成功。

本技能不是宿主权限扩展。安装成功、本地运行通过和豆包端实际执行通过分别报告。

# HTML 编写与导出

本技能将真实照片、文字、纸条、气泡和字幕作为 HTML 元素逐层排版，用 CSS 确定样式，可寻址动画确定每一时刻的状态。HyperFrames 用 Chromium 逐帧渲染，再编码 MP4。它是网页动画渲染，不是文生视频。

本包固定 HyperFrames 0.9.93、GSAP 3.15.0。内置 [旅行模板规范](video/travel-templates.md) 及环境字体接入。渲染依赖需要安装，不将技能包说成内置 Chromium 或 FFmpeg。升级版本时重新验证。

## 初始化

```bash
python3 scripts/html_pipeline.py doctor
python3 scripts/prepare_audio.py /绝对路径/recipe.json --out /绝对路径/sound-ready/recipe.json --voice-file /绝对路径/正式旁白.mp3 --bgm builtin
python3 scripts/html_pipeline.py build /绝对路径/my-video --config /绝对路径/sound-ready/recipe.json --install
```

没有正式录音时，先按 [声音准备与排错](audio-production.md) 使用实际可用的外接TTS或取得配音文件。普通讲解默认要求BGM和旁白，不可自行设置audio_required:false。只要人声文件未就绪，就不能把静音或仅字幕版本交成完成片。

Node/npm 不在 PATH 时核对已有工具链；有 NVM 的环境可加载已安装的 Node 22+。FFmpeg/ffprobe 缺失时按宿主允许方式准备或说明阻塞，不改成视频模型任务。

工程包含 `package.json`、`index.html`、`compositions/`、`lib/gsap.min.js`（安装阶段从 npm 依赖复制）、`assets/`、`recipe.json` 与 `timeline.json`。先由统一 prepare_video 按 [视频制作流程](video-mode.md) 生成本期 recipe，build 才会生成本期图层、文字、动作和声音。输出仍可直接编辑 HTML。

只有确需从零写特殊设计时才用 `init /绝对路径/my-video --install`。它生成8秒英文技术种子，不是默认的剪贴手账成片模板。

## 五部分落地

| 部分 | HTML 实现 |
| --- | --- |
| 片头 | opening 子合成内的照片/人物层、主题层和揭示动画 |
| 每幕 | 每幕一个子合成；主图、细节图、圈选和文字分别为元素 |
| 音乐转场 | 根文件独立 audio；画面过渡与音乐时段、音量、淡入淡出 |
| 视觉包装 | 一致的 CSS 变量、组件样式、字体与字幕子合成 |
| 旁白 | 正式音轨与字幕事件，依据真实发声区间安排画面 |

种子只示范结构，不能只改标题就当五部分已完成。按内容增减幕、布局和包装，不把种子的三幕变成永久内容模板。

## 编写合同

1. 根 `#root` 声明 `data-composition-id`、`data-width/height`、`data-duration`、`data-fps`。各幕 host 的 `data-start` 为全片时间，子幕内部从 0 开始。
2. 子幕样式、标记与脚本都放 `<template>` 内。host ID、子幕 composition ID 与 timeline key 相同。子幕根使用 `#root {position:absolute; inset:0}`。
3. timed 元素有稳定 ID、`class="clip"`、`data-start`、`data-duration`。z-index 决定画面叠放，轨道序号只决定时间轴分轨。
4. 每幕注册一条 paused GSAP timeline，用绝对秒数的 `fromTo`；最后写入 `window.__timelines[幕ID]`，根 timeline 不再嵌套各幕。
5. 状态只由时间决定，不用实时计时器、未播种随机数或无限循环。不让 CSS 与 GSAP 同时修改同一元素 transform。
6. 不动画化 clip 的 display/visibility/autoAlpha；进入退出在其子元素完成。有效区间为 `[start,end)`，重要终态在结束前落定。
7. 图片、音频与字体放本地 assets，渲染时不联网请求。中文字体从真实来源取得文件并用 @font-face 引用；核对字体可用、字符完整和使用条件。
8. audio 有 ID，用 `data-start/duration/media-start/volume/fade-in/fade-out` 表达时段、源偏移和声音变化。不要手动 play/pause/seek 媒体。视频明确保留音频或 muted。
9. 字幕和长文保持文字元素；按手机画幅实际排版，保护被讲解对象，不把整段解释烘焙成图片。

音轨写法示例，数值要换成真实工程值：

```html
<audio id="narration" class="clip" src="assets/narration.wav"
 data-start="0" data-duration="30" data-volume="1" data-track-index="10"></audio>
<audio id="bgm" class="clip" src="assets/music.mp3"
 data-start="0" data-duration="30" data-media-start="12" data-volume="0.1"
 data-fade-in="0.3" data-fade-out="1" data-track-index="11"></audio>
```

## 检查与导出

```bash
python3 scripts/html_pipeline.py check /绝对路径/my-video
python3 scripts/html_pipeline.py snapshot /绝对路径/my-video --review
python3 scripts/html_pipeline.py preview /绝对路径/my-video
python3 scripts/html_pipeline.py render /绝对路径/my-video --quality delivery
```

脚本调用工程本地固定版本 CLI。render 前自动 check，出错停止，不切其他引擎。依赖缺失会报告安装命令。默认输出 `film.mp4`，已有文件不覆盖，指定新文件名保留旧版。

有时间轴时，render结束后自动执行deliver：核对真实编码、尺寸、帧率、时长、所需音轨和实际素材，然后生成播放页、测量电平、导出可编辑ZIP。已有实际MP4可用 `deliver /绝对路径/my-video --output film.mp4` 单独完成该步骤。没有timeline.json的手写工程会明确标记未完成交付检查，不能仅凭渲染返回就宣称完整交付。

按宿主允许方式检查实际帧、手机可读性、声音和同步；不允许自动审片时交用户判断。音量先在HTML中确定；输出技术测量过低或有削波时根据真实轨道修正，并保持源工程与成片一致。交付完整HTML工程；播放页只是便于观看，不能代替源合成。

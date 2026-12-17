# 旅行视频制作流程（v2.0 HTML 引擎）

所有旅行视频均通过统一入口 `scripts/prepare_video.py` 编译为可寻址 **HTML + CSS + GSAP + HyperFrames** 工程，再由 `scripts/html_pipeline.py` 质检、抽帧与逐帧渲染导出 MP4。

## 四部分计划结构（`version: 2`）

AI 写定一份 JSON 计划，包含以下核心字段：

- `version`: 固定 `2`
- `title`: 视频标题
- `canvas`: 默认 `{"width": 1080, "height": 1920, "fps": 30}`
- `copy`: `{"body": "完整定稿正文", "sections": [{"id": "s1", "text": "..."}]}`，`body` 必须与有序 `sections` 拼接一致
- `presentation`:
  - `primaryMechanism`: `"travel-journal"` | `"cinema-vlog"` | `"fragment-grid"`
  - `purpose`: `"vlog"` | `"route-guide"` | `"photo-montage"` | `"city-walk"` | `"story"`
  - `reason`: 为什么选这套视觉机制
- `assets`: `[{"id": "p1", "src": "photos/01.jpg", "source": "来源", "credit": "署名"}]`
- `opening`: 片头幕（`duration`, `readingSeconds`, `actionSeconds`, `background`, `design: {mechanism, elements}`, `captions`）
- `scenes`: 正文幕数组（每幕含 `id`, `function`, `duration`, `purpose`, `background`, `transition?`, `design: {mechanism, elements}`, `captions`）
- `global`:
  - `visual`: `{"palette": "random" | "<presetId>" | {paper, pink, green, highlight, ink, caption-bg}, "captionStyle": "caption"|"caption-cinema"|"caption-clean", "artReason": "..."}`（`travel-journal` 推荐省略 `palette` 或填 `"random"`，自动从 10 套精选高对比手账配色池中随机挑选并冻结写入产物）
  - `music`: `{"trackId": "km-usuan1100499"|"km-usuan1400054", "offset": 12, "beatSync": true, "beatSnapWindow": 0.35, "reason": "...", "transitions": {"style": "..."}, "sfx": {"enabled": true}}`（也支持 `customAudio` 传入用户自有授权音频路径；`music_only` 下默认开启 `beatSync`，自动将各幕切点吸附到实测强拍）
  - `voice`: `{"mode": "music_only"|"narrated"|"silent", "preset?": "low-chat"|"edge"|"host-tts", "speed?": 1.0, "reason?": "..."}`（默认 `music_only` 纯音乐快节奏卡点；攻略口播时切 `narrated`）

## 节奏、字幕与旁白规则

- **默认纯音乐卡点（`mode: "music_only"`）**：画面以视觉氛围与快节奏切镜为主（推荐单幕 0.8–2.0 秒、全片 12–16 秒），`captions` 可留空 `[]`，不遮挡风景；完整发布正文保留在 `copy.body` 并输出到 `copy.txt`。编译时自动运行 `analyze_music_beats.py` 将切点吸附到真实鼓点，结果写入 `receipt.json` 的 `beat_sync` 与 `timeline.json` 的 `markers`。
- **攻略口播模式（`mode: "narrated"`）**：每幕 `captions` 必须绑定 `copy.sections` 并完整覆盖 `copy.body`，`prepare_video.py --tts auto` 生成逐句旁白并按发声时长延长画面，BGM 自动压低。

## 执行命令

```bash
# 1. 编译工程并自动配音、安装 HyperFrames/GSAP 依赖
python3 scripts/prepare_video.py plan.json --out ./travel-project --font-config font-config.json --tts auto --install

# 2. 检查时间轴、资源与排版
python3 scripts/html_pipeline.py check ./travel-project

# 3. 导出审片关键帧
python3 scripts/html_pipeline.py snapshot ./travel-project --review

# 4. 逐帧渲染交付级 MP4 并生成预览页与可编辑 ZIP
python3 scripts/html_pipeline.py render ./travel-project --quality delivery
```

## 地图路线集成

当内容涉及多站点攻略时，先按 [有来源服务底图](video/service-basemap.md) 使用 `scripts/capture_service_basemap.mjs` 截取真实底图并登记来源与署名，然后在对应幕中用 `{"type": "photo", "asset": "map1", "frame": "map", "fit": "cover"}` 展示，配合 `ticket` / `stamp` 文字层说明站点顺序和交通耗时。

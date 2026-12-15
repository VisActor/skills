# `product-promo-video` 模板输入契约（`v1.2.0`）

## 音频优先双阶段管线

1. **节拍器先行（`scripts/beat_grid.py`）**：支持对参考音频（默认内置 `assets/audio/opus_showcase_bgm.m4a`）执行帧级谱通量自相关节拍检测，按 `bpm` 与 `fps` 将单拍严格量化为整数帧（如 `30fps` 下 `120 BPM` = `15 frames/beat = 0.5000s`，`8 beats = 4.0000s`），输出 `beat_grid.json`（含全片拍点表、重拍能量峰值与 `Riser / Hit / Whoosh` 音效触发点）。
2. **时间轴对齐（`scripts/prepare_video.py`）**：所有镜头硬切、章回半拍军鼓下划线甩出、重低音舞台落拍、高潮半拍密集快闪（`rapidMontage`）以及尾奏主和弦标题定格均严格绑定拍点帧号，实现 `0.000ms` 零脱拍。
3. **原曲混音与转场润色（`scripts/synthesize_promo_audio.py`）**：默认 `--bgm auto` 直接解码内置高能卡点 BGM（`-16 LUFS` 标准化），并在跨镜头切点叠加克制的立体声 **Riser + Hit + Whoosh** 过渡润色（`--sfx-gain 0.16`）；也支持 `--bgm /path/to/custom.mp3` 传入任意外部 BGM 或 `--bgm procedural` 纯程序化合成。

## 主机制：`code-manifesto-showcase`（代码游标宣言 + 多模态能力快闪秀）

输入 JSON 顶层结构：

```json
{
  "mechanism": "code-manifesto-showcase",
  "width": 1280,
  "height": 720,
  "fps": 30,
  "bpm": 120,
  "lockToFrames": true,
  "intro": {
    "shot1Beats": 6,
    "shot2Beats": 6,
    "bridgeBeats": 4,
    "greeting": "Hello, 我是 OpenKit Studio。",
    "line1": "不只是一份提示词列表，而是",
    "line1Accent": "可自进化的视觉技能仓库",
    "line2Top": "告别黑盒抽卡，告别不可控幻觉。",
    "line2Main": "每一次专业交付——都由",
    "line2Highlight": "确定性代码驱动",
    "codeMatrix": [
      "packages/core -> packages/cli -> packages/studio",
      "src/compiler.ts  src/timeline.ts  src/renderer.ts"
    ],
    "bridgePrefix": "当一句自然语言，唤醒 ",
    "bridgeHighlight": "30+ 个专业视觉模块",
    "bridgeSuffix": " ——"
  },
  "modules": [
    {
      "intertitleBeats": 2,
      "stageBeats": 6,
      "intertitle": {
        "theme": "dark | paper | crimson | violet | sage | obsidian",
        "kicker": "想让冷冰冰的业务报表",
        "headline": "开口讲故事？",
        "highlight": "讲故事",
        "watermark": "数据叙事",
        "accentColor": "#3b82f6"
      },
      "stage": {
        "stageType": "chart-race | editorial-spread | deck-stage | card-fan | phone-reel | code-architecture"
      }
    }
  ],
  "rapidMontage": {
    "intertitleBeats": 2,
    "cardBeats": 0.5,
    "intertitle": {
      "theme": "paper",
      "kicker": "不止这些核心赛道——",
      "headline": "还有更多？",
      "highlight": "更多",
      "watermark": "MORE ++",
      "accentColor": "#e07a5f"
    },
    "cards": [
      { "tag": "SKILL · 01", "title": "交互式图表", "sub": "Spec 驱动零幻觉渲染", "accent": "#3b82f6", "bg": "#0b1120" }
    ]
  },
  "outro": {
    "summaryBeats": 5,
    "heroBeats": 7,
    "summaryTop": "以上每一种专业交付，",
    "summaryPrefix": "都生长自",
    "summaryHighlight": "同一个开源工程仓库",
    "summarySuffix": "。",
    "brandTitle": "OpenKit Studio",
    "specLine": "30+ 内置模块 · 模块化插件架构 · 0 视频大模型 · 100% 确定性代码",
    "ctaQuestion": "下一句 Prompt，你想创造什么？",
    "repoBadge": "org / openkit-studio"
  }
}
```

## 六种内置动态舞台（`stage.stageType`）

1. **`chart-race`**：动态水平渐变排行条 + 平滑趋势折线 + 右下角巨型镂空年份/指标水印 + 浮动 KPI 胶囊。
2. **`editorial-spread`**：暖白艺术纸 + 黄金分割网格辅助线 + 衬线报头 + 三栏非对称信息图卡片与 SVG 圆环指标。
3. **`deck-stage`**：3D 透视演示舞台，居中主幻灯片 + 两侧扇形分镜幻灯片展开 + 底部章节进度条。
4. **`card-fan`**：4 张 `3:4` 卡片扇形弹簧入场（支持传入本地图片 `image` 或使用内置多色视觉排版卡）。
5. **`phone-reel`**：左侧巨幅 `9:16` 镂空字与技术规格，中央钛金属手机真机框循环快切多张竖屏海报（`posters`），右侧弹簧弹出用户评论气泡（`bubbles`）。
6. **`code-architecture`**：左侧暗色 IDE 终端高亮展示核心工程文件（如 `AGENTS.md`），右侧发光节点流展示架构闭环与兼容宿主徽章。

---

## 电影级与强卡点竖屏 3:4 四大机制（`cinema_templates.py` + `beat_flash_templates.py`）

以下 4 套机制与主机制 `code-manifesto-showcase` 均默认输出 `1080×1440`（`3:4`）@ `30fps`，支持通过 `aspect` 切换 `9:16` / `16:9` / `1:1`，且所有展示项同时支持静态图 `image`、交互网页录屏帧目录 `framesDir`（自动打包至 `assets/media/seq-XX/`）及交互网页窗框 `browserBar`：

### 1. `eclipse-cinema`（黑曜石星跃 + 日蚀微距大片）
- 示例配方：`engines/launch/examples/eclipse-cinema-example.json`
- 核心字段：`brand`（`name`, `tagline`, `command`, `platforms`）、`hook`（`line1`, `line2`, `prefix`, `brand`）、`workspace`（`title`, `sidebarItems[]`, `greeting`, `prompt`, `status`）、`chapters[]`（每章含 `title`, `subtitle`, `items[{ name, desc, image?, framesDir?, fit? }]`）、`codeLines[]`（激光转场背景代码）、`narration[{ start, spoken }]`。

### 2. `hardware-3d-reel`（3D 触感按键 + 丝带剪辑台快剪）
- 示例配方：`engines/launch/examples/hardware-3d-reel-example.json`
- 核心字段：`brand`、`opener`（`windowTitle`, `badge`, `audioTag`, `question`）、`pivot`（`text`）、`studio`（`title`, `exportLabel`, `thumbs[]`, `items[{ label, image?, framesDir? }]`）、`focus3d`（`inspectorTitle`, `metricLabel`, `metricValue`, `items[{ url, image?, framesDir? }]`）、`exploded`（`sidebarTitle`, `thumbs[]`, `items[{ name, bg, image? }]`）、`finale`（`ctaLabel`, `brand`, `tagline`, `command`, `footer`）、`narration[]`。

### 3. `art-style-flash`（艺术史风格快闪 · 128 BPM 无旁白）
- 示例配方：`engines/launch/examples/art-style-flash-example.json`
- 核心字段：`bpm`（默认 `128`）、`brand`、`opener`（`logoChar`, `leftDigits`, `rightDigits`, `subtitle`）、`chapters[]`（2–5 章，每章含 `num`, `kicker`, `title`, `subtitle`, `theme: "blueprint"|"prism"|"gold"|"pop"`, `tags[]`, `items[{ label, pill, sub?, image?, framesDir?, browserBar?, urlLabel?, featurePills? }]`）、`strobe[]`（可选，默认自动从各章抽取 0.5 拍极速闪切）、`finale`（`tagline`, `ctaCmd`, `url`）。全程纯音乐无旁白，片尾骤静硬切纯黑定格。

### 4. `kinetic-drop-launch`（潮牌/硬件发布会巨字卡点 · 120 BPM 无旁白）
- 示例配方：`engines/launch/examples/kinetic-drop-launch-example.json`
- 核心字段：`bpm`（默认 `120`）、`brand`、`accentWord`、`logoChar`、`openerMeta`、`openerSub`、`filmstrip[]`（可选）、`slashHero`（`image?`, `framesDir?`）、`chapters[]`（2–5 章，每章含 `num`, `kicker`, `title`, `subtitle`, `style: "cobalt"|"wireframe"|"repeat-wall"|"crimson-drop"`, `wallWords[]`, `items[{ label, pill, sub?, image?, framesDir?, browserBar?, urlLabel?, featurePills? }]`）、`finale`（`brand`, `tagline`, `ctaCmd`, `url`）。全程纯音乐无旁白。

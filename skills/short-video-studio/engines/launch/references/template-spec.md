# `product-promo-video` 模板输入契约（`v1.4.0`）

## 音频优先双阶段管线

1. **节拍器先行（`scripts/beat_grid.py`）**：支持对参考音频（默认内置 `assets/audio/opus_showcase_bgm.m4a`）执行帧级谱通量自相关节拍检测，按 `bpm` 与 `fps` 将单拍严格量化为整数帧（如 `30fps` 下 `120 BPM` = `15 frames/beat = 0.5000s`，`8 beats = 4.0000s`），输出 `beat_grid.json`（含全片拍点表、重拍能量峰值与 `Riser / Hit / Whoosh` 音效触发点）。
2. **时间轴对齐（`scripts/prepare_video.py`）**：所有镜头硬切、章回半拍军鼓下划线甩出、重低音舞台落拍、高潮半拍密集快闪（`rapidMontage`）以及尾奏主和弦标题定格均严格绑定拍点帧号，实现 `0.000ms` 零脱拍。
3. **原曲混音与转场润色（`scripts/synthesize_promo_audio.py`）**：默认 `--bgm auto` 直接解码内置高能卡点 BGM（`-16 LUFS` 标准化），并在跨镜头切点叠加克制的立体声 **Riser + Hit + Whoosh** 过渡润色（`--sfx-gain 0.16`）；也支持 `--bgm /path/to/custom.mp3` 传入任意外部 BGM 或 `--bgm procedural` 纯程序化合成。

## 主机制：`code-manifesto-showcase`（代码游标宣言 + 多模态能力快闪秀）

输入 JSON 顶层结构：

```json
{
  "mechanism": "code-manifesto-showcase",
  "aspect": "3:4",
  "width": 1080,
  "height": 1440,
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
    "line2Top": "告别黑盒抽卡，告别不可控输出",
    "line2Main": "从动态图表到互动网页，",
    "line2Highlight": "一句 Prompt 直出真实作品",
    "codeMatrix": [
      "packages/core -> packages/cli -> packages/studio",
      "src/compiler.ts  src/timeline.ts  src/renderer.ts"
    ],
    "bridgePrefix": "当一句自然语言，唤醒",
    "bridgeHighlight": "全套视觉与数据引擎",
    "bridgeSuffix": ""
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
        "stageType": "live-media | waterfall | chart-race | editorial-spread | deck-stage | card-fan | phone-reel | code-architecture"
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

## 八种内置动态舞台（`stage.stageType`）与视觉排版规范

1. **`live-media`（实机录屏 / 网页预览 / 双模式多图画廊，推荐用于真实产品能力秀）**：
   - 支持单段或 `items[]` 多能力分段轮播，每次能力切换自动轮换 **4 种动效转场**（横切斜推 + 扫光、3D 透视翻转、快门裁切缩放、顶部落拍弹入），并配底部极简 120 BPM 跳动频谱条与章节进度条。
   - **极简无框标题结构**：使用 `skillName` + `skillEffect` 组成单行主标题（`能力名 · 效果`），内置开源展示字体（`SmileySans-Oblique` 得意黑 / `Syne` / `Space Grotesk`），**去掉冗余副标题、底部标签胶囊与媒体外边框**，画面更干净紧凑。
   - **单能力实机素材**：支持 `framesDir`（网页/动效逐帧录屏目录 `f_000.jpg..`）、`image`（单张高清图）、`browserBar: true`（交互网页顶栏预览框，可配 `urlLabel`）与 `portrait: true`（竖屏 3:4/9:16 作品居中特写）。
   - **多图画廊模式（`galleryDir` 或 `gallery[]` + `galleryStyle`，避免密集静态拼图）**：
     - **`galleryStyle: "concave-ribbon"`**（浅色美术馆风 3 轨曲面流，默认浅米灰点阵背景 `#f4f4f0`）：**3 条舒朗轨道 × 5 张大尺寸高清卡片**，中轨反向漂移、边缘自然放大、相邻行零重复零重叠，适合多类商业图表/UI 作品总览。
     - **`galleryStyle: "depth-flythrough"`**（深空暗黑 3D 纵深穿透画廊，默认暗黑 `#07090f` + 主题色微光）：精选 **8 张超大高清图板**沿 3D Z 轴（`perspective: 1350px`）由远及近掠过焦点，任意时刻仅聚焦 1 张正中高亮主角图 + 2 张斜对角物理亮度衰减配图（零半透明重影）。
     - **反重复建议**：若相邻两章均需展示多张静态作品图，建议交替采用 **浅色 `concave-ribbon` → 暗黑 `depth-flythrough`**，既控制单屏图片密度又形成强烈明暗节奏反差。
2. **`waterfall`（三栏反向滚动瀑布流墙）**：通过 `imagesDir`（图片目录）或 `images[]` 传入多张竖版画报、杂志排版、海报或设计稿，渲染 3 栏错速对向滚动瀑布流与顶部/底部渐隐遮罩，并支持 `skillName` + `skillEffect` 极简主标题。
3. **`chart-race`**：动态水平渐变排行条 + 平滑趋势折线 + 右下角巨型镂空年份/指标水印 + 浮动 KPI 胶囊。
4. **`editorial-spread`**：暖白艺术纸 + 黄金分割网格辅助线 + 衬线报头 + 三栏非对称信息图卡片与 SVG 圆环指标。
5. **`deck-stage`**：3D 透视演示舞台，居中主幻灯片 + 两侧扇形分镜幻灯片展开 + 底部章节进度条。
6. **`card-fan`**：4 张 `3:4` 卡片扇形弹簧入场（支持传入本地图片 `image` 或使用内置多色视觉排版卡）。
7. **`phone-reel`**：左侧巨幅 `3:4` / `9:16` 镂空字与技术规格，中央钛金属手机真机框循环快切多张竖屏海报（`posters`），右侧弹簧弹出用户评论气泡（`bubbles`）。
8. **`code-architecture`**：左侧暗色 IDE 终端高亮展示核心工程文件（如 `AGENTS.md`），右侧发光节点流展示架构闭环与兼容宿主徽章。

### 排版与换行防错守则（`code-manifesto-showcase`）
- **杜绝孤字换行与拖尾破折号**：引擎已内置 `text-wrap: balance`、开场过场双行语义分行（`bridgePrefix` 与 `bridgeHighlight` 分行居中）与品牌终章单行不换行（`white-space: nowrap`）；写配方时请将 `bridgeSuffix` 留空（`""`），避免在过场句尾出现多余的 `——` 破折号，主标题与品牌名保持精炼。
- **全量媒体预加载**：所有 `galleryDir`、`imagesDir`、`images[]` 与 `image` 均由引擎自动预加载并同步解码（`decoding="sync"`），杜绝首帧白卡闪烁。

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
- 核心字段：`bpm`（默认 `120`）、`brand`、`accentWord`、`logoImage`（真实官方 Icon，未传时自动隐藏徽标位，不虚构单字方块）、`openerMeta`、`openerSub`、`filmstrip[]`（可选）、`slashHero`（`image?`, `framesDir?`）、`chapters[]`（2–5 章，每章含 `num`, `kicker`, `title`, `subtitle`, `style: "cobalt"|"wireframe"|"repeat-wall"|"crimson-drop"`, `wallWords[]`, `items[{ label, pill, sub?, image?, framesDir?, browserBar?, urlLabel?, featurePills? }]`）、`finale`（`brand`, `tagline`, `ctaCmd`, `url`）。全程纯音乐无旁白。

### 5. `product-story-demo`（文章/功能演示商业片 · 天蓝纯白工作台，支持任意文章与 Skill 脚本）
- 通用范式：天蓝柔和摄影棚底色（支持 `theme.palette`: `"sky" | "warm-ivory" | "mint" | "indigo"`）+ 浮空纯白 macOS 窗体 + 真实官方 Icon（`brand.logoImage`，未传自动隐藏，严禁自造图标）+ 矢量光标点击触发 + 3D 透视实机成品展示 + 浅/深双场景画廊 + 硬切纯白品牌终章。
- 统一字体体系（`fontPreset`，所有 `launch` 模版通用）：基于 `scripts/studio_fonts.py` + `assets/font-lock.json` 按文案字符子集加载锁定字体（`Noto Sans SC` / `Noto Serif SC` / `Barlow Condensed` / `Long Cang` + 本地内置 `Smiley Sans` / `Syne` / `Space Grotesk`），可选 `"doubao-clean"`（默认）、`"editorial-serif"`、`"kinetic-pop"`、`"tech-cinema"`、`"editorial-warm"`、`"bold-poster"`。
- 6 种可自由编排场景（`scenes[]`，每场 `spoken` 自动驱动时长与单数据源字幕，零音画漂移）：
  1. `opener-laptop`：浮空工作台开场（`kicker`, `appTitle`, `greeting`, `subGreeting`, `placeholder`, `pills[]`, `activePill`）+ 矢量光标平滑点击目标胶囊。
  2. `kinetic-title`：大字节奏过场/痛点宣言（`kicker`, `lines[]`, `highlight`, `caption`）。
  3. `prompt-chat`：交互对话指令触发（`windowTitle`, `skillTag`, `skillDesc`, `attachment{ badge, name, meta }`, `prompt`, `replyStatus`）+ 打字机与发送按钮点击。
  4. `perspective-showcase`：3D 透视浮空 macOS 成品展台（`kicker`, `title`, `highlight`, `subtitle`, `windowTitle`, `floatingChip`, `showCursor`, `items[{ image?, framesDir?, title, badge, chip?, bg?, fit? }]`）。
  5. `scene-gallery`：多场景/浅深色切换画廊（`kicker`, `heading`, `highlight`, `subheading`, `cards[{ image?, framesDir?, label, tag, cardTheme: "light"|"dark", bg? }]`）。
  6. `outro-brand`：硬切纯白品牌收尾（`brandTitle`, `slogan`, `cta`, `footnote`），自动展示真实 `brand.logoImage`。

### 6. `editorial-explainer`（教程 / 科普口播讲解模版 · 暖纸宋体 + 豆包工作/飞书云文档实机模拟 + 局部放大镜）
- 示例配方：`engines/launch/examples/editorial-explainer-example.json`；完整方法论见 `references/tutorial-explainer-guide.md`。
- 视觉与音画基线：暖米白建筑方格纸（`theme.palette`: `"warm-paper" | "swiss-cream" | "slate-lab"`）+ `fontPreset: "editorial-serif"`（`Noto Serif SC` 标题 + `Noto Sans SC` 正文 + `Barlow Condensed` 数字）+ 砖红手绘下划线 + 单数据源口播旁白（`voiceGender: "male" | "female"`，`bgmVolume: 0.10`）与底栏字幕胶囊。
- 7 种可自由编排场景原语（`scenes[]`，全部通过 `canvasRect()` 动态校准光标，零硬编码业务字段）：
  1. `agenda-cards`：开场 3 点提纲卡（`kicker`, `title`, `highlight`, `subtitle`, `cards[{ title, tag, desc }]`），第 0 帧直接呈现标题与首张 `01` 卡片。
  2. `thesis-compare`：痛点对比卡（`before{ title, badge, points[] }`, `after{ title, badge, points[] }`）。
  3. `interactive-workflow`：**豆包工作双栏工作台实机交互模拟**（`appName`, `modelName`, `greeting`, `welcomeSub`, `skillTag`, `sidebarTasks[]`, `quickPrompts[]`, `attachment{ badge, name, meta }`, `prompt`, `composerPlaceholder`, `steps[]`, `image`, `tooltips[{ x, y, title, rows[] }]`, `actions[]`, `toastText`）：发送前居中欢迎区与已上传文件卡（零大块空白），点击发送后切入真实对话流、步骤勾选、交互成品悬停查数与一键写入提示。
  4. `chart-spotlight`：像素级 `1.6×–2.3×` 实时局部放大镜拆解（`image`, `callouts[{ label, sublabel, x, y, zoom }]`），自动计算 `object-fit: contain` 真实图幅边界，放大镜视口与光环零漂移。
  5. `catalog-gallery`：多主题参考范式画廊（`categories[]`, `items[{ image, title, note, badge, catIdx }]`），顶部主题胶囊自动联动高亮。
  6. `doc-embed-demo`：**飞书云文档嵌入与二次编辑实机模拟**（`breadcrumb`, `docTitle`, `docH1`, `docMeta`, `pluginName`, `cardBadge`, `outline[]`, `cards[{ image, label, docHeading, callout }]`, `hoverTips[{ title, lines[] }]`, `editTable{ headers[], rows[][], editRowIdx, editColIdx, beforeVal, afterVal }`, `themeButtons[]`, `editPrompt`, `applyBtnText`, `toastText`, `commentAuthor`, `commentText`）：真实飞书顶栏/左侧目录/悬浮块工具条/滑入式右侧改数抽屉，同步提示位于卡片顶缘，零遮挡 H1 标题与右下角评论。
  7. `outro-card`：品牌总结与行动卡（`brandTitle`, `slogan`, `bullets[]`, `cta`, `footnote`），自动展示真实 `brand.logoImage`。

### 7. `data-physics-cinema`（暗夜数据物理科普大片 · 真实 CSV/参数化粒子变形 + 统计反转揭秘）
- 示例配方：`engines/launch/examples/data-physics-cinema-example.json`。
- 视觉与音画基线：暗夜观测站星野（`theme.palette`: `"obsidian-cyan" | "emerald-matrix" | "amber-telemetry"`）+ `fontPreset: "editorial-serif"` + 暗黑电子低通配乐（`opus_showcase_bgm.m4a` 压低至 `0.13`）+ 单数据源口播旁白与底部星际字幕胶囊。
- 通用数据层（`data` 区块，零题材硬编码）：
  - **真实数据模式**：传 `csvPath` 或 `jsonPath`，配 `valueField`、`groupField`、`xField`、`yField`、`valueScale`、`groupLabels`、`valueUnit`、`countUnit`、`xLabel`、`yLabel`；编译器自动计算均值、10/20/30 分箱、各组四分位/离群点、整体与分组 OLS 回归系数 `r`。
  - **纯概念演示模式**：无 CSV 时配置 `syntheticGroups[{ id, label, n, vMean, vStd, xMean, xStd, yMean, yStd, r, outliers? }]`，确定性种子自动生成满足该统计特征的粒子群。
- 7 种可自由编排场景原语（`scenes[]`，同一批 `N` 颗粒子跨幕连续平滑变形）：
  1. `mean-shatter`：单一巨幅均值数字（`heroNumber`, `warningBadge`, `rangeLabel`）炸裂成 `N` 颗粒子落入分布直方图。
  2. `bin-morph`：多档分箱（`bins: [10, 20, 30]`）实时变形与激光扫描读数，末档可亮出 `peakNote` 与 `peakValue`。
  3. `group-boxplot`：粒子飞散入 2–4 条分组泳道，绘制发光箱线图与脉冲离群点，配 `footerNote` 与 `footerTag`。
  4. `scatter-reveal`：二维散点「单色错觉拟合线（`beforeTitle`, `overallLineLabel`）→ 指令胶囊（`commandText`）与电光冲击波 → 分组着色反转多条趋势线（`afterTitle`）与底部相关系数图例」。
  5. `lab-monitors`：粒子退为深空星野，平滑轮展暗夜监视器（`monitors[]`，每项支持单屏 `image` 或三联诊断屏 `layout: "triple", panels[{ title, subtitle?, image, accent? }]`）。
  6. `prompt-showcase`：暗黑指令条（`attachment`, `skillTag`, `prompt`）+ 能力胶囊（`badges[]`）+ 双卡实机成品展台（`cards[{ image, label? }]`）。
  7. `orbit-outro`：全部粒子汇聚成三层旋转轨道星环，环绕真实官方 `brand.logoImage` + `brandTitle` + `slogan` + `cta` + `footnote`。

### 8. `editorial-flipbook`（纸本翻页画报电影 · 3D 实体翻页 + 报刊亭出版美学 + 逐词音画锁步）
- 示例配方：`engines/launch/examples/editorial-flipbook-example.json`。
- 视觉与音画基线：
  - 3 套实体出版纸感主题（`theme.palette`: `"archival-linen"` 暖亚麻棉纸 / `"gallery-ivory"` 画廊象牙白 / `"mocha-press"` 摩卡印刷室）+ 微量胶片模拟颗粒 + `fontPreset: "editorial-serif"`（`Noto Serif SC` + `Noto Sans SC` + `Barlow Condensed`）+ 纪录片式深色细红边衬线字幕，全程**零圆角白卡片、零 999px 彩色胶囊**。
  - 默认内置程序化合成的 **96 BPM G 大调阳光咖啡馆 Bossa 配乐**（`sunlit_cafe_bgm.wav`，尼龙吉他和弦分解 + 明亮电钢 + 轻拂沙锤，松弛明快、不忧郁不滑稽），也支持 `--bgm` 替换外置音频；默认中文温润男声 `zh-CN-YunxiNeural`（`+2%`），可通过 `voiceGender` / `voiceRate` 调整。
  - **自动逐词音画锁步（`cuePhrase`）**：`blueprint-morph` 的 `rows[].cuePhrase`、`flipbook` 的 `pages[].cuePhrase`、`desk-fan` 的 `typePhrase` / `fanPhrase` 会按旁白原文字符位置自动计算精确触发百分比，使线框擦现、3D 翻页与纸张翻页音效严丝合缝贴合解说词。
- 6 种可自由编排场景原语（`scenes[]`，图片路径自动经 `_bundle_media` 打包，含二维 `columns[][]` 与 `cards[]`）：
  1. `photo-masthead`：全屏情绪摄影刊头开场（`image`, `kicker`, `title`, `highlight`, `quote`, `quoteMeta`），带慢速 Ken Burns 推镜与宋体引语浮现。
  2. `blueprint-morph`：斜体罗马数字印刷目录 + 裁切角标画框（`kicker`, `title`, `highlight`, `subtitle`, `rows[{ roman?, kind, rule?, desc, layoutType: "portrait-side"|"hero-route"|"press-columns", image?, cuePhrase? }]`），按 `cuePhrase` 从蓝图线框垂直擦现成实拍画报页。
  3. `flipbook`：真实 3D `rotateY` 实体书脊翻页舞台（`title`, `highlight`, `pages[{ image?, tag, cap, cuePhrase? }]`），每次翻页同步书脊折光阴影与纸张翻页声。
  4. `fullbleed-wall`：边到边三栏反向错速通栏画报墙（`title`, `highlight`, `genres[]`, `columns[[img...], [img...], [img...]]`），无外框纯画报铺满视口。
  5. `desk-fan`：深胡桃木暗调设计师工作台（`kicker`, `title`, `highlight`, `skillLabel`, `metaLabel`, `prompt`, `specs[]`, `typePhrase?`, `fanPhrase?`, `cards[img | { image, label? }]`），发丝细线引言打字后三张 3:4 实体画报扇形摊开。
  6. `colophon-outro`：博物馆/出版社双细线版权页终章（`pressTag`, `brandTitle`, `slogan`, `cta`, `footnote`），自动展示真实 `brand.logoImage` 与印章按钮。

### 9. `spatial-odyssey`（一镜到底 3D 空间运镜大片 · 真实软件开场 + 旋转卫星星图 + 四岛俯冲）
- 示例配方：`engines/launch/examples/spatial-odyssey-example.json`。
- 视觉与音画基线：
  - 3 套深空画廊主题（`theme.palette`: `"midnight-cosmos"` 午夜星图 / `"deep-slate"` 深岩蓝 / `"warm-obsidian"` 暖黑曜石）+ `4200×4200` 单一连续无限画布 + `fontPreset: "tech-cinema"`（`Smiley Sans` + `Noto Sans SC` + `Space Grotesk`）+ 右上角实时坐标缩放指示器 + 无边框电影描边字幕。
  - 默认内置强鼓点实录电子摇滚配乐 `assets/music/tracks/cutting-edge.mp3`（CC BY 4.0，自动 `2.4kHz -4dB` 人声频段避让 EQ），也支持 `--bgm` 替换或 `procedural` 兜底；默认中文口播 `zh-CN-YunxiNeural`（`+8%`）。
- 6 幕一镜到底结构：
  1. `opener`（真实办公软件开场）：红褐顶栏 PowerPoint 窗口 + 左侧 4 张实拍缩略图 + 鼠标逐页点击 `Slide 1 → 2 → 3` 硬切翻页，2.35 秒解体升空。
  2. `orbit`（13 节点行星公转星图）：无中心触发线遮挡；三层同心罗盘光环反向旋转 + 8 张真实作品卫星图卡（`orbit.satellites[]`，缺省自动从主岛抽帧补全）沿 `R=780` 轨道持续公转并自动反向补偿保持水平 + 镜头轻幅旋转巡航。
  3. `islands[0..3]`（4 座动态/高清主岛俯冲）：分别锚定 NW/NE/SW/SE 四象限，每座支持 `video`（MP4/MOV/GIF 自动 10fps 抽帧）、`framesDir` 或 `image`；`islands[3].promptCard` 可选开启第 3→4 岛间的悬浮一句需求节点停顿。
  4. `finale`（四岛同屏全景收束）：镜头拉回 29% 轨道全景，4 座主岛与 8 张卫星图同步运转，中央浮现带官方 `brand.logoImage` 的品牌 CTA 卡片。

### 10. `fx-magnifier-cinema`（暗黑动感花字 + 光学放大镜实录大片 · 原比例零裁切 + 2D Canvas 序列）
- 示例配方：`engines/launch/examples/fx-magnifier-cinema-example.json`。
- 视觉与技术基线：
  - 暗黑电影舞台 + 金属渐变花字（`hz-gold` / `hz-cyan` / `hz-pink` / `hz-emerald`）、巨型镂空幽灵数字水印、斜贴霓虹彩带与发光画笔下划线（零素薄边框卡片），底部常驻 36 柱双色声波律动。
  - **100% 原比例零裁切 + 2D Canvas 确定性播放**：所有视频/帧序列输入（`video` 自动 15fps 抽帧 / `framesDir` / `image`）按原比例容器（`9:16` 或 `16:9`）经专用 `<canvas>` 的 `ctx.drawImage()` 逐帧渲染，彻底规避无头 Metal Chrome 静态图层纹理缓存定格。
  - **430px 真光学圆镜放大镜**：按配置的归一化坐标 `(fx, fy)`（或动态起止点 `fxStart/fxEnd`, `fyStart/fyEnd`）在完整视频上锁定缩放靶环 `r = R / zoom`，并用精确圆切线算法绘制双光锥连线投影至右侧 430px 实体光学镜片，实时 `1.6×–2.8×` 放大播放画面。
  - 支持每幕可选 `ttsSpoken` 覆盖 TTS 读音以解决中文多音字误读（屏幕上仍严格展示 `spoken` 原文）。
- 顶层结构：
  1. `brand`：`name`, `kicker`, `logoImage`（可选真实官方图标）。
  2. `opener`：`video`/`framesDir`/`image`, `badge`, `stamps[{ num, tape, title, titleClass, color }]`。
  3. `specMetrics[]`：顶部/侧边无边框大字参数指标（`{ num, label, color }`）。
  4. `magnifierShowcases[]`：1–5 组光学放大特写（`{ aspect, video/framesDir/image, badge, sideTitle, fx, fy, fxStart?, fxEnd?, fyStart?, fyEnd?, zoom, color, label }`）。
  5. `studio`：灵活微调与一键导出幕（`video`/`framesDir`/`image`, `badge`, `commands[{ num, tape, title, color }]`）。
  6. `finale`：`tagline`, `chips[]`, `cta`。
  7. `acts[]`：4 幕时间轴与口播（每幕支持 `id`, `title`, `kicker`, `titleClass`, `spoken`, `ttsSpoken?`, `duration?`）。

### 11. `creator-atelier`（暖纸创作者工坊 + 多端真机预览大片 · 3D 扇展卡片 + 2D Canvas 多端实录）
- 示例配方：`engines/launch/examples/creator-atelier-example.json`。
- 视觉与技术基线：
  - 3 套暖调手账点阵纸主题（`palette`: `"warm-coral"` 暖珊瑚红 / `"matcha-cream"` 抹茶奶白 / `"apricot-ink"` 杏橙暖墨）+ 柔和彩晕 + 斜贴胶带与渐变无边框编辑花字 + 默认轻快阳光配乐 `assets/music/tracks/life-of-riley.mp3`。
  - **100% 原比例 3:4 卡片扇展 + 2D Canvas 多端实录**：开场 4 张 `3:4` 封面 3D 扇形展开，随后轮展最多 4 个赛道的 3 连页实拍摊开，再切入真实 HTML 工作台与 `PC ⇄ Pad ⇄ 手机` 多端切换 2D Canvas 序列播放（顶部/底部步进高亮条与帧进度自动同步，零定格）。
  - 支持每幕可选 `ttsSpoken` 覆盖中文多音字读音，同时保持屏幕字幕与 `spoken` 逐字一致。
- 顶层结构：
  1. `brand`：`name`, `kicker`, `logoImage`。
  2. `opener`：`cards[]`（最多 4 张 `3:4` 实拍封面）、`callouts[{ tag, title }]`（最多 3 条斜贴胶带花字）。
  3. `tracks[]`：最多 4 组赛道（`{ num, tape, name, sub, color, titleClass, centerImage, leftImage, rightImage }`），可选 `formula`（`{ left, op, mid, eq, right }`）底部宣言条。
  4. `workspaceDemo`：真实工作台交互序列（`framesDir`/`video`/`image` + `callouts[{ tag, title }]`）。
  5. `devicePreviewDemo`：多端/多主题切换实录（`framesDir`/`video`/`image` + `steps[{ label, at }]` 按进度阈值高亮步进标签）。
  6. `finale`：`tagline`, `chips[]`, `cta`。
  7. `acts[]`：5 幕口播配置（每幕支持 `id`, `title`, `kicker`, `titleClass`, `spoken`, `ttsSpoken?`, `duration?`）。

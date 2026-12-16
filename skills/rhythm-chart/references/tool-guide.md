# 工具与本地工作台使用教程

本指南说明如何通过本地可视化工作台（`http://127.0.0.1:8494/`）或命令行（`scripts/rhythm.py`）生成、预览与导出离线 HTML、`video.json` 及高帧率 MP4。

> **默认交付原则**：**若用户未明确指定“命令行直出 / 无头渲染”**，完成数据与配乐准备后**默认启动本地可视化工作台**，并在对话中给出访问地址与导出指引，让用户在工作台预览、微调并自行导出视频。仅在用户明确要求直接命令行出片、批量生成或处于无浏览器环境时，再走命令行 `rhythm.py hype`。
>
> 以下 `<SKILL_DIR>` 指本 Skill 根目录（包含 `SKILL.md`、`scripts/`、`assets/`）。

---

## 一、本地可视化工作台（默认交付方式，`rhythm.py serve`）

### 1. 预挂载素材（推荐，打开即选中）

工作台支持热加载 `<SKILL_DIR>/assets/rhythm/catalogue.json`（无需重启服务）：

- **挂载行情数据**：将校验通过的 `<id>.csv` 与 `<id>.json` 复制到 `<SKILL_DIR>/assets/rhythm/markets/`，并在 `<SKILL_DIR>/assets/rhythm/catalogue.json` 的 `"markets"` 中登记一条元数据（含 `name`、`ticker`、`period`、`from`、`to`、`events`、`source`），用户打开工作台即可自动选中该标的并看到章节预览。
- **挂载本地配乐（默认主动完成）**：不要空着音乐池交工！若用户未提供音频，按 [music-guide.md](music-guide.md) 主动从 10 首合规推荐曲单（优先免版税曲目）挑歌下载、转码为 `.m4a` 放入 `<SKILL_DIR>/assets/rhythm/music/` 并在 `catalogue.json` 的 `"music"` 登记（同时设 `"defaultTrack"`），打开工作台即可直接带配乐播放和试听切段；仅在确实无法下载音频时，再引导用户在右侧「音乐池 → 上传」自行导入，或以内置节拍 + 电影级音效试看。
- 若不便改动 `catalogue.json`，也可保留文件在当前工作目录，在对话中给出 `.csv` / `.json` / 音频路径由用户在工作台直接上传。

### 2. 后台启动工作台服务

在宿主机后台启动工作台并保持常驻（不要启动后立即退出）：

```bash
<SKILL_DIR>/.venv/bin/python <SKILL_DIR>/scripts/rhythm.py serve --port 8494
```

服务仅监听本机 `127.0.0.1`（若 `8494` 被占用请换用 `--port 8495`，切勿误杀其他应用进程）。

### 3. 在对话中引导用户通过工作台导出视频

启动成功后，在对话回复中向用户明确交代以下 4 项内容：

1. **工作台链接**：直接给出可访问地址（如 `http://127.0.0.1:8494/`）；
2. **素材就绪情况**：说明本次行情与配乐是否已自动载入工作台；若未挂载，明确附上 `.csv`、`.json` 与音频的本地路径，提示用户上传位置；
3. **导出操作步骤**：引导用户在工作台按下方流程预览与导出——确认左侧图表/主题与右侧章节/手法/配乐 → 点击「生成影片」预览并在底部 NLE 轨道微调 → 在顶部栏选好画幅、分辨率、帧率、画质与音质后，点击「导出 MP4」（或右上角「下载」保存离线 HTML / `video.json`）；
4. **版权署名文案**：附上数据来源机构、时间区间与音乐授权署名，方便用户随视频发布。

### 4. 工作台界面四步操作

1. **左侧「数据与画面」**：选择已挂载标的或上传行情 CSV 与证据 JSON（可选）→ 开关「动态条形榜」→ 选择图表样式、配色与节拍器音色。
2. **右侧「章节划分 / 手法池 / 音乐池」**：
   - 自动按行情生成 1–6 章预览与走势切分点，可一键开关「+ 闪回开局」「+ 排名落幕」；
   - 从「手法池」拖拽手法（爆燃倒叙、宏观全景、悬顶回望、近景追击、高压特写、中景推进、主升突破、拉远回望、排名落幕）到对应章节；
   - 在「音乐池」从「曲库」多选并试听切段，或切换「上传」导入本地音频。
3. **点击「生成影片」**：中央播放器即时渲染可交互 3D 成片，底部可切至「成片轨道」查看章节、音乐波形、电影级音效、节拍、品牌图标与特效字卡分布。
4. **顶部栏导出**：选择画幅、分辨率、帧率、画质与音质，点击「导出 MP4」或右上角「下载」保存离线 HTML 与 `video.json`。

---

## 二、命令行成片（`rhythm.py hype`，用户明确指定直出时使用）

支持两种自动导演模式（均支持单首或逗号分隔多首本地音频）：

### 1. 短视频模式（30–90 秒，传入 `--clip-start` + `--duration`）

```bash
<SKILL_DIR>/.venv/bin/python <SKILL_DIR>/scripts/rhythm.py hype ./hype-out \
  --csv ./prices.csv --evidence ./evidence.json \
  --music ./song.m4a --clip-start 41.28 --duration 45 \
  --aspect 9:16 --chart glow --theme classic \
  --mp4 ./hype-out/film.mp4 --resolution 1080 --fps 60
```

### 2. 全自动多章节史诗长片（2–6 章，**省略 `--duration`**）

省略 `--duration` 且音频较长时，引擎自动编排：爆燃倒叙开场 → 宏观全景 → 解套目标线 → 近景追击 → 主升突破 → 3 层排名落幕；逗号传入多首本地音乐即可按章节情绪自动分轨并无缝拼接：

```bash
<SKILL_DIR>/.venv/bin/python <SKILL_DIR>/scripts/rhythm.py hype ./hype-epic \
  --csv ./prices.csv --evidence ./evidence.json \
  --music ./fearless-funk.m4a,./sky-high.m4a,./mortals.m4a \
  --track-assign mood --aspect 9:16 --chart glow --theme classic \
  --mp4 ./hype-epic/film.mp4 --resolution 1080 --fps 60
```

### 3. 常用参数速查

| 参数 | 默认值 | 说明 |
| --- | --- | --- |
| `--csv` / `--evidence` | — | 标准 2 文件行情 CSV 与证据 JSON |
| `--music` | 省略（纯音效） | 曲库 ID 或本地音频路径（支持逗号分隔多首，如 `a.m4a,b.m4a`） |
| `--clip-start` / `--duration` | `0` / 自动多章 | 传 `--duration` 为单段短视频；省略则自动多章节编排 |
| `--track-assign` | `mood` | 多曲分配方式：`mood`（按章节情绪自动匹配）或 `order`（按传入顺序） |
| `--aspect` | `3:4` | `9:16`（自媒体竖屏短视频）、`3:4`（竖屏卡片/图文视频）、`4:5`、`2:3`、`1:1`、`4:3`、`3:2`、`16:9`（横屏中长视频/汇报演示）、`21:9` |
| `--chart` | `glow` | 13 种 3D 图表样式（见下表） |
| `--theme` | `classic` | 10 套主题配色（见下表） |
| `--bar-axis` | `scene` | `column`/`bar`/`lollipop` 基准：`scene`（局部放大）或 `zero`（零基线） |
| `--click-timbre` | `none` | 节拍器打拍音色（默认关闭仅保留原曲与电影级音效；需要强打拍可传 `classic` / `wood` / `snare` 等） |
| `--dynamic-bar-top` / `--no-dynamic-bar` | `5` / 开启 | 控制画面动态条形榜展示条数或关闭挂件 |
| `--single-track` | 关闭 | 关闭长片自动多章分段，强制单段连续播放 |
| `--mp4` / `--resolution` / `--fps` / `--to` | — / `2160` / `60` / 全片 | 同时导出 MP4（短边 `480/720/1080/1440/2160`；调试可用 `--to 8` 只导前 8 秒） |

### 4. 13 种 3D 图表与 10 套主题选型

- **图表（`--chart`）**：
  - `glow`（**K 线图，默认推荐**，日频真 OHLC 首选）
  - `area`（面积图，单收盘长周期大势）· `polyline`（折线图，极简高速）· `stepline`（阶梯折线，利率/政策调价）
  - `column`（柱状图，年/月频离散指标配 `--bar-axis zero`）· `bar`（条形图）· `lollipop`（棒棒糖图）
  - `waterfall`（瀑布图，逐期跳动与反转）· `baseline`（基准分界图，正负零轴如气温/负油价）· `ribbon`（波幅通道图，高低振幅包络）
  - `treemap`（矩形树图）· `terrain3d`（山脉地形，史诗长牛）· `ridge3d`（层峦波峰，AI/币圈赛博风）
- **主题（`--theme`）**：
  - 涨跌习惯：`classic`（红涨绿跌，`cn` 别名）、`us`（绿涨红跌）
  - 风格配色：`ocean`（蓝橙）、`ultraviolet`（紫金）、`ice`（冰蓝）、`cyberpunk`（赛博霓虹）、`aurora`（极光）、`sunset`（落日熔金）、`emerald`（流金翡翠）、`lava`（赤焰电紫）

### 5. `video.json` 还原离线 HTML

输出目录中的 `video.json` 包含完整排程与混音音轨，可随时无损还原单文件离线 HTML：

```bash
<SKILL_DIR>/.venv/bin/python <SKILL_DIR>/scripts/rhythm.py video-build \
  ./hype-out/video.json ./restored.html
```

---

## 三、交付前极简验收

- **默认工作台交付**：确认 `validate-data` 零 `[ERROR]`、工作台服务已在后台正常监听（可访问 `/api/catalogue`）、数据/配乐已挂载或给出清晰路径，并在回复中明确引导用户通过工作台预览并点击「导出 MP4」及附上数据与音乐署名。
- **命令行直出交付（仅用户指定时）**：
  1. **看报告**：检查输出目录 `film-report.json`，确认成片时长、命中落点数与章节结构符合预期。
  2. **抽帧看画面**：在浏览器打开 `film.html`，通过控制台 `window.dataStory.setTime(t)` 抽查高潮重击与片尾收束，确认竖屏安全区无裁切、字卡无遮挡。
  3. **查 MP4 与署名**：若导出 MP4，用 `ffprobe -v error -show_streams -show_format -of json ./film.mp4` 核对分辨率、帧率、音视频流及片长；交付文案附数据机构、区间与音乐授权署名。

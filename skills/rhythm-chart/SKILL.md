---
name: rhythm-chart
description: >-
  把股市、加密、黄金或任何历史趋势，变成踩点卡拍的 3D 数据大片。自动配齐真实行情、关键大事件、动态榜单与动感配乐，自带 13 种 3D 视觉风格与 10 套质感配色；无论是自媒体竖屏短视频还是横屏多章节深度长片，都能在可视化剪辑台实时预览微调，一键导出高清视频。
---

# rhythm-chart

将真实时间序列数据、有出处的热点事件与合规音乐合成为 **3D 节奏图表影片**（离线交互 HTML、`video.json` 或高帧率 MP4）。本 Skill 为**纯净通用导演引擎**，包含 13 种 3D 图表、10 套主题、96 个电影级音效与本地可视化工作台，**不内置任何行情、音乐、图标或宏观数据**，所有业务数据与实体图标均按题材实时采集并内联在证据 JSON 中。

## 1. 环境准备

从本 `SKILL.md` 所在目录（记为 `<SKILL_DIR>`）初始化环境：

- **必选（生成 HTML、拍点分析、数据校验、本地工作台）**：Python 3.10+、`ffmpeg`、`ffprobe`
  ```bash
  python3 -m venv <SKILL_DIR>/.venv
  <SKILL_DIR>/.venv/bin/python -m pip install -r <SKILL_DIR>/requirements.txt
  ```
- **可选（导出 MP4）**：Node.js 20+、Chrome 或 Chromium
  ```bash
  pnpm --dir <SKILL_DIR> install   # 或 npm install --prefix <SKILL_DIR>
  ```

## 2. 三步工作流（按需展开三份核心指南）

1. **选数据与挖事件**：先定一句话核心冲突 Hook，拉取一手 CSV，运行 `features --story-brief` 拿到真实算术钩子与硬核拐点，定向核验事件并跑 `validate-data` 体检。→ [选数据与事件制作指南](references/data-guide.md)
2. **主动找音乐与配乐 Catalogue**：**不要因为 Skill 不内置音频就跳过配乐！** 优先主动为用户寻找并下载合规音乐：用户没指定具体歌曲时，直接从 [music-guide.md](references/music-guide.md) 推荐的 **10 首合规实战曲目**（优先免版税 NCS / CC BY 曲目）按题材挑 1–3 首下载，并套用其 `catalogue` 切段配置挂载进工作台曲库；也可用 `moods` 分析任意新找来的本地音频。→ [选曲建议与 Catalogue 指南](references/music-guide.md)
3. **启动工作台与交付成片（默认走工作台）**：**若用户未明确指定“命令行直出 / 无头渲染”**，完成数据与配乐准备后**默认启动本地可视化工作台**（`rhythm.py serve`），并在对话中附上访问地址、素材状态与导出步骤，引导用户在工作台交互微调章节/镜头/NLE 音轨后自行点击「导出 MP4」或下载离线 HTML / `video.json`；仅在用户明确指定命令行直出、批量任务或无浏览器环境时，再使用 `rhythm.py hype` 直出成片。→ [工具与工作台使用教程](references/tool-guide.md)

## 3. 常用命令速查

```bash
# 1) 导出剧作特征简报（算术钩子、硬核拐点、死猫跳标记、空白期）
<SKILL_DIR>/.venv/bin/python <SKILL_DIR>/scripts/rhythm.py features \
  --csv ./prices.csv --story-brief --json

# 2) 数据与叙事质检（日期纠错、水文/剧透/盘后错位/幸存者偏差检查）
<SKILL_DIR>/.venv/bin/python <SKILL_DIR>/scripts/rhythm.py validate-data \
  --csv ./prices.csv --evidence ./evidence.json

# 3) 分析本地配乐 BPM、调性、情绪区间与 drop 地标
<SKILL_DIR>/.venv/bin/python <SKILL_DIR>/scripts/rhythm.py moods ./song.mp3 --json

# 4) 启动本地可视化工作台（默认交付方式，http://127.0.0.1:8494/）
<SKILL_DIR>/.venv/bin/python <SKILL_DIR>/scripts/rhythm.py serve --port 8494

# 5) [仅用户指定命令行直出时] 生成短视频（指定 --clip-start 与 --duration）
<SKILL_DIR>/.venv/bin/python <SKILL_DIR>/scripts/rhythm.py hype ./hype-out \
  --csv ./prices.csv --evidence ./evidence.json \
  --music ./song.mp3 --clip-start 41.28 --duration 45 \
  --aspect 9:16 --chart glow --theme classic \
  --mp4 ./hype-out/film.mp4 --resolution 1080 --fps 60

# 6) [仅用户指定命令行直出时] 生成全自动多章节史诗长片（省略 --duration，逗号传入多首本地音乐）
<SKILL_DIR>/.venv/bin/python <SKILL_DIR>/scripts/rhythm.py hype ./hype-epic \
  --csv ./prices.csv --evidence ./evidence.json \
  --music ./song1.m4a,./song2.m4a,./song3.m4a \
  --aspect 9:16 --chart glow --theme classic \
  --mp4 ./hype-epic/film.mp4 --resolution 1080 --fps 60
```

## 4. 执行红线

- **无明确指定时默认启动工作台**：除非用户明确要求命令行直出 HTML 或 MP4，否则完成数据校验与配乐准备后，默认后台启动本地可视化工作台（推荐将已备好的数据/配乐挂载进 `catalogue.json` 以便开箱即用），并在对话中给出工作台地址与清晰的操作引导，让用户通过工作台预览、微调并导出视频，不要擅自绕过工作台直接命令行渲染 MP4。
- **主动找音乐，不以“无内置音频”偷懒留空**：音乐决定一半的成片感染力。只要用户未明确要求“无音乐”，必须主动联网寻找合规配乐（不知选哪首时直接从 [music-guide.md](references/music-guide.md) 的 10 首合规推荐曲单中按题材挑歌下载并挂载进工作台曲库）；仅在用户要求纯音效或网络确实不可达时才降级为内置 128 BPM 节拍 + 音效。
- **Story-First 剪裁**：先定一句话冲突主线，砍掉无关百科流水账，不为了填满 JSON 字段牺牲节奏。
- **绝不贴水文、绝不剧透**：无明确一手催化剂的波动日（尤其熊市死猫跳）直接留白打拍；所有事件用当天现场视角叙述。
- **必须收集完整真实实体榜单（`ranking` ≥ 40 条、100 条最佳）+ 严禁年份充数 + 反幸存者偏差**：`dynamicBar`（动态条形榜，至少 2 期历史快照，保留昔日霸主退场过程）与 `ranking`（片尾 3 层落幕榜，**强制 ≥ 40 条，推荐 60–100 条，100 条最佳**）**均为必填项**，且**必须填与标的强相关的真实实体**（股市→上市公司总市值榜；个股→同赛道巨头或持仓榜；加密货币→主流币种市值或生态 TVL 榜；黄金/原油/美债→央行储备/产业链龙头/产油国/持债国）。引擎已彻底移除年份兜底合成，**缺失、条目不足 40 条或用年份充数都会在 `validate-data` 与成片构建/工作台预览时直接抛错拦截**。
- **必须按题材动态采集并内联实体 ICON（引擎零内置图标）**：引擎不内置任何品牌/企业/国旗图标！证据 JSON 顶层必须提供 `"icons": { "<id>": "data:image/<png|svg+xml>;base64,..." }` 统一图标字典，并在 `events[].icon`、`ranking.entries[].icon` 与 `dynamicBar.entities[code].icon` 中统一引用键名。`validate-data` 强制校验 `dynamicBar` 图标覆盖率 ≥ 60%、`ranking` 总覆盖率 ≥ 60% 且前 10 名 ≥ 80%（批量采集脚本见 [data-guide.md](references/data-guide.md)）。
- **事实来自数据与一手查证**：行情点位、涨跌幅、回撤与解套耗时 100% 由 CSV 计算；近 3 年热点、美股盘后次日对齐与榜单数值务必查证一手来源，交付保留数据与音乐署名。

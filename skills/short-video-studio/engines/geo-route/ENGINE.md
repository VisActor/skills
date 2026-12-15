> 本文件是 `short-video-studio` 的 **geo-route** 引擎说明。路由与模版选择以上层 [SKILL.md](../../SKILL.md) 和 [模版目录](../../references/template-catalog.md) 为准；下文保留引擎的原始制作细节，其中的题材举例只是示例，模版本身按展现形式通用（强绑定类除外）。

| 模版 id | 名称 | 引擎机制 |
| :-- | :-- | :-- |
| `film-roll-diary` | 手绘胶卷日记 | `film-roll` |
| `transit-route-3d` | 跨城中转 3D 跟飞 | `budget-transit` |
| `city-terrain-guide` | 城市地形攻略 | `city-guide` |
| `globe-loop` | 3D 地球多城环线 | `globe-budget` |

# 旅行视频制作（v2.4 内容路由 + 短视频原生通用组件引擎）

从主题或攻略数据直接写稿、拉取真实地理底图、编排镜头并出视频，也可接收定稿、照片、已有图文 HTML 或组图。不需要先调用图文 skill、制作 PNG 或另装文案 skill。本包自包含旅行原帖案例、写稿方法、真实底图拉取脚本、HTML/WebGL/GSAP 通用组件引擎、CC0 拟音音效、跨平台自动配音与渲染工具，不依赖其他 skill 目录。

## 先看材料，再写完整视频正文

已有定稿、脚本和素材时保留原句、事实与对应关系；只换模板、音乐或重导时不重写文案。用户只看稿时交完整正文与镜头脚本，暂不渲染。

只有主题时按 [本场景原帖案例](references/writing-cases/index.md) 选同类内容，先核实站点、行程顺序、真实交通票价与耗时，按 [正文写法](references/writing-method/caption.md) 起草，再用 [真人感校对](references/writing-method/editorial-pass.md) 通读。接着执行 [视频文案提示词](references/video-copy.md)：前 3–5 秒给具体价格锚点或核心看点，中间顺着路线推进，结尾自然收束总花费或收藏理由。先定完整正文（`copy.body` 与有序 `copy.sections`），再编分镜与字幕；字幕必须逐句引用 `sourceRefs` 且与定稿一致，出片阶段不二次改写。

## 内容路由表（代码层完全解耦，路由层按选题自动匹配）

> **0 秒直接进立体 3D 地球/地图铁律（强制）**：`budget-transit`、`globe-budget`、`city-guide` **严禁单独制作 3–5 秒纯黑底静态文字封面幕**！`budget-transit` 与 `globe-budget` 第 `0.0s` 必须直接亮出 **WebGL 立体球体 3D 地球 `globe-route`** 并配置 `intro: {kicker, title, badge}`（第 `0..1.8s` 叠加强描边综艺花字片头，禁止退化为平面卫星图）；`city-guide` 第 `0.0s` 直接进 `route-map`。
> **绝不遮挡地图主体 + 到达站点必展当地景点/美食（v2.4 强制）**：
> 1. 严禁把大块白底网页机票卡或整屏卡片压在 3D 地球中央遮挡飞线；`ticket-card` 必须采用紧凑短视频深底霓虹票根停靠在地球下方（`y=1116` / `1284`，`h=154`，编译器也会自动纠偏停靠），非飞线卡片幕自动隐藏底部里程 HUD。
> 2. **每个核心目的地站点必须附带当地特色景点或美食实图**：为 `globe-route` 的 `stops[]` 至少 2–4 个关键到达站点（如米兰/罗马、康定/新都桥/四姑娘山）按「用户原图 → 联网搜图 → 统一风格生图」准备真实景点/美食照片，填入 `spot_asset`、`spot_title`（如「鱼子西日照金山 · 牦牛肉火锅」）、`spot_tag`（如「必打卡」/「必吃美食」）。飞线抵达该站点时，引擎会在不遮挡路线的一侧边角弹出拍立得胶带浮窗并用金色虚线连向地球坐标点！
> **禁止纯黑底文字水幕**：地图与时间轴之外，严禁连续安排 3–4 幕纯黑底贴文字便签拉长时长；如无景区实拍图，控制在 **3–4 幕高信息密度可视化组件**（地图/地球 → 行程时间轴 → 预算条形图 → 避坑对比卡），全片紧凑控制在 **30–55 秒**。

先读 [视频制作流程](references/video-mode.md) 与 [旅行模板与组件规范](references/video/travel-templates.md)。所有机制共享同一套 `prepare_video.py` + `build_travel_html.py` 编译器与底层通用组件；在 `presentation.primaryMechanism` 中按内容原型默认路由（用户显式指定时优先遵从）：

| 选题原型 | 默认机制 (`primaryMechanism`) | 组合的底层通用组件 | 运镜与声音默认策略 |
| :--- | :--- | :--- | :--- |
| **跨国 / 跨省省钱中转攻略**（如「上海飞意大利怎么买最省」「最便宜联程交通」） | **`budget-transit`** | **`globe-route`（立体 WebGL 3D 球体地球 + `intro` 综艺花字开场 + `banners` 航段横幅 + 3D 发光大圆飞线）**+ 顶部 `ticket-card`（直飞红框对比 vs 中转特价）+ 不离图 `pip-card` + `price-summary` 汇总 | **立体 3D 地球一镜到底** + `narrated`（女声 `AvaMultilingualNeural` `+10%` / 男声 `YunxiNeural` `+8%`）+ `caption-douyin` 白字黑描边花字字幕 + `whoosh/pop/ding` 拟音 + `Life of Riley` 低电平铺底 |
| **大尺度/区域多城环线**（如「1800 元穷游川西小环线」「1480 元穷游大云南 5 天 4 晚」） | **`globe-budget`** | `globe-route`（WebGL1 立体球体卫星地球 + `intro` 综艺花字片头 + **按路线经纬度跨度自动推近区域缩放 + 高清局部卫星贴图融合** + 3D 大圆飞线 + 实时里程/花费 HUD）+ `itinerary-timeline` + `budget-bars` + `compare-cards` | 地球全景俯冲推近至区域环线 + `curtain-wipe` 转场；女声 `AvaMultilingualNeural` / 男声 `YunxiNeural` 旁白或 `music_only + beatSync` 卡点 |
| **单城 / 环湖 / 单景区精细动线攻略**（如「大理两天一夜不绕路」「京都一日动线」） | **`city-guide`** | `route-map`（Esri 真实地形底图 + WGS84 精确锚点 + SVG 路线与耗时胶囊）+ `itinerary-timeline` + `budget-bars` + `compare-cards` | `curtain-wipe` 转场 + 实景三联 `grid(3row)` 打卡证明；女声 `AvaMultilingualNeural` / 男声 `YunxiNeural` 旁白或 `music_only + beatSync` |
| **轻松旅拍 / 生活感碎片记录**（如「周末海边散步」「胶片旅记」） | **`film-roll`** | `doodle-paper` 星星彩点背景 + `film-sprockets-x` 横向炭笔手绘 35mm 胶卷 + `doodle-note` 手写体日记 | `film-roll-x` 横向过片滚动 + `music_only + beatSync` 纯音乐自动吸附节拍 |

## 第一步：自动拉取真实地理底图与归一化坐标（攻略类必做）

禁止画假地图或手估经纬度。制作 `budget-transit` / `globe-budget` / `city-guide` 时，直接调用内置脚本 `scripts/fetch_route_basemap.py` 拉取免 Key 的 Esri 真实瓦片底图并计算每个城市的精确 `[0, 1]` 归一化坐标：

```bash
# 1. 跨国/跨省省钱中转 & 3D 卫星地球环线（均使用立体 3D 球体地球）：务必传入 --stops，同步拉取全球贴图 + 区域高清卫星补丁
python3 scripts/fetch_route_basemap.py --style globe --stops stops.json --out earth-satellite.jpg

# 2. 单城/景区不绕路：真实地形底图 (960×1180) + 精确站点坐标
python3 scripts/fetch_route_basemap.py --style topo --stops stops.json --out topo-map.png --coords-out coords.json
```

## 声音策略：攻略讲解用「旁白 + 拟音」，纯旅拍用「纯音乐自动卡点」

- **攻略讲解模式（`budget-transit` / `globe-budget` / `city-guide` 默认）**：设 `global.voice:{mode:"narrated",gender:"female"}`，在 `captions` 绑定 `copy.sections`，**开场第一句严格控制在 8–15 字（≤ 2.2 秒）直接抛出价格锚点或核心路线**，并在 `global.music.sfx.cues` 为运镜俯冲、票卡弹出、抵达汇总打入帧级拟音（`whoosh` / `pop` / `ding` / `click`，均为内置 CC0 WAV）。`prepare_video.py --tts auto` 直接调用跨平台免费 `edge-tts` 官方双音色链（默认女声 `en-US-AvaMultilingualNeural` `+10% / +0Hz`，设 `gender:"male"` 时使用男声 `zh-CN-YunxiNeural` `+8% / +0Hz`），配乐自动压低铺底。
- **封面背景图铁律**：任何旅游攻略视频（尤其是 `city-guide` 颐和园等单景区/单城攻略）的封面幕（`opening`）**背景必须带目的地实景高清图**（通过 `opening.cover_asset` 或满屏 `type:"photo", frame:"cinema"` 绑定地标实拍图），**严禁纯文字 + 纯色/纯黑背景封面**；用户未传图时先联网搜图或生图补齐，编译器亦会自动兜底绑定封面图。
- **纯音乐快节奏卡点模式（`film-roll` 默认）**：设 `global.voice:{mode:"music_only"}` 与 `global.music.beatSync:true`，编译阶段自动调用 `scripts/analyze_music_beats.py`（瞬态鼓点 + 自相关 BPM 网格）将切点吸附到重拍。支持外部通过 `global.music.customAudio` 传入任意合规音频，或使用 [曲库与选段](references/music-library.md) 内置 CC BY 4.0 音频保底。

## 编译、检查与渲染

字体按 [工作环境字体配置](references/video/fonts.md) 使用 `files` 模式从宿主环境加载并随工程复制许可，不内置字体二进制。

```bash
python3 scripts/prepare_video.py 计划.json --out 视频工程 --font-config 环境字体.json --tts auto --install
python3 scripts/html_pipeline.py check 视频工程
python3 scripts/html_pipeline.py snapshot 视频工程 --review
python3 scripts/html_pipeline.py render 视频工程 --quality delivery
```

HTML 编写与导出细节见 [HTML 编写与导出](references/html-production.md)，音频排错见 [声音准备](references/audio-production.md)。默认竖屏 3:4（`1080×1440`、30fps，仅用户指定时切换 `9:16` `1080×1920` 或 `16:9`）；禁止切换到文生视频模型替代 HTML 渲染。

## 交付

交付 `film.mp4`（有声成片）、播放真实 MP4 的 `preview.html`、源码工程 `index.html` 与可编辑工程 ZIP，同时保留 `copy.txt`、`authored-plan.json`、`font-resolution.json`、`CREDITS.md`、`SFX-CREDITS.md` 及配乐署名。修正在计划或模板层完成后重新构建，不覆盖已有作品。

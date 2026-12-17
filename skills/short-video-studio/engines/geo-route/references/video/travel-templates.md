# 旅行 HTML 模板路由与通用组件规范

本规范采用与穿搭视频一致的 **「内容原型路由 + 共享底层通用组件」** 架构：所有呈现机制共用同一套 `travel_html.py` / `build_travel_html.py` 编译器与原子组件，代码层完全数据驱动、不绑定特定城市或博主。

## 一、四大主呈现机制路由表

| 机制 (`primaryMechanism`) | 默认背景 (`background`) | 默认转场 (`transitions.style`) | 默认字幕 (`captionStyle`) | 适用旅行题材 |
| :--- | :--- | :--- | :--- | :--- |
| `budget-transit`（跨国/跨省省钱中转） | `cinema` | `none`（单镜头一镜到底） | `caption-douyin`（白字黑描边无黑框） | 跨国/跨省最便宜联程交通、直飞痛点对比、中转省钱攻略（**必须用立体 WebGL 3D 球体地球 `globe-route` + `intro` 花字片头 + `banners` + `ticket-card` / `price-summary`**，禁止退化为平面卫星图） |
| `globe-budget`（3D 大地球穷游环线） | `cinema` | `curtain-wipe` | `caption-cinema` | 多城跨省/省内自驾环线/跨洲穷游环线（立体 WebGL 3D 球体地球 + `intro` 花字开场 + 按站点跨度自动俯冲缩放并融合高清局部卫星贴图） |
| `city-guide`（城市/景区地形底图不绕路攻略） | `cinema` | `curtain-wipe` | `caption-cinema` | 单城/环湖/单个大景区（故宫/龙门石窟/西湖）1–3 天保姆级动线、花费与避坑清单 |
| `film-roll`（手绘横向胶卷日记） | `doodle-paper`（星星彩点白底） | `film-roll-x`（横向过片） | `caption-clean` | 周末散步、生活感旅拍、轻松情绪记录 |

> **开场节奏、封面带图与立体地球铁律（严禁纯色文字封面与平面假地球）**：`budget-transit` 与 `globe-budget` 两套飞线/环线模版**第一幕（`0.0s` 起）必须直接呈现 WebGL 立体球体 3D 地球 `globe-route`**（先跑 `fetch_route_basemap.py --style globe --stops stops.json` 拉取世界贴图 + 区域高清补丁），并在 `globe-route` 上配置 `intro: {kicker, title, badge}`（第 `0..1.8s` 在旋转俯冲的 3D 地球上方弹入强描边综艺花字片头与斜贴角标）。**单景区/城市攻略（`city-guide`）若使用独立 `opening` 封面幕，背景必须配目的地真实景点实拍图（设 `opening.cover_asset` 或满屏 `type:"photo"`），严禁纯文字 + 纯色/纯黑背景封面**；画幅默认竖屏 3:4（`1080×1440`），除非用户明确要求其他比例。

> 历史兼容机制（`travel-journal`、`cinema-journal`、`cinema-vlog`、`fragment-grid`、`magazine-cover`、`retro-rec`、`polaroid-stack`、`triptych-cinema`、`boarding-pass`、`vintage-gazette`）仍由编译器完整保留兼容，但新片路由默认以上述四大差异化机制为主。

## 二、支持的视觉元素（`design.elements[]`）

### 1. 照片 `type: "photo"`
- `frame`:
  - `"full"`：大画幅直铺（适合手账主角图）
  - `"clean"`：无白边轻圆角大画幅（适合九宫格后的满屏出片）
  - `"cinema"`：深底暗角电影画幅（上下自然压暗，衬托标题和字幕）
  - `"polaroid"`：经典拍立得底边留白相框
  - `"postcard"`：暖白明信片装裱框
  - `"sticker"`：窄白边倾斜小贴纸照片
  - `"paper"`：纸面相纸框
  - `"map"`：圆角投影地图卡片（专用于 `service-basemap` 底图）
- `fit`: `"cover"` | `"contain"`，`object_position`: 如 `"center 35%"`
- `motion`:
  - `"ken-burns"`：电影感缓慢推拉运镜（支持 `zoom_from`, `zoom_to`, `pan_x`, `pan_y`）
  - `"snap"`：爽脆 0.18s 回弹弹入
  - `"fade"` / `"rise"` / `"left"` / `"right"` / `"pop"` / `"stamp"` / `"paper"` / `"none"`

### 2. 多图网格 `type: "grid"`（`fragment-grid` 核心组件）
- `layout`: `"3x3"`（最多 9 图）、`"2x2"`（最多 4 图）、`"3row"`（3 条横向电影分镜）
- `assets`: 绑定到 `plan.assets` 的图片 ID 数组
- `stagger`: 每格弹入间隔秒数（默认 `0.08`）

### 3. 人物/物体抠图 `type: "cutout"` 与局部裁切 `type: "detail"`
- `cutout` 支持 `outline: "torn-paper" | "sticker" | "none"`
- `detail` 支持 `crop: {width, height, left, top}` 与 `frame`

### 4. 文字与旅行装饰标签 `type: "text"`
- `style`:
  - `"title"`：手账强描边展示大标题（可配 `motion: "typewriter"` 块状光标逐字显现）
  - `"title-cinema"`：电影感宽字距纯白大标题（配 `motion: "fade"`）
  - `"stamp"`：虚线旅行邮戳 / 城市日期印章（如 `GUIYANG · 2026.11`）
  - `"ticket"`：行程票根 / 站点交通条（左色条 + 清晰站点信息）
  - `"cinema-meta"`：极简双细线胶片落款（日期 / 地点 / 主题英文短句）
  - `"quote"`：荧光引号金句条
  - `"note"`（`note_variant: "tape" | "torn"`）：斜贴薄荷胶带便签 / 手撕便签
  - `"bubble"`（`bubble_variant: "rounded" | "pixel" | "label" | "ribbon" | "glass"`）：气泡与毛玻璃地点胶囊

### 5. 数据驱动攻略可视化组件（核心差异化能力）

以下 5 类组件全部基于 HTML/SVG/WebGL + GSAP 可寻址时间线编译，用于把结构化旅行攻略直接变成高信息密度可视化视频：

- **`type: "globe-route"`（立体 WebGL 3D 卫星大地球 + 综艺花字片头 + 到达站点景点/美食拍立得浮窗 + 区域自适应高清俯冲飞线）**：
  - `asset`：绑定到等距柱状投影世界卫星贴图（`2048×1024`，通过 `fetch_route_basemap.py --style globe --stops stops.json` 拉取，内置并发+重试+磁盘缓存，同时会自动生成同目录 `<stem>-detail.jpg` + `<stem>-detail.json` 高清局部卫星补丁并由 `travel_html.py` 自动接入）
  - `intro`（强烈推荐用于第一幕）：`{kicker?: "3D 卫星实景路线", title: "川西小环线", badge?: "4天3晚 · 人均¥1,800", duration?: 1.75}`，第 0.0s 直接叠在旋转俯冲的立体 3D 地球上方呈现高冲击力短视频花字片头，1.8s 自动收起，无需黑屏片头
  - `banners`（可选，适用于 `budget-transit` 跨国/跨省中转飞线）：`[{start, end, sub, title}]`，随航段推进在顶部切换斜切短视频航段飘带，并可叠加停靠底部的 `ticket-card` / 无框大字 `price-summary`（编译器自动将 `ticket-card` 停靠在地球下方 `y=1116/1284` 绝不遮挡地图，并自动在卡片幕隐藏 HUD）
  - `stops`：`[{name, lon, lat, day?, cost?, km?, mode?: "plane"|"train"|"car", tag?, spot_asset?, spot_title?, spot_tag?, dx?, dy?}]`：
    - **到达站点当地特色景点/美食拍立得浮窗（强烈推荐/攻略类必配）**：为关键目的地站点绑定 `spot_asset`（`recipe.assets` 中的真实景点/美食实拍图 ID）、`spot_title`（如 `"米兰大教堂 · 意式手工冰淇淋"` 或 `"鱼子西雪山 · 牦牛肉火锅"`）、`spot_tag`（如 `"必打卡"` / `"当地美食"`）。当飞机/路线抵达该站点时，引擎自动在不遮挡地图主体的边角弹出贴有胶带的拍立得浮窗，并绘制金色虚线指向地球上的实时 3D 坐标点！
    - 自动根据全部站点的真实经纬度包络盒计算最佳区域缩放倍率，绘制距离自适应高度的 3D 发光大圆轨迹并做标签防重叠排布
  - `zoom_from` / `zoom_to`：留空即自动计算区域最佳倍率；`cost_label`、`hide_hud`、`attribution`
- **`type: "sat-flight-map"` + `ticket-card` + `pip-card` + `price-summary`（`budget-transit` 跨国/跨省省钱中转组合，融合 @省钱看世界 × @旅游省钱路线 范式）**：
  - **`sat-flight-map`（支持一镜到底 3D 连续运镜）**：
    - `asset`：通过 `scripts/fetch_route_basemap.py --style satellite` 生成的 `2160×3840` 2× 高清卫星底图
    - `camera.keyframes`：`[{t, x, y, zoom, pitch, heading?}]`，在单个连续场景（`scenes: []`）内按关键帧平滑插值 3D 俯仰角、航向旋转与 3.2× 俯冲/拉远，自动反向缩放城市名牌并实时更新右上角 `ALT / PITCH / HDG` 遥测读数
    - `banners`：`[{start, end, sub, title}]`，随航段推进切换顶部深蓝玻璃航段框
    - `pins`：`[{name, sub?, x, y, start?, end?}]`，城市双环青蓝雷达针脚 + 悬浮地名牌
    - `arcs`：`[{from:[x,y], to:[x,y], bend?, color?, dashed?, plane?, tag?, start, duration, end?}]`，SVG 二次贝塞尔发光飞线 + 切向旋转飞机（到达后自动隐藏）+ 航线中段价格浮标
  - **`ticket-card`**：深底霓虹短视频票根条（`tone: "expensive"` 暗红框删除线直飞锚点 vs `tone: "cheap"` 亮金框爆款中转价，高度紧凑 `154px`，放在 `globe-route` 场景中会自动停靠于地球下方 `y=1116/1284` 绝不遮挡地图主体）
  - **`pip-card`**：拍立得硬阴影实景打卡卡（`asset` + `caption` + `start` / `end`）
  - **`price-summary`**：无框大字价格冲击花字 + 斜贴角标（绝非网页弹窗）
  - **拟音音效（`global.music.sfx.cues`）**：`[{sound: "whoosh"|"pop"|"ding"|"click", at: 秒数, gain?: 0.45}]`，分别绑定到镜头俯冲/起飞、票卡弹出、抵达与总价节点
- **`type: "route-map"`（真实地图动态路线）**：
  - `asset`：绑定到真实 WGS84 经纬度底图（如 Esri World Topographic / OSM 瓦片拼图）
  - `stops`：`[{name, x, y, sub?, align?}]`，其中 `x, y` 为 `[0, 1]` 归一化底图坐标，`align: "left" | "right"` 控制标签朝向避免相邻点重叠；红点编号精确锚定在 `(x, y)` 顶点上
  - `legs`：站间交通标签数组，支持纯字符串或 `{text, dx?, dy?}` 微调偏移
  - `attribution`：底图版权署名（如 `"© Esri · World Topographic Map"`）
- **`type: "itinerary-timeline"`（动态行程时间轴）**：
  - `day`（如 `"DAY 01–02"`）、`title`（如 `"环洱海精华顺玩线"`）
  - `items`：`[{time, place, transit?, tip?}]`，导轨自上而下绘制，站点依次右侧滑入
- **`type: "budget-bars"`（花费拆解动态条形图）**：
  - `subtitle`、`total`（如 `"¥1,180"`）
  - `items`：`[{label, amount, share, color?, note?}]`，`share` 为进度条宽度百分比（6–100），条形依次弹性增长
- **`type: "compare-cards"`（推荐 vs 避坑对比卡片）**：
  - `left` / `right`：`{tone: "good" | "warn" | "alt", badge, title, points: [string]}`，左右双栏依次滑入

## 三、支持的整幕转场（`transitions.style` / `scene.transition.style`）

- `camera-roll`：iOS 多任务相机切相册转场（包裹上下幕真实画面快照，字幕置顶）
- `crossfade`：电影感柔和叠化（包裹上下幕真实快照，零黑屏跳帧）
- `film-wipe`：横向胶片推拉擦除
- `zoom-cut`：抖音风快节奏缩放冲击切
- `page-turn` / `torn-paper` / `paper`：手账翻页 / 撕纸 / 六纸条转场
- `none`：硬切

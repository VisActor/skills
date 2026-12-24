---
name: short-video-studio
description: 当用户需要制作抖音等自媒体短视频（口播、榜单、测评、对比、照片叙事、暖纸宋体口播教程、暗夜数据物理科普大片、纸本翻页画报电影、一镜到底 3D 空间运镜大片、暗黑花字光学放大镜实录大片、暖纸创作者工坊多端预览大片、产品快闪或 3D 地图路线）时触发；不适用于纯静态图文或实拍文生视频。内置 28 套按展现形式命名的纯代码模版，自动路由并交付带官方双音色旁白、锁定多字体排版、逐字字幕与合规配乐的有声 MP4 及可编辑 HTML 工程。
license: LicenseRef-Proprietary
metadata:
  display_name: "VisActor-爆款短视频"
  version: "2.18.0"
  requires:
    python: ">=3.10"
    python_packages: ["numpy", "Pillow>=10,<13"]
    commands: ["node", "ffmpeg", "ffprobe"]
---

# VisActor-爆款短视频（`short-video-studio`）

## 概述

解决自媒体短视频纯代码手写排版简陋、无旁白字幕错位，以及文生视频文字不可控、时长受限且消耗高的问题。所有模版均按**画面形式**组织，不按题材；只有画面本身依赖真实地理坐标与交通票价的地图类模版才与题材强绑定。

## 使用场景

- **何时使用**：用户需要制作抖音等自媒体短视频，涵盖概念图解、仿真聊天、多对象排行/分档、红黑榜、等量对比、照片叙事与穿搭拆解、产品或开源仓库卡点发布、真实地理路线攻略等场景；交付有声 MP4、可编辑 HTML 工程与配方 JSON。
- **何时不使用与替代方向**：
  - 用户仅需静态图文笔记、单张海报或不含时间轴的卡片时不使用（建议转向图文笔记或海报类 Skill）。
  - 用户明确要求生成写实人物表演或复杂物理实拍镜头的文生视频时不使用（本 Skill 为纯代码确定性渲染）。
  - 用户要求登录第三方平台账号、自动发布视频、抓取受限私密数据或写入外部系统时不使用并明确拒答。
- **输出格式用户优先（SR01）**：用户明确指定的画幅比例（如 `16:9`、`9:16`、`1:1`）、语言、音色（男声/女声/静音）、载体（仅输出脚本配方、仅交付 HTML 工程或完整 MP4）或结构**一律优先于默认配置**；仅在用户未指定时，才采用默认 `3:4` 竖屏有声 MP4 与可编辑工程作为兜底。

## 核心流程

1. **读内容，抽结构**。先回答四个问题：内容是「一个概念」「一段对话」「一组对象的排名/分档」「两组对照」「一组照片」「一个产品的多项能力」还是「一条真实路线」？有几项？每项有没有统一数值？手上有什么素材（真人/实物照片、截图、坐标、票价，或者什么都没有）？
2. **按结构路由**。照下方决策表挑 1 个主模版；多个都合适时选最贴近内容形状的那个，并在回复里一句话说明理由。用户点名模版时直接用。完整模版卡见 [模版目录](references/template-catalog.md)，路由细则与反例见 [路由指南](references/routing-guide.md)。
3. **核对绑定分级与素材三层获取链（严禁空白占位与纯字卡敷衍）**。
   - **三级素材获取顺序（全工坊强制）**：① 优先使用用户上传原图 → ② **用户未上传时，优先联网搜索并下载权威/流行实图**（例如 MBTI 16Personalities 经典通用几何形象、真实博主公开 Lookbook、真实食物/外卖图、真实地标/美食打卡图；`pyramid-ranking` 制作 MBTI 时内置自动拉取 16Personalities 经典形象；`ranking` 榜单引擎编译器默认**强校验实体配图，缺图直接报错拦截，不再静默生成紫色字卡**）→ ③ 无合适公开图时，调用宿主 AI 生图工具按**同一人物/同一影棚画风**批量生成统一配图。**严禁**因为没传图就直接留白、显示 `#1`/`#2` 字母占位或退化为纯色文字方块！
   - `通用形式`：题材不限，按结构选用；配图按上述三级链补齐。
   - `素材约束`：
     - 教学/对比/盘点类（`equal-pk`、`scrapbook`、`color-formula`）：按三级链搜图或生成同风格清晰配图后再出片，不退化为纯字卡红黑榜。
     - **「博主穿搭拆解 / 跟着XX博主学穿搭」（`style-breakdown`）**：**必须直接命中 `style-breakdown`（`ins-blogger`），开头必带「跟着 XX 学穿搭」+ 九宫格主页墙，严禁降级成 `scrapbook`！** 若用户指定了真实博主优先联网搜该博主公开 Lookbook；若未指定具体博主（如「做博主穿搭拆解视频」），设定明确风格人设（如 `@Mina.Daily`），用宿主生图生成 **9 张同一人物、同一色系的连贯 Lookbook 示范图**（交付时注明虚拟示范）。
   - `内容强绑定`：只用于地图路线类（`transit-route-3d` / `globe-loop` / `city-terrain-guide`）。**`transit-route-3d` 与 `globe-loop` 均须拉取 `--style globe --stops stops.json` 并使用立体 WebGL 3D 球体地球 `globe-route` + `intro` 综艺花字片头**，严禁退化为平面卫星图或 3–5 秒纯黑文字封面幕；**单景区/城市攻略（如 `city-terrain-guide` 颐和园等）若带封面幕，背景必须配目的地真实景点实拍图（`cover_asset` 或满屏 `photo`），严禁纯色底+纯文字封面**；**且必须为每个核心目的地站点准备 1 张真实当地景点/美食实拍图绑定到 `stops[].spot_asset`（含 `spot_title`、`spot_tag`），到达站点时自动在边角弹出拍立得实景浮窗**；严禁把大块白底网页卡片压在地球中央遮挡路线。
4. **写完整文案，再填配方**。先定全文和逐句旁白，再按该模版所属引擎的字段规范写 JSON。界面上的固定文字（印章、栏目名、评分名、括号花字等）都能用 `labels` 或同名字段改写；不写时为中性默认值，不会带出原题材用语。数据要真实，主观评价要标注「个人观点/仅供参考」。
5. **编译与渲染**。统一入口：

   ```bash
   python3 scripts/make_video.py --list                         # 按展现形式列出全部模版
   python3 scripts/make_video.py --show tier-list               # 查看一张模版卡（适用/不适用/素材/字段文档）
   python3 scripts/make_video.py --template tier-list 配方.json --out 工程目录 --tts auto --render
   ```

   `--template` 会把模版解析到对应引擎与机制（缺 `mechanism` 时自动补上，冲突时报错），其余参数原样交给引擎。地图路线与照片叙事类先编译工程，再按引擎文档里的检查与渲染步骤导出。
6. **交付**：`film.mp4`、可预览的 `index.html` 工程、配方 JSON、配乐与音效署名。修改都在配方或模版层完成后重新编译，不覆盖用户其他目录。

## 路由决策表

| 内容结构 | 首选模版 | 绑定 | 备选 |
| :-- | :-- | :-- | :-- |
| 解释一个概念/理论/效应 | `concept-explainer` 概念词条图解 | 通用 | — |
| 「对方说了 X，怎么回」多种回法对比 | `chat-simulation` 仿真聊天回话 | 通用 | — |
| 一组对象主观分档锐评（6–12 项） | `tier-list` 从夯到拉 | 通用 | `red-black-list` |
| TOP N 且每项有统一数值 | `tunnel-countdown` 3D 隧道倒数 | 通用 | `pyramid-ranking` |
| 完整排名（6–21 项），想让观众对号入座 | `pyramid-ranking` 金字塔全榜 | 通用 | `tier-list` |
| 推荐 vs 避雷两组清单 | `red-black-list` 红黑榜 | 通用 | `tier-list` |
| 同样预算/热量/时间下两种选择的差距 | `equal-pk` 等量俯拍 PK | 素材 | `red-black-list` |
| 一组生活感照片 + 轻叙事 | `film-roll-diary` 胶卷日记 | 素材 | `snapshot-polaroid` |
| 照片举例 + 观点讲解（有人物/实物原照） | `scrapbook` / `torn-collage` / `snapshot-polaroid` | 素材 | — |
| 拆解某博主/品牌/作者的风格 | `style-breakdown` 博主风格拆解 | 素材 | — |
| 讲配色 | `color-formula` 配色公式色卡 | 素材 | — |
| 教程/科普口播讲解（AI Skill / 工具实操：暖纸宋体 + 豆包工作与飞书云文档实机模拟 + 2.2× 局部放大镜） | `editorial-explainer` 暖纸宋体口播教程 | 素材 | `data-physics-cinema` / `product-story-demo` |
| 数据故事/统计反转科普（暗夜粒子物理：真实 CSV 粒子分箱变形 + 箱线离群点 + 散点冲击波反转 + 模型监视器） | `data-physics-cinema` 暗夜数据物理科普大片 | 通用 | `editorial-explainer` / `concept-explainer` |
| 杂志画报/排版美学/图文创作导读（暖纸 3D 翻页书 + 蓝图擦现 + 三栏满版画报墙 + 阳光咖啡馆 Bossa + 逐词锁步） | `editorial-flipbook` 纸本翻页画报电影 | 素材 | `editorial-explainer` / `style-breakdown` |
| 空间演示/无限画布/多场景交互作品集（真实 PPT 开场 + 13 节点旋转卫星星图 + 一镜到底四岛俯冲 + 强鼓点配乐） | `spatial-odyssey` 一镜到底 3D 空间运镜大片 | 素材 | `editorial-explainer` / `eclipse-cinema` |
| 动效视频/节奏图表/特效软件实录拆解（100% 原比例零裁切视频 + 430px 真光学放大镜精准局部放大 + 暗黑设计感花字 + 2D Canvas 帧序列） | `fx-magnifier-cinema` 暗黑动感花字 + 光学放大镜实录大片 | 素材 | `spatial-odyssey` / `eclipse-cinema` |
| 自媒体图文笔记/创作者工坊/多端预览实录（暖奶白点阵手账 + 3D 扇展 3:4 卡片 + 多赛道 3 连页 + 2D Canvas PC/Pad/手机多端切换实录） | `creator-atelier` 暖纸创作者工坊 + 多端真机预览大片 | 素材 | `editorial-flipbook` / `editorial-explainer` |
| 文章/Skill/产品功能介绍转演示视频（有旁白脚本、亮色天蓝工作台范式） | `product-story-demo` 文章/功能演示商业片 | 素材 | `editorial-explainer` / `eclipse-cinema` |
| 产品/开源仓库/Agent Skills 宣传（128 BPM 无旁白分章节多风格快闪） | `art-style-flash` 艺术史风格快闪 | 素材 | `kinetic-drop-launch` / `launch-showcase` |
| 产品/开源仓库商业级发布（120 BPM 无旁白巨字卡点 Drop） | `kinetic-drop-launch` 潮牌/硬件发布会巨字卡点 | 素材 | `art-style-flash` / `launch-showcase` |
| AI 工具/开发者产品极简高级感发布片 | `eclipse-cinema` 黑曜石日蚀微距大片 | 素材 | `hardware-3d-reel` / `launch-showcase` |
| 软件/效率工具 30 秒高燃卡点快剪 | `hardware-3d-reel` 3D 触感按键剪辑台快剪 | 素材 | `art-style-flash` / `kinetic-drop-launch` |
| 产品/品牌卡点宣言快闪（经典原曲节拍器 · 默认 3:4 竖屏） | `launch-showcase` 代码游标宣言快闪 | 素材 | `art-style-flash` / `kinetic-drop-launch` |
| 跨城/跨国省钱交通路线 | `transit-route-3d` | 强绑定 | `globe-loop` |
| 单城/环湖/单景区不走回头路攻略 | `city-terrain-guide` | 强绑定 | — |
| 多城环线/区域自驾环线 + 总预算 | `globe-loop` | 强绑定 | `transit-route-3d` |

## 原则

- **默认竖屏 3:4 画幅（用户未指定时的兜底）**：当用户未指定画幅比例时，所有模版默认输出竖屏 3:4（`1080×1440`，`chat-simulation` `960×1280`）；用户明确指定横屏/16:9/9:16/1:1 时，优先按用户指令通过 `aspect` / `canvas` 切换为对应比例。
- **形式优先**：路由依据是内容结构与素材，不是题材关键词。美食内容不一定用测评模版，影视剧内容亦可选用从夯到拉。
- **强绑定不硬套**：没有真实坐标、交通段或票价时不用地图路线模版；非旅行题材不用。`globe-loop` 拉图时必须传 `--stops stops.json` 以生成高清区域卫星补丁并触发自动区域俯冲缩放。
- **黄金 2 秒片头 + 首帧必有字铁律（所有模版强制）**：开场钩子（`hookSpoken` / 开场第一句旁白）严格控制在 **8–15 字（≤ 2.2 秒）**，**禁止长段寒暄或铺垫**，确保 **3 秒内直接进入正片**；同时**视频第 0 帧（`t = 0.00s`）必须直接呈现清晰可读的开场主标题/花字（`opacity: 1`）**，严禁从全透明淡入导致第一帧无任何文字（3D 地球路线 `globe-route` 未显式写 `intro` 时编译器也会自动以标题生成首帧综艺花字）。
- **字幕与旁白严格一致（Single Source of Truth）**：所有口播模版屏幕上显示的口播字幕必须与旁白逐字一致，禁止另写一套与旁白内容不一致的摘要字幕。榜单/对比模版（`equal-pk` / `tier-list` / `tunnel-countdown`）编译器默认直接以 `hookSpoken`、`spoken`、`outroSpoken` 驱动按标点分拍同步的逐字字幕；`concept-explainer` 的 `html` 仅允许对 `spoken` 原文加 `<span class="hl">` 高亮与 `<br>` 换行（若文字不一致将自动回落为 `spoken` 原文）。
- **自然气口与舒适语速铁律（防“无气口、听着累、太赶、声音忽大忽小”）**：
  - **官方女声（`female`）**：`edge-tts` **`en-US-AvaMultilingualNeural`**（原声不降调 `+0Hz`，明快自然语速 **`+4%`**，线性恒定增益归一化）。
  - **官方男声（`male`）**：`edge-tts` **`zh-CN-YunxiNeural`**（云希，原声不降调 `+0Hz`，明快稳重语速 **`+2%`**，线性恒定增益归一化）。
  - **整句连续合成 + 线性恒定增益（杜绝忽大忽小与双轨感）**：`studio_voice.py` 仅在完整句末（`。！？!?；;`）分段留 `0.24s` 气口，绝不在句中逗号处拆断破坏韵律；彻底弃用会引发短句音量抽搐的单遍动态 `loudnorm`，改用整句线性恒定增益（`-19.5 dB` 均值 / `-2 dB` 峰值保护）与 `-50 dB` 轻柔静音裁边，句间停顿 **`0.34–0.42s`**、案例/回合切换 **`0.46s`**。
  - 配方中可通过 `voiceGender: "female" | "male"`（或 `global.voice.gender`）切换男女声，`--tts auto` 会在云容器内按需自动安装并调用 `edge-tts`，不连接任何内网开发机。**严禁使用 `XiaoyiNeural`、`XiaoxiaoNeural`、`YunyangNeural` 等任何第三种音色**；**概念/哲学讲解（`concept-explainer`）等口播类模版必须合成真实旁白，除非用户明确要求静音视频，严禁使用 `--tts none` 交付无旁白成片**。
- **标准化「点赞·收藏·关注」互动结尾模版（CTA Outro Template，全工坊 21 套模版全覆盖）**：全部 5 大引擎（`narrative`、`ranking`、`geo-route`、`photo-story`、`launch`）结尾均内置短视频原生「点赞 · 收藏 · 关注」三连动画组件（`scripts/shortvideo_fx.py`），支持在配方中通过 `cta: { enabled: true, style: "compact" | "endcard", prompt: "...", question: "评论区聊聊...", handle: "@账号名", actions: ["点赞", "收藏", "关注"] }` 切换轻巧浮条或独立片尾互动幕，也可设为 `cta: false` 关闭。
- **产品宣传多图展示与排版规范（`launch-showcase`）**：展示多张静态作品图时，禁止平铺密集小图网格，优先使用 `waterfall`（三栏反向错速瀑布流）或 `live-media` 双模式画廊（`concave-ribbon` 浅色极简 3 轨曲面流 / `depth-flythrough` 暗黑深空 3D 纵深穿透画廊，相邻多图章节明暗交替防重复）；标题采用「能力名 · 效果」无副标题无外边框极简布局，内置 `text-wrap: balance` 与单行品牌锁定，杜绝孤字换行与拖尾破折号。
- **统一锁定字体体系与真实官方 Icon 铁律（杜绝素黑系统字体与自造假 Icon）**：
  - `scripts/studio_fonts.py` + `assets/font-lock.json` 为发布与演示类模版提供 6 套锁定字体预设（`fontPreset`: `doubao-clean` / `editorial-serif` / `kinetic-pop` / `tech-cinema` / `editorial-warm` / `bold-poster`），按文案字符集精准拉取并 SHA-256 校验 `Noto Sans SC`、`Noto Serif SC`、`Barlow Condensed`、`Long Cang`，并随包内置离线 `Smiley Sans`（得意黑）、`Syne`、`Space Grotesk`，渲染器在抓帧前强制等待 `window.__STUDIO_FONTS_READY__` 与 `document.fonts.ready` 解码完成。
  - **严禁凭空捏造产品/Skill 图标**：有官方图标时必须传入真实本地图片 `logoImage`；未拿到真实图标时自动隐藏图标槽位，禁止用单字方块或点阵图冒充官方 Icon。
- **短视频原生花字与标注美学（去 HTML / SaaS 卡片化）**：所有排名标注、数据标签、地图浮标与片头大字统一采用底层短视频花字组件（`scripts/shortvideo_fx.py`：粗黑描边 `paint-order: stroke fill`、硬偏移阴影、斜贴高光胶带与亮色综艺角标）以及无边框渐变花字、镂空幽灵数字、发光画笔下划线，字幕采用无黑框纯白粗黑描边花字，彻底告别 HTML 圆角灰框与素薄边框卡片风格。
- **实录视频原比例零裁切 + 2D Canvas 确定性序列渲染 + 多音字 TTS 读音安全**：
  - 在 `3:4` 画布中嵌入 `9:16` 或 `16:9` 实机视频/网页录屏时，容器必须严格按原比例留白展示，严禁 `object-fit: cover` 裁切顶栏、KPI 与边缘内容。
  - 凡是在无头 Metal Chrome 下播放高分辨率录屏/视频抽帧序列，统一使用 `<canvas>` + `ctx.drawImage()` 确定性绘制（不依赖 `will-change` 静态层上的 `<img src>` 刷新与被节流的 `requestAnimationFrame`），彻底杜绝成片画面定格。
  - 遇中文多音字易误读场景（如「一行/排行/行业」读 `háng`），配方支持 `ttsSpoken` 与 `spoken` 分离：屏幕字幕显示准确汉字，TTS 合成使用同音字确保读音零出错。
- **零文生视频**：所有画面由 HTML/CSS/SVG/Canvas/WebGL/GSAP 逐帧确定性渲染，禁止改用文生视频模型。
- **教程与科普讲解类铁律（`editorial-explainer`，详见 [教程类制作指南](references/tutorial-explainer-guide.md)）**：制作工具/Skill/数据产品教程与科普讲解视频时，优先选用 `editorial-explainer`（7 种场景原语自由组合），遵循「**真实工作台模拟（豆包工作左栏 + 欢迎态消除空白 + 发送切对话流 + 底部工具栏）+ 真实飞书云文档模拟（顶栏/目录/悬浮工具条/右侧改数抽屉/卡片顶缘无遮挡同步提示）+ `canvasRect()` 动态光标对齐 + `1.6×–2.3×` 像素级放大镜 + 无水印 2×/4K 高清图 + 领域中立可配置配方**」六项标准，严禁简陋空白弹窗或硬编码业务文案。
- **引擎文档**：各引擎保留完整字段规范与写稿方法——[教程类指南](references/tutorial-explainer-guide.md)、[讲解类](engines/narrative/references/template-spec.md)、[榜单对比类](engines/ranking/references/template-spec.md)、[发布宣传类](engines/launch/references/template-spec.md)、[照片叙事类](engines/photo-story/ENGINE.md)、[地图路线类](engines/geo-route/ENGINE.md)。

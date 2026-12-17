# 模版目录（按展现形式）

## 目录

- [绑定分级](#绑定分级)
- [总览](#总览)
- [通用形式](#通用形式)
- [素材约束](#素材约束)
- [内容强绑定](#内容强绑定)

模版按**画面形式**命名，而不是按题材。路由时先看内容结构，再看素材，最后才看题材。本文件由 `template-registry.json` 整理而来，两者保持一致。

## 绑定分级

- **通用形式（`generic`）**：只看内容结构是否匹配，题材不限。食物、影视、职场、科技、城市都可以用同一个模版。
- **素材约束（`asset`）**：题材不限，但必须拿到指定类型的真实素材（人物/实物原照、同尺度俯拍图、配色实拍、产品截图等）。拿不到就换模版，不编造素材。
- **内容强绑定（`bound`）**：画面本身就是这类内容的数据可视化（真实地理坐标、交通段、票价、景区瓦片），只能用于对应题材。

## 总览

| 模版 id | 名称 | 分组 | 绑定 | 画幅 | 典型适用 |
| :-- | :-- | :-- | :-- | :-- | :-- |
| `concept-explainer` | 概念词条图解 | 对话与讲解 | 通用形式 | 9:16 | 哲学名词（存在先于本质） / 心理学效应（鸟笼效应） / 经济学概念（沉没成本） |
| `chat-simulation` | 仿真聊天回话 | 对话与讲解 | 通用形式 | 3:4 | 恋爱聊天（Crush 说刚睡醒） / 职场沟通（领导说这个方案再想想） / 客服话术（顾客说太贵了） |
| `pyramid-ranking` | 聚光灯倒数 + 金字塔全榜 | 榜单与测评 | 通用形式 | 1:1 | MBTI 16 型人格排行 / 星座排行 / 城市宜居度排行 |
| `tunnel-countdown` | 3D 隧道数值倒数榜 | 榜单与测评 | 通用形式 | 16:9 / 9:16 | 食物热量排行 / 城市房价/物价排行 / 手机跑分/续航排行 |
| `tier-list` | 从夯到拉分档锐评 | 榜单与测评 | 通用形式 | 16:9 | 美食/主食测评 / 影视剧/综艺锐评 / 手机/数码产品 |
| `red-black-list` | 红黑榜图鉴快切 | 对比与选择 | 通用形式 | 1:1 | 易瘦 vs 易胖食物 / 护肤成分红黑榜 / App/工具推荐与避雷 |
| `equal-pk` | 等量双栏俯拍 PK | 对比与选择 | 素材约束 | 9:16 | 同样 200 大卡吃什么 / 同样 100 元买什么 / 同样 1 小时能做什么 |
| `film-roll-diary` | 手绘胶卷日记 | 照片叙事 | 素材约束 | 9:16 | 旅行碎片 / 周末日常 vlog / 毕业/纪念日回忆 |
| `scrapbook` | HTML 剪贴手账 | 照片叙事 | 素材约束 | 9:16 | 穿搭单品讲解 / 好物分享 / 读书笔记 + 实拍 |
| `torn-collage` | 打孔撕纸拼贴 | 照片叙事 | 素材约束 | 9:16 | 穿搭合集 / 旅行合集 / 品牌 Lookbook |
| `snapshot-polaroid` | 闪拍拍立得相纸 | 照片叙事 | 素材约束 | 9:16 | 穿搭合集 / 聚会/旅行合影 / 宠物照片 |
| `style-breakdown` | 博主风格拆解 | 照片叙事 | 素材约束 | 3:4 / 9:16 | 穿搭博主风格 / 摄影博主调色 / 家居博主布置 |
| `color-formula` | 配色公式色卡 | 照片叙事 | 素材约束 | 9:16 / 3:4 | 穿搭配色 / 家居配色 / 妆容配色 |
| `launch-showcase` | 代码游标宣言 + 能力快闪 | 发布与宣传 | 素材约束 | 3:4 | 开源仓库宣传 / SaaS 新版本发布 / App 上线宣传（默认 3:4 竖屏） |
| `eclipse-cinema` | 黑曜石星跃 + 日蚀微距大片 | 发布与宣传 | 素材约束 | 3:4 | AI Agent / 开源仓库 / 开发者工具极简电影感发布片 |
| `hardware-3d-reel` | 3D 触感按键 + 丝带剪辑台快剪 | 发布与宣传 | 素材约束 | 3:4 | 开源效率工具 / 设计软件 30 秒高燃卡点预告片 |
| `art-style-flash` | 艺术史风格快闪（128 BPM 无旁白） | 发布与宣传 | 素材约束 | 3:4 | 多风格 AI Skills / 设计系统仓库无旁白分章节强卡点快闪 |
| `kinetic-drop-launch` | 潮牌/硬件发布会巨字卡点（120 BPM 无旁白） | 发布与宣传 | 素材约束 | 3:4 | 开源仓库 / 视觉产品商业级巨字卡点分章节发布片 |
| `transit-route-3d` | 跨城中转 3D 跟飞 | 地图与路线 | 内容强绑定 | 9:16 | 上海去首尔只要 350 / 最便宜陆路联程 |
| `city-terrain-guide` | 城市地形攻略 | 地图与路线 | 内容强绑定 | 9:16 | 大理两天一夜 / 京都一日动线 / 故宫/龙门石窟不走回头路 |
| `globe-loop` | 3D 地球多城环线 | 地图与路线 | 内容强绑定 | 9:16 | 1480 元穷游云南 / 川西小环线 4 日攻略 / 东南亚大环线 |

## 对话与讲解

### `concept-explainer` · 概念词条图解（通用形式）

- **画面**：肖像档案 + 星盘光环 + 命题/对立/演进三段动态图解 + 双色宋体字幕，一期讲透一个概念
- **选它的信号**：解释一个名词、理论、效应或观点；有代表人物或可类比的二元对立；系列化「一天一个 X」
- **适用内容**：哲学名词（存在先于本质）、心理学效应（鸟笼效应）、经济学概念（沉没成本）、技术概念（什么是 RAG）
- **不适合**：多条并列信息的清单；需要大量实拍画面的教程
- **需要准备**：1–3 张代表人物或主体肖像（可用插画）；命题、对比两栏、4 个演进节点
- **画幅**：9:16
- **实现**：引擎 `narrative`，机制 `philosophy-term`，字段规范见 [template-spec.md](../engines/narrative/references/template-spec.md)
- **示例配方**：[existentialism-spec.json](../engines/narrative/examples/existentialism-spec.json)

### `chat-simulation` · 仿真聊天回话（通用形式）

- **画面**：1:1 仿真聊天窗：对方来一句 → 多种回法依次弹出 → 对方反应 → 底部解析卡与评分 → 结尾话术速查
- **选它的信号**：「对方说了 X，怎么回」；多种回答方式对比优劣；沟通、话术、情商、应对
- **适用内容**：恋爱聊天（Crush 说刚睡醒）、职场沟通（领导说这个方案再想想）、客服话术（顾客说太贵了）、亲子/家庭沟通、面试应答
- **不适合**：没有明确对话场景的知识点；长篇叙事
- **需要准备**：联系人昵称、来信一句、3–4 轮回复（每轮：类型、回复、对方反应、解析、评分）
- **画幅**：3:4
- **实现**：引擎 `narrative`，机制 `wechat-eq`，字段规范见 [template-spec.md](../engines/narrative/references/template-spec.md)
- **示例配方**：[wechat-eq-spec.json](../engines/narrative/examples/wechat-eq-spec.json)
- **可改写的界面文字**：`subtextLabel`、`scoreLabel`、`inputPlaceholder`、`outroTitle`、`selfEmoji`、`contactEmoji`（不写时用中性默认值，不会出现原题材用语）


## 榜单与测评

### `pyramid-ranking` · 聚光灯倒数 + 金字塔全榜（通用形式）

- **画面**：聚光灯领奖台倒数 TOP N（皇冠加冕）→ 片尾按排名逐层点亮的金字塔全榜，适合「完整排名 + 对号入座」
- **选它的信号**：有完整排名（6–21 项）且想让观众找自己的位置；人格/类型/群体类排行
- **适用内容**：MBTI 16 型人格排行、星座排行、城市宜居度排行、编程语言受欢迎度、热门职业幸福感
- **不适合**：只有 3 项以内；需要精确数值对比（用 tunnel-countdown）
- **需要准备**：问题标题、TOP 3–5 详解（名称/称号/理由，有生图能力时先生成统一风格角色立绘，不用系统 Emoji）、完整排名列表 pyramidOrder
- **画幅**：1:1
- **实现**：引擎 `narrative`，机制 `mbti-ranking`，字段规范见 [template-spec.md](../engines/narrative/references/template-spec.md)
- **示例配方**：[mbti-ranking-spec.json](../engines/narrative/examples/mbti-ranking-spec.json)
- **可改写的界面文字**：`introBadge`、`introSub`、`pyramidTitle`、`pyramidCta`（不写时用中性默认值，不会出现原题材用语）

### `tunnel-countdown` · 3D 隧道数值倒数榜（通用形式）

- **画面**：3D 透视速度线隧道 + 巨型排名数字冲镜 + 实拍推拉 + 数值 HUD/比例条/换算胶囊 + 结尾横向总榜
- **选它的信号**：TOP N 且每项有一个可比较的数值；「最高/最低/最贵/最快」
- **适用内容**：食物热量排行、城市房价/物价排行、手机跑分/续航排行、电影票房排行、年度最贵咖啡
- **不适合**：没有统一数值口径；主观分档（用 tier-list）
- **需要准备**：每项 1 张高清图（有生图能力时先生成统一风格配图，仅离线兜底用字卡）、数值 value、统一单位 unitLabel，可选换算 equivalent 与标签 badge
- **画幅**：16:9 / 9:16
- **实现**：引擎 `ranking`，机制 `calorie-ranking`，字段规范见 [template-spec.md](../engines/ranking/references/template-spec.md)
- **示例配方**：[low-calorie-top5.json](../engines/ranking/examples/low-calorie-top5.json)

### `tier-list` · 从夯到拉分档锐评（通用形式）

- **画面**：斜雨速度线砸屏片头 → 左侧五档等级表 + 右侧逐个大图展示 → 卡片弹性飞入对应档位 → 结论卡
- **选它的信号**：主观锐评/分级；一组同类对象逐个打分；「从夯到拉」「T0 到 T5」
- **适用内容**：美食/主食测评、影视剧/综艺锐评、手机/数码产品、城市/景点、游戏角色、奶茶品牌
- **不适合**：只有 2–3 个对象；需要精确数值排名
- **需要准备**：标题、6–12 个对象（名称、档位、一句点评；有生图能力时先生成统一风格白底单品图，禁止全片纯字卡凑数）
- **画幅**：16:9
- **实现**：引擎 `ranking`，机制 `tier-list`，字段规范见 [template-spec.md](../engines/ranking/references/template-spec.md)
- **示例配方**：[tier-list-spec.json](../engines/ranking/examples/tier-list-spec.json)
- **可改写的界面文字**：`tiers`、`introKicker`、`disclaimer`、`outroHeader`、`outroRule`（不写时用中性默认值，不会出现原题材用语）


## 对比与选择

### `red-black-list` · 红黑榜图鉴快切（通用形式）

- **画面**：红绿光晕扇形发牌 + 双印章盖章片头 → 白底单品卡快切（红榜/黑榜徽章）→ 双栏速查总表
- **选它的信号**：推荐 vs 避雷；好坏两组对照清单；「红榜/黑榜」「闭眼入/快避雷」
- **适用内容**：易瘦 vs 易胖食物、护肤成分红黑榜、App/工具推荐与避雷、景点值得去 vs 不值得、租房避坑
- **不适合**：只有一边；需要多档细分（用 tier-list）
- **需要准备**：每项：名称、红/黑、一句理由，有生图能力时先生成白底单品图（仅离线环境兜底字卡）与 meta
- **画幅**：1:1
- **实现**：引擎 `ranking`，机制 `red-black-cards`，字段规范见 [template-spec.md](../engines/ranking/references/template-spec.md)
- **示例配方**：[red-black-spec.json](../engines/ranking/examples/red-black-spec.json)
- **可改写的界面文字**：`goodStamp`、`badStamp`、`goodPill`、`badPill`、`goodVerdict`、`badVerdict`、`summaryTitle`、`goodColumn`、`badColumn`、`introTopTag`、`introRedLabel`、`introBlackLabel`、`introBottomLine`、`hookPrefix`、`hookJoin`（不写时用中性默认值，不会出现原题材用语）

### `equal-pk` · 等量双栏俯拍 PK（素材约束）

- **画面**：俯拍桌面 + 中线虚线 + 顶部数值跳表 + 综艺括号花字 → 左右实物盘滑入，粉笔圈与漫画线强调差距，多轮换盘
- **选它的信号**：同样的预算/热量/时间，两种选择差距多大；「同样 X，你选哪个」
- **适用内容**：同样 200 大卡吃什么、同样 100 元买什么、同样 1 小时能做什么、同样 30 元的外卖对比
- **不适合**：拿不到同尺度俯拍实物图；超过两个选项
- **需要准备**：每轮两张同尺度俯拍实物图（缺图会退化为字卡，效果明显变弱）、预算标签 budgetLabel、左右名称与分量
- **画幅**：9:16
- **实现**：引擎 `ranking`，机制 `equal-kcal-pk`，字段规范见 [template-spec.md](../engines/ranking/references/template-spec.md)
- **示例配方**：[equal-kcal-pk-spec.json](../engines/ranking/examples/equal-kcal-pk-spec.json)
- **可改写的界面文字**：`bracketTop`、`bracketBottom`、`outroHeadline`、`hookCaption`、`outroCaption`、`defaultUnit`（不写时用中性默认值，不会出现原题材用语）


## 照片叙事

### `film-roll-diary` · 手绘胶卷日记（素材约束）

- **画面**：彩点手账纸 + 炭笔手绘横向 35mm 胶卷过片 + 手写日记批注，纯音乐自动卡点
- **选它的信号**：一组生活感照片 + 轻叙事；不需要讲解数据
- **适用内容**：旅行碎片、周末日常 vlog、毕业/纪念日回忆、宠物成长记录、探店随拍
- **不适合**：需要逐条讲解信息；没有成组照片
- **需要准备**：6–12 张真实照片 + 每张一句手写短句
- **画幅**：9:16
- **实现**：引擎 `geo-route`，机制 `film-roll`，字段规范见 [travel-templates.md](../engines/geo-route/references/video/travel-templates.md)

### `scrapbook` · HTML 剪贴手账（素材约束）

- **画面**：纸感条纹画框 + 大画幅主图与角落贴纸图 + 手撕白边抠图 + 荧光引号/胶带便签/胶囊气泡 + 相机切相册转场
- **选它的信号**：照片举例 + 观点纸条；有人物或实物可抠图
- **适用内容**：穿搭单品讲解、好物分享、读书笔记 + 实拍、手作过程
- **不适合**：没有真实照片
- **需要准备**：真实人物/实物原照（可做透明抠图）+ 定稿文案
- **画幅**：9:16
- **实现**：引擎 `photo-story`，机制 `scrapbook`，字段规范见 [video-mode.md](../engines/photo-story/references/video-mode.md)

### `torn-collage` · 打孔撕纸拼贴（素材约束）

- **画面**：打孔撕纸 + 胶带人物剪贴的杂志拼贴风，照片蒙太奇开场
- **选它的信号**：照片多、想要杂志拼贴质感
- **适用内容**：穿搭合集、旅行合集、品牌 Lookbook
- **不适合**：没有人物/实物照片
- **需要准备**：多张真实照片（人物照最佳）
- **画幅**：9:16
- **实现**：引擎 `photo-story`，机制 `collage`，字段规范见 [video-mode.md](../engines/photo-story/references/video-mode.md)

### `snapshot-polaroid` · 闪拍拍立得相纸（素材约束）

- **画面**：手机对焦快门闪白定格 → 扇形拍立得相纸展开
- **选它的信号**：定格瞬间；多张照片收束成一组
- **适用内容**：穿搭合集、聚会/旅行合影、宠物照片
- **不适合**：没有照片
- **需要准备**：多张真实照片
- **画幅**：9:16
- **实现**：引擎 `photo-story`，机制 `snapshot`，字段规范见 [video-mode.md](../engines/photo-story/references/video-mode.md)

### `style-breakdown` · 博主风格拆解（素材约束）

- **画面**：3×3 主页九宫格 → 手写信纸 3D 翻页 + 取色胶囊 → 相册横滑单品箭头标注
- **选它的信号**：拆解某个博主/品牌/作者的风格；有一组同一来源的作品图
- **适用内容**：穿搭博主风格、摄影博主调色、家居博主布置、插画师画风
- **不适合**：只有零散几张不同来源的图
- **需要准备**：同一来源 9 张以上作品图 + 风格关键词
- **画幅**：3:4 / 9:16
- **实现**：引擎 `photo-story`，机制 `ins-blogger`，字段规范见 [video-mode.md](../engines/photo-story/references/video-mode.md)

### `color-formula` · 配色公式色卡（素材约束）

- **画面**：实拍图上真实取色圆点 + 比例条 + 2–4 色公式，结尾配色速查墙
- **选它的信号**：讲配色；有颜色明确的实拍图
- **适用内容**：穿搭配色、家居配色、妆容配色、海报/UI 配色
- **不适合**：素材颜色杂乱或无关配色
- **需要准备**：每组 1 张配色清晰的实拍图 + 取色值
- **画幅**：9:16 / 3:4
- **实现**：引擎 `photo-story`，机制 `color-formula`，字段规范见 [video-mode.md](../engines/photo-story/references/video-mode.md)


## 发布与宣传

### `launch-showcase` · 代码游标宣言 + 能力快闪（素材约束）

- **画面**：终端游标宣言（防孤字平衡换行）→ 巨字章回卡 + 8 种动态舞台（实机录屏/网页预览、双模式多图画廊「浅色 3 轨曲面流 / 暗黑 3D 纵深穿透」、三栏反向瀑布流、图表/杂志/幻灯片/卡片扇/真机/架构，含 4 种切换转场与无边框极简排版）→ 半拍快闪 → 暖金散景品牌收束，按原曲节拍器 0 漂移卡点
- **选它的信号**：产品/开源项目/品牌发布或宣传；有多个能力模块要逐个亮相
- **适用内容**：开源仓库宣传、SaaS 新版本发布、App 上线宣传、团队/品牌年度回顾
- **不适合**：没有可展示的产品能力或截图；个人生活内容
- **需要准备**：定位宣言、3–11 个能力模块（支持 `framesDir` 录屏、`galleryDir` 双模式多图画廊、`imagesDir` 三栏瀑布流与静态截图）、品牌名与仓库/官网地址
- **画幅**：3:4
- **实现**：引擎 `launch`，机制 `code-manifesto-showcase`，字段规范见 [template-spec.md](../engines/launch/references/template-spec.md)
- **示例配方**：[repo-launch-example.json](../engines/launch/examples/repo-launch-example.json)

### `eclipse-cinema` · 黑曜石星跃 + 日蚀微距大片（素材约束）

- **画面**：纯黑星际跃迁速度线开场 + 景深变焦切字 → 行星地平线日蚀光弧托起极简深色工作台并微距推入输入框打字 → ASCII 代码矩阵 + 横向光学激光切割转场 → 纯黑虚空真机录屏/海报轮展 → 地平线光弧品牌图标终章
- **选它的信号**：高级极简黑曜石电影感产品宣传片；AI Agent / 开发者工具 / 开源仓库官宣
- **适用内容**：AI Agent / Skill 仓库宣传、开发者工具 / IDE / CLI 官宣、极客开源项目发布片、高级感 SaaS 产品微距演示
- **不适合**：日常轻松生活类内容；传统榜单排名
- **需要准备**：开场痛点钩子、工作台提示词、1–4 组章节与真实产品截图或交互网页录屏帧目录（`framesDir`）、品牌名与安装命令
- **画幅**：3:4（支持 `aspect` 切换 9:16 / 16:9 / 1:1）
- **实现**：引擎 `launch`，机制 `eclipse-cinema`，字段规范见 [template-spec.md](../engines/launch/references/template-spec.md)
- **示例配方**：[eclipse-cinema-example.json](../engines/launch/examples/eclipse-cinema-example.json)

### `hardware-3d-reel` · 3D 触感按键 + 丝带剪辑台快剪（素材约束）

- **画面**：倾斜暗黑对话音频钩子 → 发光圆点爆发成 3D 珊瑚橙实体方圆按键特写按下 → 熔岩琥珀丝带 + 3D 倾斜暗黑 NLE 剪辑台 → 电光钴蓝丝带 + 3D 视口与悬浮白色 3D 控制卡 → 多平面 Z 轴炸开图层穿行 → 高调白光一键导出终章
- **选它的信号**：30 秒高燃卡点产品/工具快剪宣传片；想突出丝滑工作流、多素材剪辑台、3D 实时交互感
- **适用内容**：开源效率工具 / AI 剪辑 / 设计软件快剪、多 Skill 视觉工具集 30 秒高光混剪、App / 桌面软件新版本高燃预告片
- **不适合**：需要慢节奏深度科普讲解的内容；无视觉界面的纯文字工具
- **需要准备**：音频对话钩子、工作台多段真机截图或网页录屏帧目录（`framesDir`）、3D 焦点画面、多模态作品缩略图与一键安装命令
- **画幅**：3:4（支持 `aspect` 切换 9:16 / 16:9 / 1:1）
- **实现**：引擎 `launch`，机制 `hardware-3d-reel`，字段规范见 [template-spec.md](../engines/launch/references/template-spec.md)
- **示例配方**：[hardware-3d-reel-example.json](../engines/launch/examples/hardware-3d-reel-example.json)

### `art-style-flash` · 艺术史风格快闪（128 BPM 无旁白 · 素材约束）

- **画面**：紫粉蒸汽波网格开场 → 锚定同一品牌徽标按 128 BPM 强拍硬切四大视觉世界章节（蓝图交互图表 / 彩虹棱镜 3D 大屏 / 金箔杂志画报 / 波普交互网页预览）→ 0.5 拍极速全作品闪切 → 骤静纯黑高级品牌定格，全程纯音乐无旁白
- **选它的信号**：想要无旁白、纯强卡点快闪、分章节归类展示多风格视觉能力的宣传片；强反差「噪到静」结尾
- **适用内容**：多风格 AI Skills / 设计系统开源仓库宣传、数据可视化/图文/3D 综合工具集官宣、创意工作室多模块高能预告
- **不适合**：需要慢速口播逐句讲解原理的教程；无视觉成品展示的纯后端库
- **需要准备**：品牌名与单字徽标、2–5 个分类章节（支持 `framesDir` 交互网页录屏、静态图与 `browserBar` 网页预览框）、安装命令与仓库地址
- **画幅**：3:4（支持 `aspect` 切换 9:16 / 16:9 / 1:1）
- **实现**：引擎 `launch`，机制 `art-style-flash`，字段规范见 [template-spec.md](../engines/launch/references/template-spec.md)
- **示例配方**：[art-style-flash-example.json](../engines/launch/examples/art-style-flash-example.json)

### `kinetic-drop-launch` · 潮牌/硬件发布会巨字卡点（120 BPM 无旁白 · 素材约束）

- **画面**：黑底胶片滚轴 + 三斜杠遮罩切入开场 → 按 120 BPM 踩点分章炸场（钴蓝巨字章节 / 线框粒子 3D 视口 / 戴森风重复字墙杂志展 / 猩红潮牌字墙交互网页预览）→ 哑白底红环精准定格，全程纯音乐无旁白
- **选它的信号**：潮牌/硬件发布会质感、巨字强视觉冲击力；无旁白纯鼓点卡点、按明确章节盘点多类产品成品
- **适用内容**：开源视觉仓库 / AI 产品大版本发布、设计工具/图文引擎/看板产品商业级宣发、硬件或 App 高燃新品 Drop 预告
- **不适合**：需要口播解说细节的深度教程；温馨生活类 vlog
- **需要准备**：品牌名、2–5 个分类章节（支持 `cobalt` / `wireframe` / `repeat-wall` / `crimson-drop` 四种视觉风格，兼容 `framesDir` 录屏、静态图与 `browserBar` 网页预览框）、安装命令
- **画幅**：3:4（支持 `aspect` 切换 9:16 / 16:9 / 1:1）
- **实现**：引擎 `launch`，机制 `kinetic-drop-launch`，字段规范见 [template-spec.md](../engines/launch/references/template-spec.md)
- **示例配方**：[kinetic-drop-launch-example.json](../engines/launch/examples/kinetic-drop-launch-example.json)


## 地图与路线

### `transit-route-3d` · 跨城中转 3D 跟飞（内容强绑定）

- **画面**：2× 高清卫星底图一镜到底 3D 俯冲跟飞 + 票价卡（直飞 vs 中转）+ 叠票汇总
- **选它的信号**：跨国/跨省省钱交通路线；有真实交通段与票价
- **适用内容**：上海去首尔只要 350、最便宜陆路联程
- **不适合**：任何非交通路线题材
- **需要准备**：真实站点坐标（脚本拉取）、每段交通方式/票价/耗时
- **画幅**：9:16
- **实现**：引擎 `geo-route`，机制 `budget-transit`，字段规范见 [travel-templates.md](../engines/geo-route/references/video/travel-templates.md)

### `city-terrain-guide` · 城市地形攻略（内容强绑定）

- **画面**：Esri 真实地形底图 + WGS84 锚点连线 + 行程时间轴 + 预算条
- **选它的信号**：单城/环湖多日行程；单个景区/园区不走回头路路线
- **适用内容**：大理两天一夜、京都一日动线、故宫/龙门石窟不走回头路
- **不适合**：非行程类内容
- **需要准备**：站点坐标、每日行程、预算
- **画幅**：9:16
- **实现**：引擎 `geo-route`，机制 `city-guide`，字段规范见 [travel-templates.md](../engines/geo-route/references/video/travel-templates.md)

### `globe-loop` · 3D 地球多城环线（内容强绑定）

- **画面**：WebGL 真实卫星地球 + 按站点地理跨度自动俯冲缩放与高清局部卫星贴图 + 大圆发光飞线 + 里程/花费 HUD
- **选它的信号**：多城环线/区域自驾环线 + 总预算；跨省/跨洲长途路线复盘
- **适用内容**：1480 元穷游云南、川西小环线 4 日攻略、东南亚大环线
- **不适合**：单城步行或非旅行内容
- **需要准备**：多城坐标（脚本自动拉取世界地球+局部高清卫星图）、每段交通、花费明细
- **画幅**：9:16
- **实现**：引擎 `geo-route`，机制 `globe-budget`，字段规范见 [travel-templates.md](../engines/geo-route/references/video/travel-templates.md)

# VisActor Skills

[English](README.md) | [简体中文](README.zh-CN.md)

VisActor Skills 提供图表、看板、数据故事和海报相关的技能，可在 Claude Code、Codex、WorkBuddy、豆包工作等支持 Skills 的 Agent 中使用。

[官网与案例](https://visactor.com/skills) · [发布版本](https://github.com/VisActor/skills/releases) · [贡献指南](CONTRIBUTING.md)

## Skills

| Skill | 能力 |
| --- | --- |
| [chart-assistant](skills/chart-assistant/SKILL.md) | 数据驱动的商务图表与组合配方、原生 KPI 指标卡、MBB 分析标注、可编辑飞书卡片、透明 PNG 和文档插图 |
| [chart-storytelling](skills/chart-storytelling/SKILL.md) | 分析报告、业务简报与数据专题，结合图表滚动叙事与标注，输出 HTML 数据故事或 Web-PPT |
| [creative-data-storytelling](skills/creative-data-storytelling/SKILL.md) | 面向公众的交互式数据故事。按叙事需要比较量值、沿材料顺序揭示前后呼应，或用实物和单元表达数据。可结合连续阅读、全出血舞台和自由探索。交付静态 HTML 与资源。 |
| [unit-data-storytelling](skills/unit-data-storytelling/SKILL.md) | 用单元可视化讲述交互式数据故事，每个数据单元代表一条记录或固定数量。在随滚动推进的全屏画面中，点阵可以聚成读者熟悉的形象，再以粒子动画散开，按时间、类别或数值重排，让读者看见个体在整体中的位置。 |
| [editorial-magazine](skills/editorial-magazine/SKILL.md) | 杂志风图文：新闻、生平、穿搭、旅行、时序故事与科普，默认采用手机易读的 3:4 版，保留经典 9:16 版，导出 HTML / PNG |
| [self-media-note-maker](skills/self-media-note-maker/SKILL.md) | 自媒体爆款图文笔记，覆盖穿搭、旅行、美食、情感，包含文案、逐页脚本、可编辑 HTML 与 PNG 导出 |
| [short-video-studio](skills/short-video-studio/SKILL.md) | VisActor-爆款短视频：面向抖音等自媒体的纯代码短视频工坊，内置 28 套按展现形式命名的模版（仿真聊天、概念图解、金字塔/倒数/从夯到拉/红黑榜、等量 PK、照片叙事、暖纸口播教程、暗夜数据物理大片、纸本 3D 翻页画报、一镜到底空间运镜、暗黑花字光学放大镜、暖纸创作者工坊多端预览、产品快闪发布与 3D 地图路线），交付有声 MP4、可编辑 HTML 工程与配方 |
| [life-chronicle](skills/life-chronicle/SKILL.md) | 人物生平海报：照片墙、中心网格、照片环与可编辑时间线 |
| [person-poster](skills/person-poster/SKILL.md) | 人物主导的数据信息图，原生 VChart 图表、可编辑 HTML 与高清 PNG |
| [rhythm-chart](skills/rhythm-chart/SKILL.md) | 踩点卡拍 3D 节奏图表影片：结合真实行情走势、大事件字卡、动态榜单与合规配乐，提供本地可视化剪辑台，导出离线交互 HTML 或高清 MP4 |
| [visactor-light-dashboard](skills/visactor-light-dashboard/SKILL.md) | 经营概览、指标监测与专题分析，支持筛选联动和进一步探索 |
| [visactor-map2d-dashboard](skills/visactor-map2d-dashboard/SKILL.md) | 二维地图看板，联动地域、指标、事件与明细 |
| [visactor-chart-editor](skills/visactor-chart-editor/SKILL.md) | 自助图表编辑器，支持字段拖拽、图型切换与实时数据探索 |
| [visactor-map3d-dashboard](skills/visactor-map3d-dashboard/SKILL.md) | 三维地球看板，分析地域差异并联动证据与记录 |

`self-media-note-maker` 与 `short-video-studio` 均保留原有的独立许可声明（[self-media-note-maker](skills/self-media-note-maker/LICENSE.txt)、[short-video-studio](skills/short-video-studio/LICENSE.txt)），`self-media-note-maker` 运行包不含字体二进制；`short-video-studio` 随附 3 个 SIL OFL 1.1 开源展示字体（`SmileySans-Oblique`、`Syne-ExtraBold`、`SpaceGrotesk-Bold`）及 `FONTS-LICENSES.txt` 许可声明。

### VisActor 相关 Skills

图表与表格 Skill 在各自的库仓库中维护，可直接从源仓库安装：

| Skill | 能力 | 仓库 |
| --- | --- | --- |
| [VChart Skill](https://github.com/VisActor/VChart/blob/develop/skills/vchart-development-assistant/SKILL.md) | 图表生成、问题诊断、图片还原和 React 集成 | [VisActor/VChart](https://github.com/VisActor/VChart) |
| [data-science-visualization](https://github.com/VisActor/VChart/tree/develop/skills/data-science-visualization) | 生成交互式数据科学图表（HTML），展示数据分布、变量相关性，以及已有的 PCA 投影和 SHAP 特征贡献。[查看案例](https://github.com/VisActor/VChart/tree/develop/examples/data-science-visualization) | [VisActor/VChart](https://github.com/VisActor/VChart) |
| [VTable Skill](https://github.com/VisActor/VTable/blob/develop/skills/vtable-development-assistant/SKILL.md) | 明细表、透视表与透视图、交互和问题诊断 | [VisActor/VTable](https://github.com/VisActor/VTable) |

每个 Skill 可单独安装，包含所需的指令、参考资料和脚本。模型调用和工具执行由 Agent 提供。

## 安装

### 对话安装（推荐）

把 Skill 链接和安装要求发给 Agent，例如：

```text
请帮我安装 chart-storytelling Skill：
https://github.com/VisActor/skills/tree/main/skills/chart-storytelling

请获取完整 Skill 目录，包括 SKILL.md、参考资料、模板和脚本，
按当前客户端支持的方式安装，并检查安装后能否发现和调用。
如果有需要我完成的确认或导入步骤，请告诉我。
```

安装其他 Skill 时，从上表打开对应条目，把 `SKILL.md` 所在目录的链接发给 Agent。安装后新建任务，指定要使用的 Skill。

如果 Agent 无法访问 GitHub 或完成安装，可使用下面的手动导入方式。

### 命令行安装：Codex / Claude Code

以下命令从仓库默认分支安装。要使用当前检出的版本，见[从本地仓库安装](#从本地仓库安装)。

```bash
npx skills add VisActor/skills --skill chart-assistant
npx skills add VisActor/skills --skill chart-storytelling
npx skills add VisActor/skills --skill creative-data-storytelling
npx skills add VisActor/skills --skill editorial-magazine
npx skills add VisActor/skills --skill self-media-note-maker
npx skills add VisActor/skills --skill short-video-studio
npx skills add VisActor/skills --skill life-chronicle
npx skills add VisActor/skills --skill person-poster
npx skills add VisActor/skills --skill rhythm-chart
npx skills add VisActor/skills --skill visactor-light-dashboard
npx skills add VisActor/skills --skill visactor-map2d-dashboard
npx skills add VisActor/skills --skill visactor-chart-editor
npx skills add VisActor/skills --skill visactor-map3d-dashboard
```

相关 Skill 从各自仓库安装：

```bash
npx skills add VisActor/VChart --skill vchart-development-assistant
npx skills add VisActor/VChart --skill data-science-visualization
npx skills add VisActor/VTable --skill vtable-development-assistant
```

如果之前安装了 `data-storytelling`，请移除该安装副本，再安装 `chart-storytelling`。

按照安装器提示选择 Codex 或 Claude Code。每个 Skill 都可以按需单独安装。更多安装选项见 [Skills CLI 说明](https://github.com/vercel-labs/skills#usage)。

### 手动导入：WorkBuddy / 豆包工作

在 [GitHub Releases](https://github.com/VisActor/skills/releases) 中选择最新的 `skills-v*` 正式版本，在 **Assets** 中下载所需 Skill 的 ZIP，例如 `chart-storytelling.zip` 或 `visactor-light-dashboard.zip`。每个 ZIP 对应一个完整 Skill；不要选整个仓库的 **Source code (zip)**，也不要只上传 `SKILL.md`。

如果客户端要求选择文件夹，解压 ZIP 后选择直接包含 `SKILL.md` 的目录，并保留包内所有文件。

#### WorkBuddy

1. 打开左侧 **专家·技能·连接器 → 技能**。
2. 点击 **添加技能 → 上传技能**，选择下载的单 Skill 包，按界面提示完成导入。
3. 在 **已安装** 中确认该 Skill 已启用，然后新建任务，指定 Skill 名称并提供数据。

入口说明见 [WorkBuddy 官方技能指南](https://www.codebuddy.cn/docs/workbuddy/From-Beginner-to-Expert-Guide/Function-Description/Skills-Market)。

#### 豆包工作

1. 打开豆包工作的 **技能·连接器·伙伴**，进入技能管理页。
2. 使用本地技能导入入口（**上传技能**），按文件选择器要求选择 ZIP 或解压后的完整 Skill 文件夹，完成导入。
3. 新建工作任务，从技能选择入口选中该 Skill，或在需求中明确写出 Skill 名称，并提供任务数据。

豆包工作支持导入本地技能文件和在对话中指定技能，见[飞书官方功能介绍](https://www.feishu.cn/content/article/7677519271848610746)。不同客户端版本的入口名称可能有所变化，以当前界面为准。

手动导入的 Skill 需要更新时，从新的 Release 下载对应包，再通过客户端的技能管理页更新。

### 运行要求

- 具备文件读写、命令执行及自身模型访问权限的宿主 Agent；命令行安装还需要 Node.js 和 npm。
- 浏览器和网络连接，用于预览生成的 HTML 并加载外部资源。

| Skill | 运行依赖 |
| --- | --- |
| chart-assistant | 读取资料及生成/解释配置只需包内资源可读；包内脚本需 Node.js 18+。PNG 需 HTTPS 与二进制文件交付能力；飞书插图需已授权的宿主工具或 lark-cli；可编辑卡片需图表助手 ISV 应用。来源同步需对应插件、权限及 live binding。具体条件及缺能力降级见 [compatibility 声明](skills/chart-assistant/SKILL.md)。原生 KPI 与卡片尺寸需宿主模板/协议支持 |
| chart-storytelling | Python 3.10+（标准库）和 Node.js（校验 JavaScript）；从 unpkg 加载固定版本的 VSeed、VChart、VTable 与 GSAP |
| creative-data-storytelling | 支持原生 JavaScript 模块的桌面浏览器；随附预览服务需要 Python 3.9+（标准库），JavaScript 校验需要 Node.js；按需使用的库和字体可从公开 CDN 加载 |
| unit-data-storytelling | 支持 ES modules 的现代浏览器；Node.js 用于模块检查；可选 Python 3.9+（标准库）用于自带的预览与资源检查工具。内置示例使用本地素材，不依赖指定 CDN 或图表库 |
| editorial-magazine | Python 3.10+、其 [requirements.txt](skills/editorial-magazine/requirements.txt) 中的依赖，以及用于导出 PNG 的 Chromium/Chrome；字体从 CDN 加载，支持系统回退 |
| self-media-note-maker | Python 3.10+、[Playwright 与 Pillow](skills/self-media-note-maker/requirements.txt)，以及用于 PNG 导出的 Chromium/Chrome；搜图、生图与抠图由宿主提供 |
| short-video-studio | Python 3.10+（`numpy`、`Pillow`，可选 `edge-tts`）、Node.js、`ffmpeg`/`ffprobe` 与 Chromium/Chrome 用于逐帧渲染与 MP4 编码；随附免版税 CC-BY 配乐与署名说明 |
| life-chronicle | Python 3.10+、其 [requirements.txt](skills/life-chronicle/requirements.txt) 中的依赖，以及用于导出 PNG 的 Chromium/Chrome；固定版本的 VInfo 与字体 CDN，详见[环境说明](skills/life-chronicle/references/environment.md) |
| person-poster | Python 3.10+、Pillow、Python Playwright/Chromium；公开 VChart 2.1.7 CDN 或有来源记录的同版本本地副本，见 [requirements.txt](skills/person-poster/scripts/requirements.txt) 和含 POSIX/PowerShell 安装及能力边界的[环境说明](skills/person-poster/references/environment.md) |
| rhythm-chart | Python 3.10+、其 [requirements.txt](skills/rhythm-chart/requirements.txt) 中的依赖与 `ffmpeg`/`ffprobe`，用于生成离线交互 HTML、拍点分析与本地可视化工作台；可选 Node.js 20+、[package.json](skills/rhythm-chart/package.json) 中的 Playwright 与 Chromium/Chrome 用于导出 MP4 |

图片检索、生图与抠图使用宿主能力，素材要求以所选 Skill 为准。杂志模板中的占位素材需要在交付前替换。VChart/VTable Skill 的运行要求见各自仓库。

Person Poster 在交付前检查数据绑定、来源比对和图片使用记录。旧作品包需要迁移，详见[展示契约](skills/person-poster/references/display-bindings.md)、[证据说明](skills/person-poster/references/evidence-checks.md)和[渲染说明](skills/person-poster/references/render-and-acceptance.md)。这些检查不能替代来源核实和视觉审阅。

## 使用

安装后，在 Agent 中指定所需 Skill，并提供你的数据。例如：

- “使用 chart-storytelling，向增长负责人解释这个 CSV 的留存变化，生成可分享的 HTML 故事。”
- “使用 creative-data-storytelling，解释这些历史尺度如何变化，推进故事时保留可比较的早期证据。”
- “使用 editorial-magazine，把这篇文章及其来源整理成可编辑 HTML 和 PNG 杂志组图。”
- “使用 life-chronicle，根据这些有来源的事件和照片制作人物志海报，时间线文字需要可编辑。”

chart-storytelling 使用本地脚本生成 HTML 故事和 Web-PPT。Web-PPT 在浏览器中演示，不是 `.pptx` 文件；图片生成需要 Agent 提供相应工具。

生成的 JavaScript/HTML 是可执行代码。请在本地预览自己生成或已审查的产物；测试浏览器并不是用于执行任意不可信提交的安全沙箱。

## 案例展示

[案例目录](examples/README.md) 收录了数据故事、Web-PPT、杂志图文和海报，包含提示词、输入材料和结果。

自媒体爆款图文笔记提供[四场景案例](examples/self-media-note-maker/README.md)：三层穿衣法、北京 CityWalk、西红柿炒鸡蛋与自我价值绘本。每例附提示词、已有发布文案和可直接查看的 PNG；旅行案例为选页展示。

创意数据叙事可查看[尺有所长](examples/creative-data-storytelling/chi-history/README.md)、[iPhone 价格](examples/creative-data-storytelling/iphone-price-story/README.md)和[年度与累计 CO₂ 排放](examples/creative-data-storytelling/co2-emissions-history/README.md)，均包含可运行网页、输入、提示词和预览。

香港的热夜变多了，也连得更久了吗？一格代表一个夏日。读者先看到 2022 年 7 月连续 21 个热夜，再把这段经历放回 65 个夏天的日历里，最后将每年最长的一串热夜放在同一起点比较。[阅读《天黑了，还是热。》](examples/unit-data-storytelling/hong-kong-after-dark/README.md)

NBA 球员的身高怎样变了？组成 NBA 标志中球员剪影的白点随滚动散开，按场上位置和身高排成五组。读者从这批 1960 年代的球员出发，比较各个位置的身高分布后来怎样变化。[阅读《身高的分量》](examples/unit-data-storytelling/nba-height-story/README.md)

## 开发与维护

日常开发和贡献 PR 使用 `develop`，稳定版本使用 `main`。开发约定和发布步骤见[贡献指南](CONTRIBUTING.md)。

### 仓库结构

| 路径 | 内容 |
| --- | --- |
| `skills/<skill-name>/` | 可独立安装的运行内容：`SKILL.md`、参考资料、模板／资源与脚本 |
| `tests/<skill_name>/` | 按 Skill 组织的确定性回归测试；为兼容 Python 导入，连字符改为下划线 |
| `tests/test_*` | 共用工具与安装检查，以及 Node.js 浏览器／Story 集成测试 |
| `examples/<skill-name>/<case-name>/` | 面向用户的精选案例：提示词、输入、结果与预览 |
| `cases/<skill-name>/<case-name>/` | 固定 Agent 任务的提示词、输入与验收要点 |
| `tests/browser/cases/<skill-name>/<case-id>/` | 固定浏览器用例的配置、输入与验收标准 |
| `tests/browser/scripts/` | 浏览器 smoke 构建与检查；依赖固定在 `tests/browser/` |
| `.cache/skill-dev/<skill-name>/<run-name>/` | 已忽略的本地工作目录、产物、截图与日志 |
| `docs/` | 贡献者参考文档；`docs/migration/` 为历史迁移记录 |

每个运行时 Skill 都需要自包含，不依赖 `tests/`、`cases/`、`examples/` 或另一个 Skill 的本地目录。新增 Skill 与选择验证范围的约定见[贡献指南](CONTRIBUTING.md#adding-or-updating-a-skill)。

### 从本地仓库安装

在本地仓库根目录执行，安装当前工作副本中的 Skill：

```bash
npx skills add ./skills/chart-storytelling
npx skills add ./skills/creative-data-storytelling
npx skills add ./skills/unit-data-storytelling
npx skills add ./skills/editorial-magazine
npx skills add ./skills/self-media-note-maker
npx skills add ./skills/short-video-studio
npx skills add ./skills/life-chronicle
npx skills add ./skills/person-poster
npx skills add ./skills/rhythm-chart
```

也可以将 Skill 的完整目录复制到 Agent 的技能目录中，包括参考资料、模板和脚本，不要只复制 `SKILL.md`。Codex 和 Claude Code 的调试工作区准备方式见 [本地调试指南](docs/debugging.md)。修改 Skill 后，请先更新安装副本，再重新测试。

### 回归测试

Python 维护环境要求 Python 3.12+ 和 [uv](https://docs.astral.sh/uv/)：

```bash
uv sync --locked
uv run pytest tests -q -m "not poster_browser"
uv run ruff check skills tests
```

固定浏览器用例按 Skill 集中在 [tests/browser/cases/](tests/browser/cases/README.zh-CN.md)，每个用例的配置、输入和验收文件放在一起。按指南准备浏览器后，用 `uv run python tests/browser/scripts/smoke.py` 执行全部用例，也可通过 `--skill chart-storytelling` 或 `--case story-ppt` 单独选择。这些检查不调用模型。

### Agent 测试

在 Codex、Claude Code 等 Agent 中运行[固定任务](cases/README.md)，或使用自己的提示词和数据。产物、截图与日志保存在已忽略的本地工作目录中，具体见[本地调试指南](docs/debugging.md)。Agent 任务不在 CI 中运行。

固定任务目前覆盖 chart-storytelling 和 person-poster。浏览器 smoke 覆盖故事、Web-PPT 和人物海报，详细用例见[浏览器测试指南](tests/browser/cases/README.zh-CN.md)。editorial-magazine、life-chronicle 和 chart-assistant 已有脚本回归，本仓库尚未提供固定 Agent 任务或真实宿主浏览器 smoke。creative-data-storytelling 已有运行模块、预览工具和独立复制安装的确定性回归；随附机制演示作为实现参考，固定 Agent 任务及自动化浏览器 smoke 尚未纳入本仓库。 self-media-note-maker 已有场景路由、原稿交付、美食与手写 HTML、异常输入、防覆盖及独立 HTML 裁图资源的复制安装检查；图文预览与字体浏览器检查覆盖正常分辨率 PNG、锁定资源完整性、本地回退、超时及离线重开，尚无固定 Agent 任务与真实宿主浏览器 smoke。

生成结果仍需检查数据准确性、可读性和交互。自动化测试通过不代表 Agent 生成的作品质量合格。Person Poster 的测试结果及待解决问题见[验证记录](docs/validation/person-poster-2026-10-28.md)。

## 版本管理

本仓库的 Skills 使用统一版本号 `skills-vMAJOR.MINOR.PATCH`：补丁版本用于兼容修复，次版本用于新增 Skill 或能力，主版本用于不兼容变更。VChart 和 VTable Skill 使用各自仓库的版本。

默认安装跟随 `main`。反馈问题或复现结果时，请记录安装的 tag 或 commit SHA。每个 [Release](https://github.com/VisActor/skills/releases) 提供各 Skill 的独立 ZIP，以及包含内容指纹的 `skills-manifest.json`，格式见[发布产物说明](docs/release-artifacts.md)。

维护者在 `.github/release-plan.json` 中填写新版本号。发布 PR 自动预检，审核合入 `main` 并通过 CI 后自动发布，详见[发布流程](CONTRIBUTING.md#publishing-skills)。

## VMind 历史版本

原 VMind SDK 不再维护，其代码和文档仍可通过 [历史发布版本](https://github.com/VisActor/skills/releases) 获取。

[MIT 许可证](LICENSE)

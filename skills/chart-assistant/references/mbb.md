# MBB 制图规范

MBB 是 presentation policy，不是新图表协议。先确定数据/来源、模板和映射，能力校验后再应用。完整品牌色板、Scatter 四象限细则及冷门图型策略见 [mbb-palettes-and-charts.md](mbb-palettes-and-charts.md)。

## 默认适用范围

复杂新建或整体优化按 [数据驱动设计](data-driven-design.md) 决定信息层级、标签与布局；本页提供咨询风样式候选与高频图型策略。所有组件按需绘制，用户明确样式及已有编辑优先，颜色与字体默认继承宿主主题。配色候选为原生/default、shared/base、McKinsey、BCG绿、Bain；无依据时继承原生色。新建时按 [自动洞察与标注](auto-insights.md) 做表达增量检查，已有表达充分时可不加标注。

## 1. 不变量

默认不改：原始数据、统计口径、URL/source config、live/snapshot、图表类型、mappingSpec、已有业务语义。换图、聚合、排序或 Top N 会改变解释时先确认。

## 2. 信息层级

按需安排实际存在的元素（非必选清单）：
1. **标题**：完整判断或稳定主题（基准比较按 [稳定主题标题](business/recipes/baseline-comparison.md#稳定主题标题)，不把当前计算值抄进标题）；不写“XX 分析/趋势图”，不写无证据的因果词。
2. **次级说明**：仅在补充时间、单位、分母、样本时放进同一 rich title，不用 `subtext`。
3. **主图 + 直接标签/重点标注 + 必要来源/脚注**：未知来源不编造，隐藏不占位。

默认富文本标题结构与深浅背景前景色以 [富文本标题](model-spec.md#mbb-富文本标题) 为单源（主标题 `22/600/28`，次级 `12/18`；浅底 `#0F172A`/`#64748B`，确认 `clarity-dark` `#202226` 底用 `#F8FAFC`/`#CBD5E1`）。

## 3. 布局

- 离散图例默认放绘图区下方居中：`orient:"bottom"`、`position:"middle"`、`padding:[16,0,0,0]`；不用 `x/y/offset` 模拟位置，不误改 `item.spaceRow/spaceCol`。可被线尾直标替代时隐藏图例。
- 默认字体继承宿主主题，不手写非授权字号/字重覆盖；局部格式编辑保持原位置，新建空间判断见 [labels.md](labels.md#9-显示内容与空间判断)。
- 3D、阴影、渐变、装饰背景和动画仅在承担业务编码时使用。

## 4. 轴、网格和单位

- 柱/条形图数值轴默认从 0 开始（截断须显式断轴说明）；折线图可不从 0 开始但保留刻度上下文，多图比较共享轴域。
- 轴标题按需显示，已由标题/类目/标签说明时可省略；单位已知才写，不造“数值”占位。同轴标题与刻度按 [轴单位去重](data-and-formatting.md#轴标题与刻度的单位去重) 仅清刻度重复单位。
- 网格用低对比色主网格，不同时堆叠冗余 domain line/tick/网格。
- x 轴多层分组默认只显最外层：`showAllGroupLayers:false`（见 [x 轴多层分组标签](model-spec.md#x-轴多层分组标签)）。
- 百分比图明确 0–100%，百分点写 `ppt`/`pp`，与相对增长率区分。

## 5. 排序和比较

- 排名类柱/条按主要指标降序；时间/流程/瀑布按语义先后，完整执行与 direct-live 边界见 [排序规则](data-and-formatting.md#5-排序规则)。
- 实际 vs 预算/去年：实际 `focus`、基准 `context`；差异用 marker 不重复标值；类别过多建议 Top N + Other 并先确认。

## 6. 标签和注释

- 按决策精度展示，保留参考图混合精度不把极小值舍入为 0。
- `label`（值）、`seriesLabel`（系列名）、`totalLabel`（合计）各司其职：单层堆叠或单指标瀑布只需每柱一值时显式设 `totalLabel.visible:false`；仅需图例时关闭冗余 `seriesLabel`。
- 标注选型见 [auto-insights.md#3-把发现映射为现有标注](auto-insights.md#3-把发现映射为现有标注) 与 [semantic-marker-anchors.md](semantic-marker-anchors.md)；差异内容（`value`/`abs`/`percentage`/`CAGR`）按 [差异内容契约](semantic-marker-anchors.md#3-差异from--to) 与 [年度声明](semantic-marker-anchors.md#31-年度字段声明) 选择；Scatter 相关性与四象限详见 [mbb-palettes-and-charts.md](mbb-palettes-and-charts.md#2-scatter--气泡图相关性还是四象限)。
- 补充事实的承载方式见 [data-driven-design.md#5-选择标注承载方式与引线](data-driven-design.md#5-选择标注承载方式与引线)；来源文字只绘一处，不凭文件名伪造。

## 7. 语义色

语义槽（非 DSL 字段名，最终写 `fill`/`stroke`/`color`）：`focus`（重点）、`compare`（比较）、`context`（背景/基准）、`favorable`（业务定义有利）、`unfavorable`（不利）、`warning`（警示）、`categorical`/`sequential`/`diverging`。

原生 `clarity-light` categorical：`#0A345E #18ADED #A6A7AD #1A82EB #74CEF4 #E1E2E4 #138ABE #76B4F3 #898A91 #0E688E`。语义基线：`focus #0A345E`、`compare #18ADED`、`context #E1E2E4`、`favorable #1A82EB`、`unfavorable #DC6B6B`、`warning #D97706`。宿主已有 theme/palette 时优先继承；红/绿须配文本或符号满足无障碍可读。

### 7.1 单图形选择性强调

先做 [表达增量检查](auto-insights.md#表达增量检查所有图型通用)，仅强调**支撑结论的对象**（单对象 1 个、双对象最多 2 个），不机械高亮最大柱或末期；已有分类/瀑布方向色时保留原色义改用明暗/描边/线宽。

落点：整组强调写 `dataGroupSpec[groupKey]`；单图元写 `markStyle[]`（`seriesIndex/itemKeys/itemKeyMap` 须来自 runtime picker，仅单维单指标单系列 `barGroup` 可按 [element-editing.md](element-editing.md) 窄规则直接写 `_editor_dimension_field + _editor_type_field`）。

### 7.2 商务角色与填充

| 角色／目的 | 默认表达 | 适用边界 |
| --- | --- | --- |
| 实际主值 | `focus` 实心填充 | 实心不自动表示有利 |
| 预算 / 上年 / 目标基准 | `context` 浅色；轮廓需求用 `fillOpacity:0` + 可见 `stroke` | 不把空心误读为缺失 |
| 已给定预测 | 折线用虚实线契约；柱面按需用稀疏斜线纹理（`bias-lr`/`bias-rl`） | 不伪造置信区间 |
| 灰度打印 | 明暗 + 角色标签，必要时仅一类加纹理 | 不只靠红绿 |
| 目标区间 / 阶段窗口 | `markArea.area.style` 低透明度底纹（如 `0.08`） | 仅限已知范围 |

纹理用 `texture`/`textureColor`/`textureSize`/`texturePadding`（`textureSize > 2 * texturePadding`，正尺寸、非负间距），通过 [element-editing.md](element-editing.md) 分组 target 写入。

## 8. 内置配色候选与当前 preset

原生/default 继承宿主主题（不写 theme 覆盖）。其余已注册 `ChartStylePreset`（完整色板见 [mbb-palettes-and-charts.md](mbb-palettes-and-charts.md#1-完整内置配色候选色板)）：

| preset | themeName | focus | compare | context | favorable | unfavorable | warning |
| --- | --- | --- | --- | --- | --- | --- | --- |
| shared/base | `chart-assistant-consulting-base` | `#2563EB` | `#64748B` | `#CBD5E1` | `#2563EB` | `#DC6B6B` | `#D97706` |
| `mckinsey` | `chart-assistant-consulting-mckinsey-light` | `#2251FF` | `#034B6F` | `#AFC3FF` | `#027AB1` | `#E5546C` | `#FAA082` |
| `bcg` | `chart-assistant-consulting-bcg-light` | `#008660` | `#19B258` | `#CDEBDD` | `#19B258` | `#F4816A` | `#F2C200` |
| `bain` | `chart-assistant-consulting-bain-light` | `#CC0000` | `#7A7A7A` | `#E2E2E2` | `#7A7A7A` | `#B23A3A` | `#CC0000` |

## 9. DSL 落点

- 选定非原生候选时写 `commonOption.theme` 与 `options.config.theme`（保存态为 layer/chart `theme`）；选原生/default 时省略。
- `color`/`markStyle` 写 `options.config`（保存态写 `attribute`）；标题、轴、图例、series 写 `modelSpec`，应用 preset 时不覆盖既有 `modelSpec`/`marker`。
- 有真实 URL 时保留 `source.sourceName + source.pageUrl`，图面来源只绘一处。

## 10. 逐图表策略

高频图型速查（其余 Area/DualAxis/Waterfall/Funnel/Sankey/Mekko/Heatmap/Hierarchy/Gauge/WordCloud 见 [mbb-palettes-and-charts.md](mbb-palettes-and-charts.md#3-其余图表策略)）：
- **Bar**：排名降序、时间/流程按语义先后；主系列 `focus`、基准 `context`；单柱结论用 `markStyle` 强调；`barLink` 仅在构成变化为结论时开启。
- **Horizontal bar**：长标签或排名优先；空间足够时内部显示标签，薄段非必显省略、必显用内部同段色衬底（见 [labels.md](labels.md#同色标签可读性)）。
- **Line**：有重点时最多突出 1–2 条；可用线尾 `seriesLabel` 替代图例；目标阈值用 marker 参考线。
- **Pie / Rose**：适合少类别份额，默认环图；类别多可建议条形图但不擅自改型。
- **Scatter**：明确双轴指标与已知单位；策略分群且双阈值明确才标象限；异常点按需加点说明。

## 11. 默认设计配置验收

用于生成时一次到位（不要求交付前另跑一轮 MBB 自检）：
- 标题/次级说明有事实依据，符合默认 rich title 层级；用户要求省略的元素不补回。
- 原始数据、mapping、source 与 live/snapshot 不被改变。
- 配色来自候选池或宿主继承、色义一致、重点 ≤ 2 个；轴标题与父轴 `visible:true` 一致；非标题组件字体继承主题不覆盖；图例默认底部居中 + 16px 顶部留白；来源不伪造。

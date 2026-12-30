# MBB 品牌色板与低频图表策略

本页承接 [mbb.md](mbb.md) 的低频专题，仅在需要品牌完整色板、Scatter 四象限详细规则或非基础图型策略时读取。

## 1. 完整内置配色候选色板

原生 `clarity-light` 色板见 [mbb.md#7-语义色](mbb.md#7-语义色)。已选择以下内置候选时可直接使用对应色板：

- `shared/base`（`chart-assistant-consulting-base`）：`#2563EB #64748B #94A3B8 #CBD5E1 #475569 #0EA5A4`
- `mckinsey`（`chart-assistant-consulting-mckinsey-light`）：`#2251FF #034B6F #027AB1 #39BDF3 #71D2F1 #8C5AC8 #E6A0C8 #FAA082`
- `bcg`（`chart-assistant-consulting-bcg-light`）：`#008660 #19B258 #75D69C #7A7A7A #B8C2C0 #F4816A`
- `bain`（`chart-assistant-consulting-bain-light`）：`#CC0000 #7A7A7A #B8B8B8 #E2E2E2 #4B5563 #B23A3A`

选择依据：多系列优先足够区分度的 categorical 色板；少数重点比较优先 `focus/compare` 与 `context` 层级；用户喜欢绿色可选 BCG 候选。同一报告保持系列色义稳定，不逐图随机换色。用户显式主题/颜色最高优先，编辑已有卡片保留未要求更改的颜色。

代码中的 theme 只保证白底、categorical scheme 与基础标题色；结论标题、Top N、脚注和 marker 须由模型写入 DSL。

## 2. Scatter / 气泡图：相关性还是四象限

四象限不是相关性散点图的默认升级，按分析问题选择：

| 用户真正要回答的问题 | 推荐表达 | 必要条件 |
| --- | --- | --- |
| 两个变量是否同向、反向或近似无线性关系 | scatter/bubble；可选 `trendLine` | x/y 为连续数值，样本足够，拟合方法可说明 |
| 哪些对象属于不同策略组合、优先级或风险区 | scatter/bubble + 单个 `marker.quadrant` | x/y 各有可解释阈值，四个区域对应行动含义 |
| 识别异常、聚类或局部模式 | 原始 scatter/bubble + 少量 point/直接标签 | 不用象限掩盖聚类或非线性结构 |

阈值依据优先级：业务目标/政策界限/风险线 → 外部基准 → 用户明确认可的统计基准（不得静默用均值/中位数充当阈值）。仅要求说明区域策略时，将长解释写在图外正文，不自动填满四角文本框。象限名称由轴方向决定（成本/风险等越低越好的轴须反转解释）。

四象限生成前检查：
1. 明确 x/y 字段、单位、方向和阈值来源，按原始数据尺度填 `quadrant.target.x/y`，不换算绘图区百分比。
2. 区域样式写 `highHigh/highLow/lowHigh/lowLow` 业务槽位，不生成 `key/positions` 或混入旧 `partitionArea`。
3. 标题或次级说明解释阈值与区域含义，不发明区域 `label/name` 字段；仅在语义规范支持的 standard scatter/bubble 单绘图区使用。

## 3. 其余图表策略

- **Area**：只在量级/累计重要时使用；透明度低，避免多层遮挡。
- **DualAxis**：不同量纲必须解释；若结论依赖视觉相关性，优先拆图或标准化。
- **Waterfall**：普通单指标瀑布默认区分总计、增加、扣减三种方向色，按 [瀑布语义配色](waterfall-colors.md) 配置；递减模板按扣减方向而非原始正负判断；每柱只需一个值时显式设 `totalLabel.visible:false` 防与普通 `label` 重复。
- **Funnel**：标阶段值与转化率，突出最大流失，阶段保持严格先后。
- **Sankey**：结论明确时可弱化非重点路径；节点过多时建议筛选，获授权后执行。
- **Mekko**：明确宽度/高度定义，保留原生轴类型与类别标签机制，见 [Mekko 宽度与轴契约](data-and-formatting.md#mekko-宽度与轴契约)。
- **Heatmap**：连续量用 sequential，有中点偏差用 diverging；缺失值单独编码。
- **Hierarchy（Treemap/Sunburst/CirclePacking）**：层深或节点过多时可建议收缩展示或筛选，保留完整数据；业务重点路径/节点可高亮。
- **Gauge / WordCloud**：报告中谨慎使用；无法满足精确比较时可建议数字卡或条形图，不擅自替换用户指定图型。

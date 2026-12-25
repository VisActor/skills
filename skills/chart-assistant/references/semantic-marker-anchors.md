# 语义标注定位 DSL

## 状态与使用条件

本页针对 `type:"chart"`。风神 PivotChart 表格走[透视图标注](pivot-markers.md)；内置 [smallMultiples](template-catalog-specialized.md#smallmultiples) 在每条 `target` 中加 `panel`（值为 `mappingSpec.y` 原始指标字段，见[双面板示例](../examples/small-multiples-markers.json)），其他图不写 `panel`。

新建业务标注默认写 `target`，由图表助手内部解析坐标与元数据；已有配置或用户明确要求自由几何时保留旧定位，样式见 [markers.md](markers.md)。`marker-target/v1` 仅为协议名，不是 JSON 字段；不要生成旧草案的 `anchors`、`dimensions/groups` 或 `partitions[]/where`。

- 能力范围由实际模板、映射与来源决定：独立分区线与 `quadrant` 限 standard `scatter`/`bubble` 单绘图区；`growth-line` 要求 standard 来源；Aeolus 或未知来源不可照搬 standard 示例。
- 点标注需唯一可视对象：覆盖 standard 普通柱/折线、部分堆叠柱/面积、普通散点与长/宽表热力图（热力图需完整业务键及唯一 `metric`，不支持 `bindAxis`），不据此承诺全部点模板或气泡点。
- 生成、渲染、保存与同步按实际结果分别报告，不能以 JSON 合法替代运行验收。

## 新生成调用契约

API/Agent 默认使用 `markerFormat: "editor-marker-authoring/v1"`、`markerCapabilityVersion: "core-semantic-v1"`，产出 `markerCandidates: [{ collection, candidateId, record }]`，`record` 直接写本页 `target` 与样式；不要返回 `semanticTarget` 中间草案或先写原生几何再反提。直接交付 `commonOption` 时放在 `options.config.marker`，不塞入 API 协议字段。

```json
{
  "markerFormat": "editor-marker-authoring/v1",
  "markerCapabilityVersion": "core-semantic-v1",
  "config": { "annotations": { "sourceMode": "userOnly", "authorItems": [{
    "collection": "markPoint",
    "record": { "name": "mark-point", "target": { "match": { "年份": 2024 }, "metric": "A" },
      "itemContent": { "text": { "visible": true, "formatConfig": { "content": "value", "prefix": "当前值：" } } } }
  }] } }
}
```

`point`/`reference`/`area` 由 Core 按实际映射证明；无法定位时保留诊断，不用旧坐标或第一系列兜底。`total`/`growth`/`hierarchy` 严格遵守下文的堆叠、指标、边界与年度约束。

## 1. 按用户目的选结构

| 用户想表达 | marker 内的位置 | target 写法 |
| --- | --- | --- |
| 比较两个对象 | `markLine[]`，三类差异 marker | `from`、`to`，每端用 `match` 指定对象 |
| 某字段等于一个值 | `markLine[]`，`reference-line` | `field`、`value` |
| 目标带 / 时间窗口 / 矩形区域 | `markArea[]`，`mark-area` | `ranges`，每项为 `field`、`from`、`to` |
| 给一个数据点加说明 | `markPoint[]`，`mark-point` | 一个 `match` 对象 |
| 一条阈值分区线 | `markLine[]`，`partition-line` | `field`、`value` |
| 两阈值四象限 | 单个 `quadrant` 对象 | `x`、`y` 两个字段阈值 |

业务定位不输出运行时 series ID、内部 `_editor_*` 字段、百分比坐标或 polygon key；样式见 [markers.md](markers.md)。

## 2. 业务对象：match + metric

```ts
type KeyValue = string | number | boolean; // 有限数；不含 null、空字符串、对象或数组
type AxisBinding = 'left' | 'right' | 'top' | 'bottom' | 'x' | 'y';
type DataTarget = {
  match: Record<string, KeyValue>; // 至少一项；完整业务维度路径及必要的分组值
  metric?: string; // 业务指标字段；唯一指标或唯一堆叠总量可省略
  bindAxis?: AxisBinding; // 仅字段/指标同时绑定多个轴时用于消歧
  boundary?: 'start' | 'end'; // 仅 hierarchy 使用；默认 end
};
```

- **完整业务键**：多级维度写完整路径；有分组必须写目标组值，不因筛选恰好剩一组而省略。
- **堆叠总计例外**：`total`/`growth` 定位图表已有的唯一堆叠总量时，不填被求和的堆叠层字段（若有外层组仍须写外层组值），并可省略 `metric`（如宽表 A/B 同轴同单位堆叠时省略 `metric` 表整栈总量）。层级标注必须写所选层；不能用省略组值强行合计分组柱；多轴或不可比总量报歧义。
- **精确值与边界**：用原业务字段名和原始值类型（数值 `1` ≠ 字符串 `"1"`），不用别名、显示文本或序号。不支持表达式、正则、Top N 或动态 max/min，“当前最高柱”须先确定真实业务键。

## 3. 差异：from / to

保留 `growth-line`、`total-diff-line`、`hierarchy-diff-line`。`from`/`to` 是有序业务起终点，不随排序交换。

- `match/metric` 仅属 marker 通道；单元素样式 `markStyle`/`styleMap` 用 `selector/measure`（见 [element-editing.md](element-editing.md#0-语义-target只补现有-dsl-的定位)），两套不互换。
- 任一端缺失或不唯一时按 [解析状态](#8-解析状态与同步) 的 `error` 澄清，不换绑近似对象。

```json
{
  "id": "sales-a-q1-q4-diff",
  "name": "total-diff-line",
  "target": {
    "from": { "match": { "季度": "Q1", "产品": "A" }, "metric": "销售额" },
    "to": { "match": { "季度": "Q4", "产品": "A" }, "metric": "销售额" }
  },
  "label": { "visible": true, "formatConfig": { "content": ["percentage"] } },
  "line": { "style": { "stroke": "#666666" } }
}
```

无分组、单维度且唯一指标可省略 `metric`。`total`/`growth` 比较可比总量（分组柱的一组是独立总量，堆叠单层不能冒充总计）；`hierarchy` 的 `boundary`（默认 `end`）只决定连接边界，同段 `start→end` 合法，同对象同边界无效。

**百分比百分点差**：同一百分比指标的百分点差用 `label.formatConfig.content:["percentPointDiff"]`（如 20%→30% 为 +10 pp），要求 standard 来源在 `value.columnFormats` 对应列声明 `{"dataType":"number","dataFormat":{"dataType":"percent"}}` 且原值为 `0.2`/`0.3`；不能凭 0–1 数值或“率”字推断。旧 `pp` 仅存量兼容，不用于新生成；堆叠层占比差用下表 `layerShareDiff`。

| `label.formatConfig.content` 取值 | 含义 | 例子：B 原值 20→60，占比 20%→30% |
| --- | --- | --- |
| `layerValueDiff` | 本层新值减旧值 | +40 |
| `layerGrowthRate` | 本层数值差 ÷ 本层旧值 | +200% |
| `layerShareDiff` | 本层新占比减旧占比（pp） | +10 pp |
| `layerShareGrowthRate` | 本层占比差 ÷ 本层旧占比 | +50% |

- 4 种 `layer*` 仅用于 `hierarchy`，不能用于 `total`/`growth`；比较累计 `start/end` 边界差时用 `value` 并保留 `boundary`（旧卡 `value/percentage/pp/percentdiff` 保持原公式）。
- 占比内容要求两端同值轴、同 region 且为实际百分比堆叠；同层同类别 `start→end` 的本层差为 0，累计边界 `value` 才比较边界差；层序须来自模板/运行时证据，不可凭 `mappingSpec.y` 顺序推定。
- 百分比整栈定位与业务总量分开：零栈边界 0、全正 1、全负 -1；混合正负无唯一边界时不绘制整栈差异，不用净值或 100% 冒充。零分母等不可计算情况如实说明。

### 按参考图判别差异类型

先看差异段形态与口径，再写 `from`/`to`：端点侧面竖段通常是 `hierarchy-diff-line`，顶部横括号通常是 `total-diff-line`；斜向直线仅在比较总量端点、已声明年度且标签为年化含义时才用 `growth-line`。

支持 `total` 与 `hierarchy` 的图类：纵向柱（`bar`/`barGroup`/堆叠柱/`barPercent`）、横向条（`horizontalBar` 系列）、`butterfly`、`line`、`area`/`areaPercent`、`dualAxis`、`waterfall`/`waterfallDecrease`、`mekko`/`mekkoPercent`；`growth-line` 除 Mekko 外相同。`scatter`/`histogram`/饼类不支持差异标注。`butterfly` 仅限**单侧内部**比较（绑定同侧 `relativeSeriesId`），不支持跨中轴。

| 图方向 / 图类 | `total-diff-line` 默认形态 | `hierarchy-diff-line` 默认形态 |
| --- | --- | --- |
| 纵向柱、`line`、`area`/`areaPercent`、`dualAxis`、`waterfall`/`waterfallDecrease`、`mekko`/`mekkoPercent` | `connectDirection=top`：柱顶/点上方横括号，实线（cornerRadius 6），仅 `endSymbol` 单箭头 | `connectDirection=right`：层边界向右伸出，三段折线（两侧虚线 `[3,3]`、中间实线），双端符号 |
| 横向条（`horizontalBar` 系列） | `connectDirection=right`：条末端向右伸出 | `connectDirection=top`：条上方横向连接 |
| 折线/面积 | 连接两条线在两 x 位置的高度 | 连接同一层在两 x 位置的边界/厚度变化 |
| 瀑布 | 连接累计总量端点（如首柱与总计柱） | 比较各阶段正/负贡献段，不用累计高度冒充段高 |

- 模型不复刻默认 `connectDirection`/`expandDistance`；显式 `connectDirection` 只是样式覆盖，不改变类型身份。
- `barGroup` 同类别两系列比较：顶部括号用 `total-diff-line`，侧面竖段用 `hierarchy-diff-line`；无参考图且未指定形态时，层级比较默认 `hierarchy`、总量比较默认 `total`。
- `growth-line` 为斜向直实线（无阶梯、仅 `endSymbol` 箭头），默认标签 `CAGR`（须满足 §3.1 年度声明）；两端相对增长（如 `(587-267)/267=+120%`）侧面竖段用 `hierarchy-diff-line` + `layerGrowthRate`，顶部括号用 `total-diff-line` + `percentage`，不可写成 CAGR。
- **类型与分母独立判断**：占比内容仅在 `barPercent`/`areaPercent`/`mekkoPercent` 可用；普通图若需“差额÷类别总量”，仅用户明确接受百分比图时才切模板，否则说明动态计算缺口，不用增长率冒充（见 [局部修正时保留完整表达](workflow.md#局部修正时保留完整表达)）。

### 3.0 本层内容、模板与边界的生成检查

生成 `hierarchy-diff-line` 依次完成三步：

1. **配对口径与模板**（`stackType:"stack"` 不等于百分比模板）：

   | 比较意图 | `content` | 适用 standard 模板 |
   | --- | --- | --- |
   | 本层原值差 / 原值增长率 | `layerValueDiff` / `layerGrowthRate` | `bar`/`barGroup`/`horizontalBar` 系列/`line`/`area`/`dualAxis`/`waterfall`/`waterfallDecrease`/`mekko` 及对应百分比模板 |
   | 本层归一占比差 / 占比增长率 | `layerShareDiff` / `layerShareGrowthRate` | `barPercent`、`areaPercent`、`mekkoPercent` |
   | 累计 `start`/`end` 边界差 | `value`（保留两端 `boundary`） | 支持 `hierarchy` 且边界可比的模板 |

   用户要占比且未锁定模板时选对应百分比模板并保留原始数；若用户坚持普通堆叠，说明不支持并询问，不私自改口径或换图。

2. **选有意义的连接边界**：百分比图顶层 `end` 常同为 100%、底层 `start` 常同为 0，两端重合会使差异段退化。仅比较本层且未指定边界时，顶层通常选 `start`、底层通常选 `end`；比较累计边界时必须保留用户指定 `boundary`。层序须依据模板契约或运行时证据，不凭 `mappingSpec.y` 顺序猜：

   | 已核对示例与层位置 | 两端边界 | 连接位置 | 错选另一边界后果 |
   | --- | --- | --- | --- |
   | [Development：百分比柱/面积最底层](../examples/semantic-bottom-layer-share.json)，2008→2012 | `end/end` | 2.64%→33.99% | `start/start` 均为 0%，退化 |
   | [Labor：Mekko 百分比最顶层](../examples/semantic-mekko-layer-share.json)，BU 1→BU 2 | `start/start` | 56.76%→57.81% | `end/end` 均为 100%，退化 |

3. **保留动态内容**：保留动态 `content` 与业务端点/边界，不写死 `label.text`；复用[执行出口校验结果](workflow.md#commonoption-交付前校验)，不以 `ready` 替代视觉核对。

### 3.1 年度字段声明

在 standard `value.columnFormats` 对应列索引声明 `{"dataType":"date","timeUnit":"year"}`：

```json
{
  "columns": ["年份", "销售额"],
  "columnFormats": [{ "dataType": "date", "timeUnit": "year" }, { "dataType": "number" }],
  "rows": [],
  "data": [{ "年份": 2020, "销售额": 100 }, { "年份": 2024, "销售额": 146.41 }]
}
```

- 年份值为 1–9999 整数或 4 位年份字符串，保持原类型且 `match` 同类型；不凭 `YYYY` 格式或列名推断。
- 周期为 `abs(toYear - fromYear)`（2020→2024 为 4 年，CAGR=10%），缺行/排序/筛选不改变周期；相同年份、坏值或非时间类别（如 BU 1/BU 2）不回退 1 期，也不擅自换成 `layerGrowthRate`/`percentage`（遵守 [缺口处理](workflow.md#3-模板验证)）。
- 三类差异共享此 CAGR 规则，动态配置 `label.formatConfig.content:["CAGR"]`，不写死计算文字。

## 4. 直线：field / value，必要时 bindAxis

`reference-line` 在内部按实际轴转为 `h-line`/`v-line`：

```ts
type FieldValueTarget = { field: string; value: number | string; bindAxis?: AxisBinding; };
```

```json
{
  "id": "sales-target",
  "name": "reference-line",
  "target": { "field": "销售额", "value": 2000 },
  "label": { "visible": true, "text": "销售目标" },
  "line": { "style": { "stroke": "#666666", "lineDash": [4, 4] } }
}
```

- `bindAxis` 仅在同字段绑定多轴时放在 `target` 内消歧（不放 marker 根部）；`left/right/top/bottom` 是物理朝向，`x/y` 仅限方向且不等于“左/下轴”。与字段交集不唯一或冲突时报错。
- 数值按源单位写有限 `number`（如 20% 写 `0.2`，不用 `"20%"` 或 `"2,000"`）；分类/日期用原始契约值。不自动补均值/中位数；合法但超域的线为已解析但不可见，保留 `target`，不扩轴域。

### 4.1 双轴图的绑定规则

| 情况 | 处理规则 |
| --- | --- |
| 字段仅绑定一个轴（含共享日期轴多系列） | 写 `field`/`metric` 即可，不必机械加 `bindAxis` |
| 同字段绑定多轴 | 写 `target.bindAxis`（纵向 `left`/`right`，横向 `bottom`/`top`）；`y` 不能消歧左右双轴 |
| 比较同轴两期指标（如右轴利润率 Q1→Q4） | `from`/`to` 同指标同轴同 region 且单位可比；跨左右轴不同单位不生成差异线 |
| 两项 `ranges`（如利润率带 + 日期窗） | 各 `range` 独立选轴组成二维矩形；同空间方向两项（左轴+右轴）不能组成矩形 |

`bindAxis` 是物理方向约束，转置后若不再成立不静默改写；轴反转不改变 `left`/`right`。

## 5. 区域：一项或两项 ranges

```ts
type FieldRange = { field: string; from: number | string; to: number | string; bindAxis?: AxisBinding; };
type AreaTarget = { ranges: [FieldRange] | [FieldRange, FieldRange] };
```

```json
{
  "id": "margin-target-band",
  "name": "mark-area",
  "target": { "ranges": [{ "field": "利润率", "from": 0.2, "to": 0.3 }] },
  "area": { "style": { "fill": "#2563EB", "fillOpacity": 0.08 } },
  "label": { "visible": true, "text": "目标区间" }
}
```

- 一项为沿轴带状区域，两项须分别绑定同 region 两个不同轴形成矩形。
- 数值/时间 `from < to`（反转轴不改顺序）；分类区间按 domain 顺序，`from === to` 覆盖完整 band；log 轴非正值非法。部分超域绘制交集并提示裁剪，全超域不可见但保留 `target`；不存在的分类值报匹配失败。不支持开放端、多边形、跨 region 或同轴两范围。

## 6. 点：一个业务对象

`mark-point` 使用 `target: DataTarget`，保留原有 `itemContent`/`itemLine`/`targetSymbol`。

- **动态单值**：用 `itemContent.text.formatConfig: { "content": "value", "prefix": "当前值：" }`，省略 `itemContent.text.text` 与 `label.text`。省略 `target.aggregate` 时取真实 `metric` 原始值；说明生成时极值点时前缀须注明“生成时最大值点，当前值为”。
- **同行多值模板**：`itemContent.text.formatConfig.valueTemplate`（保留 `content:"value"`、省略显式 `text`），如 `[{"text":"2000: "},{"field":"Median in 2000"},{"text":" → 2023: "},{"field":"Median in 2023"}]`；`field` 限该 standard 唯一原始行的有限数值列，每段可带 `style`（`text.type:"rich"` 保留段样式）。
- **柱/面积总值点**：显式设 `target.aggregate: "sum"` 定位已核验整栈总值端点（横向条形排名同理），省略 `metric` 须唯一确定整栈；百分比总值点定位归一边界、读业务总量，混合正负保留诊断。不扩展到折线/散点/热力图。
- **哑铃端点**：standard 哑铃支持同 `match` + 独立业务 `metric`（仅限点标注，不扩差值标注）。

```json
{
  "id": "march-total",
  "name": "mark-point",
  "target": { "match": { "月份": "3月" }, "metric": "销售额", "aggregate": "sum" },
  "itemContent": { "type": "text", "text": { "formatConfig": { "content": "value", "prefix": "当前总值：" } } }
}
```

```json
{
  "id": "march-event",
  "name": "mark-point",
  "target": { "match": { "月份": "3月" }, "metric": "销售额" },
  "itemContent": { "type": "text", "offsetX": 35, "offsetY": -24, "text": { "type": "rich", "text": [{ "text": "促销结束" }] } },
  "itemLine": {
    "type": "type-cubic", "visible": true, "bezier": { "textGap": 6 },
    "startSymbol": { "visible": true, "originSymbolType": "solidArrow", "size": 7 },
    "endSymbol": { "visible": false }
  }
}
```

线/散点定位数据点，柱成员点定位柱段中心，`aggregate:"sum"` 定位总值端点；偏移与引线配置见 [点标注配置](point-marker-layout.md)。

## 7. 分区：单条阈值线或两阈值四象限

独立 `partition-line` 用 `FieldValueTarget` 放 `markLine[]`；四象限用单个 `marker.quadrant` 对象（非数组）：

```ts
type PartitionAreaStyle = {
  stroke?: string | false; lineWidth?: number; lineDash?: number | number[]; strokeOpacity?: number;
  fill?: string | false | null; fillOpacity?: number;
  texture?: string | null; textureColor?: string | null; textureSize?: number | null; texturePadding?: number | null;
};
type QuadrantLineStyle = Pick<PartitionLine, 'line' | 'startSymbol' | 'endSymbol' | 'zIndex' | 'interactive'>;
type Quadrant = {
  id: string;
  target: { x: FieldValueTarget; y: FieldValueTarget };
  lines?: { x?: QuadrantLineStyle; y?: QuadrantLineStyle };
  regions?: Partial<Record<'highHigh' | 'highLow' | 'lowHigh' | 'lowLow', { style?: PartitionAreaStyle }>>;
};
```

```json
{
  "id": "growth-margin-quadrants",
  "target": { "x": { "field": "增长率", "value": 0.1 }, "y": { "field": "利润率", "value": 0.2 } },
  "regions": { "highHigh": { "style": { "stroke": "#2563EB", "lineWidth": 1 } } }
}
```

- `highHigh` 首个 `high` 恒指 `target.x.field`、第二个恒指 `target.y.field`（`low` 为 `<`、`high` 为 `>=`），转置/反转不改变业务归属；气泡 `size` 不参与分区。
- 两阈值须唯一绑定同 region 两条不同连续数值轴且严格位于轴域内部，否则整组不可见。同图仅配一个 `quadrant`（限受支持的 `scatter`/`bubble` 单绘图区），不与同 region 的独立/旧分区线混用；普通参考线可共存。
- `PartitionAreaStyle` 中 `fill:null` 关闭填充、`stroke:false` 关闭描边、纹理四字段可为 `null`；不写 `fill:true` 或布尔 `fillOpacity`。

### 7.1 四象限名称的四角布局

长策略说明放图表正文；仅明确要求图内名称时，默认放**绘图区内部四个外角**（横排浅底框、不连气泡）。示例（x 向右增大、y 向上增大）：左上 `lowHigh`、右上 `highHigh`、左下 `lowLow`、右下 `highLow`。

名称由另外 4 条 `marker.markPoint[]` 自由文本构成（非数据点 `target`，非 `quadrant.regions.*.label`），完整样例见 [气泡四象限名称示例](../examples/bubble-quadrant-corner-labels.json)。关键覆盖：`position.x/y` 取 `"0%"`/`"100%"`、`regionRelative:true`、`itemContent.offsetX/offsetY` 向内偏移（如 12px）、`refX/refY:0`（勿写进 `text.style`）、`autoRotate:false`、`text.style.textAlign`（`left`/`right`）与 `textBaseline`（`top`/`bottom`）、`text.dx/dy:0`、`text.padding`、`text.labelBackground`，并显式隐藏 `itemLine`、首尾符号与 `targetSymbol`。固定角落文字不随 `quadrant` 自动反转或联动删除。

## 8. 解析状态与同步

以下为内部诊断状态（勿写入 DSL）：

| 状态 | 含义 | 行为 |
| --- | --- | --- |
| `pending` | 数据、变换或布局未就绪 | 暂不绘制；加载失败报错 |
| `ready + visible` | 目标确定且可见 | 绘制；裁剪附提示并保留原定义 |
| `ready + hidden` | 目标有效但被筛选（`filtered`）或超域（`out-of-domain`） | 不绘制，保留定义，恢复后重绘 |
| `error` | 目标缺失、歧义、非法值或不支持 | 保留定义并给可操作说明，不猜坐标 |

散点 X/Y 为不同指标，不支持差异标注（可用类型见 [散点标注能力](markers.md#散点标注能力)），不可用 X/Y 差值或连线替代总量差。完整解析与同步边界见 [语义标注生命周期与编辑态规则](semantic-marker-lifecycle.md)（`references/semantic-marker-lifecycle.md`）。

## 9. 保存与编辑共同规则

- **位置**：新建图放 `elements[].options.config.marker`；保存/编辑态放 `elements[].attribute.marker`。`quadrant` 为新子字段，非顶层 `partitionArea`。
- **互斥**：同一标注的 `target` 与旧几何（`coordinates`、`position`/`coordinate`、`x/x1/y/y1`）互斥；样式内 `label.position` 与文本偏移保留。
- **动态文案**：静态 `label.text` 不自动改数字；动态值用 `formatConfig` 并省略 `label.text`。
- 编辑态列表、拖动转自由定位、四象限子项撤销与 `source-sync` 细节见 [语义标注生命周期与编辑态规则](semantic-marker-lifecycle.md)（`references/semantic-marker-lifecycle.md`）。

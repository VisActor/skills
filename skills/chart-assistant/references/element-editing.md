# 单个可视元素编辑契约

单元素编辑分四层身份，先判别层级再写入：

1. 组件：`modelSpec[].id/specKey/specIndex`，见 `model-spec.md`。
2. 数据分组：`dataGroupSpec[groupKey]`，由运行时 `seriesField` 分组值生成。
3. 组件内部图元：`styleMap[key]`，由运行时渲染结构或数据身份生成。
4. series 数据 mark：`attribute.markStyle[]`，按 series + mark + datum 字段匹配。

无已有身份时按第 0 节写业务 `target` 交由实例解析，不猜内部 key，也不把单项请求扩大成整组。

## 0. 语义 target：只补现有 DSL 的定位

| 原位置 | 生成方式 | 编译后保存结构 |
| --- | --- | --- |
| `modelSpec[]` | `{specKey,target,spec}`，不同时写 `id/specIndex` | 原生组件 identity + 原 `spec` |
| `markStyle[]` | `{markName,target,style}`，可保留覆盖 `id` | 原生系列、图元及 `itemKeys/itemKeyMap` |
| 受支持 `styleMap` | `[{target,value}]`；`value` 为原 map 配置 | `{[实际key]:value}` |
| `dataGroupSpec` | `[{target,value}]`；`value` 为原分组配置 | `{[groupKey]:value}` |

- `target` 不含 `chartId/kind/role/scope`；数据目标用 `selector:{原始字段:原始值}` 与可选 `measure:"原始指标列名"`（禁止混用 Marker 的 `match/metric`）。
- 原生 series `id/specIndex` 与业务指标无编号对应；无绑定时父 series 必须用 `target.measure`（不能用空 `target:{}`），子 `styleMap` 继承父系列。单标签样式不附加整个系列 `label.visible:true`。

```json
{
  "markStyle":[{"markName":"bar","target":{"selector":{"季度":"Q4"},"measure":"销售额"},"style":{"fill":"#3370FF"}}],
  "modelSpec":[{"specKey":"series","target":{"measure":"销售额"},"spec":{"label":{"styleMap":[{"target":{"selector":{"季度":"Q4"}},"value":{"style":{"fill":"#E53935","fontWeight":"bold"}}}]}}}]
}
```

分组示例：`{"dataGroupSpec":[{"target":{"measure":"销售额"},"value":{"bar":{"style":{"fill":"#3370FF"}},"label":{"style":{"fontWeight":"bold"}}}}]}`（修改整组，勿带单季度条件）。

| 路径 | target 结构 |
| --- | --- |
| `modelSpec` series | `selector?`、`measure?`（至少一项） |
| `modelSpec` axes / legends | `field` 或 `measure`（axes 可加 `orient` 消歧） |
| 普通标签 / 总计标签 `styleMap` | `selector`、可选 `measure` |
| 层级节点 / 多层轴标签 | `path:[{field,value},...]`（按当前层级字段顺序） |
| 轴标签 / 网格 `styleMap` | `{value:原始tick值}`（须已渲染） |
| 图例 item `styleMap` | `{value:原始图例值}` 或 `{measure:指标名}`（二选一） |
| `seriesLabel.label.styleMap` | `selector?`、`measure?`、可选 `position:"start"` 或 `"end"` |
| `mekkoLabel.styleMap` | 分类 `selector`、可选 `measure` |
| `barLink.spec.styleMap` | `{from:业务selector,to:业务selector,measure?,part:"line" / "area" / "label"}` |
| axes `breaks[]` 已有条目 | `{target:{range:[起值,终值]},...原条目增量}` |

- 数据字段适配限已核验 standard 来源（其余报 `UNSUPPORTED_SOURCE`）。饼图扇区、漏斗阶段及漏斗普通/转换标签走 `dataGroupSpec`（转换标签用 `transformLabel`；漏斗 `outerLabel` 仅支持整体）；线/面积无单图形模式，数据点用 `markStyle` 的 `point`。
- 同一 map 不混用对象与数组；`markStyle` 的 `target` 不与原生匹配字段混用；已有 `id` 不得重定向。已有实例调用 `resolveSemanticTargets(patch)`，仅 `success:true` 才更新；保存态只留原生身份。完整样例见 [semantic-element-targets.json](../examples/semantic-element-targets.json)。

### 0.1 组件归属与单对象路由

内联自 [model-spec.md](model-spec.md)（完整定义见该页）：

- `modelSpec` 必须写集合键 `specKey`：`series`、`axes`、`legends`、`title`、`tooltip`、`crosshair`、`region`（无 `"bar"`/`"label"`/`"axis"`）。全部标签家族归属 `series`；轴标签在 `axes.spec.label`；图例项在 `legends.spec.item`；`crosshair` 为独立组件（`crosshair-0`）。
- 单个图形/点样式写 `markStyle` `{markName,target,style}`，**`markName` 必填**（`"bar"`/`"point"`/`"text"` 等）。禁止用 `dataGroupSpec` 整组着色降格替代单对象；匹配不唯一时澄清，不放宽条件。

## 1. Axis label

路径：`modelSpec[axis].spec.label.styleMap[key]`（图元名 `axis-label`）。

```ts
type AxisLabelItem = {
  visible?:boolean;
  text?:string|string[]|{type:"rich";text:unknown[]}|unknown[];
  style?:TextStyle;
};
```

key 为渲染零基索引（单层 `"0"`，多层 `${layerIndex}-${labelIndex}`），排序/筛选/同步后可能失效；新建写 `[{target:{value:原始tick值},value:...}]`。按轴值稳定格式化应改整体 `formatConfig`。

## 2. Axis grid line

路径：`modelSpec[axis].spec.grid.styleMap[key]`。

```ts
type AxisGridItem = { visible?:boolean;style?:LineStyle } | false;
```

key 为 `axis-grid-line` 零基渲染索引字符串。阈值线应使用 `reference-line` marker，勿用单条 grid 样式冒充。

## 3. Axis title 与 break

- 轴标题写 `modelSpec[axis].spec.title`；轴截断写 `modelSpec[axis].spec.breaks[]`（`range` 为归一化范围，`gap` 为像素或百分比；MBB 柱图不得用 break 夸大差异）。

## 4. Legend item

路径：`modelSpec[legend].spec.item.styleMap[key]`。

```ts
type LegendItemOverride = {
  label?:{text?:string|string[];style?:TextStyle};
  shape?:{style?:{visible?:boolean;symbolType?:string;size?:number;fill?:string;fillOpacity?:number}};
} | false;
```

- key 为当前可见 `legendItem` 零基索引（非系列名）；要稳定改系列样式优先 `dataGroupSpec[group]`。`title` 走 `modelSpec[legend].spec.title`；`defaultSelected` 不用于 MBB 静态强调。
- `shape.style.symbolType` 支持自定义 SVG path（无 `lineDash` 字段），虚实折线图例见 [虚实图例符号](solid-dashed-line.md#图例符号也要区分虚实)。
- 整体布局与单项分开：`spec.padding` 为 `[top,right,bottom,left]`，`item.spaceRow`/`spaceCol` 为项间距；新建默认底部居中 `orient:"bottom", position:"middle", padding:[16,0,0,0]`（左对齐用 `position:"start"`）。

## 5. 普通数据 label

路径：`modelSpec[series].spec.label.styleMap[key]`；整组走 `dataGroupSpec[group].label`。

```ts
type LabelItem = {
  visible?:boolean;text?:string|string[]|{type:"rich";text:unknown[]}|unknown[];
  style?:TextStyle;formatConfig?:FormatConfig;offset?:number;space?:number;
  line?:{visible?:boolean;type?:string;style?:LineStyle};forceVisible?:boolean;
} | false;
```

运行时优先生成数据身份 key（笛卡尔 `seriesField + dimensionFields`、scatter 加 measure、sankey 加 depth/index/key/layer、hierarchy 用 drill/dimension、range bar 用两端点，失败回退 `${labelGroupIndex}-${textIndex}`）。LLM 不手拼 key：新增定位一律用 `[{target,value}]` 数组，对象形式仅复用当前同系列已保存 key（不匹配 key 在 prepare 阶段会被拒）。整体显隐策略优先 `displayType: all|min|max|minMax|firstLast`，单点避让保底用 `forceVisible`。

## 6. Series label

路径：`modelSpec[series].spec.seriesLabel.label.styleMap[key]`。身份规则见 [labels.md](labels.md#3-series-label)（受管模板用运行时稳定业务 key，`${position}-${index}` 仅兼容键，不手猜）。仅开启写 `{"seriesLabel":{"visible":true,"position":"end"}}`；单条连接线写 `line.visible/style`（非 `barLink`）。

## 7. Total label

路径：`modelSpec[series].spec.totalLabel.styleMap[key]`。先按数据区分普通分段值（`label`）与堆叠合计值（`totalLabel`），勿丢弃用户给出的数值。父 series 须给可验证 `target.measure` 或已有 `id/specIndex`，子 `styleMap` 用分类 `selector`：

```json
{"modelSpec":[{"specKey":"series","target":{"measure":"系列 1"},"spec":{"totalLabel":{"styleMap":[{"target":{"selector":{"类别":"类别 C"}},"value":{"style":{"fill":"#E53935"}}}]}}}]}
```

运行时 key 优先级：`totalLabel:${seriesIndex}:${dataKey}` > `${seriesIndex}-${componentIndex}-${labelIndex}-${textIndex}` > 旧索引键，不手写索引。无法区分普通/合计标签时先澄清。

## 8. Pie/Rose、Funnel、Mekko、Hierarchy label

- `pie`/`rose`：整体 `outsideLabel`/`insiderLabel`，外部引导线 `line`；单标签用运行时数据 key。
- `funnel`：`label`（普通）、`outerLabel`（外部整体）、`transformLabel`（仅 transform funnel）。
- `mekko`：`mekkoLabel.styleMap` 复用拾取 key；`mekkoLine` 为系列独立配置。
- `treemap`/`sunburst`/`circlePacking`：叶 `label`、父 `nonLeafLabel`，key 来自 drill/path（不可仅用显示文本）。

## 9. 数据分组：`dataGroupSpec`

```ts
type DataGroupSpec = {
  EDITOR_ALL_DATA_GROUP?: DataGroupItem;
  [groupKey:string]: DataGroupItem|undefined;
};
type DataGroupItem = {
  bar?:MarkConfig;barBackground?:MarkConfig;line?:MarkConfig;point?:MarkConfig;area?:MarkConfig;
  pie?:MarkConfig;rose?:MarkConfig;word?:MarkConfig;funnel?:MarkConfig;transform?:MarkConfig;
  node?:MarkConfig;link?:MarkConfig;cell?:MarkConfig;leaf?:MarkConfig;nonLeaf?:MarkConfig;
  sunburst?:MarkConfig;circlePacking?:MarkConfig;
  label?:ChartLabel;outsideLabel?:ChartLabel;insiderLabel?:ChartLabel;
  outerLabel?:ChartLabel;transformLabel?:ChartLabel;nonLeafLabel?:ChartLabel;
  mekkoLabel?:ChartLabel;mekkoLine?:Record<string,unknown>;
};
type MarkConfig = {visible?:boolean;style?:Record<string,unknown>};
```

### 9.1 `dataGroupSpec` 的身份不是 `id`

- group mark/label 无独立 `id`，身份为 `(groupKey, markName)` / `(groupKey, labelKind)`，深合并更新即可；`EDITOR_ALL_DATA_GROUP` 为全组 fallback。
- `groupKey` 来自运行时 `dataGroupMap`（宽表常为指标名，长表常为系列字段值，Sankey 取 `getSeriesKeys()`）；禁止把 `dataGroupSpec[groupKey].label.styleMap` 当单标签通道。
- 数据刷新仅在 `seriesId + keyIndex` 对齐时迁移，重排/换源后须复核。重置用命令态 `{[markName]:false}`（area 联动 line/point，line 联动 point）。
- 优先级：`markStyle`/`styleMap` > `dataGroupSpec[group]` > `EDITOR_ALL_DATA_GROUP` > `modelSpec.series` > theme。

## 10. 单个 series mark：`markStyle`

```ts
interface IMarkStyle {
  /** record 内唯一覆盖 ID，不负责语义匹配。 */
  id:string;
  seriesType:string;
  /** 运行时 series.getSpecIndex()。 */
  seriesIndex:number;
  markName:"bar"|"barBackground"|"line"|"area"|"point"|"pie"|"rose"|"text"|
           "funnel"|"transform"|"node"|"link"|"cell"|"leaf"|"nonLeaf"|"sunburst"|
           "circlePacking"|string;
  itemKeys:string[];
  itemKeyMap:Record<string,unknown>;
  style:FillStyle|LineStyle|SymbolStyle|TextStyle|Record<string,unknown>;
}
```

- 命中由 `seriesType + seriesIndex + markName + itemKeys/itemKeyMap` 决定；数值型 `itemKeyMap` 须由运行时 picker/compiler 产生，不手写 scale index。
- **离线窄例外**（仅 standard 单维 + 单指标 + 单 series `barGroup` 且维度值为稳定字符串）：

```json
{"seriesType":"bar","seriesIndex":0,"markName":"bar","itemKeys":["_editor_dimension_field","_editor_type_field"],"itemKeyMap":{"_editor_dimension_field":"Q4","_editor_type_field":"销售额"},"style":{"fill":"#0A345E"}}
```

  其他任何形态（多维/多指标/双轴/风神/导入 spec）一律用语义 `target` 或物化后回读；`_editor_*` 不可推广为公共业务字段。语义色参考 [mbb.md](mbb.md#7-语义色)，删除用命令态 `{markStyle:{[id]:false}}`。

### 多维显式高亮的两阶段交付

如“只将产品 A、Q2、实际柱及标签标红”：完整目标为 `产品=A + 季度=Q2 + 指标=实际`，不得退化为整组着色或交付无高亮图并称完成。

1. 保留全量数据先初始化基础图（写卡仅为中间态）。
2. 从物化 datum/series/picker 取得唯一匹配的 `seriesIndex/itemKeys/itemKeyMap`（支持语义解析的宿主直接写 `markStyle[].target.selector/measure`，勿混用 `target.match`）。
3. 分别写 `markName:"bar"` 与 `markName:"text"`（独立 `id`、相同已验证身份）；同色标签冲突按 [标签可读性](labels.md#同色标签可读性) 处理。
4. 回读确认两覆盖与原始数据均保留；旧宿主缺解析与回读入口时如实说明尚未完成。

## 11. Marker 内部元素

Marker 用 `id` 定位，线、symbol、label、labelBackground、area、point leader/targetSymbol 为嵌套字段（见 `markers.md`）；区域多标签使用 `label` 数组索引，编辑已有状态应保留顺序，新增/删除由 marker editor 执行；差异 marker 两端用 `refRelativeSeriesId` + 实际 datum 身份。

## 12. BarLink 内部元素

`barLink.spec.styleMap` 使用 `line-${datumId}` / `area-${datumId}` / `label-${datumId}`（缺失 `datumId` 回退绘制索引），详见 [bar-link.md](bar-link.md)。

## 13. 生成原则

- 全局写 `modelSpec`，分组写 `dataGroupSpec`，单 datum 写 `styleMap`/`markStyle`。
- 新图按需写 rich 标题与值轴标题 `visible/text`，其余文字样式继承主题；局部编辑仅改授权字段。
- 索引型 key 为当前渲染快照身份，同步/排序/筛选后须重校；不复制示例 ID 到其他数据。

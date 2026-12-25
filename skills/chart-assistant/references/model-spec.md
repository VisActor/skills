# `modelSpec` 完整写入契约

`modelSpec` 是图表内部 VChart model 的持久化增量，每条必须含 `specKey` 与对象 `spec`。无已有身份时，受支持的 `series`/`axes`/`legends` 可用 [业务 target 输入](element-editing.md#0-语义-target只补现有-dsl-的定位)。坐标轴写 `{id:"axis-left",specKey:"axes",specIndex:0,spec:{...}}` 或 `{specKey:"axes",target:{field:"原始字段"},spec:{...}}`，勿把裸 VChart 轴对象 `{orient,type,...}` 直接放入 `modelSpec`。结构检查复用[执行出口规则](validation.md#commonoption-交付前校验)。

## 1. 组件身份：`id`、`specKey`、`specIndex`

```ts
interface ModelIdentity {
  /** VChart model 的 userId；不是 DOM ID、element ID 或业务字段名。 */
  id: string | number;
  /** 组件在 VChart spec 中的集合键。 */
  specKey: "axes" | "title" | "legends" | "region" | "series" |
           "tooltip" | "crosshair" | "player" | "dataZoom" | "scrollBar" | string;
  /** 该 specKey 对应规范化数组中的零基索引。 */
  specIndex: number;
}
interface IModelSpec extends ModelIdentity {
  /** 对目标组件做深合并的编辑增量。 */
  spec: Record<string, unknown>;
}
```

### specKey 速查与字段归属

`specKey` 只取运行时组件集合键，禁止用图型名或猜测键（`"bar"`、`"label"`、`"axis"`、`"xAxis"`），禁止省略 `specKey`。

| specKey | 该条目 `spec` 承载内容 | 常见内置模板身份 |
| --- | --- | --- |
| `series` | 系列本体与**全部标签家族**：`label`、`seriesLabel`、`totalLabel`、`transformLabel`、`outerLabel`、`outsideLabel`/`insiderLabel`、`mekkoLabel` | `series-${runtimeDataId}` 或业务 `target` |
| `axes` | 轴标题、刻度、网格、轴线、截断；**不含十字准线** | `axis-left`/`axis-bottom` 等 |
| `legends` | 图例整体与单个图例项（`spec.item`） | `legend-discrete`/`legend-color` |
| `title` | 图表标题 | `chart_title` |
| `tooltip` | 悬停提示 | 模板实际身份 |
| `crosshair` | 十字准线（独立组件，勿塞进 `axes` 或 `tooltip`） | `crosshair-0` |
| `region` | 绘图区 | `region-0` |

- **匹配规则**：有 `id` 时默认严格按 `id` 匹配（不自动按索引回退）；`id` 与 `specKey/specIndex` 必须指向同一组件。
- **确定性公共 ID**：`chart_title`、`legend-discrete`、`legend-color`、`region-0`、`axis-left`、`axis-right`、`axis-bottom`、`axis-top`、`axis-angle`、`axis-radius`、`crosshair-0`（勿猜 `title`/`x_axis`/`y_axis`/`legend`）。
- **直角坐标默认 axes**：纵向模板默认 `axis-left/specIndex:0`（数值）、`axis-bottom/specIndex:1`（分类）；横条模板身份相同但 band/linear 角色互换，且默认隐藏 `axis-bottom` 值轴（需显示时显式设 `spec.visible:true`）。
- **`transposed:true`（折线/面积）**：仅旋转 `orient`，**保留轴身份与 band/linear 角色**——默认数值轴仍是 `axis-left/specIndex:0`（显示在底部），分类轴仍是 `axis-bottom/specIndex:1`（显示在左侧）；设数值轴标题时定位真实 linear 轴。
- **显示轴/标题**：父轴 `spec.visible:true` 与 `title.visible:true` 分别设置，子项可见不覆盖父轴隐藏。
- **series ID 窄例外**：仅恰好两列（首列维度 + 第二列唯一指标）的 standard `barGroup` 或 `pie` 确定为 `id:"series-0", specKey:"series", specIndex:0`；多维/多指标/双轴/瀑布/风神/导入 spec 须用实际身份或业务 `target`。
- **写入策略**：编辑已有 `browserData` 保留原 identity 深合并 `spec`；零创建先产 `commonOption`；无法确定真实 `id` 时对受支持路径写 `{specKey,target,spec}`（不同时写 `id/specIndex`），不猜 ID。

## 2. 公共 JSON-safe 子类型

```ts
type TextStyle = {
  fill?: string; stroke?: string; lineWidth?: number;
  background?: string; boundsPadding?: number;
  fontFamily?: string; fontSize?: number; fontWeight?: string;
  fontStyle?: string; direction?: "horizontal"|"vertical";
  textAlign?: "auto"|"start"|"middle"|"center"|"end"|"left"|"right";
  textBaseline?: "auto"|"top"|"middle"|"bottom"|"alphabetic"|"ideographic";
  angle?: number; dx?: number; dy?: number; underline?: number;
};
type LineStyle = { visible?:boolean;stroke?:string;lineWidth?:number;strokeOpacity?:number;lineDash?:number[] };
type MarkTextureType = "circle"|"diamond"|"rect"|"vertical-line"|"horizontal-line"|"bias-lr"|"bias-rl"|"grid";
type FillStyle = LineStyle & {
  fill?:string;fillOpacity?:number;cornerRadius?:number;
  texture?:MarkTextureType|null;textureColor?:string|null;
  textureSize?:number|null;texturePadding?:number|null;
};
type SymbolStyle = FillStyle & {
  symbolType?:"circle"|"square"|"diamond"|"triangle"|"rect"|"star"|"cardioid";size?:number;
};
type FormatConfig<T extends string = string> = {
  prefix?:string;postfix?:string;
  unit?:"none"|"auto"|"CN_K"|"CN_W"|"CN_BW"|"CN_QW"|"CN_Y"|"K"|"M"|"B";
  unitSymbol?:string;significantDigits?:number;
  fixed?:number|"auto";content?:T|T[];contentWrap?:boolean;separator?:boolean;
  dataType?:"digit"|"percent"|"permil";dateFormat?:string;
  contentFormat?:Record<string,{prefix?:string;postfix?:string;unit?:string;unitSymbol?:string;significantDigits?:number;fixed?:number|"auto";
    dataType?:string;separator?:boolean}>;
};
```

- 文本 `underline` 用 `1`/`0`；不输出函数（`formatter`/`formatMethod` 由运行时生成）。
- **纹理规则**：写在填充图元 `style`（如 `series.spec.bar.style.texture`），关闭用 `texture:null`（编辑器关闭时可为四纹理字段写 `null`，`dataGroupSpec`/`markStyle` 可保留空尺寸/间距以继承下层默认值，但原始 `spec`/`modelSpec` 的活动纹理不得将 `textureSize`/`texturePadding` 设为 `null`，且勿泛化到 `fill`；分区面见 [markers.md](markers.md#6-scatter-趋势线与分区)）。显式设尺寸/间距时须满足 `textureSize > 2 * texturePadding`（可绘宽 `textureSize - 2 * texturePadding > 0`，`grid` 为交错方块非十字网线）。仅用户要求时启用；无指定外观可用 `textureSize:12, texturePadding:5`，纹理色在底色与白（深底）/`#2B2F36`（浅底）间混合约 28%。

## 3. AxisModelSpec

```ts
type AxisModelSpec = ModelIdentity & { specKey:"axes"; spec:{
  orient?:"left"|"top"|"right"|"bottom"|"radius"|"angle";
  type:"linear"|"ordinal"|"band"|"point"|"time"|"log"|"symlog";
  base?:number;linearToBand?:boolean;
  label?:{visible?:boolean;style?:TextStyle;_originStyle?:TextStyle;space?:number;
    containerAlign?:"left"|"right"|"center"|"top"|"bottom"|"middle";flush?:boolean;inside?:boolean;
    autoHide?:boolean;autoRotate?:boolean;autoRotateAngle?:number[];overlapStrategy?:"autoHide"|"autoRotate";
    sampling?:boolean;formatConfig?:FormatConfig;
    styleMap?:Record<string,{visible?:boolean;text?:unknown;style?:TextStyle}|false>};
  title?:{visible?:boolean;position?:"start"|"middle"|"end";space?:number;autoRotate?:boolean;
    angle?:number;text?:string|string[];style?:TextStyle};
  domainLine?:{visible?:boolean;onZero?:boolean;style?:LineStyle};
  tick?:{visible?:boolean;tickCount?:number;inside?:boolean;tickSize?:number;alignWithLabel?:boolean;style?:LineStyle};
  grid?:{visible?:boolean;style?:LineStyle;alignWithLabel?:boolean;smooth?:boolean;
    styleMap?:Record<string,{visible?:boolean;style?:LineStyle}|false>};
  min?:number;max?:number;sampling?:boolean;inverse?:boolean;
  breaks?:{gap?:number|string;scopeType?:"count"|"length";range:[number,number];
    breakSymbol?:{visible?:boolean;style?:LineStyle&{size?:number}}}[];
  showAllGroupLayers?:boolean;trimPadding?:boolean;zero?:boolean;
}};
```

`type` 必填；修改已有轴须深合并。`base` 仅用于 `log`；`min`/`max`/`breaks` 仅用于数值轴；新建柱/条图默认 `zero:true`。

### x 轴多层分组标签

新建或整体优化遇多层 x 轴分组时，默认在对应 x 轴（纵向直角坐标常为 `axis-bottom/specIndex:1`）显式写 `showAllGroupLayers:false`（不可仅省略）；不删维度或设 `label.visible:false`。用户明确要求全层级时设 `showAllGroupLayers:true`；局部编辑保留原值。

首次新建仅要求显示轴标题时，开父轴 `visible:true` 并只写 `title:{visible:true,text:"<真实字段名>"}`，省略 `position`/`angle`/`autoRotate` 让模板决定默认布局（勿照抄 `"数值"` 占位，按实际字段或 `axisTitleDefaults` 选择）。

## 4. Title、Legend、Region、Tooltip、Crosshair

```ts
type RichTitleItem = TextStyle & {text:string;lineHeight?:number|string};
type TitleModelSpec = ModelIdentity & {specKey:"title";spec:{visible?:boolean;
  textType?:"rich";text?:string|RichTitleItem[];subtext?:string;
  textStyle?:TextStyle&{align?:"left"|"right"|"center"};subtextStyle?:TextStyle;
  _initialize_?:boolean;_auto_offset_y?:boolean;offsetY?:number}};
type LegendModelSpec = ModelIdentity & {specKey:"legends";spec:{
  type?:"color"|"size"|"discrete";visible?:boolean;forceLayout?:"none"|"vertical"|"horizontal";
  orient?:"top"|"bottom"|"left"|"right";position?:"start"|"middle"|"end";padding?:number|number[];
  autoPage?:boolean;maxRow?:number;maxCol?:number;
  item?:{
    label?:{style?:TextStyle};background?:{visible?:boolean;style?:{fill?:string;fillOpacity?:number}};
    spaceRow?:number;spaceCol?:number;spaceColumn?:number;boundsPadding?:number;
    shape?:{visible?:boolean;space?:number;style?:{visible?:boolean;symbolType?:string;size?:number;
      fill?:string;fillOpacity?:number}};
    styleMap?:Record<string,{label?:{text?:string|string[];style?:TextStyle};
      shape?:{style?:{visible?:boolean;symbolType?:string;size?:number;fill?:string;fillOpacity?:number}}}|false>;
  };
  title?:{visible?:boolean;text?:string|string[];textStyle?:TextStyle;
    align?:"start"|"middle"|"end"|"left"|"right"|"center"};
  zIndex?:number;reversed?:boolean;inverse?:boolean;
  background?:{visible?:boolean;padding?:number;style?:{fill?:string;fillOpacity?:number;stroke?:string;
    strokeOpacity?:number;lineWidth?:number;cornerRadius?:number}};
  handlerText?:{visible?:boolean;style?:TextStyle};shapeFollowPoint?:boolean}};
type RegionModelSpec = ModelIdentity & {specKey:"region";spec:{stackInverse?:boolean;style?:FillStyle;clip?:boolean}};
type TooltipModelSpec = ModelIdentity & {specKey:"tooltip";spec:{visible?:boolean;mark?:Record<string,unknown>;
  dimension?:Record<string,unknown>;style?:Record<string,unknown>;enterable?:boolean;showDelay?:number;hideDelay?:number}};
type CrosshairModelSpec = ModelIdentity & {specKey:"crosshair";spec:{visible?:boolean;xField?:Record<string,unknown>;
  yField?:Record<string,unknown>;categoryField?:Record<string,unknown>;valueField?:Record<string,unknown>}};
```

- **Legend**：`padding` 为 `[top,right,bottom,left]`（组件留白），`item.spaceRow`/`spaceCol` 为项间距。无明确布局依据时默认底部居中：`orient:"bottom", position:"middle", padding:[16,0,0,0]`（左对齐用 `position:"start"`）。[smallMultiples](template-catalog-specialized.md#smallmultiples) 整图共享一个 `legend-discrete`。独立来源/脚注不压图例。
- **Crosshair / Tooltip**：Crosshair 只改模板生成的方向字段；Tooltip 函数格式化交由运行时。

### 普通标题最小配置

合并进 `commonOption.elements[].options.config`（禁止写成被白名单忽略的 `config.title` / `config.label`）：

```json
{"modelSpec":[{"id":"chart_title","specKey":"title","specIndex":0,"spec":{"visible":true,"text":"各年份地区指标构成"}}]}
```

建议始终显式写 `visible:true`；普通数值标签写在 `series` 条目的 `spec.label` 中。

### MBB 富文本标题

无其他样式依据的新建标题默认使用 rich 结构（不用 `subtext`）：主标题 `22px / fontWeight:"600" / lineHeight:28`，次级说明 `12px / lineHeight:18`，`textStyle.align:"left"`（非根级），继承 `fontFamily`。公共画布标题或用户隐藏时设 `visible:false`。

```json
{
  "id":"chart_title","specKey":"title","specIndex":0,
  "spec":{
    "visible":true,"textType":"rich",
    "text":[
      {"text":"Q4 销售额达 2,905，较 Q1 增长 196%","fontSize":22,"fontWeight":"600","fill":"#0F172A","lineHeight":28},
      {"text":"\n6 家店铺合计｜季度口径","fontSize":12,"fill":"#64748B","lineHeight":18}
    ],
    "textStyle":{"align":"left"}
  }
}
```

- **前景配色**：浅色背景默认主标题 `#0F172A`、次级 `#64748B`；已确认 `clarity-dark` 且背景 `#202226` 时用 `#F8FAFC` / `#CBD5E1`；背景未知时不猜主题。已有标题与用户配色优先，切主题不全局重置。
- **句内局部换色/换行**：按样式拆成相邻 item，各 item 保留本行字号/行高/字重/颜色，仅真实换行处用 `\n`；不发明 `href/url/onClick`。
- **`_initialize_`**：新标题写 `visible:true` + 非空 `text` 时运行时自动清为 `false`；将已有占位标题（`_initialize_:true`）转真实标题时删除旧 `true` 或显式设 `false`。

### 默认字体与轴标题配置

轴标题去留按[必要元素判断](data-driven-design.md#2-决定哪些元素需要绘制)；与刻度单位去重见 [data-and-formatting.md](data-and-formatting.md#轴标题与刻度的单位去重)。除新建 rich 标题采用 22/12 默认层级外，轴标题、刻度、图例项、普通标签无明确依据时一律继承主题（不写空 `style`、不强加 `fontSize`/`fontFamily`）；局部编辑保持已有位置与样式。

### 4.1 `player`、`dataZoom`、`scrollBar`

编辑已有图表时保留 JSON-safe `spec` 与 identity，仅按用户要求做最小深合并；零创建不主动添加；跨类型转换无等价能力时警告或拒绝。`indicator`/`brush`/`media` 不属于图表助手结构化 `modelSpec`。

## 5. SeriesModelSpec

```ts
type SeriesModelSpec = ModelIdentity & {specKey:"series";spec:{
  label?:ChartLabel&{overlap?:boolean;smartInvert?:boolean|{interactInvertType:"background"}};
  outsideLabel?:ChartLabel;insiderLabel?:ChartLabel;
  seriesLabel?:{visible?:boolean;position?:"start"|"end"|"both-ends";label?:{
    style?:TextStyle;formatConfig?:FormatConfig<"series"|"CAGR"|"percentage">;space?:boolean;
    styleMap?:Record<string,SeriesLabelItem>}};
  totalLabel?:ChartLabel&{visible?:boolean;
    formatConfig?:FormatConfig<"dimension"|"value"|"percentage"|"incrementalRate">;
    styleMap?:Record<string,LabelItem|false>};
  transformLabel?:ChartLabel;mekkoLabel?:ChartLabel;mekkoLine?:Record<string,unknown>;
  zIndex?:number;type?:"area"|"bar"|"line";_editor_axis_orient?:"left"|"right";
}&SeriesStyle};
```

单数值标签新增样式用语义数组（勿把类别名当对象 key；对象形式只复用同系列已保存 key）：

```json
{"modelSpec":[{"specKey":"series","target":{"measure":"系列 3"},"spec":{"label":{"styleMap":[{"target":{"selector":{"类别":"类别 B"}},"value":{"style":{"fill":"red"}}}]}}}]}
```

完整 label 定义与 `seriesLabel` 身份见 [labels.md](labels.md)（[Series label 规则](labels.md#3-series-label)）。

## 6. SeriesStyle 全量字段索引

| 家族 | 可写字段 |
| --- | --- |
| bar | `barWidth`, `barMinHeight`, `barBackground{visible,style}`, `bar{style}`, `barGapInGroup` |
| line | `invalidType`, `line{visible,style.curveType}`, `point{visible,style}` |
| area/radar | line 全部字段 + `area{visible,style.curveType}` |
| waterfall | `bar{style}`, `stackType:'stack'|'group'`, `firstToTotal`, `addLastTotal`, `calculationMode`, `groupBySign` |
| pie | `pie.style{centerOffset,padAngle}`, `innerRadius`, `outerRadius`, `minAngle`, `startAngle`, `endAngle` |
| rose | `rose.style`, `innerRadius`, `outerRadius`, `startAngle`, `endAngle` |
| wordCloud | `word{style,padding}`（style 含 `underline`）, `maskShape`, `wordMask`, `fontSizeRange`, `rotateAngles`, `wordCloudShapeConfig{fillingTimes,fillingRotateAngles}` |
| scatter | `point.style`, `_editor_spec_size`, `size`, `sizeMapping:'area'|'diameter'|'radius'` |
| funnel | `funnel.style`, `transform.style`, `isTransform`, `funnelOrient`, `funnelAlign`, `shape`, `isCone`, `maxSize`, `minSize`, `outerLabel` |
| sankey | `node.style`, `link.style`, `mode`, `direction`, `nodeAlign`, `nodeWidth`, `nodeLayerAdjust` |
| heatmap | `cell.style`, `valueFieldDomain{min,max}` |
| treemap | `splitType`, `gapWidth`, `nodePadding`, `maxDepth`, `minVisibleArea`, `minChildrenVisibleArea`, `drill`, `roam`, `nonLeaf`, `leaf`, `label`, `nonLeafLabel` |
| sunburst | `innerRadius`, `outerRadius`, `startAngle`, `endAngle`, `gap`, `drill`, `sunburst`, `nonLeaf`, `leaf`, `label`, `labelAutoVisible.enable` |
| circlePacking | `layoutPadding`, `drill`, `circlePacking`, `nonLeaf`, `leaf`, `label` |
| mekko | bar 全部字段 + `mekkoLabel`, `mekkoLine{id,visible,style}` |

## 7. 合并与校验

- identity 不变、`spec` 深合并；同一组件最多一项，禁止局部新数组覆盖整个 `modelSpec`；`id` 不匹配应报错。
- 保留已有 `_editor_*`/`_origin*`；从零仅生成明确列出的 `_editor_axis_orient`、`_editor_spec_size`；禁止函数、`undefined`、循环引用与凭证。

## 新开发宿主：统计与持续评价的保存协议

二者为 `options.config` 顶层字段（勿放进 `modelSpec[].spec` 或 `mappingSpec`），需目标宿主明确支持，详见[统计与评价配方](business/recipes/statistical-and-evaluation.md)：

```ts
statistics:
  | {kind:"histogram"; input:"samples"; measure:"count"|"density"; boundaries:number[]; closure:"left-closed-last-inclusive"}
  | {kind:"histogram"; input:"bins"; measure:"count"|"density"}
  | {kind:"boxPlot"; input:"fiveNumber"}
  | {kind:"boxPlot"; input:"samples"; quartileMethod:"linear-r7"; whiskerMethod:"tukey"; whiskerMultiplier:1.5};
businessContext: {version:1; comparisons:{markerId:string; metricDirection:"high"|"low"|"unknown"}[]};
```

`statistics` 须与 native `chartType` 一致；`histogram`/`boxPlot` 轴序为 `axis-bottom:0`、`axis-left:1`。`businessContext` 仅绑定 standard `hierarchy-diff-line` 的 `marker.id`（`high` 高好/`low` 低好/`unknown` 不判好坏），自动色低于作者显式覆盖且不落盘作者态。

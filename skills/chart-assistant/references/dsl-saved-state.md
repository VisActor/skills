# 图表助手完整编辑态与保存态契约（`ILayerData[]` / `attribute`）

仅在编辑已有 `readback`、完整 `browserData`/`ILayerData[]` 或处理历史保存态字段时读取本页。首次新建内置图直接读 [dsl.md](dsl.md#5-icommonchartassistantdata)。

## 2. `ILayerData[]`

```ts
interface ILayerData {
  id: string | number;
  type: 'chart' | string;
  theme?: string;
  canvasStyle?: {
    themeMode?: 'light' | 'dark' | 'system';
    backgroundColor?: string;
    gridVisible?: boolean;
    gridColor?: string;
    gridSize?: number;
    gridGap?: number;
    fontFamily?: string;
    fontSize?: number;
  };
  elements: IElementData[];
}

interface IElementData {
  rect: { x: number; y: number; width: number; height: number };
  anchor?: { x: number; y: number };
  id: string | number;
  type:
    | 'chart'
    | 'table'
    | 'text'
    | 'rect'
    | 'oval'
    | 'diamond'
    | 'callout'
    | 'straightLine'
    | 'elbowLine'
    | 'curveLine'
    | 'chartConnectorLine'
    | 'image'
    | 'svg'
    | string;
  attribute: Record<string, unknown>;
  groupedId?: string;
  groupLevel?: number;
}
```

要求：layer ID 和 element ID 在 record 内唯一；`rect.width/height > 0`；生成新元素时使用稳定 UUID；不要复制来源 block/component instance 的只读 ID。

## 3. 图表 `attribute`

```ts
interface ChartAttribute {
  temp: TemplateChartType | 'aeolus' | 'vizData' | string;
  data: StandardData | AeolusData | OtherSupportedData;
  layout: ILayoutData;
  color: string[];
  modelSpec: IModelSpec[];
  zIndex: number;

  mappingSpec?: Record<string, string | string[]>;
  sourceBinding?: SourceBinding;
  theme?: string | object;
  enableEditorTheme?: boolean;
  keepStyle?: boolean;
  graphicOpacity?: number;
  fontFamily?: string;
  fontSize?: number;
  dataTransposed?: boolean;
  transposed?: boolean;
  templateVersion?: 'v1.0' | 'v2.0' | string;
  dataGroupSpec?: Record<string, object>;
  markStyle?: object[];
  marker?: MarkerConfig;
  barLink?: BarLinkConfig;
  trendLine?: object;
  partitionArea?: Record<string, object>;
  stackType?: 'no_stack' | 'stack' | 'stack_percent';
  syncAxisDomain?: boolean;
  butterflyAxisPosition?: 'center' | 'both' | 'left' | 'right';
  dumbbellArrow?: {
    visible?: boolean;
    from?: string;
    to?: string;
    size?: number;
    gap?: number;
    style?: { fill?: string; fillOpacity?: number; stroke?: string | false; lineWidth?: number };
  };
  markZIndexRange?: { dataGroup?: [number, number]; mark?: [number, number] };
  originalOptions?: object;
  source?: ISource;
  insights?: object[];
  isInsightsLatest?: boolean;
}
```

`keepStyle` 表示数据源变换时尽量保留现有配置；`graphicOpacity` 是整个 chart element 的透明度。`seriesSpec` 以及 root-level `title/label/seriesLabel/totalLabel/tooltip/crosshair` 是历史兼容字段，读取时保留、迁移时归并，新生成数据不得以它们作为主路径。`[key:string]:any` 只为插件/历史前向兼容，不授权 LLM 发明字段。

`layout/color/modelSpec/zIndex` 是完整保存态的重要组成；从零构造时如果没有可靠布局元数据，优先走 `commonOption` 让运行时初始化布局，或使用经过真实编辑器导出的 fixture。不要伪造 component layout ID。

### 3.1 `temp`

- 内置：`bar`、`barGroup`、`barPercent`、`horizontalBar`、`horizontalBarGroup`、`horizontalBarPercent`、`area`、`areaPercent`、`line`、`pie`、`rose`、`scatter`、`dualAxis`、`waterfall`、`waterfallDecrease`、`gauge`、`wordCloud`、`radar`、`funnel`、`sankey`、`treemap`、`sunburst`、`circlePacking`、`mekko`、`mekkoPercent`、`heatmap`。
- 导入适配：`vchartSpec`、`vseedDsl`。
- 风神：`aeolus`，并继续读取实际 `chartType`。
- 外部：`vizData` 或插件注册值；不能据此承诺全部编辑能力。

### 3.2 保存态标准数据

```ts
type StandardData = {
  type: 'standard';
  value: StandardDataContent | string;
};

interface StandardDataContent {
  data: Record<string, unknown>[];
  rows: string[];
  columns: string[];
  columnFormats?: ColumnFormat[];
  columnFilters?: DataFilter[];
  columnSorts?: ('ASC' | 'DESC' | 'NORMAL')[];
  originData?: unknown[];
  initialOriginData?: unknown[];
  invalidCells?: { row: number; column: number }[];
  transposedData?: StandardDataContent;
  source?: { url: string; type?: 'lark' | 'larkSheet' | 'larkBase' | string; config?: unknown };
  tableData?: (string | number)[][];
  tableOriginData?: (string | number)[][];
  initialTableOriginData?: (string | number)[][];
}
```

保存态 `attribute.data.value` 通常为 JSON 字符串。Parser 会补缺失的 `columns/rows`，但应显式提供以固定字段顺序和维度；`columnFormats/Filters/Sorts` 与 `columns` 按索引对齐。无效值保留并用 `invalidCells` 标识，不要静默填零。完整格式与筛选规则见 [data-and-formatting.md](data-and-formatting.md)。

### 3.3 `modelSpec` 完整保存态与样式优先级

```ts
interface IModelSpec {
  id: string | number;
  specKey: string;
  specIndex: number;
  spec: Record<string, unknown>;
}
```

结构化编辑常用 `specKey`：`axes`、`title`、`legends`、`region`、`series`、`tooltip`、`crosshair`。运行时也会保留 `player`、`dataZoom`、`scrollBar`，当前 Skill 只承诺保留已有 raw spec。有 `id` 时默认严格按 ID 匹配；编辑已有数据必须复用真实 identity，组件详细契约见 [model-spec.md](model-spec.md)，单元素定位见 [element-editing.md](element-editing.md)。

样式优先级从高到低：单图元 `markStyle` → 指定分组 `dataGroupSpec[group]` → `dataGroupSpec.EDITOR_ALL_DATA_GROUP` → `modelSpec.series` → theme/template 默认值。修改某一层时保留其他层。

### 3.4 marker 与专属字段

- `marker.markLine` / `markArea` / `markPoint` / `quadrant`（单个四象限对象，非数组）：业务定位见 [semantic-marker-anchors.md](semantic-marker-anchors.md)，共享样式见 [markers.md](markers.md)。
- `trendLine`（散点趋势线 canonical 顶层字段）、`partitionArea`（散点分区面）、`barLink`（柱/条系列连接，见 [bar-link.md](bar-link.md)）、`syncAxisDomain`（仅 `dualAxis`）、`butterflyAxisPosition`（仅 `butterfly`）、`dumbbellArrow`（仅 `dumbbell`，见 [template-catalog-specialized.md](template-catalog-specialized.md#dumbbell)）、`kpiCardLayout`/`kpiCardStyle`/`kpiCardStyleMap`（见 [kpi-card.md](kpi-card.md)）、`markZIndexRange`（仅 `scatter`）。

## 4. 非图表元素

`commonOption` 支持 `table`、`text`、直线/折线/曲线、`chartConnectorLine`、矩形、椭圆、菱形、callout、图片和 SVG，转换到 `ILayerData[]` 后使用 `rect + attribute`。表格支持 `ListTable`/`PivotTable`/`PivotChart` VTable spec（`ListTable` 亦支持标准数据），不要写进图表 `temp`。完整定义见 [components.md](components.md)。

## 6. `sourceBinding`

```ts
type SourceBinding =
  | { mode: 'live'; kind: 'commonOption' | 'commonUrl' | 'dataSource' }
  | { mode: 'snapshot'; detachedFrom: 'vchartSpec' };
```

`live` 允许合法 source-sync；`snapshot` 拒绝来源刷新。`sourceBinding` 是物化后 chart attribute 字段，不在 `commonOption.config` 白名单中，首次生成不要手工塞入 config。

## 7. 最小可维护保存态示例

真实 `browserData` 还应包含编辑器计算或可信 fixture 中的 `layout`：

```json
{
  "temp": "bar",
  "data": {
    "type": "standard",
    "value": "{\"columns\":[\"月份\",\"销售额-A\",\"销售额-B\"],\"rows\":[\"1月\",\"2月\"],\"data\":[{\"月份\":\"1月\",\"销售额-A\":120,\"销售额-B\":90},{\"月份\":\"2月\",\"销售额-A\":140,\"销售额-B\":110}]}"
  },
  "mappingSpec": { "x": "月份", "y": ["销售额-A", "销售额-B"] },
  "modelSpec": [
    { "id": "series-sales", "specKey": "series", "specIndex": 0, "spec": { "seriesLabel": { "visible": true } } }
  ],
  "barLink": { "enable": true },
  "color": ["#2563EB", "#94A3B8"],
  "zIndex": 0
}
```

## 8. `dataVersion`

`dataVersion` 属于 record，不属于 `ILayerData`。新数据默认省略（运行时用 `CurrentSaveDataVersion`）；旧数据迁移时保留真实原始版本，不从示例复制固定版本。

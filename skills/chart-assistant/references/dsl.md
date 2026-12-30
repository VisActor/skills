# 图表助手 DSL 入口（首次建图 `commonOption` 速查）

首次新建内置图读本页即可直接产出合法 `commonOption` 并导出 PNG。编辑已有完整 `ILayerData[]`/`browserData` 时读 [完整保存态契约](dsl-saved-state.md)；风神透视图标注读 [pivot-markers.md](pivot-markers.md)；普通图业务标注读 [semantic-marker-anchors.md](semantic-marker-anchors.md)。

## 1. 三层协议，不要混用

| 层 | 结构 | 用途 | 数据值形态 |
| --- | --- | --- | --- |
| 首次建图 | `ICommonChartAssistantData` (`commonOption`) | 新建图表、导出 PNG 或首次写卡 | 标准数据 `value` 为普通对象 |
| 完整编辑态 | `ILayerData[]` (`browserData`) | 读取、编辑、保存、恢复 | `attribute.data.value` 通常为 JSON 字符串 |
| 飞书卡片 | record 对象的 JSON 字符串 | OpenAPI `add_ons.record` | 包装 `browserData`、`commonOption` 或 `url` |

- 原始/已读取的 standard 数据首次建内置图：**统一输出 `commonOption`**，不手工构造 `browserData`/`layout`。
- 已有 `readback`/导出编辑态或用户明确要求 `ILayerData[]` 时，读 [dsl-saved-state.md](dsl-saved-state.md)。
- 写入飞书卡片时，将 `{commonOption, option}`、`{browserData}` 或 `{url, option}` 序列化为 `add_ons.record` 字符串（详见 [feishu-doc-card.md](feishu-doc-card.md)）。

## 5. `ICommonChartAssistantData`

```ts
interface ICommonChartAssistantData {
  source?: {
    appName: string;
    showSource?: boolean;
    sourceName?: string | { zh?: string; en?: string };
    pageUrl?: string | { zh?: string; en?: string };
    sourceName_en?: string; // deprecated，只兼容读取
    pageUrl_en?: string; // deprecated，只兼容读取
  };
  elements: Array<{
    id?: string | number;
    type: ElementType; // chart | table | text | rect | oval | diamond | callout | straightLine | elbowLine | curveLine | chartConnectorLine | image | svg
    position?: { x: number; y: number; width: number; height: number };
    options?: Record<string, unknown>;
  }>;
  theme?: string;
}
```

### 5.1 element 外壳不可混写

- `commonOption.elements[]` 使用 `type + position + options`；图表的 `chartType`/`data`/`config` 必须写在 `options` 内，**禁止**把 `chartType`/`data`/`config` 放到 element 顶层，也**禁止**写 `rect`/`attribute`。
- 单个元素可省略 `position`；**多个元素必须显式写 `position`**（唯一例外是使用语义 `target` 的 `chartConnectorLine`）。
- 图表 `options` 四选一（不可混用）：
  1. 内置模板（推荐）：`{ chartType, data, config? }`
  2. 原始 VChart：`{ spec }`（切型需显式 `enableTypeChange: true`）
  3. 风神 URL：`{ sourceType: "aeolus", sourceInfo: { url } }`
  4. VSeed DSL：`{ sourceType: "vseedDsl", vseedDsl }`
- `options.config` 白名单与冲突规则见 [special-logic.md](special-logic.md)；非图表元素完整属性见 [components.md](components.md)。

### 5.2 高频内置图型与 `mappingSpec` 速查

| 场景 | 推荐 `chartType` | `mappingSpec` 通道 | 关键注意 |
| --- | --- | --- | --- |
| 单指标/分组柱图 | `barGroup`（单指标默认） | `{ x, y: ["指标"] }` | 排名类降序；普通柱不加堆叠 |
| 堆叠柱 / 百分比堆叠 | `bar` / `barPercent` | `{ x, y: ["列A","列B"] }` | 百分比标签按分母选择：前两层维度组合内占比用 `secondaryDimensionPercentage`，其余情况查 [data-and-formatting.md](data-and-formatting.md) |
| 横向条形（单/分组/堆叠） | `horizontalBarGroup` / `horizontalBar` | `{ x, y: ["指标"] }` | 横向不交换 x/y 通道，仅模板交换物理轴 |
| 折线 / 面积趋势 | `line` / `area` | `{ x, y: ["系列1","系列2"] }` | 时间按真实先后；多系列默认底部居中图例 |
| 饼图 / 环图 | `pie` | `{ category, value }` | 默认环图，无轴不加 `axes` |
| 散点 / 瀑布 / 双轴 | `scatter` / `waterfall` / `dualAxis` | 散点 `{x,y,size?,group?}`；双轴 `{x,leftY,rightY}` | 单指标瀑布显式关 `totalLabel.visible:false` 防重复标签 |

其他图型（`rose`/`funnel`/`sankey`/`mekko`/`heatmap`/`butterfly`/`dumbbell`/`histogram`/`boxPlot`/`bullet`/`treemap`/`sunburst`/`circlePacking`/`radar`/`gauge`/`wordCloud`/`smallMultiples`）查对应模板目录。

### 5.3 新建标准内置图最小合法骨架

```json
{
  "elements": [
    {
      "type": "chart",
      "position": { "x": 0, "y": 0, "width": 720, "height": 420 },
      "options": {
        "chartType": "barGroup",
        "data": {
          "type": "standard",
          "value": {
            "columns": ["季度", "销售额"],
            "rows": ["Q1", "Q2", "Q3", "Q4"],
            "data": [
              { "季度": "Q1", "销售额": 120 },
              { "季度": "Q2", "销售额": 180 },
              { "季度": "Q3", "销售额": 150 },
              { "季度": "Q4", "销售额": 240 }
            ],
            "columnFormats": [
              { "dataType": "text" },
              { "dataType": "number", "dataFormat": { "dataType": "digit", "separator": true, "fixed": 0, "postfix": "万元" } }
            ]
          }
        },
        "config": {
          "mappingSpec": { "x": "季度", "y": ["销售额"] },
          "modelSpec": [
            {
              "id": "chart_title",
              "specKey": "title",
              "specIndex": 0,
              "spec": {
                "visible": true,
                "_initialize_": false,
                "textType": "rich",
                "text": [
                  { "text": "季度销售额", "fontSize": 22, "fontWeight": "600", "lineHeight": 28 },
                  { "text": "\n2026 年｜单位：万元", "fontSize": 12, "lineHeight": 18 }
                ],
                "textStyle": { "align": "left" }
              }
            },
            {
              "id": "axis-left",
              "specKey": "axes",
              "specIndex": 0,
              "spec": {
                "visible": true,
                "title": { "visible": true, "text": "销售额（万元）" },
                "label": { "formatConfig": { "contentFormat": { "value": { "postfix": "" } } } }
              }
            },
            {
              "id": "series-0",
              "specKey": "series",
              "specIndex": 0,
              "spec": { "label": { "visible": true } }
            }
          ]
        }
      }
    }
  ]
}
```

### 5.4 高频防返工铁律（4 条）

1. **字体继承主题**：新建图表的 `axes`、`legends`、`series.label`、`dataGroupSpec.*.label` **不要手写 `fontSize`/`fontFamily`/`fontWeight`/`lineHeight`/`fontStyle`**（仅富文本标题按主标题 `22/600/28`、次级 `12/18` 配置）。
2. **轴标题必配父可见性**：写 `axes.spec.title.visible: true` 时必须同时写 `axes.spec.visible: true`。
3. **缩放单位防重**：列 `dataType` 只允许 `number|date|text`，`dataFormat.dataType` 只允许 `digit|percent|permil`。显式缩放 `unit` 已自带符号（`CN_W`→万、`CN_Y`→亿、`CN_K`→千、`K/M/B`），原数据为元、图上显示万元写 `unit:"CN_W", postfix:"元"`（禁止写 `postfix:"万元"` 拼出「万万元」）。
4. **导出 PNG 一步直达**：将配置保存为 JSON 后直接执行（默认透明背景，客户端在出口自动完成结构、纹理与单位防重校验；仅用户明确要求白底时追加 `--background '#ffffff'`）：
   `node scripts/export-image.mjs --input ./chart.json --output ./chart.png`

## 9. 校验清单

- `commonOption.elements` 非空，使用 `position + options`；多元素显式写 `position`。
- 内置图 `chartType` 合法、`data.type === "standard"` 且 `data.value` 为非空对象，`mappingSpec` 字段均存在于 `columns`/`data`。
- `columnFormats` 与 `columns` 按索引对齐，无 `CN_W` + `万元` 重复后缀。
- `modelSpec` 合法且不手写非授权主题字体覆盖；不含 token/cookie/secret。

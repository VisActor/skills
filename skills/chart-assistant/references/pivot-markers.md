# 风神透视图标注

## 确定写入对象

1. 只有 URL 时先按[风神导入](aeolus.md#保存结构)让插件加载，再读完整编辑态和解析结果。确认目标元素 ID、`type:"table"`、`attribute.temp:"aeolus"` 和表体内实际的 PivotChart 图格。组合图也按解析结果判断。只有透视表名称、截图或图型枚举时，不能推断存在可标注的图格。
2. 对该元素修改 `attribute.pivotMarkers`。它包含 `markLine[]`、`markArea[]`、`markPoint[]`。首次可按需创建。新建用唯一字符串 `id` 追加到对应数组，编辑按集合和 ID 定位，保留其他条目、样式、标签位置、来源、图例与布局。写回整个集合会替换原内容，删除只移除指定项，暂时隐藏用 `visible:false`。
3. 不写入导入用的 `commonOption`、普通图 `marker`、`markerCandidates`、`chartOptions` 或单元格原生 spec。普通 `chart` 元素走[普通图语义标注](semantic-marker-anchors.md)，内置[小多图](template-catalog-specialized.md#smallmultiples)不走透视图协议。

## 定位图格和数据点

从宿主返回的业务路径、轴、数据点或已保存的同一对象中取得身份。缺少可确定的身份时先请求对应的解析结果。若同名对象仍有多个候选，向用户确认地区、类目、指标或系列，不猜第一个。

- `cell` 含 `rowPath`、`colPath`、`indicator`。两条路径按表头层级保留全部 `{dimensionKey,value}`，无该维度时用空数组。保留原值类型，不把指标节点放进路径。
- 普通透视格的 `indicator` 形如 `{"mode":"pivot","indicatorKey":"10002"}`。组合格沿用宿主的 `mode:"combination"`、源端 `stableCellId`（若有）、`chartType` 和按主次轴顺序排列的 `axisRoles:[{orient,measureIds}]`。不要用临时的 `INDICATOR_KEY_0`、行列序号或像素定位。
- 数据点含 `cell`、`dimensions`（格内类目字段 ID 到原值）、`measureId`（原始度量 ID 字符串）。按系列拆分时补全 `seriesMember` 中的系列维度 ID 与原值。折叠度量从当前行的 `foldInfo.id` 对应字段取原始 ID。不要用公共值字段、显示别名、数值或颜色替代 ID。

## 选择标注

[六类示例](../examples/aeolus-pivot-markers.json)的每个场景都给出独立的 `attribute` 增量。示例假定按地区分列，格内按年份比较预算和实际，地区、年份、预算、实际的示例字段 ID 分别为 `110001`、`110002`、`210001`、`210002`。按需求挑选并合并，场景名称不写入记录。

| 用户意图 | 集合和 name | 关键字段 |
| --- | --- | --- |
| 同年预算与实际相比、跨年比较、跨地区比较 | `markLine` · `total-diff-line` | 直接写 `from` 和 `to` 两个数据点，前者为基准。并列柱可以跨颜色、跨类目或同色连接。整栈总计用 `level:"total"`，省略系列成员 |
| 比较层边界或本层贡献 | `markLine` · `hierarchy-diff-line` | 两端使用 `level:"member"` 和 `boundary:"start"` 或 `"end"`。非堆叠柱起点取实际轴基线。层值差用 `layerValueDiff`，层增长用 `layerGrowthRate` |
| 复合增长 | `markLine` · `growth-line` | 同样直接写 `from/to`。已知周期数可写正数 `period`。年度按相隔年数，同年或周期不明时请用户确认周期，不能把类目步数当年数 |
| 业务阈值 | `markLine` · `reference-line` | `cell`、`scope`、`axisRef`、原始轴值 `value`。已有手绘线保留 `h-line` 或 `v-line` |
| 目标带或类目区间 | `markArea` · `mark-area` | `cell`、`scope`、`axisRef`、`ranges`。按轴写 `{"y":[800,1200]}` 或 `{"x":["2023年","2024年"]}`。包含首尾整个类目带时用 `includeBand:true` |
| 给某个点加说明 | `markPoint` · `mark-point` | `target` 直接放一个数据点，说明用 `itemContent.text.text`。仅明确要求固定在格内相对位置时用 `freeAnchor:{cell,ratioX,ratioY}` 替代 `target` |

**按编辑条默认方式添加。** 用户要求按默认方式添加差异或复合增长时，从当前选中的图格取点。整表入口取正文首个图格。折线和面积沿同一度量、同一组 `seriesMember` 比较相邻类目，分组柱的总计差异优先比较同类目成员。年度复合增长优先比较同一指标的不同年份，跳过同年点对。同格总计差异默认省略 `expandDistance`，由编辑器自动排层。连续添加跳过同类型已用点对，保留原标注。目标格没有可用点对时请用户指定端点，不自动换格或跨线。用户明确指定两端时按指定方向比较。

**两端比较。** 按用户指定方向和可比口径选择两个不同端点。可跨同一表的图格，格内须在同一绘图区。同一栈的两个度量别名指向同一总计，不能连成两端。仅层级差异可比较同一成员的起止边界。换端时替换完整端点，不能遗留旧系列字段。调整线高只改 `expandDistance`，增长线偏移用 `coordinatesOffset`，不新增数据点。

**计算标签。** 用 `label.formatConfig.content` 选择 `value`（终值减基准）、`abs`、`percentage`（相对变化）、`CAGR` 等。层内占比差 `layerShareDiff`（百分点）和占比增长 `layerShareGrowthRate` 需要同轴同组的百分比堆叠，`percentdiff` 比较累计边界。保留计算结果随数据更新，不把百分比写死在 `label.text`。零分母、复合增长两端异号或周期无效时说明计算限制，不填零。

**直线与区域。** `scope:"cell"` 只覆盖一格，`"track"` 贯通共享轴所在行或列，`"span"` 需给出终点 `endCell`。跨格先确认方向和轴尺度适用。`axisRef.orient` 用实际的 `left/right/top/bottom`，双轴采用目标轴的完整引用，保留宿主给出的 `fieldId`、`fieldAlias` 和 `seriesIndex`。切换业务阈值轴保留数值，手绘线和区域按保持位置的交互换轴时由宿主反算新值。

## 刷新和回读

排序、筛选或同步后按原业务身份重新定位。宿主返回状态时，`ready` 表示定位就绪，仍需检查 `calculationError`。`offscreen` 表示在视口外，`hidden-manual` 表示手动隐藏，`hidden-by-filter` 或 `ambiguous` 表示当前无法唯一定位。保留原定义，不改绑相邻点。只完成配置时不声称已渲染、保存或同步。

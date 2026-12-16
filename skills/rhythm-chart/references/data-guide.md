# 选数据与事件制作指南

本指南覆盖如何围绕**成片戏剧张力**选择标的、获取一手 CSV、用「Story-First」方法挖掘高密事件、构造榜单，并通过 `validate-data` 体检。

---

## 一、四条 Story-First 核心原则

1. **叙事钩子优先于数据结构**：动手前先用一句话定义整条片子的核心冲突（如「高点套牢 15 年才回本」「每一代市值王都被下一代干掉」「从 8 美元死刑到 260 美元涅槃」）。**与主线无关的大事敢于删减**，短视频聚焦 10–18 条刀刀见血的字卡，长片聚焦 30–60 条高冲击节点，切忌堆成百科流水账。
2. **榜单必配「40–100 条真实实体 + 真实 ICON/LOGO」，禁止缺失与年份充数**：
   - **必填且无兜底**：引擎已彻底移除按年份切桶的兜底合成逻辑，**`dynamicBar`（至少 2 期历史快照）与 `ranking`（强制 ≥ 40 条，推荐 60–100 条，100 条最佳）均为必填**；缺失、条目不足 40 条或使用年份充数，都会在 `validate-data` 与成片构建/工作台预览时直接判 **`[ERROR]`** 或抛出异常拦截！
   - **必须配齐 ICON / LOGO**：严禁让榜单沦为无图标的纯字母方块！`validate-data` 强制要求 `dynamicBar` 实体图标覆盖率 **≥ 60%**、`ranking` 总图标覆盖率 **≥ 60% 且前 10 名 ≥ 80%**（见下方「三级 ICON/LOGO 采集与内联规范」）。
   - **绝对禁止**：严禁把 CSV 自身按年份/月份排序做成「1999年 / 2003年 / 2020年 年度回报榜 / 年度涨幅榜」塞进 `ranking` 或 `dynamicBar`！时间维度的涨跌已经在 K 线主画面演完了，拿年份凑榜毫无信息增量。
   - **必须高相关性**：榜单实体必须揭示**驱动行情的真实主角**（见下方「题材 → 实体榜单映射表」——选股市就排上市公司市值、选币圈就排主流加密货币市值或链上 TVL、选大宗/美债就排央行/国家/产业链龙头）。
   - **反幸存者偏差**：`dynamicBar`（动态条形榜）必须按当年真实快照纳入**已跌出榜单的昔日霸主**（如早期周期或上一轮行情中的昔日市值王），观众看到旧王退场才有宿命感。
3. **无明确催化剂的波动日，宁可留白打拍，绝不贴水文**：
   - 熊市单日暴涨大多是“死猫跳/空头回补”，无明确救市/政策/财报等硬核催化剂时，直接留白交给音乐重击 + 涨跌幅数字冲击；
   - 严禁写入“获利回吐 / 市场情绪谨慎 / 技术性反弹 / 外围拖累”等空洞财经水文。
   - **区分两类事件**：「K 线冲击事件」（直接驱动当日剧烈涨跌，配重击字卡）与「时代伏笔事件」（如标志性新品或划时代技术首发当天风平浪静，放在时代横幅或前后呼应伏笔，不强行编造当日大涨）。
4. **LLM 做「导演与剪辑师」，不做「历史数据库」**：
   - 价格、涨跌幅、最大回撤、解套耗时 **100% 由 CSV 计算**；
   - 远期经典事件可由 LLM 提出线索，但必须核对准确日期与**盘后次日对齐**（美股盘后发财报/公告，K 线异动在**次日**）；
   - **近 3 年热点（观众体感最鲜活）与榜单最新数值必须联网查证一手信源**，严禁编造 URL。

---

## 二、标准 4 步制作流程

### 第 1 步：获取一手真实 CSV 并清洗

优先选用官方直链与真日频 OHLC（金融交易标的优先数千根日线 K 线；宏观/人口/气候使用官方月/年频公报）：

- **全球股指 / 个股 / 加密（Yahoo Finance Chart v8，真日频 OHLC）**：
  ```bash
  curl -fLsS -A "Mozilla/5.0" \
    'https://query1.finance.yahoo.com/v8/finance/chart/%5ENDX?interval=1d&period1=473385600&period2=2000000000' \
    -o ./raw.json
  <SKILL_DIR>/.venv/bin/python <SKILL_DIR>/scripts/rhythm_market_import.py \
    --yahoo ./raw.json ./prices.csv --decimals 2
  ```
- **利率 / 原油 / 宏观（FRED 官方 CSV）**：
  ```bash
  curl -fLsS 'https://fred.stlouisfed.org/graph/fredgraph.csv?id=DGS10&cosd=2000-01-01&coed=2025-12-31' \
    -o ./DGS10.csv
  <SKILL_DIR>/.venv/bin/python <SKILL_DIR>/scripts/rhythm_market_import.py \
    DGS10 ./DGS10.csv ./prices.csv --from 2000-01-01 --through 2025-12-31
  ```
- **口径红线**：只有源表自带真实开高低时才写 `open,high,low`，否则只保留 `date,close`；保留真实负值（如负油价、气温差值）与真实缺测，不做线性插值。

### 第 2 步：运行 `features --story-brief` 拿剧作简报

```bash
<SKILL_DIR>/.venv/bin/python <SKILL_DIR>/scripts/rhythm.py features \
  --csv ./prices.csv --story-brief --json
```

简报会自动算出：
- `hooks`：全周期倍数、最大回撤（顶日 → 底日）、最长套牢解套耗时、单日最大涨跌幅；
- `structuralPivots`：最值得优先核查一手催化剂的硬核拐点（大顶、大底、解套、连击终结、关键倍数）；
- `bearRallies`：熊市区间内的单日大涨（已标记 `bearRally: true`，无硬核催化剂直接留白）；
- `coverage`：时间空白区与近 3 年事件占比。

### 第 3 步：定向核验并编写证据 JSON

- 对照 `structuralPivots` 与一句话冲突主线，筛选最有画面冲击力的事件（围绕「关键突破口 / 核心成分股与产品 / 政策与黑天鹅」提炼 **≤ 16 字短标题** 与 **≤ 66 字带具体数字的现场摘要**）；
- 严禁事后剧透（禁止“随后开启长牛”“后来跌去九成”）；周末/节假日公告在 `summary` 开头写明原日期，`time` 锚定紧邻有效交易日；美股盘后公告按次日行情异动日锚定；
- 按需补充 `eras`（时代标：4–6 字克制中性纪实词如「互联网浪潮」「移动互联」「AI 时代」，**严禁**「爆燃开局」「泡沫破裂」「长牛跨越」「危机洗礼」「冲刺新高」等廉价 AI 营销词）、`levels`（整数关口）、`threads`（宏观政策周期计数）；**必须配齐** `dynamicBar`（含昔日霸主更迭的多期真实实体快照，至少 2 期）与 `ranking`（**至少 40 条、推荐 60–100 条、100 条最佳**的强相关真实实体 3 层落幕榜单，**禁用年份充数**），并为榜单实体配齐真实 `icon` / `logo` / `logoData`。

#### 题材 → 真实实体榜单映射表（`ranking` 强制 ≥ 40 条、100 条最佳）

| 标的题材 | 最佳 `ranking`（片尾 3 层落幕榜，40–100 条） | 最佳 `dynamicBar`（动态条形榜） | 一手数据源与图标来源 |
| --- | --- | --- | --- |
| **大盘股指**（宽基/行业指数） | **核心成分股 / 上市公司总市值 Top 60–100**（全成分或市场 Top 60–100） | 历年龙头**上市公司市值霸主更迭**（保留早期已退场旧王） | CompaniesMarketCap、Yahoo Finance、交易所权重公告 |
| **单只明星个股**（行业龙头企业） | **全球同赛道巨头市值 Top 50–100**（如全球科技/半导体/汽车 Top 60–100）或 **13F 核心持仓 Top 40+** | 赛道市值王位争夺战 / 全球行业市值 Top 更迭 | SEC 10-K/13F、CompaniesMarketCap |
| **加密货币**（主流币种与公链） | **主流加密货币流通市值 Top 50–100**（CoinGecko `/coins/markets?per_page=100` 一键拿齐 100 条+币标）或 **生态协议 TVL Top 50–100** | 历年加密市值 Top 10 更迭（保留历轮周期退场旧王） | CoinGecko、CoinMarketCap、DeFiLlama |
| **黄金 / 原油 / 大宗商品** | **全球央行黄金储备 Top 50–100 国** / **全球能源或矿业上市公司市值 Top 50–100** / **主要产油/产金国 Top 50** | 历年央行储备 / 全球产油国或石油巨头格局变迁 | World Gold Council、EIA、USGS、CompaniesMarketCap |
| **国债收益率 / 汇率** | **海外主要美债持有国/地区全表（TIC 约 40–50 个国家地区）** 或 **全球外汇储备 Top 50–100 经济体** | 历年主要持债国持仓变迁 | 美国财政部 TIC、IMF COFER、World Bank |
| **宏观 / 人口 / 经济** | **全球各国或全国各省市横向实体 Top 50–100**（GDP / 出生人口 / 产业规模） | 各国或各省市历年排名变迁 | 世界银行 WDI、国家统计局 |

> 反面示例（严格禁止）：❌ 仅塞 10–20 条凑数（导致落幕画面大面积留黑）、❌ `某某指数历年年度回报榜`、❌ `某标的历年涨幅榜`、❌ 省略 `dynamicBar` / `ranking` 或不配图标。引擎已移除年份兜底，`validate-data` 与构建阶段均会直接报错拦截。

#### 统一 `icons` 数据结构与按题材自动采集规范（引擎零内置图标）

引擎保持 100% 纯净通用，**不内置任何品牌、企业、币种或国旗图标**。所有图标统一内联在证据 JSON 顶层的 **`icons`** 字典中，并在 `events[]`、`ranking.entries[]`、`dynamicBar.entities{}` 三处使用完全一致的 `"icon": "<id>"` 引用（零重复、自动二进制打包）：

- **上市公司**：`https://companiesmarketcap.com/img/company-logos/64/<TICKER>.png`（按标的交易所代码拼接，如 `<CODE>.png`、`<CODE>.HK.png`、`<CODE>.SS.png`）或官方 SVG / Clearbit；
- **加密货币与 DeFi**：CoinCap `https://assets.coincap.io/assets/icons/<symbol>@2x.png`、DeFiLlama `https://icons.llamao.fi/icons/protocols/<slug>?w=64&h=64` 或 CoinGecko API `image` 字段；
- **国家 / 央行（美债/黄金储备/GDP/产油国）**：FlagCDN `https://flagcdn.com/w80/<iso2>.png`（如 `us.png`、`cn.png`、`jp.png`、`gb.png`、`sa.png`）；
- **核心事件主角品牌（可选）**：仅对有明确真实官方品牌的里程碑事件（如产品首发/龙头财报）在 `events[].icon` 引用 `icons` 中的键名，并可配 `"brand"` 与 `"iconColor": "#RRGGBB"` 激发聚光灯；宏观/监管事件留空，严禁编造或使用通用剪贴画。
- **批量采集并内联到 `evidence["icons"]` 示例（零额外依赖 Python）**：
  ```python
  from base64 import b64encode
  import urllib.request

  def fetch_icon_uri(url: str) -> str | None:
      req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
      with urllib.request.urlopen(req, timeout=10) as resp:
          raw = resp.read()
      if raw[:8] == b"\x89PNG\r\n\x1a\n":
          mime = "image/png"
      elif raw[:4] == b"RIFF" and raw[8:12] == b"WEBP":
          mime = "image/webp"
      elif raw.lstrip().startswith((b"<svg", b"<?xml")):
          mime = "image/svg+xml"
      else:
          return None
      return f"data:{mime};base64," + b64encode(raw).decode("ascii")
  # 统一写入 evidence["icons"][key] = uri；在 events[] / ranking.entries[] / dynamicBar.entities[code] 中统一写 "icon": key
  # 若图标为纯黑轮廓在深色背景不易看清，可补充 "iconBackdrop": "light"
  ```

### 第 4 步：运行 `validate-data` 一键体检

```bash
<SKILL_DIR>/.venv/bin/python <SKILL_DIR>/scripts/rhythm.py validate-data \
  --csv ./prices.csv --evidence ./evidence.json
```

- 必须修复全部 `[ERROR]`（日期缺失、非法数字、`sourceId` 断裂、占位域名、**缺失 `dynamicBar`/`ranking`、`ranking` 少于 40 条、年份充数榜单、或 `ranking`/`dynamicBar` 实体图标覆盖率不足**）；
- 逐条复核 `[WARN]`（水文归因词、事后剧透、标题看涨/跌但当日反向且次日同向的疑似盘后错位、超长截断、非法图标、`dynamicBar` 零淘汰幸存者偏差提示）。

---

## 三、标准 2 文件格式速查

完整模板见 [evidence-schema.example.json](../assets/hype/evidence-schema.example.json)。

### 1. `<id>.csv`
- UTF-8，升序无重复主键；必填列 `date`、`close`，可选真实 `open,high,low`。
- 日期格式：`day` 用 `YYYY-MM-DD`、`month` 用 `YYYY-MM-01`、`quarter` 用 `YYYY-01/04/07/10-01`、`year` 用 `YYYY-01-01`。

### 2. `<id>.json` 核心字段

```json
{
  "title": "指标全称",
  "subtitle": "可选副标（如指数代码）",
  "unit": "点",
  "granularity": "day",
  "closeLabel": "日收盘",
  "maxGapDays": 7,
  "decimals": 2,
  "source": { "label": "发布机构", "url": "https://...", "note": "口径与截点" },
  "sources": [{ "id": "src-1", "kind": "public", "label": "一手公告机构", "url": "https://..." }],
  "marketClosures": [{ "before": "2001-09-10", "after": "2001-09-17", "sourceId": "src-1" }],
  "icons": {
    "ent-a": "data:image/png;base64,...",
    "ent-b": "data:image/png;base64,..."
  },
  "events": [
    {
      "id": "ev-1",
      "time": "2024-09-24",
      "title": "16 字以内硬核短标题",
      "summary": "带真实数字的当天现场摘要（≤66字，禁剧透）",
      "sourceId": "src-1",
      "weight": 9,
      "icon": "ent-a",
      "brand": "主体名称",
      "iconColor": "#76b900"
    }
  ],
  "hotspots": { "ev-1": 3 },
  "eras": [{ "from": "2020-01-02", "to": "2026-11-27", "label": "AI 时代" }],
  "levels": [1000, 5000, 10000, 20000],
  "ranking": {
    "title": "榜单名（至少 40 条，推荐 60–100 条）",
    "metric": "市值",
    "unit": "亿美元",
    "tiers": [10, 20, 70],
    "entries": [
      { "code": "ENT-A", "name": "示例龙头 A", "value": 36000, "icon": "ent-a" },
      { "code": "ENT-B", "name": "示例龙头 B", "value": 6600, "icon": "ent-b" }
    ]
  },
  "dynamicBar": {
    "title": "霸主变迁",
    "unit": "亿美元",
    "entities": {
      "ENT-A": { "name": "示例龙头 A", "icon": "ent-a" },
      "ENT-B": { "name": "示例龙头 B", "icon": "ent-b" }
    },
    "snapshots": [
      { "date": "2010-12-31", "values": { "ENT-B": 3680, "ENT-A": 2950 } },
      { "date": "2025-12-31", "values": { "ENT-A": 36000, "ENT-B": 6600 } }
    ]
  }
}
```

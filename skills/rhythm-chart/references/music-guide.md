# 选曲建议、推荐曲目 Catalogue 与音乐处理

> **默认执行原则：必须主动找音乐，绝不偷懒用“无音乐”交差！**
>
> 本 Skill 为精简体积未预打包音频文件，但这**不代表应该直接用“无音乐 / 128 BPM 节拍”交付**。只要用户未明确要求“无音乐”，Agent 必须按以下顺序**主动获取合规音乐**并挂载到工作台（或传入 `--music`）：
> 1. **用户没指定歌名 / 不知道找什么时**：直接按题材从下方**「二、10 首合规推荐曲目总表」**中挑选 1 首（短视频）或 2–3 首（长片：`1 首 phonk + 1 首 edm + 1 首 outro`），**优先免版税曲目**（如 NCS 的 `Sky High`、`Fearless Funk`、`Mortals`、`Royalty`、`Heroes Tonight`、`Invincible`、`Symbolism`，或 Newgrounds CC BY 的 `Unity`），主动联网检索下载音频、转码为 `.m4a` 放到 `<SKILL_DIR>/assets/rhythm/music/<id>.m4a`，并套用**第三节现成的 `catalogue` 切段配置**登记进 `catalogue.json`（同时设置 `"defaultTrack"`）。
> 2. **用户指定了风格/曲风或想换新歌时**：先在 10 首合规推荐曲单中匹配；若需更多曲目，主动在 OpenGameArt（CC0）/ Wikimedia Commons / Incompetech / Pixabay 检索下载合规音频，并用 `rhythm.py moods` 自动分析切段。
> 3. **降级底线**：仅当用户明确要求“无音乐/纯音效”，或当前网络环境确实无法下载任何外部音频时，才降级使用内置 128 BPM 拍表 + 电影级分层音效，并在回复中如实说明尝试过程与本地上传指引。

引擎支持任意本地音频（`.mp3`、`.m4a`、`.wav`、`.flac`、`.ogg`），使用原始选段与按落点混入的电影级分层音效，可按需开启节拍器打拍音色（`--click-timbre`）。[工具与工作台使用教程](tool-guide.md)

---

## 一、选曲策略与多曲搭配建议

节奏图表的冲击力一半来自 K 线形态，一半来自音乐的**稳态脉冲（BPM）与情绪落差（Drop）**。推荐按三大风格分类选曲：

| 风格分类 (`category`) | 典型 BPM | 最佳适用题材与章节角色 | 选曲要点 |
| --- | --- | --- | --- |
| **高燃电音 (`edm`)** | 105–145 BPM | 跨十年/数十年宏大长牛史诗（宽基股指、行业龙头、黄金）、全景推进（`macro`）、解套突围（`quest`）、主升浪（`breakout`） | 选「前奏 → 蓄力 → 双高潮 → 尾声」结构完整的曲目，单曲即可支撑 4–5 段不重叠切段 |
| **强拍卡点 (`phonk`)** | 111–130 BPM | 短周期高波动行情（A 股近三年、加密货币、个股闪崩）、爆燃倒叙开场（`flashback`）、危机暴跌章（`crash`） | 强鼓点瞬态极利落，连击簇（`cascade`）卡点炸裂感强；若原曲鼓点已极重可传 `--click-timbre none` |
| **巅峰落幕 (`outro`)** | 100–170 BPM | 片尾「3 层排名落幕（`ranking`）」榜单揭晓、王者加冕与终章收束 | 选带明显王者加冕高潮段（`crown: true`）的燃曲，在榜单 Top 1 定格时引爆副歌 |

### 推荐组合公式

- **30–60 秒短视频（单曲）**：
  - 宏大长周期标的：`Xenogenesis`（`52.18s` 起）或 `Unity`（`41.28s` 起）或 `Sky High`（`93.75s` 起）。
  - 币圈/短期剧烈震荡：`Fearless Funk`（`25.15s` 起）或 `Symbolism`（`90.01s` 起）。
- **2–4 分钟多章节史诗长片（多曲自动分轨）**：
  - 经典黄金搭配（`--track-assign mood`）：**1 首 `phonk`（倒叙/危机）+ 1–2 首 `edm`（全景/解套/主升）+ 1 首 `outro`（榜单落幕）**。
  - 推荐组合示例：
    - 科技/美股史诗：`Xenogenesis` + `Unity` + `Mortals`
    - 全免版税 NCS 组合：`Fearless Funk` + `Sky High` + `Heroes Tonight`（或 `Royalty` / `Invincible`）
    - A 股/币圈高密节奏：`Fearless Funk` + `Xenogenesis` + `Symbolism`

---

## 二、10 首合规推荐曲目总表

> 以下 10 首曲目均已在节奏图表实战中验证过节拍稳定度与高潮落点，且均带明确官方/免版税使用条款。下载后可直接通过 `--music <本地路径>` 使用，或按第三节的 `catalogue` 模板挂载进工作台曲库。发布商用前请核对每首歌的官方授权条款并在作品简介保留署名链接。

| ID | 曲名 | 作者 | 分类 | BPM | 时长 | 推荐段数 | 授权与获取来源 | 适用场景 |
| --- | --- | --- | --- | ---: | ---: | ---: | --- | --- |
| `xenogenesis` | Xenogenesis | TheFatRat | `edm` 高燃电音 | 145 | 3:53 | 4 段 | [官网](https://www.thefatrat.com/release/xenogenesis) · [条款](https://www.thefatrat.com/terms-and-conditions) | 万能高燃主线、爆燃倒叙开局、科技/AI 超级周期 |
| `unity` | Unity | TheFatRat | `edm` 高燃电音 | 105 | 4:09 | 4 段 | [Newgrounds](https://www.newgrounds.com/audio/listen/621134) · [CC BY 3.0](https://creativecommons.org/licenses/by/3.0/) | 40 年史诗股指、稳健推进、解套破顶释放 |
| `monody` | Monody (feat. Laura Brehm) | TheFatRat | `edm` 高燃电音 | 107 | 4:50 | 5 段 | [官网](https://www.thefatrat.com/release/monody) · [条款](https://www.thefatrat.com/terms-and-conditions) | 超长周期叙事（黄金/宽基股指等）、史诗感强 |
| `sky-high` | Sky High | Elektronomia | `edm` 高燃电音 | 128 | 3:56 | 5 段 | [NCS](https://ncs.io/skyhigh) · [NCS 条款](https://ncs.io/usage-policy) | 轻快上升浪、科技牛市、免版税长片主力 |
| `fearless-funk` | Fearless Funk | Lost Sky & LXNGVX | `phonk` 强拍卡点 | 130 | 2:18 | 2 段 | [NCS](https://ncs.io/fearlessfunk) · [NCS 条款](https://ncs.io/usage-policy) | 免版税高燃 Phonk、闪回开场、币圈/高频连击 |
| `mortals` | Mortals (feat. Laura Brehm) | Warriyo | `outro` 巅峰落幕 | 113 | 3:48 | 4 段 | [NCS](https://ncs.io/mortals) · [NCS 条款](https://ncs.io/usage-policy) | 史诗铜管+陷阱鼓点，0:49 王者加冕契合榜单揭晓 |
| `royalty` | Royalty | Egzod, Maestro Chives & Neoni | `outro` 巅峰落幕 | 160 | 3:44 | 4 段 | [NCS](https://ncs.io/royalty) · [NCS 条款](https://ncs.io/usage-policy) | 暗黑弦乐霸气副歌，1:27 蓄力直冲王者登顶 |
| `heroes-tonight` | Heroes Tonight (feat. Johnning) | Janji | `outro` 巅峰落幕 | 128 | 3:28 | 4 段 | [NCS](https://ncs.io/heroestonight) · [NCS 条款](https://ncs.io/usage-policy) | 英雄凯旋 Progressive House，1:03 荣耀副歌落幕 |
| `invincible` | Invincible | DEAF KEV | `outro` 巅峰落幕 | 100 | 4:40 | 4 段 | [NCS](https://ncs.io/invincible) · [NCS 条款](https://ncs.io/usage-policy) | Glitch Hop 核爆神曲，2:25 满格能量揭晓榜首 |
| `symbolism` | Symbolism | Electro-Light | `outro` 巅峰落幕 | 170 | 4:53 | 4 段 | [NCS](https://ncs.io/symbolism) · [NCS 条款](https://ncs.io/usage-policy) | 170 BPM 高燃电音图腾，1:58 拉升引爆 2:02 Drop |

### 其他常用免版税检索渠道

| 渠道 | 常见许可 | 擅长风格 | 使用说明 |
| --- | --- | --- | --- |
| [OpenGameArt.org](https://opengameart.org/art-search-advanced?field_art_type_tid[]=12&field_art_licenses_tid[]=4) | CC0 1.0（免署名） / CC BY | 赛博电子、Synthwave、史诗管弦 | 适合命令行检索直链下载，优先选 CC0 零版权顾虑 |
| [Wikimedia Commons Audio](https://commons.wikimedia.org/wiki/Category:Audio_files_of_music) | CC0 / CC BY / CC BY-SA | 古典史诗、电子、公有领域交响 | 支持 MediaWiki API 按音频类型搜索与核对许可 |
| [Incompetech (Kevin MacLeod)](https://incompetech.com/music/royalty-free/) | CC BY 4.0 | 稳健电子、史诗电影配乐（如 `Voltaic`、`Cipher`） | 发布须署名作者与 CC BY 4.0 链接 |
| [Pixabay Music](https://pixabay.com/music/) | Pixabay License | 史诗管弦、EDM、Phonk | 确认无 Content ID 且允许对应发布场景 |

---

## 三、每首歌建议的 `catalogue` 配置模板

将用户或自己下载好的音频转码为 `.m4a` 放到 `<SKILL_DIR>/assets/rhythm/music/<id>.m4a`（例如 `unity.m4a`、`sky-high.m4a`），并把对应曲目条目粘贴进 `<SKILL_DIR>/assets/rhythm/catalogue.json` 的 `"music"` 字段即可：

- **本地工作台自动热加载**（无需重启服务），右侧「音乐池 → 曲库」会立即出现分类筛选、BPM、时长与精选切段下拉菜单；
- **命令行可直接按 ID 调用**（如 `--music xenogenesis,unity,mortals`），引擎会自动采用下方精选 `category` 与 `sections`（含 `crown: true` 榜单加冕段）。
- 若不挂载曲库、直接传本地路径（`--music ./unity.m4a`），也可直接参考下方 `sections` 的 `from` / `duration` 作为 `--clip-start` 与 `--duration` 参数。

### 1. 高燃电音（`edm`）

```json
{
  "xenogenesis": {
    "recommended": true,
    "category": "edm",
    "bpm": 145,
    "name": "Xenogenesis",
    "artist": "TheFatRat",
    "url": "https://www.thefatrat.com/release/xenogenesis",
    "seconds": 233.379,
    "license": "TheFatRat 官网使用条款",
    "licenseUrl": "https://www.thefatrat.com/terms-and-conditions",
    "sections": [
      { "id": "sec-1", "index": 1, "label": "前奏起势", "mood": "intro", "from": 52.18, "to": 82.75, "duration": 30.57, "energy": 0.896 },
      { "id": "sec-2", "index": 2, "label": "主高潮爆发", "mood": "climax", "from": 82.75, "to": 107.58, "duration": 24.83, "energy": 0.823 },
      { "id": "sec-3", "index": 3, "label": "主高潮爆发", "mood": "climax", "from": 109.24, "to": 137.38, "duration": 28.14, "energy": 0.899 },
      { "id": "sec-4", "index": 4, "label": "终章收尾", "mood": "outro", "from": 184.61, "to": 218.9, "duration": 34.29, "energy": 0.88 }
    ]
  },
  "unity": {
    "recommended": true,
    "category": "edm",
    "bpm": 105,
    "name": "Unity",
    "artist": "TheFatRat",
    "url": "https://www.newgrounds.com/audio/listen/621134",
    "seconds": 249.286,
    "license": "CC BY 3.0",
    "licenseUrl": "https://creativecommons.org/licenses/by/3.0/",
    "sections": [
      { "id": "sec-1", "index": 1, "label": "前奏起势", "mood": "intro", "from": 41.28, "to": 64.14, "duration": 22.86, "energy": 0.904 },
      { "id": "sec-2", "index": 2, "label": "主高潮爆发", "mood": "climax", "from": 64.14, "to": 100.71, "duration": 36.57, "energy": 0.922 },
      { "id": "sec-3", "index": 3, "label": "主高潮爆发", "mood": "climax", "from": 82.43, "to": 119.0, "duration": 36.57, "energy": 0.945 },
      { "id": "sec-4", "index": 4, "label": "尾声冲刺", "mood": "outro", "from": 162.43, "to": 210.43, "duration": 48.0, "energy": 0.864 }
    ]
  },
  "monody": {
    "recommended": true,
    "category": "edm",
    "bpm": 107,
    "name": "Monody (feat. Laura Brehm)",
    "artist": "TheFatRat",
    "url": "https://www.thefatrat.com/release/monody",
    "seconds": 290.467,
    "license": "TheFatRat 官网使用条款",
    "licenseUrl": "https://www.thefatrat.com/terms-and-conditions",
    "sections": [
      { "id": "sec-1", "index": 1, "label": "前奏起势", "mood": "intro", "from": 49.35, "to": 89.72, "duration": 40.37, "energy": 0.913 },
      { "id": "sec-2", "index": 2, "label": "主高潮爆发", "mood": "climax", "from": 89.72, "to": 123.36, "duration": 33.64, "energy": 0.919 },
      { "id": "sec-3", "index": 3, "label": "主高潮爆发", "mood": "climax", "from": 125.61, "to": 159.25, "duration": 33.64, "energy": 0.96 },
      { "id": "sec-4", "index": 4, "label": "主高潮爆发", "mood": "climax", "from": 222.06, "to": 262.43, "duration": 40.37, "energy": 0.916 },
      { "id": "sec-5", "index": 5, "label": "终章收尾", "mood": "outro", "from": 244.49, "to": 286.87, "duration": 42.38, "energy": 0.871 }
    ]
  },
  "sky-high": {
    "recommended": true,
    "category": "edm",
    "bpm": 128,
    "name": "Sky High",
    "artist": "Elektronomia",
    "url": "https://ncs.io/skyhigh",
    "seconds": 236.255,
    "license": "NCS 免费创作者使用条款",
    "licenseUrl": "https://ncs.io/usage-policy",
    "sections": [
      { "id": "sec-1", "index": 1, "label": "前奏起势", "mood": "intro", "from": 41.24, "to": 76.87, "duration": 35.63, "energy": 0.893 },
      { "id": "sec-2", "index": 2, "label": "主高潮爆发", "mood": "climax", "from": 93.75, "to": 129.38, "duration": 35.63, "energy": 0.896 },
      { "id": "sec-3", "index": 3, "label": "中段推进", "mood": "climax", "from": 133.13, "to": 163.13, "duration": 30.0, "energy": 0.592 },
      { "id": "sec-4", "index": 4, "label": "主高潮爆发", "mood": "climax", "from": 148.13, "to": 181.88, "duration": 33.75, "energy": 0.829 },
      { "id": "sec-5", "index": 5, "label": "终章收尾", "mood": "outro", "from": 185.63, "to": 221.26, "duration": 35.63, "energy": 0.904 }
    ]
  }
}
```

### 2. 强拍卡点（`phonk`）

```json
{
  "fearless-funk": {
    "recommended": true,
    "category": "phonk",
    "bpm": 130,
    "name": "Fearless Funk",
    "artist": "Lost Sky & LXNGVX",
    "url": "https://ncs.io/fearlessfunk",
    "seconds": 138.462,
    "license": "NCS 免费创作者使用条款",
    "licenseUrl": "https://ncs.io/usage-policy",
    "sections": [
      { "id": "sec-1", "index": 1, "label": "前奏起势", "mood": "buildup", "from": 25.15, "to": 59.3, "duration": 34.15, "energy": 0.975 },
      { "id": "sec-2", "index": 2, "label": "终章收尾", "mood": "outro", "from": 99.11, "to": 133.15, "duration": 34.04, "energy": 0.971 }
    ]
  }
}
```

### 3. 巅峰落幕（`outro`）

```json
{
  "mortals": {
    "recommended": true,
    "category": "outro",
    "bpm": 113,
    "name": "Mortals (feat. Laura Brehm)",
    "artist": "Warriyo",
    "url": "https://ncs.io/mortals",
    "seconds": 228.345,
    "license": "NCS 免费创作者使用条款",
    "licenseUrl": "https://ncs.io/usage-policy",
    "edit": "史诗铜管与陷阱鼓点爆发，0:49 王者加冕高潮完美契合榜单揭晓",
    "sections": [
      { "id": "sec-1", "index": 1, "label": "开篇推进", "mood": "intro", "from": 24.34, "to": 38.74, "duration": 14.4, "energy": 0.656 },
      { "id": "sec-2", "index": 2, "label": "王者加冕爆发", "mood": "climax", "from": 49.41, "to": 85.67, "duration": 36.26, "energy": 0.897, "crown": true },
      { "id": "sec-3", "index": 3, "label": "终极副歌狂潮", "mood": "climax", "from": 151.55, "to": 188.0, "duration": 36.45, "energy": 0.884 },
      { "id": "sec-4", "index": 4, "label": "高燃尾声冲刺", "mood": "outro", "from": 181.91, "to": 224.41, "duration": 42.5, "energy": 0.884 }
    ]
  },
  "royalty": {
    "recommended": true,
    "category": "outro",
    "bpm": 160,
    "name": "Royalty",
    "artist": "Egzod, Maestro Chives & Neoni",
    "url": "https://ncs.io/royalty",
    "seconds": 223.539,
    "license": "NCS 免费创作者使用条款",
    "licenseUrl": "https://ncs.io/usage-policy",
    "edit": "弦乐暗黑女声加冕神曲，1:27 蓄力直冲 1:36 Royalty 霸气副歌",
    "sections": [
      { "id": "sec-1", "index": 1, "label": "开篇起势", "mood": "intro", "from": 27.03, "to": 49.53, "duration": 22.5, "energy": 0.639 },
      { "id": "sec-2", "index": 2, "label": "王者加冕爆发", "mood": "climax", "from": 87.01, "to": 120.03, "duration": 33.02, "energy": 0.88, "crown": true },
      { "id": "sec-3", "index": 3, "label": "二次高潮冲顶", "mood": "climax", "from": 169.52, "to": 205.52, "duration": 36.0, "energy": 0.86 },
      { "id": "sec-4", "index": 4, "label": "终章燃情收尾", "mood": "outro", "from": 186.02, "to": 219.52, "duration": 33.5, "energy": 0.78 }
    ]
  },
  "heroes-tonight": {
    "recommended": true,
    "category": "outro",
    "bpm": 128,
    "name": "Heroes Tonight (feat. Johnning)",
    "artist": "Janji",
    "url": "https://ncs.io/heroestonight",
    "seconds": 208.144,
    "license": "NCS 免费创作者使用条款",
    "licenseUrl": "https://ncs.io/usage-policy",
    "edit": "128 BPM 英雄凯旋 Progressive House，1:03 蓄力拉爆荣耀副歌",
    "sections": [
      { "id": "sec-1", "index": 1, "label": "人声蓄力起势", "mood": "buildup", "from": 52.51, "to": 82.04, "duration": 29.53, "energy": 0.8 },
      { "id": "sec-2", "index": 2, "label": "王者加冕爆发", "mood": "climax", "from": 63.01, "to": 97.5, "duration": 34.49, "energy": 0.89, "crown": true },
      { "id": "sec-3", "index": 3, "label": "终极副歌冲刺", "mood": "climax", "from": 138.0, "to": 172.97, "duration": 34.97, "energy": 0.9 },
      { "id": "sec-4", "index": 4, "label": "终章凯旋落幕", "mood": "outro", "from": 157.5, "to": 187.5, "duration": 30.0, "energy": 0.86 }
    ]
  },
  "invincible": {
    "recommended": true,
    "category": "outro",
    "bpm": 100,
    "name": "Invincible",
    "artist": "DEAF KEV",
    "url": "https://ncs.io/invincible",
    "seconds": 279.615,
    "license": "NCS 免费创作者使用条款",
    "licenseUrl": "https://ncs.io/usage-policy",
    "edit": "重拍 Glitch Hop 核爆神曲，2:25 满格能量冲顶揭晓榜首",
    "sections": [
      { "id": "sec-1", "index": 1, "label": "开篇高能推进", "mood": "intro", "from": 10.79, "to": 51.59, "duration": 40.8, "energy": 0.879 },
      { "id": "sec-2", "index": 2, "label": "中段电音爆发", "mood": "climax", "from": 92.39, "to": 128.4, "duration": 36.01, "energy": 0.856 },
      { "id": "sec-3", "index": 3, "label": "王者加冕爆发", "mood": "climax", "from": 145.19, "to": 186.0, "duration": 40.81, "energy": 0.945, "crown": true },
      { "id": "sec-4", "index": 4, "label": "终章强拍收尾", "mood": "outro", "from": 204.0, "to": 241.19, "duration": 37.19, "energy": 0.887 }
    ]
  },
  "symbolism": {
    "recommended": true,
    "category": "outro",
    "bpm": 170,
    "name": "Symbolism",
    "artist": "Electro-Light",
    "url": "https://ncs.io/symbolism",
    "seconds": 293.315,
    "license": "NCS 免费创作者使用条款",
    "licenseUrl": "https://ncs.io/usage-policy",
    "edit": "170 BPM 高燃电音图腾，1:58 蓄力拉升引爆 2:02 经典 Drop",
    "sections": [
      { "id": "sec-1", "index": 1, "label": "高能电音推进", "mood": "buildup", "from": 90.01, "to": 122.83, "duration": 32.82, "energy": 0.82 },
      { "id": "sec-2", "index": 2, "label": "王者加冕爆发", "mood": "climax", "from": 118.25, "to": 152.0, "duration": 33.75, "energy": 0.88, "crown": true },
      { "id": "sec-3", "index": 3, "label": "二次冲顶爆发", "mood": "climax", "from": 202.95, "to": 235.0, "duration": 32.05, "energy": 0.87 },
      { "id": "sec-4", "index": 4, "label": "终章燃点收尾", "mood": "outro", "from": 224.48, "to": 255.19, "duration": 30.71, "energy": 0.85 }
    ]
  }
}
```

---

## 四、分析任意本地音频（`rhythm.py moods`）

拿到任意本地音频后，运行 `moods` 可立即透视 BPM、调性（`key`）、情绪区间（`calm` / `buildup` / `climax` / `breakdown` / `outro`）与转折地标（`drop` / `buildup_start` / `breakdown`）：

```bash
<SKILL_DIR>/.venv/bin/python <SKILL_DIR>/scripts/rhythm.py moods ./song.mp3 --json
```

- **短视频选段**：优先使用第三节精选段落的 `from`/`duration`，或从 `buildup:1` 前 4–6 秒 / `drop:1` 前 2–4 秒切入（`--clip-start` + `--duration`）。
- **多曲长片**：省略 `--duration` 并逗号传入多首本地音乐（`--music a.m4a,b.m4a,c.m4a`），引擎按章节情绪自动选段并在小节首拍无缝拼接。

---

## 五、内置基础音效授权说明

`assets/hype/sfx/` 中的 6 条基础碰撞/转场采样（`air.wav`、`crunch.wav`、`glitch.wav`、`metal.wav`、`punch.wav`、`rumble.wav`）来自 [Kenney](https://kenney.nl/assets)（Sci-fi / Impact / Interface Sounds），采用 [CC0 1.0](https://creativecommons.org/publicdomain/zero/1.0/) 公共领域许可，可免署名自由使用。

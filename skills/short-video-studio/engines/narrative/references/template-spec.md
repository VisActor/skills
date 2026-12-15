> 模版 id 对照：`philosophy-term` → `concept-explainer`，`wechat-eq` → `chat-simulation`，`mbti-ranking` → `pyramid-ranking`。三者都是通用形式：哲学/MBTI/恋爱只是示例题材。界面固定用语可通过 `introLead`、`subtextLabel`、`scoreLabel`、`inputPlaceholder`、`outroTitle`、`introBadge`、`introSub`、`pyramidTitle`、`pyramidCta` 改写；`pyramid-ranking` 的 `pyramidOrder` 支持任意 3–21 项，`topItems[].code` 可写任意名称，`avatar` 可省略。
> **黄金 2 秒片头铁律**：`hookSpoken`（或 `philosophy-term` 第一句）严格控制在 **8–15 字（≤ 2.2 秒）**，直接抛问题进正片第一轮，禁止长篇铺垫导致片头拖沓。全引擎采用严格双音色 `edge-tts` 体系（`philosophy-term` 默认官方女声 `en-US-AvaMultilingualNeural` `+10% / +0Hz`，`wechat-eq` / `mbti-ranking` 默认官方男声 `zh-CN-YunxiNeural` `+8% / +0Hz`）。
> **字幕与旁白严格一致**：`philosophy-term` 每句 `html` 的纯文本必须与 `spoken` 逐字一致，只允许添加 `<span class='hl'>` 高亮与 `<br>` 换行；若文本不一致，编译器会自动回落为 `spoken` 原文显示。

# 心理成长与哲学认知视频模板规范（`template-spec.md`）

## 1. 画布与纵向安全分区（1080 × 1920）

为彻底避免头像、图解与字幕相互遮挡，画布严格划分为五个不重叠纵向区域：

- **顶部档案栏（`y = 86..140`）**：系列期号（如 `一天一个哲学名词 · NO.01`）与流派/年份纪年（如 `EXISTENTIALISM · 1945`）。
- **肖像与星盘主舞台（`y = 185..810`）**：居中 `470×600` 黑白档案肖像 + 四角金边取景框 + 背后 `800×800` 双层反向旋转神圣几何星盘光环；首幕支持 `left / focus / right` 三张肖像横向平滑移入聚焦。
- **人物署名栏（`y = 832..880`）**：思想家/心理学家中英文姓名与生卒年。
- **动态概念图解区（`y = 905..1240`）**：随旁白段落按需切换三套内置 SVG 动态图解组件（`proposition`、`contrast`、`constellation`）。
- **双色宋体字幕带（`y = 1285..1540`）**：居中 `54px` 宋体，象牙白正文配暖金发光关键词 `<span class="hl">...</span>`。
- **底部进度与时间码（`y = 1760..1815`）**：暖金细进度条 + `00:00 / 00:25` 等宽时间码。

---

## 2. 配方 JSON 字段结构

```json
{
  "mechanism": "philosophy-term",
  "episodeTag": "一天一个哲学名词 · NO.01",
  "eraCode": "EXISTENTIALISM · 1945",
  "term": "存在先于本质",
  "termForeign": "L'existence précède l'essence",
  "thinker": "让-保罗·萨特",
  "thinkerYears": "Jean-Paul Sartre · 1905–1980",
  "theme": "gold",
  "bgmBpm": 88,
  "ttsRate": "+14%",
  "portraits": {
    "left": "assets/nietzsche.jpg",
    "focus": "assets/sartre.jpg",
    "right": "assets/camus.jpg"
  },
  "diagrams": {
    "proposition": {
      "leftCn": "存在",
      "leftEn": "Existence",
      "relation": "先于 · 决定",
      "rightCn": "本质",
      "rightEn": "Essence",
      "motto": "L'existence précède l'essence"
    },
    "contrast": {
      "leftTitle": "器物 · 剪刀",
      "leftFormula": "先有图纸 ──▶ 后被制造",
      "leftTag": "本质先于存在（宿命锁定）",
      "rightTitle": "人类 · 主体",
      "rightFormula": "先降生世界 ──▶ 后自我定义",
      "rightTag": "存在先于本质（绝对自由）"
    },
    "constellation": {
      "nodes": ["抛入世界", "每一次选择", "承担行动", "自我本质（行动总和）"]
    }
  },
  "nextEpisode": {
    "no": "NO.02",
    "term": "荒诞",
    "en": "THE ABSURD · ALBERT CAMUS"
  },
  "lines": [
    {
      "spoken": "一天一个哲学名词，今天我们要学的是：存在先于本质。",
      "html": "一天一个哲学名词<br>今天我们要学的是：<span class='hl'>存在先于本质</span>",
      "isIntro": true,
      "sfx": "ding",
      "pulse": true
    },
    {
      "spoken": "十九世纪末以后，传统哲学对固定本质的信仰开始动摇。",
      "html": "十九世纪末以后<br>传统对<span class='hl'>固定本质</span>的信仰开始动摇",
      "diagram": "none"
    },
    {
      "spoken": "萨特提出了他的核心命题：存在先于本质。",
      "html": "<span class='hl'>萨特</span>提出了他的核心命题：<br><span class='hl'>存在先于本质</span>",
      "diagram": "proposition",
      "sfx": "ding",
      "pulse": true
    },
    {
      "spoken": "一把剪刀在被造出来之前，用途就已经被定义好了。",
      "html": "一把剪刀在被造出来之前<br><span class='hl'>用途就已经被定义好了</span>",
      "diagram": "contrast-left",
      "sfx": "pop"
    },
    {
      "spoken": "但人不一样，人先是被抛入这个世界，",
      "html": "但人不一样<br>人先是<span class='hl'>被抛入这个世界</span>",
      "diagram": "contrast-right",
      "sfx": "pop"
    },
    {
      "spoken": "随后才用每一次选择，亲手雕刻出自己是谁。",
      "html": "随后才用<span class='hl'>每一次选择</span><br>亲手雕刻出自己是谁",
      "diagram": "constellation-1",
      "sfx": "whoosh"
    },
    {
      "spoken": "简单地说，人生没有预设剧本，你就是你行动的总和。",
      "html": "简单地说，人生<span class='hl'>没有预设剧本</span><br>你就是<span class='hl'>你行动的总和</span>",
      "diagram": "constellation-2",
      "sfx": "ding",
      "pulse": true
    },
    {
      "spoken": "下一期我们讲：荒诞。",
      "html": "下一期我们讲：<span class='hl'>荒诞</span>",
      "isOutro": true,
      "sfx": "ding",
      "pulse": true
    }
  ]
}
```

## 3. 内置特效与音效映射

- `pulse: true`：在该句起点触发 Canvas 双层金色扩散震荡波纹。
- `sfx`：支持 `"whoosh"`（转场/连线滑出）、`"pop"`（对比卡弹出）、`"ding"`（核心命题与悬念落点），均绑定 `assets/audio/` 内置 CC0 WAV。
- `diagram`：
  - `"proposition"`：展开核心命题推导框与动态箭头；
  - `"contrast-left"` / `"contrast-right"`：依次点亮二元对立左栏与右栏，并在右栏亮起时自动压暗左栏；
  - `"constellation-1"` / `"constellation-2"`：分两阶段绘制四节点演进路径并点亮终点主星。


---

## 4. 机制二：`wechat-eq`（仿真微信高情商回复拆解 · `960 × 1280` 3:4）

面向两性沟通、职场回话、边界感反击等高频社交选题：

- **仿真微信聊天窗（`y = 40..1240`）**：顶部状态栏与联系人昵称、时间戳、来信白底气泡 + 可选表情包贴纸（`incomingSticker`）。
- **多轮回复对决区（清爽单弹窗设计）**：每轮除聊天消息外**只保留 1 枚黄色话术分类胶囊**（`badge` + 内嵌好感度/效果分值 `score`，踩雷款自动切红底）→ 右侧微信绿底回复气泡（`reply`）→ 左侧对方即时反应气泡（`theirReaction`）。**严禁叠加第二张暗色底部潜台词弹窗**，避免画面弹窗过多遮挡聊天体验（如需补充思路请直接融入旁白 `spoken`）。
- **结尾公式汇总卡**：一屏汇总全部话术类型与回复金句，提升收藏率。

```json
{
  "mechanism": "wechat-eq",
  "contactName": "Crush",
  "chatTime": "上午 10:42",
  "incomingText": "刚睡醒～",
  "incomingSticker": "assets/sleepy_cat.jpg",
  "hookSpoken": "暗恋对象发刚睡醒，高情商这三种回法直接把氛围拉满！",
  "rounds": [
    {
      "badge": "第一种：暧昧拉扯型",
      "tone": "good",
      "reply": "巧了，我也在床上呢，咋没看见你？",
      "theirReaction": "哈哈哈讨厌，你在想什么呢！",
      "subtext": "用错位空间感制造无伤大雅的小暧昧，瞬间激活情绪波动。",
      "score": "+45",
      "spoken": "第一种，暧昧拉扯型：巧了，我也在床上呢，咋没看见你？"
    }
  ],
  "outroTitle": "高情商回话 3 招公式 · 建议收藏",
  "outroSpoken": "少说教多接情绪，收藏起来下次直接抄作业！"
}
```

---

## 5. 机制三：`mbti-ranking`（MBTI 16 型人格排行与金字塔全榜 · `1080 × 1080` 1:1）

面向 MBTI 16 型人格特质盘点、依恋类型与性格测试互动榜单：

- **深紫星芒聚光灯舞台**：Canvas 旋转聚光灯束 + 星空微粒背景，开场大字问题钩子弹入。
- **TOP 5 角色领奖台倒数（NO.5 → NO.1）**：居中几何角色立绘卡 + 四字母人格代码 + 排名勋章胶囊 + 底部毛玻璃性格反差解析卡，榜首叠加皇冠加冕动效。
- **片尾 16 型五层金字塔全榜**：按 `1 + 2 + 3 + 4 + 6 = 16` 逐层点亮完整 16 型人格排名，引导观众暂停对号入座。

```json
{
  "mechanism": "mbti-ranking",
  "questionTitle": "MBTI里哪个人格最吸引异性？",
  "hookSpoken": "十六型人格里，到底哪个人格天生最吸引异性？",
  "topItems": [
    {
      "rank": 1,
      "code": "ENTP",
      "nickname": "辩论家 · 智力性感之王",
      "dims": "幽默风趣 × 推拉高手 × 灵魂共振",
      "reason": "能接住所有奇思妙想，三分坏笑七分清醒的顶级拉扯感",
      "color": "#facc15",
      "avatar": "assets/mbti_entp.jpg",
      "spoken": "第一名，ENTP！幽默与高智并存的推拉天花板！"
    }
  ],
  "pyramidOrder": [
    "ENTP",
    "ISTP", "INTJ",
    "ENFP", "INFJ", "ENTJ",
    "ENFJ", "INTP", "ISFP", "ESTP",
    "INFP", "ESFP", "ISFJ", "ESFJ", "ESTJ", "ISTJ"
  ],
  "pyramidSpoken": "完整十六型人格金字塔都在这张图里了，暂停看看你的MBTI排第几层？",
  "pyramidCta": "你的 MBTI 在第几层？评论区对号入座！"
}
```

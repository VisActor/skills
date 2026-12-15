> 本文件是 `short-video-studio` 的 **narrative** 引擎说明。路由与模版选择以上层 [SKILL.md](../../SKILL.md) 和 [模版目录](../../references/template-catalog.md) 为准；下文保留引擎的原始制作细节，其中的题材举例只是示例，模版本身按展现形式通用（强绑定类除外）。

| 模版 id | 名称 | 引擎机制 |
| :-- | :-- | :-- |
| `concept-explainer` | 概念词条图解 | `philosophy-term` |
| `chat-simulation` | 仿真聊天回话 | `wechat-eq` |
| `pyramid-ranking` | 聚光灯倒数 + 金字塔全榜 | `mbti-ranking` |

# 心理成长与哲学认知视频制作（v1.0 纯模板动态特效引擎）

面向「一天一个哲学名词解释」「每天一个心理学效应」「认知与个人成长拆解」等知识型短视频场景。全流程**零额外文生视频模型依赖**，仅需 1–3 张静态人物黑白肖像（或概念配图）与结构化 JSON 配方，即可通过 HTML5 Canvas + SVG 路径动画 + GSAP 时间轴 + 自动配音 + 本地合成钢琴混响 BGM 生成完整成片。

## 核心设计原则

1. **纯模板确定性生成**：禁止切到文生视频模型生成不可控画面；全部镜头、粒子光影、几何星盘、概念图解均由 `window.__seek(t)` 逐帧确定性驱动。
2. **黄金 2 秒片头与结尾悬念**：
   - **片头（≤ 2 秒）**：开场第一句（`hookSpoken` / 首句 `spoken`）严格控制在 **8–15 字（≤ 2.2 秒）**，直奔痛点或本期词条，绝不写长段铺垫，确保 3 秒内进入正片第一轮/第一张核心图解；
   - **结尾（最后 1.5–2.5s）**：以「下一期我们讲：XXX」悬念预告卡或速查卡收尾，提升完播与收藏率。
3. **必须带完整旁白配音（严格双音色 `edge-tts` 链 + 自然气口，严禁静音占位交付）**：`concept-explainer`（哲学/概念图解，默认女声 `en-US-AvaMultilingualNeural` `+6% / +0Hz`）、`chat-simulation`、`pyramid-ranking`（默认男声 `zh-CN-YunxiNeural` `+2% / +0Hz`）均须通过 `--tts auto` 合成完整逐句旁白；**除非用户明确要求静音视频，严禁使用 `--tts none` 交付无旁白成片**。编译器完整保留句中停顿并在句间自动预留 `0.32~0.42s` 自然气口。
4. **随文动态图解（拒绝中段静态站桩）**：肖像定焦后，中景图解区随论证逻辑依次切换参数化 SVG 图解，让每一句抽象概念都有具象视觉锚点。

## 内容路由表

先读 [模板与字段规范](references/template-spec.md)，按选题原型选择 `mechanism`：

| 选题原型 | 默认机制 (`mechanism`) | 组合的底层视觉与特效组件 | 声音与配乐策略 |
| :--- | :--- | :--- | :--- |
| **一天一个哲学名词解释 / 心理学效应**（如「存在先于本质」「荒诞」「德西效应」） | **`philosophy-term`** | 默认 `1080×1440`（3:4 竖屏，可选 `9:16`）炭黑斜纹石板底 + 丁达尔体积光与金粉粒子 + 肖像横向时间轴滑入 + 反向旋转星盘光环 + `proposition` / `contrast` / `constellation` 三段动态 SVG 图解 + 西西弗斯线描下期预告卡 | 必带旁白配音（`--tts auto`：官方女声 `en-US-AvaMultilingualNeural` `+10% / +0Hz`，可切男声 `zh-CN-YunxiNeural`）+ 88 BPM 新古典钢琴混响 BGM + `whoosh/pop/ding/paper-turn` 拟音 |
| **高情商微信聊天复盘 / 社交潜台词拆解**（如「crush发刚睡醒怎么回」「职场高情商拒绝」） | **`wechat-eq`** | `960×1280`（3:4 竖屏）仿真微信聊天界面 + 来信气泡/表情包 + 每轮仅保留 1 枚黄色话术类型胶囊（内嵌加减分标签，默认去掉冗余第二弹窗）+ 绿气泡回复与「对方正在输入…」反应 + 结尾话术速查表 | 活力口播配音 + 内置 `Cold Funk` 轻律动铺底 + 消息气泡 `pop/ding/click` 拟音 |
| **MBTI 16型人格特质排行 / 性格图鉴**（如「MBTI哪个人格最吸引异性」「内核最稳MBTI排行」） | **`mbti-ranking`** | 默认 `1080×1440`（3:4 竖屏，可选 `1:1`/`9:16`）深紫星空聚光灯舞台 + 16Personalities 经典几何角色立绘 + 3D 台阶领奖台倒数（NO.5 → NO.1 皇冠加冕）+ 片尾 **16 型人格五层金字塔全榜**逐层点亮 | 快节奏口播 + `Cold Funk` 律动 BGM + 晋级揭晓 `whoosh/pop/ding` 拟音 |

## 快速构建与渲染

1. 按 [模板与字段规范](references/template-spec.md) 编写配方 JSON（可参考 [examples/existentialism-spec.json](examples/existentialism-spec.json)），并将所需的 1–3 张静态肖像放入素材目录。
2. 运行内置编译器生成完整的 HyperFrames HTML 工程与混音母带 `assets/audio.wav`：

```bash
python3 scripts/prepare_video.py examples/existentialism-spec.json --out ./output-project --tts auto --install --render
```

- `--tts auto`：按工坊严格双音色 `edge-tts` 链自动合成旁白（女声 `en-US-AvaMultilingualNeural` `+10% / +0Hz` / 男声 `zh-CN-YunxiNeural` `+8% / +0Hz`）；**禁止使用 `--tts none` 交付无旁白视频**。
- `--install`：安装或软链本地 `hyperframes` 与 `gsap` 运行时依赖。
- `--render`：直接导出 `film.mp4`（默认竖屏 3:4 `1080×1440`，`wechat-eq` `960×1280`，30fps；用户明确指定时支持 `9:16` / `1:1`）。

## 交付物规范

交付有声成片 `film.mp4`、可独立预览与二次编辑的 `index.html`、结构化配方 `spec.json` 以及内置音效署名 `assets/audio/SFX-CREDITS.md`。所有修改均在配方 JSON 或模板脚本层重编译，不覆盖用户无关目录。

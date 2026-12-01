# HTML制作与交付（文案优先＋功能页）

用户输入仍是主题或照片；以下JSON由宿主在本次工作目录填写，用户不必填简报。先按[穿搭文案方法](copywriting.md)核对素材、写完整正文并保存，再据文案写 `pages`。新入口不要求选固定 content_template，不要求文章以推荐合集形式开头。

## 制作文件

```json
{
  "copy": {
    "title": "🧥这套造型，先看配色和层次",
    "title_alternatives": ["灰蓝穿搭的两个观察点", "基础色怎么搭出层次"],
    "sections": [
      {"id":"opening","text":"基础色穿在一起，怎么才不显得平？🧥\n\n先看颜色深浅，再看衣服叠在哪儿，这套就能拆开看。"},
      {"id":"details","text":"🤍 先让浅色内搭露出来\n灰色上衣里面留一点浅色，明暗就分开了。\n\n鞋包先别急着加新颜色，看看能不能呼应衣服里已有的颜色 👜"},
      {"id":"method","text":"💡 可以记住这个顺序：先理清基础色，再用一两个细节呼应，不必每处都抢眼。"},
      {"id":"question","text":"👇 你搭衣服时，更常从上装还是鞋包开始？","on_images":false}
    ],
    "hashtags":["穿搭拆解","基础款穿搭"]
  },
  "narrative_structure": "overview_breakdown",
  "design": {"paper":"#F8F6EF","ink":"#202524","accent":"#35626A","background":"grid"},
  "pages": [{
    "id":"look-overview", "type":"overview", "variant":"stack",
    "title":"造型先看整体", "dek":"读者场景与本篇问题",
    "stages":["overview"], "copy_refs":["opening"],
    "looks":[{"image":"photo-1","name":"灰蓝搭配","text":"用深浅关系建立层次。"}]
  },{
    "id":"look-details", "type":"breakdown", "variant":"grid",
    "title":"把层次拆开看", "stages":["items","summary"], "copy_refs":["details","method"],
    "hero":"photo-1", "look_id":"look-1",
    "items":[{"name":"灰色上衣","text":"大面积基础色，不叠加额外重点。"}],
    "notes":[{"heading":"可以借鉴","text":"先找深浅区别，再决定用哪些配饰。"}]
  }],
  "sources":[{"id":"photo-1","file":"assets/look.png","kind":"user","presentation":"cutout","processing":"用户提供的透明人物图"}]
}
```

新作使用 `scripts/build.py --new-post --input post.json --output build`。在 design.style 选 style_one 或 style_two，整篇继承色盘和功能页设计。手账使用[手账功能页](outfit-journal.md)与现场照片。两种风格普通造型的 `design.layout_intent` 为 `subject`，总览和拆解的缺省页型分别为 `stack`、`grid`，主图使用经过透明度校验的人物。按用户的照片版式要求选 `photo`；场景本身有叙事作用时选 `context`。标注和对比页按自身用途保留所需原图。成品的 `build.json` 记录模块标识、版本、视觉意图与各页实际变体。

`narrative_structure`可省略；指定时必须用六种全局ID之一，并用每页`stages`覆盖全部阶段，顺序一致。阶段可以连续合并/重复。新作没有独立总结页，末段的建议、检查或边界并入最后一张内容页 notes 或发布正文。旧含总结页的工程可按旧构建命令重导；不要将其当作新作模板。按[本篇风格选择](template-selection.md)明确 `design.style` 后，运行 `python3 scripts/functional_pages.py --route overview_breakdown --style <已选风格>` 查看结构建议；它不替 AI 选风格。新作构建使用 `--new-post`。

## 文案源文件与映射

先把`copy`对象独立保存为`copy.json`，可在没有图片文件、没有浏览器的情况下保存审阅稿：

```bash
python3 scripts/post_copy.py --input /work/copy.json --output /work/draft
```

它保留宿主已经写好的文案并检查格式，输出标题、正文、文案JSON及可读HTML，不代替模型写作。宿主随后将同一份文案放入`post.json.copy`，准备图片和逐页内容，再构建。默认自行完成初稿和图文；用户明确要求先审文案时才停在审阅阶段。

- `copy.title`是最终发布标题；`title_alternatives`可选，默认两个有差异的备选。
- `copy.sections`按发布顺序排列，每项`id/text`。正文按这些段落原样组合；ID是内部关联，不出现在发布稿。一个段落可带换行。`on_images:false`适合结尾提问等无需专门配图的内容，默认true。
- 每页`copy_refs`引用一个或多个段落。一个段落可以跨页；需要配图的段落必须得到覆盖。它检查关联与覆盖，不证明缩句后的语义和图片事实正确，仍要逐页核对。
- `copy.hashtags`保存话题。根级`title/intro/hashtags`可省略；如同时填写，须与文案的标题/首段/话题一致，避免两个版本漂移。新任务不再使用根级closing另写结尾。
- `post.txt`保留完整正文，再附图片来源与话题；不再把页标题、页号、侧注机械拼成正文。`build.json`记录文案哈希及每页关联，`copy.json`随最终材料交付。该标记代表使用了文案优先协议，不能证明模型实际写作顺序或内容质量。
- 旧作品不含`copy`时仍可回放原页面稿；新创作使用本协议。旧content_template JSON不能夹带会被忽略的新文案，需迁到pages。

## 共有字段

- 使用`copy`时，发布内容以文案源文件为准。无`copy`的旧稿以根级`title/intro`回放。
- 首页未指定颜色时，`--new-post` 从[精选色盘](cover-palettes.md)抽取整套配色；手账默认只抽浅纸色。`cover_palette` 可指定 `ivory/oat/sage/mist/blush/charcoal` 或 `random`，`cover_seed` 可固定抽样。`design.cover` 支持 `paper/ink/accent`，字色会检查对比度，剪字、衬纸、横线从同一组派生；结果随工程保存。全局色用于内页，首页单独配色。
- `design`全局样式：`paper/ink/accent`六位十六进制色，`background`为`plain/stripe/grid/paper`，`body_font/display_font`为已授权字体。默认Noto Sans SC和Noto Serif SC。全组通常一致；只有用户明确做模板对照或特殊场景时给页面级`design`覆盖。
- `pages[].id/type/variant/title`必填；首页标题优先6–12字、上限14字，副标题上限28字；内页标题最多16字，`dek`最多48字；`time_label`可记录真实时间或阶段，`eyebrow`是可读栏目名。
- `notes`最多2段，各`heading`≤14字、`text`≤65字。用于原因、步骤、方法总结或边界，不是额外独立页。
- `sources`遵循[素材约定](materials.md)，图片相对JSON或用户明确提供的绝对路径。整页参考图不能标为人物/单品素材。仅文本搜图属于宿主能力，脚本不会代搜。

## 各功能页字段

| type | variant | 主要内容 |
| --- | --- | --- |
| overview | stack / collage | stack的`looks`为1–3项，collage为1–6项；每项`image/name/text`，`name`≤10字、`text`≤32字；collage可加`detail`≤45字与`cluster_titles`（每组一个、最多三组、各≤14字）。可选`takeaway`≤55字。stack需真实透明图；collage的透明人物生成轮廓剪纸，普通照片保留原背景 |
| breakdown | grid / polaroid / context | `hero`与`items`；grid1–6项，其余1–4项。每项`name`≤12字、`text`≤28字；可选`image`或`crop`。有归属标签时`look_id`必须相符 |
| annotation | arrows | `hero`与1–4个`annotations`；每项`title/text/target/label`，标题≤10字、正文≤32字 |
| comparison | side_by_side | `left/right`各有`image/label/text`；可选最多2个`criteria`，每行`dimension/left/right`；底部`notes`给适用建议 |

collage按数量排成1–3组；两人组优先使用短说明。5–6套时下方说明区变为紧凑分栏，`detail`宜省略或精简；导出会拒绝超出留白区的长注释，此时续页，不能缩成无法阅读的小字或藏掉文案。

### 堆叠的轮廓环绕文字

`overview/stack`可选`annotation_flow:contour`，每套`text`≤24字，以19–21.5px原生SVG文字沿人物外缘弯曲，造型名称仍作可读标题。`text_side:left/right`可调环绕侧；默认首套左侧，其余右侧。需要真实透明人物图。路径按实际alpha与contain后的位置计算，袖口、包袋的转折作平滑处理；不得用一条无关弧线压住服装。短说明超出路径时明确报错，须精简/换侧/续页，不截断文字。未选该项时保留周边段落。

### 拆解素材

`crop:[x,y,width,height]`使用原图归一化坐标，裁出实际存在的局部，生成前后都不改写服装。`image`可省略，用文字侧注；`crop`自动从hero取图并标“原图局部”。独立图未核实同款时标“搭配参考”；`match:same_item`必须提供`identity_evidence`，不能仅因为颜色相似就当同款。

`crop`的坐标参照是**hero文件整张画布**，不是海报坐标或去透明留白后的人物范围。透明边距很大时，可先用alpha≥16找到主体框`(x0,y0,x1,y1)`，在该框内目视选细节`(u,v,w,h)`，再换算为：

```text
[(x0+u*(x1-x0))/W, (y0+v*(y1-y0))/H,
 w*(x1-x0)/W, h*(y1-y0)/H]
```

`W/H`是原文件宽高；写入JSON的仍是整张画布坐标。每张图分别选框，不跨人物复用固定的领口/鞋子坐标。裁出后实际查看是否包含目标细节、留白是否过多，再放入两侧；换算本身不能证明选中了正确单品。来源记录该局部来自原照还是处理后的hero。

`context`必须`presentation:photo`，不能先去背景。可给原图归一化`subject_box`，宿主据此避开人物；侧边空间不足应续页。`polaroid`胶带和框为CSS，中心与两侧照片仍是独立资产。

### 原图箭头

```json
{"type":"annotation","id":"adjust","variant":"arrows","title":"可以从这两处调整",
 "hero":"original-photo","evidence_status":"proposal",
 "annotations":[{"title":"腰线位置","text":"如果希望腰线更清楚，可试着内收下摆。",
 "target":[0.48,0.55],"label":[0.04,0.28]}]}
```

`target`在**原始照片**中的0–1位置，脚本处理抠图收边和contain留白后投影到实际海报位置。`label`是海报归一化位置，x0–0.77、y0.17–0.75。箭头与文字需实看，避开脸、衣服重点和其他标签。`evidence_status:proposal`会显示尚无调整后结果；不是把AI示意说成真实改善。

### 左右对比

默认`mode:choice`，不同造型可并列，但按同样维度解释条件。若`mode:before_after`，必须`evidence_status:observed`和`same_subject_evidence`，确认真实对应原图；无后图或仅AI方案不允许声称验证成功。摄影角度、光线改变不证明服装带来体型改变。

## 构建与截图

```bash
python3 scripts/check_environment.py --browser /absolute/path/to/Chrome
python3 scripts/build.py --new-post --input /work/post.json --output /work/build
python3 scripts/export.py --html /work/build/artwork.html --output /work/export --browser /absolute/path/to/Chrome
python3 scripts/build.py --assemble /work/build --export /work/export --output /work/delivery
```

三个输出目录均用新空目录。HTML文字/照片/箭头独立，最终PNG是真实浏览器截图，不是整页AI图。保留全部逐页PNG、images.zip、title.txt、post.txt、copy.json、artwork.html、index.html、post.json与assets；copy.json仅文案优先任务产生。旧JSON仍可重建，新创作优先pages协议。

字体CDN失败时可`--font-mode offline --font-assets /work/fonts`，授权字体目录使用`fonts.json`（`family/weight/file/licenseFile`）。字体回退标为草稿，不能改报告冒充完成。视觉审核仍需逐页原尺寸和手机缩略图，检查主体、周边文字、箭头、配对和原生文本。

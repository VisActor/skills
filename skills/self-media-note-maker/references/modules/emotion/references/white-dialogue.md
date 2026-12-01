# 留白对话漫画

画布 1080 × 1440。复用的是页面布局和表达任务；同一篇保持角色轮廓、服饰与用色一致，可按题目另选角色。作品页不印功能名称或说明。

| 功能 / type | 何时用、怎么画 | 字段（按阅读顺序） |
| --- | --- | --- |
| 共鸣引入 resonance | 单幅画面：用具体动作或困扰引入，可兼封面 | title、thought、image、caption |
| 情境推进 scene | 上格动作、下格回应；连续事件可重复此页。两句短文也可写作内心话或旁白 | top_caption、top_thought、top_image、left_dialogue、right_dialogue、bottom_image |
| 隐喻解释 metaphor | 一个物体承载一个感受，一句话点明两者关系；预留能读出短标签的空白面 | title、image、metaphor_label、caption |
| 转折对照 contrast | 同角色、同视角并列两种理解或回应。假设的另一种可能，不写成真实结果 | title、left_quote、right_quote、left_image、right_image、caption |
| 情绪收束 closure | 安静单幅，动作回扣开头；允许尚未解决或开放式结尾 | title、image、caption |
| 文字摘录 excerpt | 白底墨字，浅绿引号标出阅读起点。可选插画放右下角。 | text、可选 source、可选 image |

**组合示例**：解释观点可用「引入 → 情境 → 隐喻 → 收束」，需要比较时插入对照。讲经历可用「引入 → 情境 × N → 收束」，有转折才加对照。上游若指定其他结构，按各段的表达任务选择功能页，不把所有主题强行改写成同一个故事。

**内容数据**：可从 [完整样例](../assets/white-dialogue/example.json) 修改。顶层 style 为 white-dialogue；post.title 和 post.body 必填，tags 和 alternative_titles 为可选数组。assets 用自定键记录 src（相对素材目录的 PNG、JPEG、WebP，或编辑器导出的图片数据）与 alt。pages 按成品顺序排列，逐页填 type 和上表字段；所有 image 类字段引用 assets 的键。短对白可主动换行。隐喻标签默认在图的左上部；给新图预留相应位置或调整模板中的 .metaphor-label 坐标。确认是一个新主题时，用新的文案、场景与动作，勿照搬范例情节。

**运行**：在本 Skill 根目录执行。构建需要 Python 3.9+；导出 PNG 需要 Python Playwright 和可用 Chromium。可用 --browser 指定本机 Chrome/Chromium；只需要 HTML 时加 --html-only，无需浏览器。

    python3 scripts/build.py --data /path/to/note.json --assets /path/to/illustrations --out /path/to/new-delivery

省略 --assets 时，插画路径相对于 JSON。样例 JSON 只示范内容结构，不附带插画；先按其中的 assets.alt 准备本次插画，将 src 指向真实文件，再构建。请使用新的交付目录。完整构建生成 index.html、artwork.html、可离线编辑的 editable.html、content.json、post.txt、pages/ 和 images.zip。纯 HTML 模式不生成依赖 PNG 的索引。

**继续编辑**：在 editable.html 中点文字修改、双击插画替换；保存 HTML 后可用 scripts/export.py --html <编辑稿> --out <新目录>/pages 重新截图打包。需要更新整套交付时，在编辑器导出 JSON，按上面的命令重建。插画是独立资源；对白和框线不烘焙进图片。

重导不修改 `--html` 原稿；固化稿另存为新目录的 `exported.html`，并生成 `export-report.json`。已有导出位置会拒绝写入。中途失败时先核对报告里的 completed、failed_step、skipped 和原稿 SHA，再修正问题、选择新目录重试；不在旧目录反复覆盖，也不把部分截图称为完整成品。

字体优先 LXGW WenKai，采用 CDN → 可选本地 WOFF2 → 系统栈；不分发字体二进制。文字样例描述虚构情境，插画由本次制作。详见[字体协议](../../../fonts.md)。

仅需标题的封面，使用 type 为 resonance、variant 为 text，填写 title 即可。文字摘录可在任意位置插入或重复。text 保留主动换行，source 只在有出处时填写，image 引用适合这一页的素材。

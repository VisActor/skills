# 纸上手写

三种风格共用六种功能。先看文案这一段要做什么，再用下表选页。照片或纸纹承载场景，手写文字在 HTML 里可编辑。

| 功能 | type 与内容字段 | 这页怎么写、怎么排 |
| --- | --- | --- |
| 共鸣引入 | resonance · title | 一句困扰或内心话，落在照片留白处，可单独做封面。 |
| 情境推进 | scene · moment、next_moment | 两个先后发生的动作，沿页边细线错落排成两段，让人看见事情往前走了一步。 |
| 隐喻解释 | metaphor · observation、meaning | 先用带划线的短句点出眼前的物象，再以较小的字写它与感受的联系。 |
| 转折对照 | contrast · before_label、before、after_label、after | 写出同一件事的两种反应，用时间或情境作小标题，横线隔开两段。 |
| 情绪收束 | closure · action、echo | 写一个回应开头的小动作，再用略靠右的小字留一句余韵。 |
| 文字摘录 | excerpt · text，可选 source | 一段能单独保存的文字。保留原文与已知出处，原创无须署名。 |

摘抄合集可用「引入 → 摘录 × N」。散步随笔可用「引入 → 情境推进 → 情绪收束」。功能可重复、跳过或重排。手写页允许主动换行，留意标点和手机上的阅读字号。

[摘抄样例](../assets/paper-handwriting/example.json)演示原文和署名。[六种功能页样例](../assets/paper-handwriting/six-pages.json)用同一个傍晚演示每种功能。运行示例可生成 HTML、逐页 PNG、图片 ZIP 和配套文案。

    python3 scripts/build.py --data assets/paper-handwriting/six-pages.json --out new-delivery

备用纸纹为随包可平铺纹理。手写字体 Long Cang 按 CDN → 可选本地 WOFF2 → 系统栈加载，不分发字体二进制；授权见 [SIL OFL](../assets/paper-handwriting/LongCang-OFL.txt)。[字体来源](https://github.com/google/fonts/tree/main/ofl/longcang)

## 按文案找背景

用户给了图片，直接用。只给文字时，先用可用的联网图片搜索按内容找素材。例如长段可搜「无字米色纸张纹理」，散步题材可搜「傍晚 湖面 开阔天空」，生活感悟可搜「窗台 花影 空白墙面」。查看来源页与照片，再按 3∶4 竖裁考虑文字会落在哪里。整组可用同一图片或一组色调呼应的场景。下载原图到素材目录，保留作者、来源页及可得的授权信息。用原创文字或用户提供的引用。

把选中的照片写入 assets，例如：

    "lake": {"src":"lake.jpg","alt":"暮色里的湖和远山","author":"摄影作者","source_url":"https://example.org/photo","license":"来源页所列授权"}

在任意手写页上设置 `"background_image": "lake"`。模板会按照图片测算字位与墨色。可用 position（top、center、bottom、left、right）或 ink（light、dark）单独指定。暗字适合天空、浅色墙面，亮字适合深色林线或阴影；请用缩略图检查局部明暗与主体是否被字遮住。背景来源汇总在预览和 post.txt 中，与摘录的 source 分开。

也可在整篇或逐页填写 `background_query`，使用简短、描述画面的搜索词。构建脚本会为缺图页调用 Wikimedia Commons 的公开图片搜索，同一搜索词在一篇里复用结果。没有提供搜索词时默认检索纸纹。显式指定图片的页面优先使用已有素材；找不到可用照片的页面恢复为随包纸纹，预览会标明对应页码。已生成的 content.json 保存了选图，可离线重建。只想用本地素材时加 `--offline`。

真实照片的自动落字依赖 Pillow。缺少依赖时构建会明确报错并停止，不静默套用上方浅字；补齐 `requirements.txt` 后在新交付目录重试。若已有人工排版判断，可在该页同时明确 `position` 和 `ink`，构建会记录 `background_analysis.status: manual` 并按这两个值排版；仍须人工检查对比度。自动分析成功记录 `analyzed`，不得将人工指定说成自动分析通过。

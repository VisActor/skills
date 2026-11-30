# B · 温暖生活绘本

以米白纸感、橄榄绿、陶土红和木色统一画面。人物在空间里做事，旁白落在预留的墙面、桌面或纸面。一篇只追踪少数有意义的物件。例如示例里，碗从桌角挪到桌子中央，读者便看见主人公终于给自己留了吃饭的位置。

| 功能页 | 怎么画 | 页面字段 |
| --- | --- | --- |
| 情境封面 `resonance` | 用一个动作引入。人物偏右下，左上留标题与短旁白。 | title、caption、image |
| 生活片段 `scene` | 上方放 4∶3 环境图，下方写当时发生的一件事。事件较长可重复用页。 | title、caption、image |
| 物件隐喻 `metaphor` | 拉近一件物品，放左下。右上的文字点出它和人物的关系。 | title、caption、image |
| 心态变化 `contrast` | 上下两幅图保持同一镜位、家具和光线，改变一个动作或物件的位置。分别写出前后发生了什么。 | title、before_image、before、after_image、after |
| 小行动收束 `closure` | 人物回到左下，右上留短句。用一个收尾动作回扣开头。 | title、caption、image |
| 文字摘录 excerpt | 米白纸色、橄榄色正文和陶土色笔触。可选生活插画横排在页底。 | text、可选 source、可选 image |

讲经历可用「封面 → 生活片段 → 心态变化 → 收束」。解释观点可用「封面 → 物件隐喻 → 生活片段 → 收束」。按情节选页。制作新插画时先定角色、房间和主色，再以该图为参照画其他场景。做对照时优先用前一帧作参考。把标题和旁白留到排版阶段，检查字是否挡住手、脸或关键道具。

[完整样例](../assets/warm-picturebook/example.json)包含按顺序排列的 pages，以及 post、assets 和模板标识 `warm-picturebook`。post 至少包含 title 和 body，tags 为可选数组。虚构示例可在 post.fiction_note 中注明。图像字段引用 assets 中的自定键，每项含 src 和 alt。src 支持相对素材目录的 PNG、JPEG、WebP 或编辑器导出的内嵌图片。可参考[六幅示例插画的生成提示](../assets/warm-picturebook/generation-prompts.json)设计新的镜头。

先按样例的 assets.alt 或生成提示准备本次插画，放入 illustrations 目录或修改 src。样例不附带图片；然后从模块目录运行：

    python3 scripts/build.py --data assets/warm-picturebook/example.json --out new-delivery

默认相对于 JSON 定位素材，另放插画时用 `--assets` 指定目录。完整构建需要 Python 3.9+、Python Playwright 与 Chromium。交付目录包含预览、纯作品 HTML、独立可编辑 HTML、文案、内容 JSON、1080 × 1440 PNG 及图片 ZIP。只需 HTML 和文案时加 `--html-only`。可编辑稿支持点文字修改、双击插画替换，导出 JSON 后可重建整套笔记。

仅需标题的封面，使用 type 为 resonance、variant 为 text，填写 title 即可。文字摘录可在任意位置插入或重复。text 保留主动换行，source 只在有出处时填写，image 引用适合这一页的素材。

**图片画幅。** 对照页每幅图片槽位为 906 × 414，默认居中裁切。需要保留全身人物或完整道具时，提前准备约 2.19∶1 的横幅；方形分镜可在同色横幅中等比完整摆放后由 HTML 截图，避免头脚被裁掉。生活片段可在上方约 4∶3 区域组合两个有先后关系的分镜，旁白按相同顺序分段。隐喻与收束页按表中位置留出文字区域，不用整页统一缩小插画来避字。

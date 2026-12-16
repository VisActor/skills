# 人物全景页填稿

把事实、图注和素材整理成一个 UTF-8 文件 `overview.json`。下列虚构稿件演示字段写法。正式制作时用已核实的本期材料替换，完整出处和图片授权信息随作品记入 `sources.md`。

```json
{
  "name": "林序",
  "identity": "独立编辑与口述史记录者",
  "intro": "从记者到编辑，她把目光留给街巷中的普通人。",
  "mastheadRight": "LIN XU · 人物特写",
  "milestones": [
    {"date": "2010", "title": "走进街巷", "text": "在地方刊物做记者，开始访谈街边的店主。"},
    {"date": "2017", "title": "重访老街", "text": "她回到原址，逐一核对受访者记忆中的变化。"}
  ],
  "topics": [
    {"title": "怎样记录", "text": "录音之外，她还保存门牌照片和访问日期。"},
    {"title": "读者来信", "text": "老街坊翻出相册，帮她辨认照片里的邻居。"}
  ],
  "worksTitle": "代表作品",
  "works": [
    {"date": "2016", "title": "《街角的声音》", "text": "一条街的口述笔记。"}
  ],
  "portrait": {"path": "assets/portrait.png", "alt": "林序半身肖像", "caption": "林序 · 编辑"},
  "early": {"path": "assets/early.jpg", "alt": "林序早年的全身照", "caption": "初入编辑部"},
  "scene": {"path": "assets/scene.jpg", "alt": "林序与街坊翻看影集", "caption": "回访现场"},
  "source": "资料来源：访谈记录、编辑手记（虚构示例）"
}
```

- `milestones` 和 `topics` 各至少填一条，底栏 `works` 填一至三条。日期也可写为有依据的阶段名。正文中用 `\n` 表示自然分段。可选字段为 `worksTitle` 和 `mastheadLeft`，后者默认显示「人物档案 / 生平全景」。其余字段必填。
- 三个图片路径相对于 JSON 所在目录。将下载或加工完毕的文件放在该目录或其子目录。中央 `portrait` 需要透明 PNG；左上 `early` 与右下 `scene` 各用一张与内容对应的静态照片，支持 PNG、JPEG、WebP 等可解码格式。每张图片上限为 32 MiB、4000 万像素。
- `source` 用于一行简短页脚，图片的实际来源、授权和加工记录写入 `sources.md`。稿件字段只接收内容和路径；排版使用当前阅读版的固定字号、版心和图文关系。

## 组图与单页

完整人物组图先准备好对应阅读版的封面和详情页，保留草稿中第二个 `article` 的 `data-template="biography"`。组内主题颜色沿用现有草稿。最后在技能根目录运行以下命令，输出路径可使用绝对路径，导出目录使用新目录。

```bash
python3 scripts/start_layout.py biography bound.html --book draft.html --content overview.json
python3 scripts/export.py --html bound.html --output publish
```

绑定程序以实际页数填入第二页页码。只试单张全景页时，下面的命令会直接生成该页，`--folio 2 5` 表示在页脚显示 02 / 05，省略时为 01 / 01。

```bash
python3 scripts/start_layout.py biography page.html --content overview.json --folio 2 5
python3 scripts/export.py --html page.html --output preview --inner-pages-only
```

两种用法均默认手机悦读版 1080×1440。经典版在起稿或绑定命令中追加 `--edition classic`，导出时追加 `--page-size 1080 1920`，整组草稿也使用相同阅读版。有现成 Chromium 时导出命令可追加 `--browser /绝对路径/Chromium`。导出器完成字体加载、两栏垂直定位和画布检查，交付导出目录中的 HTML 和 PNG。

若缺图或透明背景无效，按字段提示更换该素材。若报告指出页首、左栏、右栏或底栏容纳不下，回到对应字段做编辑；原文需保留时，将整段移至允许的详情页。固定页数同时容纳不下原文时，保留草稿并指出放不下的内容。沿用整单的修复上限，成功导出后交付。

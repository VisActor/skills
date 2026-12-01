# 穿搭对比选择 · 总览与两种详解

`content_template: outfit_comparison`、`narrative_structure: comparison_choice`、`visual_template: comparison_editorial`。
回答“这几个方案，什么条件下选哪个”。沿用上游题目和读者，不额外要求用户填写简报；内部制作文件由宿主整理。

## 三类页面与路由

| 页型 | 视觉关系 | 内容职责 |
| --- | --- | --- |
| 多组总览 | 参考多组成对人物剪贴的杂志排版；组与组错位安排，每组内方案并排并标 A/B | 先说本篇选择问题，再展示各组比较主题；编号对应子图 |
| 整套对比 `whole_look` | 参考双栏服装组合版式；左右两套完整造型或平铺组合，同等尺度；下方按相同维度对照 | 讲清两套整体差异，并分别给适用条件与理由 |
| 单品替换 `item_swap` | 中间保留基础穿搭，左右放候选单品或真实替换后的局部图，配短注 | 明确只替换哪件、其余哪些保持不变；分别解释选择理由 |

- **一组**：直接用对应详解页作为主图，不硬造多组总览。信息多或候选多时可续页。
- **多组**：全部总览 → 按总览顺序逐组详解；两种详解可混用。默认总览每页2–3组，支持1–8组并完整分页。超过范围分成系列或扩展母版，不截断。
- 整套对比固定左右两个方案；单品替换支持2–4个候选，每页最多两个，续页保留同一基础图与原有 A/B/C/D 标识。不同组独立编号；每组内部的标签、图片、比较顺序不能漂移。
- 每个子图保留“问题/比较条件 → 同维度说明 → 分场景建议”。建议放在各方案底部，不强制增加独立总结页。主图有总览不改变整篇的 `comparison_choice` 结构。
- 字体、主色可调整；保持原生HTML文字与独立图片。不同母版不是单纯换色。原照片可保留背景用contain，透明素材才使用剪贴效果。

## 素材与比较边界

整套比较可以同时变化多个单品，但只能说明组合差异，不能把结果归因于某一个单品。使用同一组维度、同样的信息粒度；避免把不同人、机位或姿势造成的差异说成衣服效果。比较维度可以是轮廓、配色、鞋包呼应；舒适度、耐走或保暖需要额外实测证据。

单品替换必须明确共同基础和被替换项。中心大图与周围细节卡的参考版式，不自动证明只有一件变化：逐张核对其余衣物是否保持一致。按证据选择：

- `observed`：实拍整套/局部替换对照；写清核对依据，不用生成图证明真实试穿。局部图记录来源和裁切父图。
- `illustrative`：用户已接受的AI/其他示意；写清保持项及检查依据。图内与正文表明示意；生成图片本身仍需 `kind: generated`。
- `proposal`：只有基础图和候选单品图；明确“单品搭配方案 · 非替换实拍”，不伪造替换后的上身结果。该模式只用于 `item_swap`。

缺少同一基础的替换证据时，改用明确的候选方案或解释素材缺口；不把多件同时变化的两张图硬写成只换一件。实际 `evidence_note` 用于宿主核对，脚本只校验字段与绑定，不能识别实物一致性。

## 内部制作数据

共用 [构建与交付](rendering.md) 的 `title/intro/cover/sources/closing/hashtags/palette/fonts`。本模式使用 `comparisons`，不填推荐合集的 `looks` 和 `summary`。每组含：

```json
{
  "id": "pair-1",
  "name": "鞋履怎么选",
  "question": "这套搭配选哪双鞋？",
  "conditions": "固定上衣与下装，比较鞋型和视觉风格",
  "mode": "item_swap",
  "evidence_mode": "proposal",
  "base": {
    "image": "base-photo",
    "framing": "full",
    "replace_item": "鞋履",
    "invariant": "白衬衫、黑色长裤与包保持不变",
    "evidence_note": "只有基础照片与候选鞋图，尚无替换后实拍"
  },
  "dimensions": [{"id": "shape", "label": "鞋型"}],
  "options": [
    {
      "id": "a", "label": "乐福鞋", "image": "shoe-a", "image_type": "item",
      "findings": [{"dimension_id": "shape", "text": "填写候选图可见的鞋型特征"}],
      "when": "填写适用条件", "reason": "说明与该条件相关的选择理由"
    },
    {
      "id": "b", "label": "运动鞋", "image": "shoe-b", "image_type": "item",
      "findings": [{"dimension_id": "shape", "text": "用相同维度描述另一候选"}],
      "when": "填写另一适用条件", "reason": "不简单判定哪套更好看"
    }
  ]
}
```

这是字段说明，制作时替换成实际内容与已取得的素材。每组1–3个维度，所有选项的 `findings.dimension_id` 按同一顺序完整覆盖。每个选项都要有 `when` 和 `reason`；图与文案从这些相同字段生成。

`whole_look` 不填 `base`，每组选两个 `image_type: outfit` 的方案；`framing: full/partial` 记录实图范围。`item_swap` 在 `observed/illustrative` 时，选项用 `image_type: outfit/detail` 并补 `evidence_note`；`proposal` 选项用 `image_type: item`。中心图始终通过 `base.image` 跨页复用。

来源增加 `comparison_id`；候选图再加 `option_id`，中心基础图不填 `option_id`。同一原素材确需跨组使用时，可建立各组各自来源条目并保留相同原文件/来源；组内不同选项不能只是同图改名。`asset_role: composed_page/reference_layout` 不可进入图片槽。

为保持手机阅读：组名≤14字、问题≤28字、条件≤42字；维度标签≤6字、发现≤30字；选项名≤10字、适用条件≤24字、理由≤36字；保持项≤38字、替换项≤8字。超长先精简或调整母版，不能裁断隐藏。版式在 `assets/comparison.css`，关系校验与DOM在 `scripts/comparison.py`。

导出后检查：总览组数齐全、分组与子图一致、选项不串组；对比栏同维度同顺序；候选单品没有冒充上身实拍；每个选项的建议可读，正文与图内无相反结论。

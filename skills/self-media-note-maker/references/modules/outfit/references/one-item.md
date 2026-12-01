# 一衣多穿 · 中心单品与四周搭法

适合“同一件衣服，换下装、鞋包或穿法”。`content_template: one_item_many_looks`、`narrative_structure: overview_breakdown`、`visual_template: one_item_editorial`。不可用四张相似衬衫照片冒充同一件实物。

## 固定构图关系

- **总览**：上方短标题与主题；中心放核心单品，四周放不同造型，编号对应详情。每页2–4套，总量2–8套时均衡分页，不丢掉多出的造型，也不在空位复制同一人物。
- **详情**：顶部编号、场合与“不变／变化”；左侧按实际数量列独立单品图和用途，右侧大幅人物。下方解释配色与搭配理由。缺少单品图片用明确文字项；不从另一套挪来相似产品。
- 单品名称、说明较长时，同套拆解可续页，重复核心单品与人物作为参照，页脚标明“拆解1/2”等；其他单品按原顺序完整分配，不缩小文字硬塞。实际导出还检查文字项和页脚重叠。
- **收束**：简短复用建议合入最后详情，默认四套为1张总览＋4张详情。建议超过2条、合计64字或边界超过45字时，脚本自动增加方法页，保留全部内容。
- 米色底、深色衬线标题、棕色编号与细线是本母版的默认语言。文字用HTML，构图用CSS。人物和单品为独立透明PNG；不把参考图当页面背景，不把图中文字烘焙进图片。

## 素材约束

准备一个核心单品透明图、每套不同的透明人物图，以及能取得的对应单品图。中心图与每页的“保持”项复用同一文件。图片用contain完整展示；半身素材如实标注，不补造鞋脚。

真实模式 `observed`：宿主逐张检查款式、颜色、领口、口袋、纽扣、袖口等可见特征；来源中的用户确认或同款系列页可补充身份依据。`identity_note` 和每套 `core_evidence` 记录判断依据。脚本只检查关联，无法识别照片是否真为同一件；最终需看图。

示意模式 `illustrative`：仅在用户要求/接受AI素材时采用。先定核心单品，再以它为参考分别生成各套独立人物，固定衣物特征；无五官人物可作为本模板选项，不要求把真实用户面孔默认抹去。逐张核对设计一致性；图与正文写明AI示意，不宣称实物同一性、本人试穿或授权已解决。

生图提示只描述独立人物或单品，要求透明背景、完整主体、无文字、无版式、无编号。生成后检查真实alpha、身体范围和核心衣物，不生成整页海报。使用宿主工具；本skill不依赖自建MCP，也不自动安装图像服务。

## 在通用输入上增加的字段

沿用[构建输入](rendering.md)，增加：

```json
{
  "content_template": "one_item_many_looks",
  "narrative_structure": "overview_breakdown",
  "visual_template": "one_item_editorial",
  "core_item": {
    "id": "core-a",
    "name": "牛仔衬衫",
    "image": "core-cutout",
    "invariant": "蓝色翻领、双口袋、卷袖保持不变",
    "evidence_mode": "observed",
    "identity_note": "填写本次用户确认或可核对的同款来源依据"
  },
  "summary_placement": "last_detail"
}
```

每个 `look` 增加 `core_item_id`（对应 `core_item.id`）、`changes`（≤48字）、`core_evidence`（≤160字）、可选 `cover_note`（≤12字）。`items`中**恰好一个**标记 `core: true` 并绑定 `core_item.image`；其余单品仍需正确的 `source.look_id`。核心图片是跨造型唯一共享例外，不扩大为任意图片跨套复用。

本模式 `teaser` 可省略；填写时作为正文补充，若与 `changes` 相同则不重复。封面用 `cover_note` 作短注，详情用 `changes` 说明变化。

`core_item.name`≤10字，`invariant`≤40字，`identity_note`≤200字。核心图及造型图要求 `presentation: cutout`。来源可加 `asset_role: garment` / `person`；`composed_page`、`reference_layout` 不能进入素材槽。示例字段只是内部制作约定，不要求用户填JSON。

导出后核对：中心图与各套衣物一致；封面人物和相应详情使用同一源素材；每页变化说明与实图相符；正文、图内文本共用内容；最终PNG来自HTML截图。实际修改 `post.json` 后重构建，或修改 `artwork.html` 后重新导出；不要修改PNG假装源稿已同步。

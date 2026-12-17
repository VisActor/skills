# 视频计划字段

本页是旧整片入口的冻结协议，用于历史工程兼容。新作从[四部分计划v2](plan-v2.md)进入；此页作为人物/局部等字段参考，不再整片抽选一套皮肤。

`plan.json` 由 AI 编写，不是用户表单。`title`、`seriesLabel`、`credit` 为全篇信息；`sources` 保存图片、音频出处与使用说明。`actors` 与 `shots` 的 ID 稳定，JSON 与本地素材一并保留。

- `actors[]`：`id`、`number`、`label`、`paper`（衬纸颜色）、`photo`（原照文件）、`cutout`（真实透明人物 PNG）、`bbox:[x,y,width,height]`（原照中的对应框）。可选 `swatches` 六位色值数组，`pieces:[{rect:[x,y,w,h]}]` 悬浮局部；AI 按本张图目视选框，不跨照片复用。所有路径相对计划文件。
- `shots[]`：`id`、`function`、`duration`（秒）、`title`（原句）、`actorIds`（本镜头主体顺序）。可选 `lead`、`footer`、`bridge`（转场时显示的原句）、`transition`（包含在 duration 内的入场时间，第一镜头不计）。`carry` 写前一镜头继续出现的主体编号，不能凭空借用未出场人物。
- `overview`、`advice` 同时容纳 1–4 套，`detail`、`confirm` 为单套，`compare` 为两套。需要更多则由 AI 编排多个镜头。`advice`、`compare` 的 `items:[{text}]` 与主体一一对应。不要用小字挤进超过容量的信息。
- `overview.displayCycle` 可选 `[{at,actor}]`：AI 决定在本镜头哪一秒转而展示哪套，时刻递增且在镜头内，actor 来自本镜头。其作用是视觉轮换，原句和镜头顺序保持；最后一套位置承接下一镜头。
- `detail`：`details` 为 1–2 项，每项 `rect`（原照像素裁框）、`label`（实际展示的文字）。裁框不得越界，持留时间须允许看清局部。材料不足时补素材，不拿空文字框冒充细节图。
- 选择动作：`selected` 是本镜头中的主体编号，`selectAt` 为转场结束后第几秒选中。`confirm.button` 为 `{label,after,at}`，所有文字来自定稿。
- `compare.zoom` 可选 `{at,until,scale,focus:{主体ID:[原照x,原照y]}}`。两套各自取同一比较部位，在同一时间内放大、返回整身；不能以单边放大制造优劣。
- `audio[]` 可选：`src`、`start`（进入成片时间）、`offset`（原曲起点）、`volume`（线性增益 0–1），可选 `duration`；应在 `sources` 记录出处、许可和制作使用范围。AI先取得曲目或编谱并用本包合成，构建只验证与打包。

构建器验证文件、alpha、裁框、镜头容量、承接与时长，固定 1080×1920/30fps。它不生成文字、决定页数、选择造型或改写脚本。两风格使用相同输入，回执的 content_sha256 应一致。

新作必须同时遵循[每篇视频的构建约束](creation-policy.md)，提供visual、selection、pace、soundtrack及每镜readingSeconds/actionSeconds。音频字段扩展role/source/credit/license、可选loop与score，见[配乐协议](music.md)。这些是制作元数据，不改正文与镜头原句。

字体资源见[环境字体](fonts.md)。pace.version为2；单镜2–4秒，4–6秒需holdReason，超过6秒拆镜；每镜的readingSeconds/actionSeconds必须真实可读。全片不设15秒上限。

`street-camera`与`snapshot-paper`使用可选首镜overview和单主体look，另绑定scenes/camera，见[街景相机字段](street-camera.md)和[闪拍相纸](snapshot-paper.md)。look也可在新的电脑窗口/纸面拼贴中用于整身与近景；逐件解析仍用带真实裁框的detail，不能写空裁框绕过素材要求。构建器从本次人物alpha推导描边，不沿用其他人物的轮廓。

新作增加copy、videoText和shots[].captions，见[照片优先与ELI5说明](photo-first-text.md)。四风格同稿比较时保留相同原句、字幕时间、文案来源和摄影。窗口/纸面模板仍支持overview/detail/compare/advice/confirm，按内容选；旧稿重导使用原冻结协议。

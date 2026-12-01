# JSON输入

顶层 `tags` 与 `sources` 必须是数组；无话题或没有外部来源时可为 `[]`，不能为了通过校验虚构来源。用户提供的照片仍在照片对象的 `source` 中注明用户提供。

顶层：title、body、tags数组、sources来源数组、pages；style 可为 photo-recipe、photo-collage、illustrated-recipe 或 cream-soft，命令行 --style 优先。新作按[模板选择](template-selection.md)明确风格，并用 --new-post 构建；缺少风格时报错。旧工程不带此参数时保留 photo-recipe 的兼容默认。旧 comic、cream-line、retro-diner 分别兼容为 illustrated-recipe、photo-recipe、photo-collage。旧photo-grid也转到photo-collage。演示用 demo:true；图页不加固定演示页眉。
每页共用：type、title、subtitle。不要用固定页眉、页脚或 NOTE 承载主要信息；实际需要的结论、条件与提醒写入对应内容字段。旧输入中的 note、sourceNote 会保留在材料集的页面说明中，来源仍记录在顶层 sources。
照片对象：{"src":"相对JSON路径.jpg","alt":"照片内容","source":"来源URL或用户提供说明"}。支持PNG/JPG/WebP；构建时复制到制作目录并改为本地相对路径。网页图先下载核实，不能填未取得的文件。可选focalPoint:[x,y]（0–1）调整裁切焦点；细节标注页始终完整居中，不按焦点裁切。

`focalPoint` 必须恰好包含两个有限数字，范围均为 0–1，例如 `[0.5,0.5]` 表示居中。字符串、布尔值、NaN、无穷大、超范围或长度错误均无效；修正该数组，或省略此可选字段以使用居中默认值，不将无效值静默截断。

- overview：photos 1–3张；points:[{label,text}] 1–3条；旧bubble字段可保留但新模板不显示固定气泡。
- ingredients：servings；items:[{name,amount,group,image}] 1–6项，image为上面的照片对象；用户实拍优先，缺图默认联网搜索真实食材照片并下载核对。数量不能空。若无法取得图片或用户要求图解，填写imageFallback说明具体原因，并可选icon为tomato/cucumber/beet/mango/egg/oil/salt/bowl；页面显示“图解示意 · 暂缺实物图”，不得无声降级。每张搜索图片的来源、作者、许可加入顶层sources。
- steps：steps:[{title,text,check,image,imageRole?}] 1–4步。image为照片对象，优先用户提供的过程照，否则联网搜索匹配步骤、食材及动作的真实照片并下载核对。搜索图片逐张加入sources并记录作者、许可；imageRole默认为reference，页面显示“动作参考图”；仅有依据的同菜连续过程照可设为process。无法取得或用户要求图解时填写imageFallback原因，并可选wash/cut/mix/plate图标，页面显示“操作图解 · 暂缺实拍”。check为可观察的状态。
- detail：photo；annotations:[{label,text,x,y}] 1–3项，x/y为原图0–1坐标，先看原图核实，图片完整适配。
- comparison：options:[{title,image,advice}]恰好2项；dimensions:[{label,left,right}] 1–3项，相同条件与单位。
- meal-plan：servings；columns 1–3个餐次名；rows:[{day,meals:[...]}] 1–7行，meals与columns等长；shopping采购或复用说明。

容量超限拆同类续页；缺字段、超容量或素材缺失会报错，不暗删内容。用量和来源按实际输入保留；图片中不显示固定页码，材料集仍按页序编号。

## 模板的可选补充

- ingredients沿用上面的必需字段，可另给photo（整盘参考）、dish（菜名）、tip（备料顺序）。这些字段缺少时不补造；按已提供内容显示。食材按分组排两列，最多3行卡片；分组后超过3行应拆页，不能为排满版面合并原分类。
- comparison可给verdict作为末尾“怎么选”说明；缺少时只保留两个对象各自的advice，不生成额外结论。
- meal-plan可给photos 1–3张作为顶部配图；未提供时直接显示日期表。餐次columns支持1–3列，meals必须逐列对应。
- 三套新模板按实际步骤数调整构图，实拍拼图优先把备料与完整过程放在成品下方。过长内容通过导出检查后拆同类续页，不缩字或隐去步骤。
- `recipe`：整道食谱同页。实拍拼图的主版式是大成品在上、下方先备料再顺序拼接步骤，白色描边字贴图。title、可选subtitle、photo、servings、items（1–6项）、steps（1–6步）；items和steps沿用上方字段。所有步骤必须完整，不自动摘要；较长内容使用独立备料和步骤页。该功能仅支持三套新模板。
- 三套新模板的图片对象可给 `kind:"illustration"`，在步骤图中标注插画示意。插画食谱的食材小图也可显式使用带原因的imageFallback及icon，显示插画示意，勿写成照片。
- 三套新模板的图片对象支持 `crop:[x,y,width,height]`（原图归一化0–1，矩形须完全在图内），用于明确裁切或从已核对的素材表取单个图。HTML原生取景且保留原图；不改变文字或生成不存在的操作。细节页坐标此时相对于裁切后的图，仍使用完整居中适配。

奶油柔影总览的subtitle首行用作菜名、后续行用作介绍；标题含换行时最后一行金色强调。其步骤沿用原有横向柔影卡，奶油风模板和输入保持。详见[奶油柔影模板](cream-soft.md)。

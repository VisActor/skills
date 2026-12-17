# 文字、转场与动作音效

这些是构建器实际支持的HTML组件，不是待实现的创意描述。可借鉴参考原片的逐字光标、纸张动作和字体职责；不声称精确识别原片字体或复刻其未核定的音效落点。

## 片头逐字标题

文本元素使用 `style:"title"`、`motion:"typewriter"`、`reveal_duration:0.8`。支持真实换行 `\n`，逐字显示并在当前字后显示块状光标，完成后有限次闪烁再消失。字形在HTML中预先排好，不会随着打字挤动后面的字，也没有定时器或实时播放状态。片头先给人物/照片，再让标题成为焦点；为最终完整标题保留实际阅读时间。

```json
{"id":"topic","type":"text","style":"title","text":"厚衣服\n也能有层次","box":[100,130,880,290],"start":0.5,"end":4,"motion":"typewriter","reveal_duration":0.85,"font_size":98}
```

`reveal_duration`必须大于0且比元素显示时间至少短0.2秒；这个校验只防止动画截断，实际阅读仍需审片。文字逐字动画由独立字节点和暂停GSAP时间轴控制，可任意前后跳帧。当前按Unicode码点处理；组合emoji或复杂连字请改用完整文字入场。

## 五种文字职责

| style/职责 | 默认字族 | 配合设计 |
| --- | --- | --- |
| title/片头主题 | ZCOOL KuaiLe | 白色展示字、深色描边和短阴影 |
| quote/观点纸条 | LXGW WenKai | 亮黄底板、青蓝/绿色引号 |
| note/解释批注 | LXGW WenKai | 淡黄纸面，torn撕边或tape胶带 |
| bubble/单品组合 | Smiley Sans | 白底深边，短标签，贴近相关单品 |
| caption/旁白字幕 | Noto Serif SC | 奶油黄窄底条，稳定阅读位置 |

上表是字形方向示意，具体字族按[工作环境字体](video/fonts.md)选择。skill不内置字体二进制，不固定这四个字族；额外语义角色title/quote/note/bubble/caption可在环境配置中明确填写，由统一prepare_video打包实际文件与许可。低层font_roles由适配器生成，不手填不可用的CSS名字。单个文本可用font_role覆盖职责。

## 照片画框、抠图手撕边与构图方式

- **条纹画框 + 大画幅主角（推荐杂志手账构图）**：每幕使用 `background:"stripes"`（纸感粉绿竖条纹贯穿外框），主图使用 `type:"photo"` + `frame:"full"`（默认 `fit:"cover"`，可用 `object_position:"center 20%"` 保住人物头部和关键单品），占画布约 86%–90% 区域，四周露出精致条纹边框；避免把照片缩成小块四周大面积留白。
- **角落斜贴小图**：在同一大背景图上叠加延伸或对照视图时，使用 `frame:"sticker"`（窄白边 + 立体投影 + 轻微 `rotation`）配合 `motion:"snap"` 贴在右上/右下角落。旧工程默认 `frame:"paper"`（厚白相纸框，`fit:"contain"`）与 `frame:"polaroid"` 继续保留。
- **手撕白边人物抠图**：片头或多人物快速叠入时，透明 PNG 使用 `type:"cutout"` + `outline:"torn-paper"`（SVG 不规则白纸撕边 + 阴影，也支持平滑白边 `outline:"sticker"`），配合 `motion:"snap"` 以 0.2–0.4s 间隔叠满画面，再在画面正中叠放逐字大标题。

## 气泡与便签

所有文字组件（`title`、`quote`、`note`、`bubble`、`caption`）均按实际文字宽度紧凑包裹，通过外层 `box` 与可选 `align:"left/center/right"`、`valign:"top/center/bottom"` 精准贴放在大照片的顶部、角落或留白区，不占满僵硬大方块。

- `style:"bubble"`，`bubble_variant:"rounded"`：圆角对话框，`tail:"left/right/none"` 选择下方尖角，放在对应单品旁，不挡脸或证据区域。
- `bubble_variant:"pixel"`：锐利直角阶梯像素框，白底黑边紧凑单行，适合叠在照片正上方展示搭配公式（如 `长款大衣+卫衣+运动裤`）；不添加尖角。
- `bubble_variant:"label"`：轻边圆角标签，适合收尾要点；不添加尖角。
- `bubble_variant:"ribbon"`：高对比亮色胶囊强调条（白字蓝底），适合放在画面右下角标出关键配饰或单品锚点。
- `style:"note"`，`note_variant:"torn/tape"`：解释便签，前者不规则撕边，后者为白纸便签加左上角斜贴薄荷绿胶带，适合叠在照片左上角。
- `style:"quote"`：荧光黄紧凑观点纸条（左上青蓝引号、右下草绿引号），支持居顶或左上角贴放，可在读完后提前 `end` 退出。
- `caption`：奶油黄紧凑底条随字宽自适应，单行优先，直接叠在大照片下部偏上（避开底部 18%–22% 平台文案遮挡区）。
- `motion:"snap"`：0.18s 爽脆回弹落位，适合片头人物叠层与贴纸小图；另有 `none/rise/left/right/pop/stamp/paper`。`paper` 是小幅平移及旋转落定，用于幕内照片，避免每次都遮住整屏。

字数、font_size和box一起调整，气泡优先1—2行。尖角当前朝向下方，需侧向指示时直接编辑生成的HTML/CSS；不能把不支持的方向写入配置。

## 章节转场

全局 `transitions:{"style":"camera-roll"}` 或 `"page-turn"`；后续每幕可通过 `transition:{"style":"camera-roll","duration":0.50}` 覆盖其入幕切点。

| style | 实际动作 |
| --- | --- |
| camera-roll | iOS多任务相机切相册转场：右侧黑色相机卡（包裹上一幕真实画面与缩略图）先缩小露出深色模糊桌面与左侧白色相册卡（包裹下一幕真实画面），向右横滑居中后再放大无缝落入下一幕 |
| paper | 六片不透明纸条错时覆盖后揭开 |
| page-turn | 整张纸先覆盖切点，再以左侧为轴透视翻开，带折边光影 |
| torn-paper | 两片重叠撕边纸覆盖切点，再向两边分离 |
| none | 不加整幕覆盖 |

所有样式在章节切点完整遮住换幕；转场覆盖在 `z-index:7`、旁白字幕保持在 `z-index:8` 置顶显示，不会延长全片。`camera-roll` 默认时长 0.52 秒（其余默认 0.8 秒），自动限制到相邻幕各自时长的 80%，避免短幕间连续转场重叠。使用 `camera-roll` 入幕时，下一幕主图建议设 `start:0, motion:"none"` 以便相册卡放大后零跳帧衔接，本幕叠加的气泡/观点标签建议设 `start>=0.28` 在落位后弹入。只在章节改变时使用整幕覆盖，同章节照片/细节切换通过元素 `start/end` 和 `motion` 设计。

## 自动音效是真实文件与独立事件

默认 `sfx:{"enabled":true,"paper_gain":0.32,"click_gain":0.22,"typing":true}`。包内包含两条CC0实录音效，离线复制即可，声音来源与变更见 `assets/audio/SFX-CREDITS.md`。它们不是参考原片提取音轨，不能以文件就绪推断听感已认可。

- 章节转场开始绑定翻纸声；幕内照片入场绑定翻纸声，落位绑定点击声。
- 章节转场已覆盖照片入场时，避免再叠翻纸声，点击推迟到遮挡退出后；落点须仍处在图片有效区间。
- 气泡、便签、观点出现时轻点一次；逐字标题最多安排4次轻点，不机械逐字响。
- 同类声音过近会合并，避免拼贴人物同时出现造成多条音效叠加。音效增益0—1，0关闭该类音效，实际混音需测量和回听。
- 元素 `sound:"none"` 禁用该元素自动音效；`sound:"click/paper-turn"` 在元素出现时只安排指定声音。`sfx.enabled:false` 关闭全部自动音效。用户明确静音模式也不会新增声音。用户自带的手工sfx事件保留。

构建后每条自动音效有 `trigger_event`、`cue` 和 `packaging_generated:true`，可查出声音对应哪个元素/转场。重新构建会按最新动作重新生成，不重复累加；改配音时长后先准备声音再build。自定义声音请关闭相应自动音效，登记真实audio素材并手工配置sfx事件。

生成工程包含真实WAV、带ID的audio标签、时间轴事件和声音来源说明。交付会核对声明音效的HTML绑定与源信号；最终混音信号检查不等于主观听审，仍应检查是否抢词、音量是否突兀。

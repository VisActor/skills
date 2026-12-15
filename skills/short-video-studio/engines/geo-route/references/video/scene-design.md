# 每一幕：内容功能与画面组织

scenes只放正文。先定这幕让读者理解什么，再选布局/运动，不能先按“翻页模板”写一份新文案。每幕沿用global.visual和global.music，不单独换字体皮肤或叠另一套转场。

| module | 内容功能 | 可用布局/能力 |
| --- | --- | --- |
| overview | 1–4个备选对象总览 | strips、grid、columns、mosaic；同照片身份的fromLayout→layout位置过渡 |
| route | 真实路线、站序与交通 | 有来源服务地图、全局站点推进、按media切换照片 |
| timeline | 2–5个时段 | 时间线、照片或明确交通文字卡 |
| detail | 实景与完整说明 | single、stack、windows；2–4图明确绑定；同图focus裁切 |
| quote | 原句的停顿/转折/落点 | 主照片与完整旁注，不另造金句 |
| compare | 2–4候选的同维度选择 | cards，照片与原句对应，不重复无新信息结尾 |

以前七模块中的opener现在独立为片头部分；正文六种功能可重复、省略、续接。一段路线不是只能一幕，每个media通常2–4秒推进一个景物/站点。同一objectId、路线代号、照片或动作保持相邻幕的承接；备选路线之间用章节关系，不能误连为一趟步行。

每幕design可配置layout、photos、fromLayout以及photoMotion。photoMotion.zoom是1–1.3之间的起终缩放，pan是−0.12至0.12的归一化位移；实际绘制限制在原图有效范围，不露黑边，不改变景物事实。多图只用明确绑定的同一阅读任务素材；不能为相纸叠片把另一个景点塞进来。

detail/quote还可绑定design.video:{asset,offset,speed}，引用assets中mediaType:video的真实本地片段。来源、许可和覆盖时长须核对；原图asset保留作为场景/背景关联。导出先await prepareFrame，再renderFrame，使用真实解码帧，不以合成图样冒充旅行实拍。

每幕写readingSeconds/actionSeconds，时长至少容纳入场和读文/动作。静态幕超过4秒说明holdReason；更长内容优先按完整原句续幕。容量不够报错退回编排，不截句、缩字、自动概括。全片不限15秒。该幕的切入及幕内换照片节点都在全局音乐特效中明确登记。

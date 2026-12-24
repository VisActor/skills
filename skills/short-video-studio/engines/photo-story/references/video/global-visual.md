# 全局视觉包装

global.visual是整片唯一艺术方向：palette、paletteReason、artReason、surface/edge/radius/strokeWidth/shadowOpacity/grainOpacity、typography，及可选ornaments/decorations。沿用[艺术约束](creation-policy.md)，照片真实颜色保持。字体由环境--font-config提供，不绑定某个幕机制。

花字在global.visual.captions中写mode:eli5、treatment、size、y，各幕也可用 `captionY` 按本幕控件微调位置（例如 `window`/`collage` 取 `1445` 避开上方胶囊子标签与底部窗口栏，`camera` 取 `1365` 落在下移后的弧形变焦轮 `y=1548` 上方的暗底阅读带，`snapshot` 取 `1415` 落在取景底栏 `y=1590` 上方且相纸抽离时控件自动渐隐）。可选camera-editorial、desktop-sticker、cut-paper、camera-pop、outline-pop、plain；全部样式均支持 `captions[].lines` 与标点优先的双行字宽均衡断行（自动抑制 1–3 字孤尾）。camera-editorial也可用于窗口或拼贴幕，不要求相机控件常驻。原句重点由AI指定emphasis，字体需实际打样和字形验证。

`camera-editorial`的纸签与标题字体仅作用于每句`emphasis`中的原文片段；只填样式名、全片emphasis都为空，实际会退回普通描边字幕，新作构建会拒绝。AI选少量真正要读者记住的词，并抽看实际纸签、字形与颜色；用户要素字幕时明确用plain。字体加载成功不等于有文字设计，同一家族不同字重可以使用，但需用实际大小、重点和留白形成看得见的层级。强调底色搭配accentInk，避免深底深字。

需要弹框/气泡时，global.visual.panels每项写scene、kind:panel|bubble、text、sourceRefs、x/y/w/h、start/end（幕内秒数）和可选size。只放本篇有价值的原句，保留来源；包装随该幕整组转场，颜色取secondary/secondaryInk、字体取body。不挡脸、领口、腰线与字幕。不需要就留空，不为填空堆气泡。

装饰、透明材质和框线保持同一套密度与动作速度。取景幕才出现相机控件；窗口与相纸保留自身特征。全片通过字体、颜色、材质与运动节奏统一，不要求每幕同一个外框。

# 全局：视觉风格

global.visual是贯穿整片的包装设计，片头和每幕共同读取；不是每幕独立的皮肤。写palette、paletteReason、artReason、typography、materialReason，并按本篇需要配置下面的部件。

- 字体：沿用[工作环境配置](fonts.md)，heading负责主题和情绪，body负责自然旁注，numeral负责地图/时间等清楚信息。可以选不同字族，不强制得意黑/文楷，不在skill里内置字体二进制。
- 花字：统一描边、短影、字组关系；lettering.outlineRatio为0.02–0.12、shadowRatio为0.015–0.1。默认保留当前综艺字组比例，不让小地图标签和大标题同样厚重。
- 弹框/气泡：bubbleKind:paper或rounded；labelKind:ticket或flat。整片同一材质和轮廓语言。卡内按真实字形含描边/短影垂直居中，不靠空行撑高度。
- 相框：photoFrame:paper/window/clean，所有实景采用同一方框处理，不临时混入另一种抠图。相框是视觉部件，叠片/多窗是幕布局，不能又算成独立视频模板。
- 材质与装饰：materialAtlas引用本篇实际资产，sprites把surface/badge/tape/clip/side/corner等角色绑定到真实源区域。只保留与主题有关的道具，不默认秋叶、飞机或行李箱。可选builtin:variety-field-kit及源区域见[素材表](../../assets/video/variety/materials.json)；这是明确选用的素材，不是每题默认。
- 背景：使用本篇照片的模糊派生资产，backgroundOverlay三个0–1值控制顶/中/下遮罩；背景与摄影一起随整幕切换。背景图与derivation/source记录在assets和backgroundTreatment中。

palette使用bg/ink/muted/paper/paperInk/accent/accentInk/secondary/secondaryInk/line/shadow颜色角色；文字对实际表面至少4.5对比。主题决定颜色、字形和道具，模板仅沉淀空间与组件关系；不按城市、季节或案例id自动套固定皮肤。照片中的衣物、建筑、食物等事实色不为配色改动。

这套综艺包装参考OHA Studio的[《种地吧》](https://www.zcool.com.cn/work/ZNjQ2MjczMTY%3D.html)和[《哈哈哈哈哈》第二季](https://www.zcool.com.cn/work/ZNTY5MjA4NDA%3D.html)的信息层级与形状一致性，不携带其专用logo、人物表情、工程或音乐。新增包装方向也应按同一全局视觉槽位编排。

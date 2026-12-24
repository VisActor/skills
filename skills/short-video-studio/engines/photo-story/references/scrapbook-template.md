# HTML剪贴手账技术模板

新作统一从[四部分计划的剪贴手账机制](video/scrapbook.md)进入，沿用本skill的完整文案、配乐索引和环境字体。prepare_video将opening/scenes/global编译成portable recipe；build_scrapbook只做技术展开，不写稿或选镜。

真实HTML模板位于templates/scrapbook/root.html、scene.html、theme.css；组件参数见[文字与动作音效](scrapbook-packaging.md)。开发者可编辑生成的HTML或在新目录重建recipe；手改后以实际源码为准同步时间轴。低层recipe包含version:1、canvas、assets、scenes、captions、font_roles、audio、transitions和sfx。font_roles必须来自本次环境字体文件及许可，不使用内置字体名回退。音乐为真实music事件、人声为narration、动作声为sfx，媒体先就绪再正式build。

工程内recipe、authored-plan、copy及voice-lines均保留。默认canvas为1080×1920，其他比例按实际图片与阅读重排；不绑定历史40秒、照片、台词或字体。渲染与交付见[HTML流程](html-production.md)。

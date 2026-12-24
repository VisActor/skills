# 闪拍相纸

`snapshot-paper`适合真实穿搭整身与近景交替的短片。机制来自[Pippit「流行趋势」/ Wy_🍓](https://www.pippit.ai/template-detail/fashion-trending-7445499801489247541)：手机三分网格和对焦框进入，真实人物带白色光晕；背景照片抽离成相纸，人物留在前景；通过叠片、撕边、白底或黑底光晕接到下一套。

复用本篇文案和照片，由AI写镜头顺序、取景和ELI5说明。不是固定六镜、三套或12秒，不把参考片的人物、原相纸贴图和音乐放进Skill。原照、真实透明人物与独立场景图都按实际输入绑定，来源和许可随工程保存；字体来自工作环境，色板由本篇决定。

输入采用 `actors / scenes / camera` 绑定。首镜可为`overview`，后续`look`每镜一套；`view:whole|upper|return`分别表示整身、放大上半身、从近景回整身。近景明确是裁切，不能用放大补全照片里看不到的衣服。整身构图留住头和鞋，字幕区另留空。

每个look可选`paperTransition:slide|stack|fold|iris|tear|isolate`，由AI按相邻画面选择，不按标题关键词套用：slide加速抽离、stack叠片、fold黑底光晕、iris从黑底进入、tear撕边、isolate白底人物。动作按本镜头进度计算，调整duration不会固定在第2秒切走。最后停在有内容的画面，不用白闪收成空白。

配上[照片优先的简短说明](photo-first-text.md)。说明固定在阅读区，不随相纸旋转，人物和照片在上方继续运动；文字放不下时拆语意和留时间，不压低字号。需要逐件拆解、同屏比较或场合选择时，使用纸面拼贴或剪贴手账。

构建：`python3 scripts/prepare_video.py plan.json --style snapshot-paper --out 视频工程/闪拍相纸`。字体、默认有声、受管浏览器导帧、MP4/预览HTML/可编辑ZIP沿用视频主流程。检查照片与alpha是否对应、场景与人物是否分层、光晕是否遮住衣服细节、字幕是否简单自然，以及转场中的主体是否连续。

# Canvas 纸纹：前端生成与静态交付

核心为[paper-texture.js](../scripts/paper-texture.js)，classic script、零第三方 JS 依赖，可离线运行；[paper-demo.html](../assets/paper-collage/paper-demo.html)支持按种子生成、换一张和下载。Python 仅用于批量准备 HTML／压缩 PNG，纸面算法仍在前端 Canvas 2D 执行。

```html
<canvas id="paper"></canvas>
<script src="paper-texture.js"></script>
<script>
const canvas = document.getElementById('paper');
const result = PaperTexture.render(canvas, {
  seed: 24680, width: 1080, height: 1528,
  folds: 18, strength: 0.8, grain: 0.65, warmth: 0.45
});
// result: version、options、geometry、drawMs
// await PaperTexture.toBlob(canvas) 得到 PNG Blob。
</script>
```

`PaperTexture.geometry(options)` 返回折痕几何，可用于检查复现；`PaperTexture.defaults` 给出默认值。seed 为0..4294967295整数；宽高128..4096整数；folds为0..40整数；strength／grain为0..2；warmth为0..1。超范围或非数字会报错。生成前设置整组画布比例；算法在1080×1528参考坐标上缩放，横竖比例差异很大时需重新审视折痕外观。

## 生成方式和性能

低分辨率多尺度明暗构成纸面；局部渐变带描出折痕；小块随机噪点和短纤维形成颗粒。不为每条折痕遍历整幅画布，不持续动画。内部使用 OffscreenCanvas（可用时）作临时画布，但**没有自动放到 Worker**，render 是同步调用。

生成速度取决于设备、尺寸、折痕与编码。绘制、PNG编码、Python无损压缩、浏览器启动、字体与整页截图是不同阶段；`drawMs` 仅计绘制，不能作为完整交付耗时。交互调参可防抖，批量逐页处理并及时释放画布；已确定纸纹直接缓存，不在滚动、窗口 resize 或每次截图时重算。

相同版本、参数与浏览器下可复现同一像素结果；跨浏览器的抗锯齿可能不同。强度、颗粒、暖度不改变折痕几何；seed 才改变分布。保存 `version + options`，需要跨设备完全一致时交付已固化的 PNG。

## 批量固化，再共用导出

共用导出器只接受静态 HTML/SVG/图片，不能将 Canvas 或脚本留在成品中。先使用[prepare_paper.py](../scripts/prepare_paper.py)：

```bash
# 从本 skill 目录执行，输出目录需为空。
python scripts/prepare_paper.py --html /绝对路径/已填素材的travel.html --output /绝对路径/paper-ready
python scripts/export.py --html /绝对路径/paper-ready/ready.html --output /绝对路径/final
```

两步均可加 `--browser /绝对路径/Chrome`，否则使用 Playwright Chromium。依赖沿用本 skill 的 Playwright／Pillow，无新增图像算法包。

- 输入页面为 `article[data-style="paper-collage"][data-page]`，每页有 `[data-paper-layer]`。母版已配置这些标记。
- 不传 `--seed` 时读取每页 `data-paper-seed`；传入时从基准种子按页加7919并取uint32，适用于任意页数。可传 `--width --height --folds --strength --grain --warmth`；宽高必须与实际页面一致。
- 输出 `ready.html`、逐页纸纹 PNG、`paper-manifest.json`，包含实际参数、折痕、绘制时间和背景解码检查。所有照片、中文、图形仍原生保留，脚本替换标记的纸纹层。母版不附带 WOFF2，无须复制不存在的字体文件；如工作 HTML 显式声明了本次提供的本地 `@font-face`，固化脚本按输入HTML目录解析并内嵌实际文件，已有 data URL 字体原样保留。未声明本地字体时直接保留字体栈，后续由[共用导出字体链路](fonts.md)处理；固化阶段自身不下载远程字体。
- 纸纹生成在独立空白浏览器页中进行；输入 HTML 保持脚本禁用。固化脚本不准备照片、不修正文案、不替代共用导出器的最终检查。

## 避免静态导出时纹理丢失

较大的 PNG data URL 经 CSS 自定义属性 `--paper-texture` 展开时，可能导致浏览器静默丢弃背景。仅收到“导出成功”不足以证明纹理存在。

固化脚本先**无损压缩 PNG并校验像素不变**，再用直接 `background-image:url(data:...)` 声明匹配每页纸纹层，避免大 data URL 经自定义属性展开。每页主纸面与照片纸纹共用一个规则。脚本检查实际 computed background、解码与页面尺寸；失败不输出成功的 ready.html。最终仍需检查导出 PNG 的空白纸面与375px预览，确认折痕／颗粒没有消失，也未压过正文。

浏览器实时预览可用短 Blob URL，替换纹理时先保留旧 URL 至新图片加载，再 revoke；交付时改为静态内嵌 PNG。不要把临时 Blob URL 当作离线永久资源。

## 固化失败后的处理

| 现象 | 处理 |
| --- | --- |
| `Paper compression changed pixels` | 停止最终导出。本页纸纹与 `ready.html` 不会写入，前面已完成的纸纹保留供排查；输入 HTML 不变。检查 Pillow 的 PNG 编码与运行环境，排除颜色转换或有损优化后，用相同 seed/options 在新的空目录重新固化。不能跳过像素检查或把部分纸纹当作整组成功。 |
| 页面与纸纹尺寸不一致 | 核对 article 的实际宽高与 `--width/--height`，保持整数像素且两者一致；修正制作副本后换新空目录重做，不能拉伸成品蒙混通过。 |
| 输出目录非空 | 保留旧目录，另选新的 `--output`；不要删除已确认成品后盲目重跑。 |
| 浏览器或字体文件缺失 | 指向宿主已有的浏览器或本次授权 WOFF2；未取得资源时停止此步骤，列出缺项，不改写用户文案。 |

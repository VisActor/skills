# HTML与图片导出

最终HTML含UTF-8、内联CSS与一个或多个 `<article data-page>`，默认1080×1440整数像素画布；每页按DOM顺序导出。文字、箭头、编号和路线可编辑，不用整页栅格图代替排版。照片与实际加载的自定义字体内嵌，离线成品不依赖外部子资源。

先运行 `python scripts/check_environment.py`；脚本不会安装软件。需要Python≥3.10、Playwright≥1.49,<2、Pillow≥10,<13和可执行Chromium。已有浏览器对环境检查和导出均传 `--browser /绝对路径/Chrome`。

```bash
python scripts/export.py --html /绝对路径/travel.html --output /绝对路径/空输出目录 --draft /绝对路径/定稿.json
```

导出器调用本目录内的字体加载与环境检查，按[字体规则](fonts.md)准备字形，阻止页面外部子资源，再检查画布、文字越界、图像解码和占位。成功生成 `magazine.html`、`page-01.png` 等、`images.zip`、`report.json`。用户下载 `成品/` 下的逐页 PNG 和独立 `图文.html`；成品预览内嵌逐页 PNG 和 `--draft` 的标题、正文、话题，制作稿与来源清单存放在工作目录。手头只有制图稿时可省略 `--draft`，预览会展示图片和制作稿标题。输出目录必须为空；失败诊断在报告中，不交付部分PNG冒充成功。

两套风格共用此导出器；输出名magazine.html不决定风格。真实地图和原生标注用diagram。

模板含示例文案和图槽占位，不可直接作为正式作品导出。内容图保留 `data-image-policy="raster"`，按[素材规则](materials.md)替换真实资源后才移除占位标记。准确的路线解释图可用 `diagram`，装饰可用 `decorative`，均说明用途。把几何占位转成PNG或改成diagram不能代替素材准备。

实际查看每页原尺寸与约375px预览，检查中文、照片、图注、路线端点、编号与交通标签以及全文完整性。字重／字体回退如实记录。自动检查不证明事实、透明边缘、视觉叠压或场景图片正确。

复古纸张拼贴风默认1080×1528，导出前按[纸纹协议](paper-texture.md)运行 `prepare_paper.py` 固化背景；提交生成的 `ready.html`，不能保留 Canvas／脚本或临时 Blob URL。原生照片与纸纹层分离，逐页确认最终 PNG 中纸纹可见。

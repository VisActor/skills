# 视频字体来自工作环境

视频和图文使用同一字体资源原则：先读取工作环境已有的字体/字体目录/字体服务，按本题选标题与正文；skill不携带字体二进制，不限定几款内置字形，也不暗中用包内字体覆盖工作环境。制作前由AI检查环境字体清单；资源不足时按图文的字体加载方法把有许可的资源取得到本次工作目录，再配置给视频，不写回skill目录。

字体加载通过仅证明资源可用。还要用本篇标题与一句正文实际打样，比较笔画、斜度、字面与字号，再说明标题/说明/数字如何分工。展示型片头通常需要比系统默认正文更鲜明的字形；用户明确要极简或指定字族时照做。花字是字体、色彩、衬纸/描边与动态的组合，不能只靠加粗或换CSS字体名称。

## 共用环境配置

传入`--font-config /工作环境/video-fonts.json`，或设置`SHORT_VIDEO_FONT_CONFIG`。可复用图文的外部fonts.json作为manifest（同样的family/weight/style/file/licenseFile/unicodeRange字段）。实际字体只复制本篇选中的字族/字重到成品工程，以便出帧和重开稳定；不是复制整个环境目录。

```json
{
  "mode": "files",
  "roles": {
    "body": {"family": "环境提供的正文字体", "weight": 400},
    "heading": {"family": "环境提供的标题字体", "weight": 700}
  },
  "manifest": "fonts.json"
}
```

也可把图文字体清单直接放在`faces`数组里。路径相对配置/manifest所在目录；WOFF2/WOFF/TTF/OTF均可，TTC先在环境中导出所需face。静态字重须匹配，变量字重可声明区间；许可证或使用授权文本必填。numeral角色可单独配置，省略时沿用body。字族任意，不能把`body`写死成某个模板专用字体。

只使用环境已安装字体时设`mode:system`，roles中给准确family，可选local给实际本地face名称。也可在`visual.fonts`写body/heading角色，此时明确按环境系统字体加载。缺配置时报出需要配置的入口，AI应先检查本次环境并补齐，不让用户填写内部表单。找不到所选字体则停止出帧并修环境，不把系统回退稿当完成品。

## 渲染与检查

渲染器按body/heading/numeral角色读本次配置。FontFace解码和所需字重加载完成后才设window.ready，随后在导出前检查真实字形。`font-resolution.json`记录环境选择/资源哈希，`window.videoFontReport`记录加载结果。仅document.fonts.check返回true不能证明中文没有回退；制作检查用包内`inspect_video_fonts.mjs`在已有受管Page上调用`inspectVideoFonts(page)`，查看CDP报告的真实绘制字体与glyphCount；文件模式若中文/字母落到非自定义字体则阻止出帧，不把缺字回退当作已配置成功。标题和正文都检查，包含本篇实际文字的中文、拉丁字母和数字。emoji如由环境emoji字体补足需记录，不把它当作中文主体缺字。

正文、标题和编号可以有不同字重，但必须来自配置真实支持的字重，不靠合成加粗伪造。缺字/加载失败先换环境中可用的字体或补资源，再检查换行与边界、手机可读性。只有本次实际使用的字体进入成品；skill安装包不应出现视频WOFF/TTF/OTF资源。

旧成品仍保留自己的字体和播放能力。显式重导旧计划也改为提供所需的环境配置；如需复现旧字形，把旧成品中有权复用的字体作为本次外部环境资源，不重新塞回skill包。

标准逐帧导出器要求inspectVideoFonts完成，并把实际字体检查写入font-verification.json。系统模式的真实字族仍要与环境清单核对；字体家族本地名称可能不同于CSS别名。

系统模式会核对真实绘制字族；本地化字族名不同时，可在该角色allowedFamilies中声明环境清单已确认的名称。不要用此项放行未核对的缺字回退。

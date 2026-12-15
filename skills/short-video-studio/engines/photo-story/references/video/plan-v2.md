# 四部分计划 v2

AI写定JSON，用户不需填表。顶层version:2、title、copy（完整发布稿）、presentation、assets、可选actors/locations/camera、opening、scenes、global、pace。先按[观看目的](scene-design.md)选主机制，再补素材。以下是造型展示的窗口骨架，不能把字段占位当作可直接构建的工程。

```json
{
  "version": 2,
  "title": "本篇主题",
  "copy": {"title": "本篇标题", "body": "本篇完整定稿", "hashtags": []},
  "presentation": {"purpose": "showcase", "primaryMechanism": "window", "reason": "本篇展示真实造型，窗口承接人物与单品检查"},
  "assets": [{"id": "photo-a", "src": "实际照片.jpg", "source": "实际出处", "credit": "摄影来源", "crop": [0, 0, 1, 1]}],
  "actors": [{"id": "photo-a", "number": "01", "label": "本套造型", "paper": "#FFFDF9", "photo": "实际照片.jpg", "cutout": "对应透明人物.png", "bbox": [0, 0, 500, 900], "source": "实际出处", "credit": "摄影来源"}],
  "opening": {
    "kind": "editorial-cover", "duration": 2,
    "titleLines": ["本篇主题"], "titleSizes": [150], "photoIds": ["photo-a"],
    "readingSeconds": 1.5, "actionSeconds": 1.5, "captions": []
  },
  "scenes": [{
    "id": "first", "function": "look", "title": "本套造型", "duration": 3, "actorIds": ["photo-a"],
    "design": {"mechanism": "window"}, "readingSeconds": 2.6, "actionSeconds": 1,
    "captions": [{"text": "从定稿写定的本幕原句", "emphasis": ["本幕原句"], "sourceRefs": ["body"], "start": 0.2, "end": 2.8}]
  }],
  "global": {
    "music": {
      "soundtrack": {"mode": "music", "reason": "本篇实际选段依据"},
      "tracks": [], "beatMaps": [],
      "transitions": [{"frame": 60, "effect": "crossfade", "frames": 7, "sync": "free", "reason": "先读完主题再进入造型窗口"}]
    },
    "visual": {
      "palette": {}, "paletteReason": "本篇配色依据", "artReason": "本篇视觉依据",
      "typography": "本篇实际环境字形意图", "surface": "paper", "edge": "clean",
      "radius": 8, "strokeWidth": 1, "shadowOpacity": 0.15, "grainOpacity": 0.08,
      "captions": {"mode": "eli5", "treatment": "camera-editorial", "size": 64, "y": 1520}, "panels": []
    }
  },
  "pace": {"version": 2, "mode": "brisk", "transitionSeconds": 0.23333333333333334, "reason": "实际阅读与动作时间"}
}
```

上面为字段示意，空palette/tracks不可构建，bbox必须换成实际原照中的人物框并与透明图对应，主体字段见[主体与镜头](plan.md)。duration在30fps帧格，片长由阶段相加、不限15秒；4–6秒持留需holdReason，过长拆镜。每幕容纳转场和readingSeconds/actionSeconds，字幕停留另按原句校验。

若本篇确为保留原照环境的照片故事或平铺讲解，可将presentation明确设为`{"purpose":"photo-story","primaryMechanism":"scrapbook","reason":"本篇要保留原照中的实际环境关系与纸页批注"}`走HTML剪贴手账分支；不要仅为省去alpha就将普通造型展示改名为photo-story。

assets为原照，crop归一化；actors沿用原照+alpha+bbox与来源，locations沿用实景src/source/credit/license。幕字段见[每幕](scene-design.md)，片头与第一幕共享已出现对象；carry只引用上一幕实际出现的主体/原照。

音乐协议见[音乐](global-music.md)，包装见[视觉](global-visual.md)。构建保存authored-plan.json原始字节，movie.json为技术展开；离线工程含原照、字体与许可、音频署名、可编辑源码，运行不依赖仓库维护目录。

新作需写presentation并实际实现所选主机制；camera-editorial需有原句重点。此前冻结计划缺这些声明时，仅重导可用`--legacy-reexport`；重复同一照片视图冒充拆解仍会拒绝。

## HTML剪贴手账分支

共同使用上述四部分计划与文案。primaryMechanism为scrapbook时，design.elements承载HTML图层，global.music显式选曲并定义纸页转场/动作音效，global.voice定义正式人声。统一prepare_video入口分派，不安装第二个skill；实际字段与导出见[剪贴手账](scrapbook.md)。原机制的计划和构建协议保持。

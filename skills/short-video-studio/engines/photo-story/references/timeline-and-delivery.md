# 时间轴与交付

## 共用时间轴

计划可以先用 Markdown；进入可精确编排的执行路径后，以实际媒体更新。用户已有格式时沿用，必要时等值导出本包检查格式。不要把内部记录 JSON 直接当成某个生成工具的 API 参数。

[示例](../templates/timeline.example.json) 是一条 24 秒短片的计划记录，媒体路径与时间为示意，不是实际成片。格式如下：

- `version`：当前为 1。
- `status`：`planning`、`production` 或 `delivered`，分别是规划、制作、已交付。
- `title`、`canvas`（`width`、`height`、`fps`）、`duration`：成片基本信息，秒为单位。
- `assets`：`id`、`kind`（`image`/`video`/`audio`/`font`）、`role`、`path`、可选来源 `source`。路径相对于时间轴文件；远程 URL 可记录，检查器不负责下载。
- `scenes`：`id`、`role`（通常为 opening/body/ending）、`start`、`end`、`purpose`。按顺序覆盖全片，不重叠；实际转场重叠用事件表达，不让内容段落重复计时。
- `events`：`id`、`type`（`image`/`video`/`text`/`voice`/`music`/`sfx`/`transition`）、`start`、`end`，可有 `scene_ids`、`asset_id`、`source_start`、`text`、`speaker`、`design`、`timing_basis`。图像/视频/声音事件引用真实素材 ID，文字单独写文本。`source_start` 是原始媒体取用起点，默认 0；正常速度取用区间长度等于事件时长。有变速、循环或其他复杂混音时，在实际工程另存完整参数，不以此简化格式代替。
- `markers`：可选。`id`、`time`、`kind`、`source_asset_id`、`timing_basis`（`estimated`/`measured`）；音乐拍点必须标记实际来源。测量时间按成片时间坐标记录；换音轨或移动音轨后更新。
- `output`：实际文件相对路径 `mp4`、可选 `preview`。计划时可以没有。

`scene_ids` 可为多个，容纳跨镜头旁白；音乐可不归单幕。同一说话者两句不能重叠。正常对话不同说话者的有意重叠由设计记录解释。

样音 `role: voice-reference` 不能作为正式 `voice` 事件的音轨；正式人声用 `role: narration` 或其他准确用途。`timing_basis` 区分估计和实际对齐。已有视频可作为 HTML 中的一个素材层并按允许用途保留其原声，但它不是替代整片 HTML 编排的生成路线。

## 检查命令

```bash
python3 scripts/check_project.py /绝对路径/timeline.json
python3 scripts/check_project.py /绝对路径/timeline.json --require-local-media
python3 scripts/check_project.py /绝对路径/timeline.json --delivery
```

第一个命令检查逻辑；第二个检查引用素材在本地；第三个要求真实 MP4、已交付状态和输出探测。交付检查使用环境中的 `ffprobe`，不自动安装。读取的是编码、尺寸、帧率、音轨和时长；这些不证明叙述正确或效果好。

检查器不解析远程文件、不下载、不替代宿主审片规则，不自动修正内容。先看错误原因，再在真实工程修改。暂缺本地媒体的计划能过逻辑检查，不代表可以渲染。

## 输出与预览

默认有声 MP4。分辨率、比例和帧率按输入与实际路径确定；通常使用广泛可播的 H.264/AAC，但不伪造工具不支持的转码。检查是否存在音轨、时长是否与工程吻合。必要时用宿主允许的方式核对首尾、正文、字幕和音画同步；不允许自动审片时标记为待用户审阅。

有本地 MP4 时可创建同目录播放页：

```bash
python3 scripts/make_preview.py /绝对路径/film.mp4 --output /绝对路径/preview.html --title '本期主题'
```

预览页使用旁边的实际视频文件，无联网依赖。连同 MP4 一起分发；它是播放页，不是可编辑动画工程。正式工程另含根 HTML、各幕 HTML、CSS/动画、素材、时间轴和依赖声明，不只交付播放器。

交付时展示真实可访问的文件，说明完成和待确认部分。本地文件用宿主支持的文件入口。包中不夹带账户凭证、node_modules、缓存或无关原始资料；保留 package.json 和可用锁文件以恢复依赖。

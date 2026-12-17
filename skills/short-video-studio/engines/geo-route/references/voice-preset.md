# 选定声音：工坊官方双音色（Edge TTS）

本工坊全线采用严格双音色 `edge-tts` 体系（零私有服务器依赖，Apple Silicon / Linux / 豆包云容器行为完全一致）：

- **官方女声（`female`）**：`en-US-AvaMultilingualNeural`，`rate=+10%`，`pitch=+0Hz`（原声不降调、语速略微轻快），默认用于旅行攻略、穿搭/照片叙事与概念图解。
- **官方男声（`male`）**：`zh-CN-YunxiNeural`（云希），`rate=+8%`，`pitch=+0Hz`，默认用于榜单倒数、从夯到拉、红黑榜、等量 PK、仿真聊天与金字塔榜。

## 生成与导入方式

已有用户认可的同稿逐句录音时，优先通过 `--voice-lines` 复用。无现成录音时，`prepare_video.py`（默认 `--tts auto`）会自动检测并按需安装 `edge-tts` 逐句合成 24kHz WAV（`-18 LUFS` 响度归一 + `-42dB` 首尾静音裁剪）：

```bash
# 默认跨平台自动合成（女声 AvaMultilingualNeural +10% / 男声 YunxiNeural +8%）
python3 scripts/prepare_video.py 计划.json --out 工程目录 --font-config 环境字体.json --tts auto

# 也可先单独生成声音再导入
python3 scripts/synthesize_voice.py /绝对路径/recipe.json --out /绝对路径/voice-lines --backend auto --voice-gender female
python3 scripts/prepare_video.py /绝对路径/plan.json --out /绝对路径/film --font-config /绝对路径/fonts.json --voice-lines /绝对路径/voice-lines/voice-lines.json
```

导入清单格式：`{"preset":"en-US-AvaMultilingualNeural","lines":[{"id":"与caption相同的id","text":"该句定稿","path":"speech-000.wav"}]}`。每个 caption 恰好对应一条录音，文字一致，只允许视觉换行不同。

## 响度、时间轴与混音

- 人声统一经 `loudnorm=I=-18:TP=-2:LRA=8` 与首尾静音裁剪处理，不叠加降调滤镜。
- `prepare_audio.py` 以实际录音时长自动延长对应字幕、画面和幕内元素；声音不被截断，不为塞进旧时长强制加速。
- 音乐保持原曲速度和取用位置；默认人声出现时通过 `sidechaincompress` 压低音乐，音乐、旁白、动作音效仍是独立音轨。`--no-duck` 可保留固定音乐增益。

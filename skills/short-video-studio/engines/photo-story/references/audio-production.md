# 正式声音准备

新作从[四部分计划](video/scrapbook.md)统一入口准备：默认 `global.voice:{mode:"narrated",gender:"female"}`，由 `prepare_video.py --tts auto` 直接调用跨平台免费 `edge-tts` 官方双音色（女声 `en-US-AvaMultilingualNeural` `+10% / +0Hz`、男声 `zh-CN-YunxiNeural` `+8% / +0Hz`，零私有服务器依赖）；外网受限时可经 `--voice-lines` 导入同稿逐句录音；BGM 显式从本包[两首索引](music-library.md)选取。

`prepare_audio.py` 与 `video_structure.py` 均按实际语音时长自动延展对应镜头、保留音效时长，并在人声段自动 sidechain 压低 BGM；不变速音乐，不用旧句音频充当新稿。每个 caption 与正式录音 ID 和文本一一对应；录音与处理元数据随工程保存。没有真实音轨时不能改 `audio_required:false` 绕过；显式无人声与静音分别记录本轮用户选择。

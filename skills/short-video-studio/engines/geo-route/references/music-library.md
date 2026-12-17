# 配乐索引与选段

默认从本包 `assets/music/catalog.json` 选择音乐。当前只内置用户试听后选定的两首：

| 曲目 | 作者 | 情绪与试听依据 |
| --- | --- | --- |
| Cold Funk | Kevin MacLeod | 放松律动；本轮选定的试听段从原曲12秒起 |
| Life of Riley | Kevin MacLeod | 清爽明亮；本轮选定的试听段从原曲8秒起 |

两首完整官方 MP3 在 `assets/music/tracks/`，离线可用，保留来源、SHA-256和 CC BY 4.0 署名。内置索引、音频和备用中都不再保留其他曲目或仅参考候选。场景标签用于发现，不代表每个主题都适合这两首；按本篇情绪试听，安静或沉重的主题不强套轻快音乐。

用户给定音乐、要求保留或静音时优先。默认只在当前两首中选择，不为补备用而恢复旧曲库；用户明确要求扩充或提供其他音乐时，再核实授权并使用外部曲目。

## 使用范围与取曲

`--use personal|commercial|advertising|client` 分别表示个人内容、商业用途、广告、客户项目；继续核对许可和署名。当前两首的完整音频优先从包内读取，不依赖联网。工具支持外部目录的下载/仅参考状态，但这不代表本包还有其他默认曲目。

## AI负责选择，工具负责取曲

1. 用户给定音乐、要求保留或静音时优先。新作根据本篇情绪、动作密度、有无人声选择候选，不仅看菜名、目的地或“轻快”标签。
2. 用`list`看适用场景、情绪、作者BPM、片段起点和可用时长。这里BPM来自作者目录，不冒称自动检测；初始条目也不代表用户已认可。实际试听两三段再判断，在成片中比较开/中/末、起拍与结尾。安静的主题不强塞欢快音乐。
3. AI写定曲目ID、片段ID与理由后运行`resolve`。工具按索引下载、校验SHA和实际音轨长度，将音频放进当前工程，生成新的计划和署名文件；保留所有文字、脚本、时长、照片和地图路径。它不自动选歌，不把音乐强行循环到片长。
4. 将实际音轨写入`global.music.tracks`，用[全局音乐与转场](video/global-music.md)分析瞬态候选、试听并确认卡点，再构建/混音。候选不等于音乐学意义上的节拍；不自动做旁白ducking。只换音乐时先保留已确认画面时序，不为卡点压缩阅读时间；需要调整切点时重新确认并渲染画面。

```bash
python3 scripts/music_library.py list --scene outfit --mood relaxed --use commercial --limit 8
python3 scripts/music_library.py list --scene travel --limit 4
python3 scripts/music_library.py resolve plan.json --out plan.music.json --track 曲目ID --segment main --use commercial --reason "本篇为什么适合这段音乐"
```

场景可为`outfit|travel|food|emotion`。兼容顶层`audio/soundtrack`计划及原生v2的`global.music`，写回原结构；换曲后若已有拍点映射，会标记`needsBeatReview`，不能照用旧音轨的拍点。选择曲库片段不会自动重新编排转场，须按实际所选音频重新分析、试听并确认。输入、输出计划放在同一目录，输出使用新文件名，保持原素材相对路径。既有背景音乐要有明确换曲意图，再加`--replace-bgm`；不覆盖用户原计划。音轨需明确`role:bgm|voice|sfx`，口播/音效保留。

默认音频保存在工作目录的缓存与`assets/music`，不写入安装的Skill目录；`--cache`可指定任务缓存。最后得到`plan.music.json`、`plan.music.music.json`取曲回执和`plan.music.music-credits.txt`署名文本。选择记录区分请求曲目与实际使用曲目、网络下载与备用、原曲起点与本地文件内部起点。缺少合适项或时长不够就报具体缺口，不偷偷换一首、不补静音，也不降级成几段音符合成。

离线可用`python3 scripts/music_library.py --offline resolve ...`；只会使用显式选定的随包完整音频。需要更长片段时用足够长的原曲、另选音乐或明确编排后续音轨；不会改变视频片长。

## 反馈与更新

用户明确说喜欢或不喜欢时，记到工作目录的反馈文件，不将AI自行选择算作用户认可：

```bash
python3 scripts/music_library.py feedback --file music-feedback.json --track 曲目ID --segment main --status approved --reason "用户的原反馈"
python3 scripts/music_library.py list --scene travel --feedback music-feedback.json
```

`rejected`片段从该反馈文件参与的列表排除，`approved`优先展示；`resolve`也可传`--feedback`将真实认可状态写进记录。同系列还应查看最近作品的选曲，避免反复用同一首。

仅在用户明确要求扩充时提供本地`--catalog`，或将增量JSON放在稳定HTTPS地址，通过`--catalog-url`或环境变量`SHORT_VIDEO_MUSIC_CATALOG_URL`读取。每次显式配置远端索引时重新读取并验证；不可用则报告并保留内置索引。远端仅提供数据和音频地址，不替换脚本，也不授予访问本机文件的能力。首版音频使用作者官方直链，不要求先部署自有音乐服务器；尚未配置的远程索引不能声称已经上线。

## 署名与素材边界

结果HTML、可编辑工程及单独署名文本保留实际曲名、作者、来源、许可链接和截取/转码改动。发布时将该署名带入发布说明；不改写已确认正文或逐页脚本。曲目可用范围以索引原页为依据，不把授权曲目称为“抖音热歌”，也不从参考视频抽走原曲当生产曲库。

用户明确希望原创音乐时可调用宿主音乐模型，试听后再作为新的曲库条目；简单离线编谱合成用于用户要求的草稿实验，不能作为缺音乐时的默认正式配乐。

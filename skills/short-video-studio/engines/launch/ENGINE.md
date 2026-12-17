> 本文件是 `short-video-studio` 的 **launch** 引擎说明。路由与模版选择以上层 [SKILL.md](../../SKILL.md) 和 [模版目录](../../references/template-catalog.md) 为准；下文保留引擎的原始制作细节，其中的题材举例只是示例，模版本身按展现形式通用（强绑定类除外）。

| 模版 id | 名称 | 引擎机制 |
| :-- | :-- | :-- |
| `launch-showcase` | 代码游标宣言 + 能力快闪（默认 3:4 竖屏） | `code-manifesto-showcase` |
| `eclipse-cinema` | 黑曜石星跃 + 日蚀微距大片 | `eclipse-cinema` |
| `hardware-3d-reel` | 3D 触感按键 + 丝带剪辑台快剪 | `hardware-3d-reel` |
| `art-style-flash` | 艺术史风格快闪（128 BPM 无旁白） | `art-style-flash` |
| `kinetic-drop-launch` | 潮牌/硬件发布会巨字卡点（120 BPM 无旁白） | `kinetic-drop-launch` |

# 产品与开源仓库宣传视频制作（`product-promo-video`）

面向 GitHub 开源仓库、AI Agent Skills 体系、开发者工具与 SaaS 产品官宣场景的**纯代码确定性宣传片生成 Skill**。全程 **零文生视频大模型抽卡**，采用 **「谱通量节拍检测与帧对齐节拍器先行（`beat_grid.py` → `beat_grid.json`）→ 按节拍器严格推导视觉时间轴（`timeline.json`）→ 参考原曲 BGM（`assets/audio/opus_showcase_bgm.m4a`）叠加 Riser / Hit / Whoosh 润色转场」** 的音频优先管线，导出 `0.000ms` 零漂移卡点的有声 MP4 与可二次编辑网页工程。

## 核心呈现机制

1. **`code-manifesto-showcase`（代码游标宣言 + 多模态能力快闪秀）**：
   - **第一幕 · 终端游标宣言（Act I）**：深邃黑底 + 琥珀色块状闪烁光标逐字敲出核心技术主张（内置 `text-wrap: balance` 防孤字换行），背景渐显源码矩阵，随后经浅雾反相双行语义过场与 Riser 铺垫切入能力秀。
   - **第二幕 · 节拍章回卡 + 实机动态舞台 + 鼓点密集快闪（Act II）**：交替呈现「高对比巨字章回卡（军鼓重拍下划线甩出 + 重低音落拍硬切）」与 **8 种通用纯代码动态舞台**（内置 `SmileySans-Oblique` 得意黑 / `Syne` / `Space Grotesk` 展示字体、4 种能力切换转场、底部 120 BPM 跳动频谱条与无边框极简布局），并支持高潮鼓点段的 `rapidMontage` 半拍连切快闪卡：
     - `live-media`：实机录屏（`framesDir`）/ 网页预览窗（`browserBar`）与**双模式多图画廊**（浅色极简 3 轨曲面流 `concave-ribbon` + 暗黑深空 3D 纵深穿透画廊 `depth-flythrough`，相邻多图章节可明暗交替防重复）
     - `waterfall`：三栏反向错速滚动瀑布流墙（`imagesDir` / `images[]`，适合杂志排版、海报、设计稿合集）
     - `chart-race`：动态数据图表与多维指标增长舞台
     - `editorial-spread`：瑞士网格杂志信息图拼版舞台
     - `deck-stage`：3D 透视发布会幻灯片扇形舞台
     - `card-fan`：多赛道图文卡片扇形陈列舞台
     - `phone-reel`：真机样机快切 + 悬浮互动气泡舞台
     - `code-architecture`：双栏源码窗口 + 架构闭环节点流舞台
   - **第三幕 · 暖金散景收束与尾奏和弦定格（Act III）**：Canvas 实时渲染景深暖金散景光斑，先浮现总结宣言，再精确卡在尾奏主和弦落拍处揭晓单行不换行品牌主标题、核心指标行与仓库地址徽章。
2. **`eclipse-cinema`（黑曜石星跃 + 日蚀微距大片）**：星际速度线钩子 → 行星地平线日蚀光弧工作台微距打字 → ASCII 代码矩阵 + 光学激光切割转场 → 纯黑虚空真机录屏/海报轮展 → 地平线光弧品牌终章。适合 AI Agent、开发者工具与高质感开源仓库官宣。
3. **`hardware-3d-reel`（3D 触感按键 + 丝带剪辑台快剪）**：倾斜暗黑对话钩子 → 3D 珊瑚橙实体方圆按键特写按下 → 熔岩琥珀丝带 3D 暗黑 NLE 工作台 → 电光钴蓝丝带 3D 视口与悬浮白色 3D 控制卡 → 多平面 Z 轴炸开图层穿行 → 高调白光一键导出终章。适合 30 秒高燃产品卡点快剪。
4. **`art-style-flash`（艺术史风格快闪 · 128 BPM 无旁白）**：紫粉蒸汽波开场 → 锚定品牌徽标按 128 BPM 强拍硬切蓝图/彩虹棱镜/克里姆特金箔/波普撞色四大视觉章节 → 0.5 拍极速全作品闪切 → 骤静纯黑高级品牌定格。纯音乐零旁白，极适合多风格能力集合宣传。
5. **`kinetic-drop-launch`（潮牌/硬件发布会巨字卡点 · 120 BPM 无旁白）**：黑底胶片滚轴 + 三斜杠遮罩开场 → 按 120 BPM 踩点切入钴蓝巨字 / 线框粒子 / 戴森风重复字墙 / 猩红潮牌四大章节 → 哑白底红环精准定格。纯音乐零旁白，商业发布会冲击力极强。

> **网页真机录屏（`framesDir`）、多图画廊/瀑布流与默认 3:4 竖屏**：全引擎 5 套机制一律默认竖屏 `3:4`（`1080×1440`），全部原生支持 `image`（静态高清图）、`framesDir`（交互网页/动效录屏帧目录 `f_000.jpg..`）与 `browserBar`（交互网页预览窗框）；`code-manifesto-showcase` 额外内置 `waterfall`（3 栏反向滚动瀑布流）与 `galleryDir` 双画廊模式（`concave-ribbon` 浅色 3 轨曲面流 / `depth-flythrough` 暗黑 3D 纵深穿透画廊）。

## 快速构建与导出流程

1. 阅读 [references/template-spec.md](references/template-spec.md) 与内置示例 [examples/repo-launch-example.json](examples/repo-launch-example.json)，整理目标产品/仓库的定位宣言、核心能力模块（推荐 `120 BPM` 下 11 组模块 + 8 张半拍快闪卡以 1:1 贴合内置 `61.0s` 宣传原曲）及真实截图素材（可选）。
2. 先生成节拍器并编译可寻址 HTML 工程（默认 `--bgm auto` 自动启用内置 `assets/audio/opus_showcase_bgm.m4a` 原版卡点 BGM 并叠加微量的转场润色音效；若传 `--bgm procedural` 则使用纯程序化合成配乐）：
   ```bash
   python3 scripts/prepare_video.py \
     --spec /绝对路径/promo-spec.json \
     --out /绝对路径/promo-project \
     --bgm auto \
     --tts none
   ```
3. 逐帧渲染导出高清有声 MP4：
   ```bash
   python3 scripts/prepare_video.py \
     --spec /绝对路径/promo-spec.json \
     --out /绝对路径/promo-project \
     --bgm auto \
     --render /绝对路径/promo-project/film.mp4
   ```

## 成片与真实性准则

- 仓库名称、架构目录、技能数量与指标须与用户给定事实一致，示例演示数据须标注示意口径，不虚构外部获奖或未核实的线上播放量。
- 所有画面元素、时间轴与音轨均保存在输出工程目录中，方便随时微调文案与重渲染。

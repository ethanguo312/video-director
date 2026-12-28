# Video Director

一套通用型 AI 视频制片 Agent Skill 套件（统一总控入口 `product-video` + 同仓自带 2 个开源配套技能 + 白名单开源子技能按需自动拉取）：让 AI 编程助手根据需求选工具、拆解参考片、编排分镜与时间轴、配音混音、分段渲染、自动质检成片，并在本机积累可复用的制作经验。

**不锁死品牌、风格、画幅或渲染引擎**，不依赖特定技能管理器。只装 Python 3.9+ 与 FFmpeg/ffprobe 即可跑通核心管线；需要外部开源子技能或参考库时，通过内置白名单脚本**用谁拉谁**，不乱装未知代码。

![示例画面，左侧为虚构香水品牌广告，右侧为正弦函数讲解](examples/preview.jpg)

[下载源码](https://github.com/ethanguo312/video-director/archive/refs/heads/main.zip) · [总控技能](skills/product-video/SKILL.md) · [实拍+AI混剪](skills/hybrid-keynote-video/SKILL.md) · [发布会配音混音](skills/zh-keynote-voiceover/SKILL.md) · [编辑示例](examples/Films.jsx) · [MIT 许可证](LICENSE)

## 仓库内置的 3 个开源技能（MIT）

克隆或导入本仓库 `skills/` 目录，即可直接获得以下 3 个原生联动、已脱敏且品牌中立的技能：

| 技能目录 | 定位 | 核心内容 |
|---|---|---|
| [`skills/product-video`](skills/product-video/SKILL.md) | **统一总控导演入口** | 路由调度、参考片拉片、AI 镜头可控生成与三分离审片（`ai-directing.md`）、词锚点时间轴与 `--lint-plan`、Remotion 分段缓存、自动硬质检、离线画框审片台、留存复盘与本机自学习 |
| [`skills/hybrid-keynote-video`](skills/hybrid-keynote-video/SKILL.md) | **实拍 + AI 2K 混剪工作流** | 三镜暗调和谐混搭方法论、I2V 底图排雷与 6 条视觉红线（含越轴/反机械感）、L-cut/J-cut 跨切点、动态跳角水印精确测算脚本（`inspect_watermarks.py`）、2×2 四宫格同屏对比脚本（`make_quad_compare.py`）、深浅分治字幕与 Remotion 真 2K 导出配方 |
| [`skills/zh-keynote-voiceover`](skills/zh-keynote-voiceover/SKILL.md) | **中文发布会配音与混音** | 零 API Key `edge-tts` 分句动态语速、中文多音字/断词预检（`--lint-only` / `--strict-pronunciation`）与 `WordBoundary` 精准裁切（`synthesize_keynote_voice.py`）、7 类弹性交互微音效（`generate_keynote_sfx.py`）、104 BPM 自动侧链闪避 BGM（`generate_ducked_bgm.py`）与 Remotion/JSON 字幕清单 |

## 直接描述想要的结果

- 「用这份录屏做一分钟新手教程，保留真实点击顺序，加步骤字幕。」
- 「把这篇文章做成 30 秒竖屏讲解，先给我看分镜。」
- 「做一支无声品牌短片，让产品先出现，最后停两秒展示品牌。」
- 「给这条 2K 产品宣传片配发布会质感中文配音、弹性微音效和自动闪避 BGM。」
- 「用同一段流程做三张风格稿，选手机上最容易看清的一版，再做 10 秒样片。」
- 「拆解这条参考片，重点看第 2 到 4 秒的动作，按我们的品牌和素材写一版原创分镜。」

![同一流程的工程蓝图、几何海报和数据仪表三种原创构图](examples/styleframes.jpg)

这组三稿共用[一份画面源码](examples/styleframes/index.html)，分别取第 0、1、2 秒。已有品牌规范时沿用原方案；需要探索时，先对比同一画面再决定整片风格，也可直接通过文字、品牌色板或参考片自由定制。

## 核心脚本一览（`skills/product-video/scripts/`）

核心管线全部为纯 Python 标准库 CLI（调用本机 FFmpeg / ffprobe / git / SQLite）：

| 脚本 | 能力说明 |
|---|---|
| `doctor.py` | 只读检测本机工具、可选子技能路径、剪映 MCP 就绪状态与本地参考库索引 |
| `fetch_optional.py` | **白名单开源按需拉取器**：按需拉取缺失的开源子技能或只读参考库索引，绝不执行上游安装脚本，绝不拉取闭源工具 |
| `catalog.py` | 离线检索本地风格库、案例库与视频工具目录（不联网、不执行上游指令） |
| `reference.py` | 本地拆解参考片：检测切点、抽首中尾及局部密集帧接触表、统计音轨，生成 `VIDEO.md` 与 `timeline.json` |
| `timeline.py` | 校验时间轴、按口播词时间戳自动编译精确帧号（`--words`）、渲染前分镜体检（`--lint-plan`）、导出 SRT 与节拍音轨 |
| `render_segments.py` | Remotion 按镜头哈希缓存分段渲染，支持 `--max-seconds 30` 快速试渲前段，改单镜其余镜头自动 `reuse` |
| `check_video.py` | 成片自动硬质检：分辨率/帧率/时长、死帧冻结、黑/白屏、频闪、音轨电平与削波、MP4 `faststart`、字幕密度 |
| `jury.py` | 生成抽帧接触表并校验独立评审的 7 维度加权报告 |
| `review_board.py` | 生成单文件离线 HTML 画框审片台，支持暂停拖框批注问题帧并导出返工单 |
| `retention.py` | 将发片后的平台留存曲线（CSV/JSON）对齐到 `timeline.json`，定位流失最快的镜头与文案 |
| `review.py` | 本机 SQLite 经验库（`recall` / `learn` / `forget`），按项目与视频类型隔离并沉淀跨项目通用规律 |

## 风格与引擎：完全可自定义

- **视觉风格不预设、不锁死**：遵循「沿用当前项目品牌规范与输出规格，不带入其他项目风格」原则。可自由指定横屏/竖屏/方形、亮色/暗色、写实/矢量/三维等任意方向，或通过 `reference.py` 拆解参考片后原创改写。
- **渲染与剪辑引擎按需选择**：支持复用工程现有栈，也可按[专业引擎选型](skills/product-video/references/styles.md#专业引擎选型)灵活选用 [Remotion](https://github.com/remotion-dev/remotion)、[HyperFrames](https://github.com/heygen-com/hyperframes)（HTML/GSAP）、[Manim](https://github.com/ManimCommunity/manim)（数学图解）、Three.js / Blender（三维）、FFmpeg（实拍快剪）或可选的剪映多轨草稿。

## 安装和检查

克隆仓库或下载源码解压，将 `skills/` 下的 3 个技能目录（或至少 `skills/product-video`）导入助手的技能管理器，或复制到助手个人技能目录（如 `~/.agents/skills/`、`~/.claude/skills/`、`~/.codex/skills/`）。新会话直接描述视频需求即可，未被自动触发时点名 `product-video`。技能仅在对话中按需执行，不常驻后台监听文件。

**基础环境**：Python 3.9+、FFmpeg、`ffprobe`、`git`（用于按需拉取开源子技能/参考库）。运行内置 Remotion 示例另需 Node.js、npm、浏览器和中文字体；运行配音/混剪脚本按需使用 `uv`（自动隔离运行 `edge-tts` / `numpy`）或 `Pillow`。

```bash
git clone https://github.com/ethanguo312/video-director.git
cd video-director
python3 skills/product-video/scripts/doctor.py --project examples
cd examples
npm ci
npm run render
```

## 子技能按需自动拉取方案（最优实践）

本套件采用 **「同仓自带 + 白名单开源用时自动拉取 + 闭源商业项明确隔离」** 的三层策略：

1. **同仓自带（免拉取）**：`hybrid-keynote-video`、`zh-keynote-voiceover` 直接随本仓库提供；若使用者只单独复制了 `skills/product-video`，命中需求时 `fetch_optional.py` 也能自动从本仓补齐。
2. **开源外部子技能 & 开源只读参考库（按需自动拉取）**：日常使用时**无需预先装齐所有生态**。当 `doctor.py` 发现本次任务所需的开源子技能或参考库尚未安装时，助手会直接调用内置白名单脚本 `fetch_optional.py` 按需拉取到你的技能/参考目录，立即可用（也支持你手动一键预拉取）：

```bash
# 查看所有支持自动拉取的开源子技能、参考库，以及仅手工安装的闭源/桌面工具
python3 skills/product-video/scripts/fetch_optional.py --list

# 仅预演不写盘（看会从哪个 GitHub 仓拉到哪里）
python3 skills/product-video/scripts/fetch_optional.py --preset recommended --dry-run

# 按需单独拉取某一个开源子技能（示例）
python3 skills/product-video/scripts/fetch_optional.py --skill video-shotcraft
python3 skills/product-video/scripts/fetch_optional.py --skill remotion-best-practices

# 按需拉取全部 6 个轻量只读参考库索引（风格/案例/工具目录）
python3 skills/product-video/scripts/fetch_optional.py --catalog all

# 一键装齐全部推荐开源子技能 + 6 个只读参考库（已安装项自动跳过，加 --update 可更新）
python3 skills/product-video/scripts/fetch_optional.py --preset recommended
```

> **安全保障**：`fetch_optional.py` 仅允许从代码中写死的公开 HTTPS GitHub 白名单仓库执行 `git clone --depth 1 --filter=blob:none --sparse` 稀疏检出，**绝不执行上游的任何 `npm install`、`pip install` 或 shell 安装脚本**，并在每个拉取的技能目录写入 `.video-director-source.json` 记录仓库、路径与精确 commit SHA。离线或无网络授权时自动降级，不影响核心使用。

### 全部关联技能 / 工具清单与边界

| 技能 / 工具 | 用途 | 开源属性 | 自动拉取 | 来源与说明 |
|---|---|---|---|---|
| `hybrid-keynote-video` | AI + 实拍 2K 混剪、跳角水印测算、四宫格对比 | 作者开源（MIT） | 同仓自带 / 支持自动拉取 | 本仓库 [`skills/hybrid-keynote-video`](skills/hybrid-keynote-video/SKILL.md) |
| `zh-keynote-voiceover` | 中文发布会配音、7 类弹性微音效、自动闪避 BGM | 作者开源（MIT） | 同仓自带 / 支持自动拉取 | 本仓库 [`skills/zh-keynote-voiceover`](skills/zh-keynote-voiceover/SKILL.md)（默认 `edge-tts` 会将待朗读文本发往在线语音服务，保密文本请改离线 TTS） |
| `video-shotcraft` | 网页/产品录屏宣传片、Ink Press 模板与音效（与 `video-talkcraft` 互斥） | 第三方开源 | **支持按需自动拉取** | [Vincentwei1021/video-shotcraft](https://github.com/Vincentwei1021/video-shotcraft) |
| `video-talkcraft` | 旁白/口播驱动的解说与竖屏跟练教程（字级同步 + 108 套动效卡；与 `video-shotcraft` 互斥） | **非商用开源**（PolyForm Noncommercial 1.0.0） | **支持按需单独拉取**（不进默认 preset） | [Vincentwei1021/video-talkcraft](https://github.com/Vincentwei1021/video-talkcraft)（商业用途须先获上游作者授权，默认走本仓 MIT 管线） |
| `lemo-opuscar` | 多画风代码短片引导技能（99 套画风） | 第三方开源 | **支持按需自动拉取** | [lemomo-ai/lemo-opuscar](https://github.com/lemomo-ai/lemo-opuscar) |
| `remotion-best-practices` | Remotion 官方编码与渲染最佳实践 | 第三方开源 | **支持按需自动拉取** | [remotion-dev/skills](https://github.com/remotion-dev/skills) |
| `screen-workflow-review` | 离线录屏操作步骤与耗时复核 | 作者开源（MIT） | **支持按需自动拉取** | [ethanguo312/workflow-replay-skills](https://github.com/ethanguo312/workflow-replay-skills) |
| 6 个只读参考库 | 风格 / 案例 / 662 个视频工具目录 | 第三方开源 | **支持按需自动拉取** | 通过 `--catalog all` 稀疏拉取至 `VIDEO_DIRECTOR_SOURCES`（默认 `~/.local/share/video-director/sources`） |
| `OpenScreen` | 桌面手动录屏辅助工具 | 第三方开源 GUI | 否（用户自装） | [getopenscreen/openscreen](https://github.com/getopenscreen/openscreen) |
| `jianying-create` | 剪映多轨草稿、口播去水词与智能包装 | **商业官方闭源 MCP** | **绝不自动拉取** | 详见下方「关于剪映官方 MCP」重要说明 |

### 关于剪映官方 MCP（`jianying-create`）的重要说明

**剪映 MCP 完全不是必装项！** 不装剪映、不接该 MCP，完全不影响 `product-video` 及所有本地引擎（Remotion / HyperFrames / FFmpeg / Blender 等）的正常使用；`fetch_optional.py` 也会显式拒绝自动拉取它。

如果你**确实希望**利用剪映生成可手动 GUI 二改的多轨草稿、口播去水词或剪映智能包装，启用前请清楚以下 4 件事：

1. **闭源商业环境要求**：需在本机自行安装字节剪映桌面客户端 **`≥ 11.9.1`**（仅支持本地 macOS/Windows 电脑，不支持云主机或 Linux VM），并在你的 AI 助手中接入官方 MCP `@capcut/jianying-mcp` 及其配套技能 `jianying-create`。
2. **数据上传与隐私影响**：
   - 仅列出或打开本地已有草稿：不上传视频素材、不产生费用；
   - **提交制作、包装或 AI 素材生成（如 Seedance）任务**：会将本次需求描述、**所需素材文件**以及必要的账号与设备信息**上传至剪映服务端处理**。因此**严禁对保密资料、未公开产品或高隐私原片启用剪映云端任务**。
3. **费用 / 积分消耗**：提交剪映制作或生成任务会**消耗「剪映积分」**（具体额度消耗可在剪映积分消费明细中查看）。协议规定助手在触发任何上传或扣积分操作前，**必须先向你明示并获得明确同意**。
4. **推荐边界**：只把剪映当作可选的多轨精修与口播快剪收尾台；3D/WebGL、精确数据 HUD、代码动效与隐私原片建议始终留在本地渲染引擎完成。

## 离线检索风格、案例与工具

拉取只读参考库后（`fetch_optional.py --catalog all`），即可完全离线检索：

```bash
python3 skills/product-video/scripts/catalog.py styles "蓝图 isometric"
python3 skills/product-video/scripts/catalog.py cases "demo onboarding" --limit 5
python3 skills/product-video/scripts/catalog.py tools --category promo --tested
```

检索只读本地元数据，不执行上游代码或手册里的指令，结果中的链接和授权条款仍需人工核实。

## 拆解一条参考片

只需本地 Python、FFmpeg 和 `ffprobe`，无需下载任何参考库。完成示例渲染后，从仓库根目录运行以下命令（也可替换为获准使用的本地视频，输出目录需为新目录）：

```bash
python3 skills/product-video/scripts/reference.py examples/out/Dune.mp4 private/dune --fps 30 --focus 3.3 4.3 --every 0.1
python3 skills/product-video/scripts/timeline.py private/dune/timeline.json --lint-plan
```

打开 `private/dune/VIDEO.md`，先看全片总览，再核对每镜首中尾、镜内变化前后和局部密集抽帧。`shots_manifest.json` 保存采样帧号与声音统计，`timeline.json` 可直接编辑并按目标帧率换算。脚本只标候选变化，由助手看图并按[拆解流程](skills/product-video/references/reference.md)补全分析与原创方案。原片画面及分析报告请留在本地。

## 两个可编辑示例与局部改版

`examples/Films.jsx` 完全用代码绘制画面，不引用外部客户文件或图片：`npm run tall` 生成 8 秒竖屏数学讲解 `out/Sine.mp4`，`npm run wide` 生成 7 秒横屏虚构香水广告 `out/Dune.mp4`（均为 30 fps 静音片，可修改 `defaultProps` 调整配色、品牌与文案）。技能内另附 [FieldTrace.jsx](skills/product-video/assets/FieldTrace.jsx)，适合演示表格字段核对。

- **试一次局部改版**：按[分段渲染指南](skills/product-video/references/render.md)渲染 `Dune`，修改[时间轴](examples/timeline.json)第二段的 `notesSize`，保持模式不变并换一个输出文件名再跑，第一段会直接命中缓存显示 `reuse`（修改公共源码会触发全量重渲）。分段模式会静音组件内音频，正式旁白通过 `--audio` 整片混音，频繁改词时可用 `timeline.py draft.json --words words.json --out timeline.json` 自动重算帧号。
- **审片台与发片复盘**：交付前按[成片复核指南](skills/product-video/references/jury.md)执行 `check_video.py` 自动质检，并用 `scripts/review_board.py` 生成单文件离线 HTML 审片台拖框批注导出返工单；发片后可用 `scripts/retention.py` 将平台真实留存曲线对齐 `timeline.json`，精准定位流失镜头。

## 每次如何积累经验

1. 助手开工时按视频类型（`promo` / `tutorial` / `explainer` / `social` / `edit`）和项目目录读取经验。项目目录按绝对路径摘要区分，不同项目/客户请使用独立目录。
2. 验收时附加 `--review` 和 `--project`。同一项目、类型、输出路径和检查参数下，出现失败后复测通过，脚本自动沉淀对应的修复规律；单次成功或单次失败均不写入噪声。
3. 画面、节奏和偏好由助手复核后显式写入。默认仅对当前项目生效；只有剥离项目私密事实、适合跨项目复用的经验才加 `--generalized`，跨项目验证次数越多越靠前展示。复盘不会自动修改技能源码、训练模型或上传素材。

在仓库根目录可直接用临时目录隔离试跑：

```bash
export VIDEO_DIRECTOR_HOME="$(mktemp -d)"
scripts=skills/product-video/scripts
python3 "$scripts/check_video.py" examples/out/Sine.mp4 --project examples --review explainer --fps 30 --size 900x1600 --max-seconds 8
printf '%s\n' '讲解变化的数值时，同一个参数驱动画面和读数，抽查峰值与终点。' | python3 "$scripts/review.py" learn explainer --project examples --category recipe
python3 "$scripts/review.py" recall explainer --project examples
unset VIDEO_DIRECTOR_HOME
```

真实记录默认保存在 `~/.local/share/video-director/reviews.sqlite3`，不放入技能包或代码仓库。它是本机明文数据库，写入前请确保不含身份信息、商业数据或客户原文，不要将其指向共享盘或公开仓库。可用 `recall` 查编号后通过 `review.py forget <kind> --project <dir> --id <id>`（通用条目另加 `--generalized`）删除指定记录。

## 共享边界与许可

- 拆片思路参考 [GPT-code-video-skills](https://github.com/zhenbai123/GPT-code-video-skills) 与 [rea-video](https://github.com/JuneYaooo/rea-video)，脚本与 `VIDEO.md` 简版结构为本项目独立实现；可选工具目录及基准来源包括 [awesome-claude-video-skills](https://github.com/zhuyansen/awesome-claude-video-skills) 等社区整理资料。
- 可选参考库来自 [Lemo-Opuscar](https://github.com/lemomo-ai/lemo-opuscar)、[MG Styles](https://github.com/Vincentwei1021/mg-styles-15)、[Awesome Opus](https://github.com/yihui-dev/awesome-opus5-5-videos)、[Awesome Claude](https://github.com/athemeroy/awesome-claude-5-5-videos) 与 [Opus Video Prompts](https://github.com/joeseesun/opus-video-prompts)；时间轴和分段缓存思路参考 [pdoom-video](https://github.com/mexicat/pdoom-video) 与 [PDoomVideo](https://github.com/JohnHeibel/PDoomVideo)。所有外部仓库及工具均受各自上游许可约束，本仓库不代为授权或分发。
- 本仓库的原创代码、文档、示例及内置的 3 个技能（`product-video`、`hybrid-keynote-video`、`zh-keynote-voiceover`）均按 [MIT 许可证](LICENSE) 发布。运行示例所依赖的 [Remotion](https://github.com/remotion-dev/remotion) 请单独核对其许可证。二次分发前请确认未混入私有经验库、客户素材或本地缓存。

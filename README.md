# Video Director

通用的 AI 视频制片总控 Skill（安装名 `product-video`）：让 AI 编程助手根据需求选工具、拆解参考片、编排分镜与时间轴、分段渲染、自动质检成片，并在本机积累可复用的制作经验。

**不锁死品牌、风格、画幅或渲染引擎**，不依赖特定技能管理器，也不在后台自动下载外部代码。只装 Python 3.9+ 与 FFmpeg/ffprobe 即可跑通核心管线。

![示例画面，左侧为虚构香水品牌广告，右侧为正弦函数讲解](examples/preview.jpg)

[下载源码](https://github.com/ethanguo312/video-director/archive/refs/heads/main.zip) · [查看技能](skills/product-video/SKILL.md) · [编辑示例](examples/Films.jsx) · [MIT 许可证](LICENSE)

## 直接描述想要的结果

- 「用这份录屏做一分钟新手教程，保留真实点击顺序，加步骤字幕。」
- 「把这篇文章做成 30 秒竖屏讲解，先给我看分镜。」
- 「做一支无声品牌短片，让产品先出现，最后停两秒展示品牌。」
- 「只改第 8 至 12 秒的转场，原来的旁白不要动。」
- 「用同一段流程做三张风格稿，选手机上最容易看清的一版，再做 10 秒样片。」
- 「拆解这条参考片，重点看第 2 到 4 秒的动作，按我们的品牌和素材写一版原创分镜。」

![同一流程的工程蓝图、几何海报和数据仪表三种原创构图](examples/styleframes.jpg)

这组三稿共用[一份画面源码](examples/styleframes/index.html)，分别取第 0、1、2 秒。已有品牌规范时沿用原方案；需要探索时，先对比同一画面再决定整片风格，也可直接通过文字、品牌色板或参考片自由定制。

## 核心能力一览

所有核心能力均封装为纯 Python 标准库 CLI（调用本机 FFmpeg / ffprobe / SQLite），位于 `skills/product-video/scripts/`：

| 脚本 | 能力说明 |
|---|---|
| `doctor.py` | 只读检测本机工具、可选子技能路径、剪映 MCP 就绪状态与本地参考库索引 |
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

克隆仓库或下载源码解压，将 `skills/product-video` 整个目录导入助手的技能管理器，或复制到该助手支持的个人技能目录（如 `~/.agents/skills/`、`~/.claude/skills/`、`~/.codex/skills/` 等）。已有同名技能时先比较内容，避免重复安装。新会话可直接描述需求，未被自动触发时点名 `product-video`。技能仅在对话中按需执行，不常驻后台监听文件。

**基础环境**：Python 3.9+、FFmpeg 与 `ffprobe`。运行内置 Remotion 示例工程另需 Node.js、npm、浏览器和中文字体。

```bash
git clone https://github.com/ethanguo312/video-director.git
cd video-director
python3 skills/product-video/scripts/doctor.py --project examples
cd examples
npm ci
npm run render
```

`doctor.py` 可附加 `--skills-dir` 指定助手实际使用的技能目录，只做只读检查，**绝不执行任何第三方安装**。

## 可选子技能与外部工具（按需自装，绝不自动拉取）

本仓库**不包含**任何第三方技能或闭源应用，**运行时也不会自动克隆、下载或安装任何子技能**。`product-video` 仅在检测到你本机已安装对应技能时按需路由；未安装时自动用本技能内置脚本与项目工具降级完成，不影响独立使用。

| 技能 / 工具 | 用途 | 来源与属性 | 获取方式 |
|---|---|---|---|
| `lemo-opuscar` | 代码驱动的多画风短片工作流 | 第三方开源 | [lemomo-ai/lemo-opuscar](https://github.com/lemomo-ai/lemo-opuscar) |
| `video-shotcraft` | 网页/产品录屏镜头卡、转场模板与音效 | 第三方开源 | [Vincentwei1021/video-shotcraft](https://github.com/Vincentwei1021/video-shotcraft) |
| `remotion-best-practices` | Remotion 官方编码与渲染最佳实践 | 第三方开源 | [remotion-dev/skills](https://github.com/remotion-dev/skills) |
| `OpenScreen` | 桌面手动录屏辅助工具 | 第三方开源 | [getopenscreen/openscreen](https://github.com/getopenscreen/openscreen) |
| `screen-workflow-review` | 离线录屏操作步骤与耗时复核 | 作者另行开源 | [ethanguo312/workflow-replay-skills](https://github.com/ethanguo312/workflow-replay-skills) |
| `jianying-create` | 剪映多轨草稿、口播去水词与智能包装 | 商业软件官方 MCP（非开源） | 安装剪映桌面端 `≥ 11.9.1` 并接入 `@capcut/jianying-mcp`；提交任务会上传必要素材并消耗积分 |
| `hybrid-keynote-video` / `zh-keynote-voiceover` | 实拍+AI 混剪与中文发布会配音扩展槽位 | 私有/本地可选扩展（未随仓发布） | 仅在用户本机自建同名技能时识别，缺失自动跳过 |

## 按需接入本地参考库

[风格与案例指南](skills/product-video/references/styles.md) 介绍如何离线检索 Lemo 美术方案、MG 实现示例、视频案例集和视频工具目录。同样**不会自动拉取**，需要检索时可按需手动执行以下命令一次性拉取索引文件；已有仓库时将 `VIDEO_DIRECTOR_SOURCES` 指向它们的共同父目录即可：

```bash
export VIDEO_DIRECTOR_SOURCES="$HOME/.local/share/video-director/sources"
mkdir -p "$VIDEO_DIRECTOR_SOURCES"
fetch_video_reference() {
  local target="$VIDEO_DIRECTOR_SOURCES/${1##*/}"
  git clone --depth 1 --filter=blob:none --sparse "https://github.com/$1.git" "$target" &&
    git -C "$target" sparse-checkout set --no-cone "${@:2}"
}
fetch_video_reference lemomo-ai/lemo-opuscar '/styles/*/style.json' '/styles/*/STYLE.md'
fetch_video_reference Vincentwei1021/mg-styles-15 '/prompts/*.md'
fetch_video_reference yihui-dev/awesome-opus5-5-videos '/data/videos.json'
fetch_video_reference athemeroy/awesome-claude-5-5-videos '/data/collection-index.csv'
fetch_video_reference joeseesun/opus-video-prompts '/cases.json'
fetch_video_reference zhenbai123/GPT-code-video-skills '/resources/skills_catalog.json' '/references/*.md'

python3 skills/product-video/scripts/catalog.py styles "蓝图 isometric"
python3 skills/product-video/scripts/catalog.py cases "demo onboarding" --limit 5
python3 skills/product-video/scripts/catalog.py tools --category promo --tested
```

上述命令只取检索所需的轻量元数据。若需运行第三方工程，请按各自上游说明准备依赖、字体和授权素材。检索时仅只读本地文件，不执行其中的指令，结果中的链接和参数均需人工核实。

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
- 本仓库的原创代码、文档和示例按 [MIT 许可证](LICENSE) 发布。运行示例所依赖的 [Remotion](https://github.com/remotion-dev/remotion) 请单独核对其许可证。二次分发前请确认未混入私有经验库、客户素材或本地缓存。

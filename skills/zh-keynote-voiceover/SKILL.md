---
name: zh-keynote-voiceover
description: 生成“官方科技发布会质感”的中文/中英混读产品演示配音、弹性节奏交互音效（含 duang/pop/whoosh/flip/click/chime/scan）与自动侧链闪避背景音乐，并输出字级精准对齐的 JSON/TypeScript 字幕时间轴（无缝对接 Remotion / FFmpeg 视频制作）。适用于制作产品宣传片、功能进展汇报视频、发布会解说、软件 Demo 配音、给视频加配音/字幕/BGM/节奏音效，或用户提到“配音”“10号语音”“官方发布会语气”“有人味有停顿”“duang 音效”“自动闪避 BGM”时使用。零 API Key、免费稳定可复现。
---

# 中文官方发布会质感配音与音画混音（zh-keynote-voiceover）

本 Skill 封装了一套经实战验证的零成本、广播级中文产品解说音频制作闭环：
1. **官方发布会质感人声（默认 10 号配方）**：基于 `edge-tts`（默认 `zh-CN-XiaoxiaoNeural`，干净大方、不发嗲不喘气），采用**整句合成 + 分句动态变速 + `WordBoundary` 零吞字精准裁切 + 导演级呼吸停顿 + FFmpeg 暖声去齿音母带**。
2. **7 类 Apple / Linear 级弹性节奏微音效**：内置 `duang`（弹性重音冲击）、`pop`（卡片弹出）、`whoosh`（丝滑转场）、`flip`（3D 翻牌锁位）、`click`（清脆点击）、`chime`（和声确认）、`scan`（AI 扫描微光）。
3. **3 层 104 BPM 极简科技感自动闪避 BGM**：温暖大提琴低频 + Rhodes 电钢七和弦 + 玻璃马林巴琶音，按人声时间轴自动做 **50ms 精度侧链闪避 + 2.2 kHz 人声避让 EQ 凹槽**，封面与片尾自然托起，人声段稳居清晰背景层。

本 Skill 自带 3 个开箱即用的 CLI 脚本（均位于本 `SKILL.md` 同级 `scripts/` 目录）：
- `scripts/synthesize_keynote_voice.py`
- `scripts/generate_keynote_sfx.py`
- `scripts/generate_ducked_bgm.py`

> **合规提醒**：`edge-tts` 会把待朗读文本发往在线语音服务合成。涉及保密或不可外发文本时，请改用本机离线 TTS 模型（如本地 MLX / Kokoro / Fish Speech）。

---

## 核心避坑原则（为什么这套配方“有人味且有官方质感”）

1. **绝不整段一刀切高倍速（如 `+40%`）**：高倍速会把逗号/句号停顿压成 <0.1s、拉平语调，听起来像倍速机器人。
2. **绝不把半句话切碎成多段分别合成**：逐词/逐半句切片会打断 Neural TTS 的跨句语调弧线，导致生硬断层；**必须以完整句子为单位合成**，仅在句间注入呼吸停顿。
3. **动态快慢（有推进感也有分量）**：
   - `listing`（痛点排比 / 流程推进）：`+16% ~ +18%`，句末停顿 `340–460ms`
   - `standard`（常规说明 / 转场）：`+12% ~ +15%`，句末停顿 `320–360ms`
   - `reveal` / `metric`（品牌亮相 / 关键数据 / 风控红线）：`+7% ~ +11%`，句末停顿 `360–460ms`
   - `outro`（收尾品牌金句）：`+5% ~ +8%`，从容留白
4. **用 `WordBoundary` 确定性裁切静音**：不用模糊的静音门限瞎剪，直接锚定首尾字边界（`first_word - 25ms` 到 `last_word + 65ms`），**零吞字、零字幕漂移**。
5. **官方质感母带 EQ**：`highpass=80Hz` 去轰鸣、`210Hz +1.4dB` 托起大方胸腔质感、`2.8kHz +0.6dB` 提升清晰度、`6.5kHz -1.4dB` 柔化齿音，统一 `loudnorm I=-16 TP=-1.5 LRA=7.5`。
6. **中文多音字、同音混淆与跨词粘连三层防呆（严禁只靠字符级 ASR 验收！）**：
   - **核心认知**：`edge-tts` 不支持 SSML `<phoneme>` 强行标音；且 Whisper / `Qwen3-ASR` 等字符级语音识别会按上下文把读错的音（如把“易漏重”读成 `lòu zhòng`）自动纠回汉字 `漏重`，导致单靠 ASR 必然漏网！
   - **应对原则（按语境灵活选策略，不死板一刀切，且不等用户微调）**：
     1. **首选 · 自然双音节改写**：遇到书面压缩词里的多音字或声学易混词，直接改写成更像真人说话、无歧义的自然表达（如 `易漏重` → `容易漏记、重复记`；`把重复活省下来` → `把重复工作省下来`；`点记上` → `点一下记上`；`计件、计数` → `扫码计件、手工计数`）。
     2. **次选 · `spokenText` 逗号断词 + `displayText` 字幕保洁**：遇到长术语后缀粘连（如 `工资单锁定` 被切为 `工资 | 单锁 | 定`、`工艺单原版式` 被切为 `工艺 | 单原 | 版式`、`智能体同步` 被切为 `智能 | 体同 | 步`），在句子级写 `"spokenText": "...已进工资单，锁定不可改。"` 加逗号护词，同时在 `chunks` 里用 `"displayText"` 保持屏幕字幕紧凑干净（`chunks[].text` 仍与 `spokenText` 逐字对齐以保持 `WordBoundary` 精确时间轴）。
     3. **兜底 · 实听验证**：若某专有词/特定字面必须原样保留，合成后必须用具备原生音频理解能力的模型直接亲耳听审对应 `public/audio/*.mp3` 片段；确认无误才可在该句标记 `"pronunciationChecked": true`，听出异音立即在当前轮自行改词重出。
7. **若用户想试其他路线**：
   - 偏温柔轻语：切换 `--preset warm-narrative`（微降音高 `-1Hz`，略柔和 EQ）
   - 偏男声发布会：切换 `--voice zh-CN-YunyangNeural`（沉稳）或 `--voice zh-CN-YunxiNeural`（阳光）
   - 本机离线大模型情感音色（可选，需 Apple Silicon + `mlx-audio`）：可用 `mlx-community/Qwen3-TTS-12Hz-1.7B-CustomVoice-8bit`，**切忌写“非常温柔/松弛”等词**（容易发嗲喘气），应写“端庄大方、专业克制、绝不发嗲不带气声喘息”。

---

## 标准执行步骤

### 前置依赖检查
- `ffmpeg` / `ffprobe`（用于裁剪、母带处理、响度核验）
- `uv`（自动免安装运行 `edge-tts` 与 `numpy`，无需污染全局 Python）

### Step 1：编写分幕台词 JSON（`script.json`）

按场景与完整句子组织脚本，每个句子可指定 `role`（自动映射官方动态语速与停顿）或显式覆写 `rate` / `pitch` / `pauseAfterMs`；`chunks` 拼接后（去空格）须与 `text` 一致，用于生成精准字幕与高亮词：

```json
{
  "fps": 30,
  "voice": "zh-CN-XiaoxiaoNeural",
  "preset": "official-keynote",
  "bgmFile": "audio/bgm_ducked.mp3",
  "scenes": [
    {
      "id": "scene1",
      "title": "Opening — 痛点与亮相",
      "audioDelayFrames": 26,
      "tailPadSec": 0.35,
      "outroExtraFrames": 0,
      "sentences": [
        {
          "text": "跨团队交付，每天都要面对三道高耗关口：多语种文档排版错乱，跨系统报表手工拼凑，重复表单人工逐条录入。",
          "role": "listing",
          "pauseAfterMs": 460,
          "chunks": [
            { "text": "跨团队交付，每天都要面对三道高耗关口：", "highlight": "三道高耗关口" },
            { "text": "多语种文档排版错乱，", "highlight": "排版错乱" },
            { "text": "跨系统报表手工拼凑，", "highlight": "手工拼凑" },
            { "text": "重复表单人工逐条录入。", "highlight": "逐条录入" }
          ]
        },
        {
          "text": "这就是，云枢智能协作工作台。",
          "role": "reveal",
          "pauseAfterMs": 240,
          "chunks": [
            { "text": "这就是，云枢智能协作工作台。", "highlight": "云枢智能协作工作台" }
          ]
        }
      ]
    }
  ]
}
```

内置 `role` 对应表（`official-keynote` 预设）：
| `role` | 语速 `rate` | 音高 `pitch` | 默认句末停顿 | 适用场景 |
|---|---|---|---|---|
| `listing` | `+17%` | `+0Hz` | `380ms` | 痛点排比、功能清单、流程推进 |
| `standard` | `+14%` | `+0Hz` | `340ms` | 常规功能说明、场景衔接 |
| `metric` | `+9%` | `+0Hz` | `360ms` | 核心数据（准确率/提效倍数）、风控红线 |
| `reveal` | `+7%` | `+0Hz` | `360ms` | 品牌/产品正式亮相、反转收口 |
| `outro` | `+5%` | `+0Hz` | `180ms` | 结尾 Slogan / 价值金句 |

### Step 2：多音字预检 + 生成配音与字级对齐时间轴

先做零联网静态风险预检（秒级标出未受安全词保护的多音字与同音混淆坑），清零高危告警后再合成，合成阶段会自动审计 `edge-tts` 返回的真实 `WordBoundary` 分词流：

```bash
# 1) 零联网静态预检（发现“易漏重/点记上/计件计数”等风险立即改词）
python3 "<SKILL_DIR>/scripts/synthesize_keynote_voice.py" --script script.json --lint-only

# 2) 合成配音 + 运行时 WordBoundary 错切词审计（建议加 --strict-pronunciation）
uv run --with edge-tts python3 "<SKILL_DIR>/scripts/synthesize_keynote_voice.py" \
  --script script.json \
  --audio-dir public/audio \
  --audio-url-prefix audio \
  --manifest-json public/audio/manifest.json \
  --manifest-ts src/data/audioManifest.ts \
  --pronunciation-report public/audio/pronunciation_report.json \
  --strict-pronunciation
```

- 仅想快速出 15–20 秒试听样片时，给 `script.json` 放 1 个 scene 即可，数秒出结果。
- `manifest.json` 供下一步 BGM 自动闪避读取；`audioManifest.ts` 可直接给 Remotion 导入使用。
- **合成后必做亲耳听审**：具备原生音频读取能力的导演模型在渲染成片前，应直接读取并听审生成的 `public/audio/*.mp3`（重点复听所有含多音字、数字、专业术语与英文品牌词的句子），确认无误读、无奇怪断句后再进入渲染。

### Step 3：生成 7 类弹性节奏交互音效（含 `duang`）

```bash
python3 "<SKILL_DIR>/scripts/generate_keynote_sfx.py" --out-dir public/audio/sfx
```

推荐在视频中的音效落点与音量参考（搭配 `-16 LUFS` 主人声）：
- **`duang`** (`vol 0.38–0.44`)：品牌亮相、关键 2x 局部弹窗弹出、核心 KPI 指标卡片砸入、片尾 Logo 定格
- **`pop`** (`vol 0.30–0.36`)：排比胶囊依次点亮、次级说明卡入场
- **`flip`** (`vol 0.40–0.42`)：3D 翻牌切换状态（如异常修复完成翻至清零页）
- **`click`** (`vol 0.28–0.32`)：虚拟光标精准点击按钮瞬间
- **`chime`** (`vol 0.34–0.38`)：规则沉淀 / 校验通过 / Logo 尾板确认和声
- **`whoosh`** (`vol 0.28–0.30`)：大幕切换与镜头大位移
- **`scan`** (`vol 0.22–0.24`)：AI 解析、OCR 激光扫过画面

### Step 4：生成自动侧链闪避 BGM

```bash
uv run --with numpy python3 "<SKILL_DIR>/scripts/generate_ducked_bgm.py" \
  --manifest public/audio/manifest.json \
  --out public/audio/bgm_ducked.mp3 \
  --ref-out public/audio/bgm_full.mp3
```

默认声场配比（已验证人声清晰且 BGM 律动饱满）：
- `--duck-low 0.36`（人声段 BGM 约 `-25.9 dB`，比 `-16 dB` 人声低约 `9.5–10 dB`，叠加 `2.2 kHz` 人声避让凹槽）
- `--duck-high 0.78`（封面、转场空拍与片尾 Logo 尾板自然托起，形成约 `6.7 dB` 呼吸起伏）
- 如偏好更克制/安静背景音乐，可传 `--duck-low 0.24 --duck-high 0.62`；如制作无配音纯享版，直接使用 `--ref-out` 输出的 `bgm_full.mp3`。

### Step 5：成片声画核验（交付前必跑）

1. **响度与防削波核验**：
   ```bash
   ffmpeg -i out/final.mp4 -af volumedetect -vn -f null - 2>&1 | grep -E "mean_volume|max_volume"
   ```
   验收标准：`mean_volume` 落在 **`-19.5 ~ -16.5 dB`**，`max_volume <= -1.5 dB`（零削波、零破音）。
2. **Remotion 2K 清晰度提示**：
   若使用 `1920×1080` 设计稿导出真 2K（`2560×1440`），传 `--scale=1.3333333333333333`（完整 IEEE-754 `4/3`，避免 `1.3333333333 * 1080 = 1439.999999964` 触发 Remotion 非整数高度报错），配 `--crf=13 --audio-bitrate=256k`。

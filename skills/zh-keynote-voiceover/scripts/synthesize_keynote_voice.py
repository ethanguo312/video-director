#!/usr/bin/env python3
"""
Synthesize "Official Keynote" Chinese / bilingual voiceover MP3 files via edge-tts
with sentence-level dynamic pacing, WordBoundary-exact trimming, director-timed
breath pauses, FFmpeg voice mastering, Chinese polyphone/homophone/boundary
pronunciation guardrails, and aligned JSON / TypeScript subtitle manifests.

Usage:
  # Offline pronunciation & polyphone risk check before synthesis:
  python3 synthesize_keynote_voice.py --script script.json --lint-only

  # Full synthesis + runtime WordBoundary segmentation audit:
  uv run --with edge-tts python3 synthesize_keynote_voice.py \
    --script script.json \
    --audio-dir public/audio \
    --manifest-json public/audio/manifest.json \
    --manifest-ts src/data/audioManifest.ts \
    --pronunciation-report public/audio/pronunciation_report.json
"""

from __future__ import annotations

import argparse
import asyncio
import json
import math
import re
import subprocess
import sys
import tempfile
import unicodedata
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Optional

PRESETS: dict[str, dict[str, Any]] = {
    "official-keynote": {
        "voice": "zh-CN-XiaoxiaoNeural",
        "roles": {
            "listing": {"rate": "+17%", "pitch": "+0Hz", "pause_ms": 380},
            "standard": {"rate": "+14%", "pitch": "+0Hz", "pause_ms": 340},
            "metric": {"rate": "+9%", "pitch": "+0Hz", "pause_ms": 360},
            "reveal": {"rate": "+7%", "pitch": "+0Hz", "pause_ms": 360},
            "outro": {"rate": "+5%", "pitch": "+0Hz", "pause_ms": 180},
        },
        "master_filter": (
            "highpass=f=80,"
            "equalizer=f=210:t=q:w=1.1:g=1.4,"
            "equalizer=f=2800:t=q:w=1.3:g=0.6,"
            "equalizer=f=6500:t=q:w=1.8:g=-1.4,"
            "acompressor=threshold=-19dB:ratio=2.2:attack=15:release=160,"
            "loudnorm=I=-16:TP=-1.5:LRA=7.5"
        ),
    },
    "warm-narrative": {
        "voice": "zh-CN-XiaoxiaoNeural",
        "roles": {
            "listing": {"rate": "+12%", "pitch": "-1Hz", "pause_ms": 400},
            "standard": {"rate": "+8%", "pitch": "-1Hz", "pause_ms": 380},
            "metric": {"rate": "+5%", "pitch": "-1Hz", "pause_ms": 400},
            "reveal": {"rate": "+2%", "pitch": "-2Hz", "pause_ms": 420},
            "outro": {"rate": "+0%", "pitch": "-2Hz", "pause_ms": 220},
        },
        "master_filter": (
            "highpass=f=75,"
            "equalizer=f=190:t=q:w=1.0:g=2.0,"
            "equalizer=f=3200:t=q:w=1.4:g=-1.0,"
            "equalizer=f=6800:t=q:w=1.8:g=-1.6,"
            "acompressor=threshold=-20dB:ratio=2.0:attack=18:release=180,"
            "loudnorm=I=-16:TP=-1.5:LRA=8"
        ),
    },
    "brisk-demo": {
        "voice": "zh-CN-XiaoxiaoNeural",
        "roles": {
            "listing": {"rate": "+24%", "pitch": "+0Hz", "pause_ms": 280},
            "standard": {"rate": "+20%", "pitch": "+0Hz", "pause_ms": 260},
            "metric": {"rate": "+14%", "pitch": "+0Hz", "pause_ms": 300},
            "reveal": {"rate": "+12%", "pitch": "+0Hz", "pause_ms": 300},
            "outro": {"rate": "+10%", "pitch": "+0Hz", "pause_ms": 160},
        },
        "master_filter": (
            "highpass=f=85,"
            "equalizer=f=220:t=q:w=1.1:g=1.0,"
            "equalizer=f=3000:t=q:w=1.2:g=1.2,"
            "equalizer=f=6500:t=q:w=1.8:g=-1.2,"
            "acompressor=threshold=-18dB:ratio=2.4:attack=12:release=140,"
            "loudnorm=I=-16:TP=-1.5:LRA=7"
        ),
    },
}

# =============================================================================
# Chinese Polyphone, Homophone & WordBoundary Mis-segmentation Guardrails
# =============================================================================
# Rationale:
# - edge-tts does NOT honor SSML <phoneme>; character-level ASR (Whisper/Qwen3-ASR)
#   also masks polyphone misreadings by auto-correcting characters from context.
# - Therefore we prevent errors at 3 layers:
#   1) Static pre-synthesis scan of unprotected polyphones & acoustic blur traps
#   2) Runtime inspection of edge-tts WordBoundary tokens for cross-word gluing
#   3) Mandatory director audio audition for any remaining flagged spans
# =============================================================================

POLYPHONE_RULES: dict[str, dict[str, Any]] = {
    "重": {
        "readings": "chóng / zhòng",
        "hint": "把孤立或压缩的“重”改写成自然双音节词（如“漏重/记重→漏记、重复记”，“重算→重新计算”，“重复活→重复工作”）。",
        "safe_compounds": (
            "重复", "重新", "重要", "重点", "重心", "重量", "重力", "注重", "尊重", "严重",
            "慎重", "双重", "多重", "权重", "繁重", "沉重", "比重", "负重", "超重", "重工",
            "重塑", "重建", "重做", "重构", "重试", "重排", "重播", "重演", "重写", "重启",
            "重绘", "重装", "重置", "重审", "重测", "重来", "重申", "重叠", "重影", "重合",
            "重逢", "重现", "保重", "稳重", "侧重", "偏重", "着重", "并重", "举重", "克重",
            "毛重", "净重", "皮重", "配重", "自重", "载重", "承重", "失重", "加重", "减轻",
            "轻重", "贵重", "隆重", "厚重", "稳重", "郑重", "重磅", "重大", "重度", "重器",
        ),
    },
    "调": {
        "readings": "tiáo / diào",
        "hint": "确认“调”在语境中读音无歧义，必要时改写为“调整价格/调用/微调/调度”等双音节词。",
        "safe_compounds": (
            "调整", "调节", "调试", "调优", "调参", "调色", "调音", "调价", "调和", "协调",
            "微调", "联调", "回调", "下调", "上调", "空调", "单调", "格调", "步调", "语调",
            "调用", "调度", "调查", "调研", "调取", "调出", "调动", "调拨", "调配", "调换",
            "低调", "高调", "基调", "主调", "强调", "定调", "对调", "失调", "烹调",
        ),
    },
    "数": {
        "readings": "shù / shǔ",
        "hint": "作动词“清点/点数”时易被读成 shù，建议改写为“清点/核对件数/数一数”。",
        "safe_compounds": (
            "数据", "数字", "数量", "数值", "数目", "数额", "参数", "系数", "件数", "层数",
            "次数", "总数", "人数", "天数", "秒数", "分数", "倍数", "整数", "小数", "偶数",
            "奇数", "余数", "差数", "基数", "指标数", "统计数", "实裁数", "制单数", "缺数",
            "改数", "记数", "计数", "算数", "对数", "函数", "代数", "数学", "数码", "数字",
            "多数", "少数", "无数", "全数", "如数", "倒数", "指数", "读数", "字数", "行数",
            "页数", "帧数", "包数", "款数", "单数", "复数", "常数", "变量数", "数以", "数千",
            "数百", "数十", "数万", "数次", "数秒", "数分钟", "数小时", "数天", "数月",
        ),
    },
    "差": {
        "readings": "chà / chā / chāi",
        "hint": "区分“差距/差额(chā)”与“还差/差一点(chà)”，避免孤立单字导致读错。",
        "safe_compounds": (
            "差额", "差距", "差异", "差价", "差值", "误差", "偏差", "温差", "时差", "落差",
            "公差", "容差", "方差", "极差", "色差", "反差", "剪刀差", "还差", "差一点",
            "差不多", "差评", "差错", "出差", "差旅", "交差", "差劲", "较差", "极差", "很差",
        ),
    },
    "行": {
        "readings": "háng / xíng",
        "hint": "避免孤立“行”导致 háng/xíng 误判（如“行号/单行/同行”建议加语境或停顿并听审）。",
        "safe_compounds": (
            "行业", "行列", "行号", "行情", "行家", "行话", "同行", "银行", "排行", "换行",
            "首行", "末行", "逐行", "按行", "每行", "单行", "多行", "跨行", "一行", "两行",
            "三行", "四行", "五行", "几行", "整行", "执行", "运行", "进行", "实行", "推行",
            "通行", "可行", "并行", "串行", "先行", "发行", "流行", "行动", "行为", "行程",
            "行走", "出行", "步行", "骑行", "飞行", "航行", "滑行", "随行", "同行", "例行",
            "强行", "自行", "另行", "现行", "试行", "暂行", "不行", "也行", "就行", "还行",
        ),
    },
    "长": {
        "readings": "cháng / zhǎng",
        "hint": "区分“长度/长期(cháng)”与“增长/厂长/组长(zhǎng)”，避免孤立单字。",
        "safe_compounds": (
            "长期", "长度", "时长", "袖长", "衣长", "全长", "总长", "超长", "漫长", "绵长",
            "擅长", "特长", "专长", "长处", "长远", "长久", "长效", "长图", "长片", "长文本",
            "长袖", "长裤", "增长", "成长", "生长", "拉长", "延长", "加长", "变长", "厂长",
            "组长", "班长", "站长", "队长", "院长", "部长", "科长", "董事长", "家长", "长辈",
        ),
    },
    "还": {
        "readings": "hái / huán",
        "hint": "确认“还是/还没/还差(hái)”与“还原/归还/退还(huán)”无误读。",
        "safe_compounds": (
            "还是", "还有", "还没", "还没有", "还能", "还会", "还要", "还得", "还差", "还在",
            "还可", "还可以", "还行", "还好", "还不", "还算", "还写", "还留", "还带", "还把",
            "还原", "归还", "退还", "返还", "偿还", "交还", "奉还", "以牙还牙",
        ),
    },
    "得": {
        "readings": "de / dé / děi",
        "hint": "口语“得(děi)跑去/得重做”在 TTS 中常误读成 de/dé，建议改写成“必须/需要/还得”。",
        "safe_compounds": (
            "得到", "获得", "取得", "赢得", "值得", "显得", "觉得", "记得", "懂得", "晓得",
            "变得", "使得", "免得", "省得", "难得", "心得", "得意", "得力", "得当", "得体",
            "得分", "得出", "得知", "得以", "不得", "不得不", "看得懂", "看得清", "算得清",
            "算得准", "走得通", "跑得通", "用得上", "查得到", "找得到", "做得完", "读得完",
            "看得见", "听得清", "说得清", "管得住", "守得住", "接得进", "落得下", "记得住",
        ),
    },
    "卡": {
        "readings": "kǎ / qiǎ",
        "hint": "区分“卡号/卡片(kǎ)”与“卡点/卡住/卡顿(qiǎ)”，避免单字误读。",
        "safe_compounds": (
            "卡号", "卡片", "卡槽", "色卡", "打卡", "刷卡", "读卡", "插卡", "绑卡", "发卡",
            "工卡", "胸卡", "磁卡", "显卡", "声卡", "网卡", "字卡", "镜头卡", "提示卡",
            "卡点", "卡住", "卡顿", "卡死", "卡壳", "关卡", "哨卡", "发卡", "卡扣", "卡在",
        ),
    },
    "校": {
        "readings": "jiào / xiào",
        "hint": "“校对/校准/校验(jiào)”不要简写成单字“校”。",
        "safe_compounds": (
            "校验", "校准", "校对", "校正", "校核", "校样", "校稿", "审校", "复校", "调校",
            "学校", "校园", "高校", "院校", "校友", "校长", "母校", "校招",
        ),
    },
    "模": {
        "readings": "mó / mú",
        "hint": "“模板/模样(mú)”在部分 TTS 易读 mó，建议实听确认或改用“样式/版式”。",
        "safe_compounds": (
            "模型", "模式", "模块", "模拟", "规模", "楷模", "建模", "模糊", "模仿", "模态",
            "多模态", "大模型", "小模型", "模板", "模具", "模样", "字模", "刀模",
        ),
    },
    "率": {
        "readings": "lǜ / shuài",
        "hint": "确保“效率/准确率/良率(lǜ)”使用完整词，不孤立使用。",
        "safe_compounds": (
            "效率", "速率", "帧率", "频率", "概率", "比率", "汇率", "利率", "税率", "费率",
            "功率", "分辨率", "准确率", "命中率", "覆盖率", "转化率", "完播率", "留存率",
            "利用率", "损耗率", "良品率", "合格率", "达标率", "返工率", "出错率", "次品率",
            "率先", "率领", "坦率", "直率", "草率", "轻率", "大概率",
        ),
    },
    "角": {
        "readings": "jué / jiǎo",
        "hint": "确认“角色/主角(jué)”与“视角/角落/圆角(jiǎo)”无误读。",
        "safe_compounds": (
            "角色", "主角", "配角", "独角兽", "视角", "角度", "角落", "圆角", "直角", "锐角",
            "钝角", "三角", "对角", "转角", "边角", "左上角", "右上角", "左下角", "右下角",
            "广角", "仰角", "俯角", "倾角", "全视角", "死角", "冰山一角",
        ),
    },
    "落": {
        "readings": "luò / là / lào",
        "hint": "作“遗漏(là)”讲时务必写成“漏掉/遗漏”，不要写单字“落”。",
        "safe_compounds": (
            "落地", "落盘", "落版", "落定", "落点", "落针", "落差", "落实", "落位", "落后",
            "落选", "落幕", "回落", "滑落", "跌落", "散落", "角落", "段落", "部落", "村落",
            "坐落", "干净利落", "水落石出", "着落", "起落", "降落", "脱落", "剥落", "坠落",
            "落下", "落在",
        ),
    },
    "露": {
        "readings": "lù / lòu",
        "hint": "口语“露脸/露馅/露出”在 TTS 中易在 lù/lòu 摇摆，建议听审或改为“出镜/显现”。",
        "safe_compounds": (
            "披露", "暴露", "泄露", "显露", "流露", "透露", "揭露", "展露", "裸露", "露天",
            "露营", "表露", "吐露", "渐进披露",
        ),
    },
    "卷": {
        "readings": "juǎn / juàn",
        "hint": "确认“布卷/卷尺(juǎn)”与“试卷/问卷(juàn)”在语境中读音正确。",
        "safe_compounds": (
            "卷尺", "卷轴", "卷动", "卷入", "卷曲", "卷边", "席卷", "内卷", "布卷", "纸卷",
            "问卷", "试卷", "案卷", "画卷", "胶卷", "长卷", "考卷", "答卷", "手卷",
        ),
    },
    "干": {
        "readings": "gàn / gān",
        "hint": "口语“干活/干什么(gàn)”尽量写作“做活/做什么”，避免读成 gān。",
        "safe_compounds": (
            "干净", "干脆", "干练", "干声", "干货", "干涩", "干燥", "干预", "干扰", "干涉",
            "若干", "相干", "骨干", "主干", "树干", "实干", "能干", "精干", "才干", "干劲",
            "干部", "干事",
        ),
    },
    "划": {
        "readings": "huà / huá",
        "hint": "区分“规划/计划/划分(huà)”与“划算/划过(huá)”，避免单字误读。",
        "safe_compounds": (
            "规划", "计划", "策划", "筹划", "谋划", "划分", "划定", "划清", "划归", "划拨",
            "区划", "企划", "笔画", "划算", "划过", "划线", "划掉", "划走", "划动", "滑动",
        ),
    },
    "量": {
        "readings": "liàng / liáng",
        "hint": "作动词“量尺寸(liáng)”时建议写成“测量/量取”，避免读成 liàng。",
        "safe_compounds": (
            "数量", "产量", "用量", "流量", "销量", "质量", "重量", "体量", "容量", "能量",
            "音量", "热量", "含量", "变量", "常量", "向量", "张量", "批量", "全量", "增量",
            "存量", "海量", "大量", "少量", "轻量", "超量", "过量", "限量", "定量", "计量",
            "衡量", "考量", "商量", "打量", "测量", "丈量", "思量", "无量", "力量", "分量",
            "工作量", "信息量", "计算量", "含金量", "高质量",
        ),
    },
    "转": {
        "readings": "zhuǎn / zhuàn",
        "hint": "作“旋转/打转(zhuàn)”时请使用双音节词，避免单字误读。",
        "safe_compounds": (
            "转换", "转化", "转发", "转码", "转写", "转场", "转账", "转正", "转移", "转向",
            "转折", "转交", "转入", "转出", "转手", "转运", "转机", "转型", "运转", "流转",
            "翻转", "反转", "扭转", "跳转", "好转", "旋转", "自转", "公转", "打转", "转盘",
            "转速", "空转", "连轴转", "转角", "转弯", "转身", "转头", "转眼",
        ),
    },
    "省": {
        "readings": "shěng / xǐng",
        "hint": "确保“省下/省时/省心(shěng)”使用常见双音节词。",
        "safe_compounds": (
            "省下", "省去", "省掉", "省事", "省心", "省时", "省力", "省钱", "节省", "省略",
            "省电", "省流", "省份", "全省", "跨省", "本省", "外省", "反省", "自省", "深省",
        ),
    },
    "分": {
        "readings": "fēn / fèn",
        "hint": "确认“分包/拆分/分工(fēn)”与“成分/分量/本分(fèn)”无歧义。",
        "safe_compounds": (
            "分包", "分工", "分类", "分析", "分层", "分段", "分镜", "分幕", "分屏", "分配",
            "分发", "分流", "分批", "分期", "分级", "分组", "分享", "分清", "区分", "拆分",
            "划分", "评分", "满分", "百分", "部分", "充分", "十分", "几分", "分钟", "分秒",
            "分角色", "分权限", "分出", "分为", "分开", "分离", "分解", "分支", "分布", "分摊",
            "成分", "分量", "本分", "过分", "水分", "天分", "缘分", "安分", "名分", "身份",
            "分辨率", "分毫", "分明",
        ),
    },
    "发": {
        "readings": "fā / fà",
        "hint": "确保“头发/发际线(fà)”与“发放/发布(fā)”搭配完整双音节词。",
        "safe_compounds": (
            "发放", "发薪", "发布", "发送", "发出", "发现", "发生", "发展", "发挥", "发起",
            "发票", "发货", "发往", "发给", "发片", "发抖", "发紧", "发牌", "发掘", "开发",
            "研发", "触发", "启发", "爆发", "并发", "群发", "直发", "分发", "转发", "重发",
            "补发", "审发", "首发", "外发", "头发", "发际线", "白发", "黑发", "理发", "脱发",
        ),
    },
}

# Acoustic blur / homophone / mis-segmentation regex traps on spoken Chinese
ACOUSTIC_TRAPS: list[tuple[re.Pattern[str], str, str]] = [
    (
        re.compile(r"重复活"),
        "TTS 易将“重复活”切分为“重(zhòng) | 复活”",
        "改写为“重复工作”或“重复劳动”",
    ),
    (
        re.compile(r"(?<!一)(?<!下)点记(?=[上录下入])"),
        "“点记上/点记录”在快速语速下极易连读听成“点击上/点击录”",
        "改写为“点一下记上”或“点确认记上”",
    ),
    (
        re.compile(r"计件[、,，\s]*计数"),
        "“计件、计数”紧邻时，“计数”容易被听众误听为“技术”",
        "改写为“扫码计件、手工计数”或在语义上补足限定词",
    ),
    (
        re.compile(r"工艺单原"),
        "TTS 易将“工艺单原版式”错切为“工艺 | 单原 | 版式”",
        "改用 spokenText 加逗号断词：“工艺单，原版式”",
    ),
    (
        re.compile(r"智能体同"),
        "TTS 易将“智能体同步”错切为“智能 | 体同 | 步”",
        "改用 spokenText 加逗号断词：“智能体，同步”",
    ),
    (
        re.compile(r"工资单锁"),
        "TTS 易将“工资单锁定”错切为“工资 | 单锁 | 定”",
        "改用 spokenText 加逗号断词：“工资单，锁定”",
    ),
]

# Noun-suffix characters that edge-tts often glues onto the following verb/adj
# when no comma separates them (e.g. 工资|单锁|定, 工艺|单原|版式, 智能|体同|步).
GLUE_SUFFIX_CHARS = set("单体表票款件包码单")
SAFE_SUFFIX_BIGRAMS = {
    "单价", "单据", "单位", "单号", "单子", "单人", "单次", "单页", "单张", "单包", "单行",
    "单机", "单条", "单独", "单点", "单纯", "单向", "单屏", "单色", "单品", "单款", "单笔",
    "单手", "单帧", "单轨", "单件", "单批", "单床", "单一", "单颗", "单项", "单句", "单列",
    "体验", "体系", "体现", "体积", "体量", "体面", "主体", "整体", "具体", "立体", "实体",
    "表格", "表单", "报表", "表现", "表达", "表示", "表明", "表面", "表头", "表态", "列表",
    "票据", "票房", "票面", "工票", "飞票", "发票", "小票", "门票", "车票",
    "款式", "款号", "款项", "款名", "扣款", "付款", "收款", "退款", "条款", "爆款", "旧款",
    "件数", "计件", "配件", "零件", "原件", "文件", "软件", "硬件", "组件", "条件", "事件",
    "包号", "包装", "包含", "包括", "打包", "分包", "整包", "外包", "数据包",
    "码数", "码农", "编码", "扫码", "条码", "密码", "代码", "源码", "尺码", "推码", "加码",
}


@dataclass(frozen=True)
class SubtitleSpec:
    text: str  # Exact spoken substring matching spoken_text for WordBoundary alignment
    highlight: Optional[str] = None
    display_text: Optional[str] = None  # Optional on-screen subtitle override


@dataclass(frozen=True)
class SentenceSpec:
    text: str  # Canonical / display text
    spoken_text: str  # Actual text sent to TTS (defaults to text)
    rate: str
    pitch: str
    pause_after_ms: int
    chunks: list[SubtitleSpec]
    pronunciation_checked: bool = False


@dataclass(frozen=True)
class SceneSpec:
    id: str
    title: str
    audio_delay_frames: int
    tail_pad_sec: float
    outro_extra_frames: int
    sentences: list[SentenceSpec]
    cinematic_title: Optional[str] = None
    cinematic_sub: Optional[str] = None


def strip_punct_and_space(text: str) -> str:
    out: list[str] = []
    for ch in text:
        if ch.isspace():
            continue
        cat = unicodedata.category(ch)
        if cat.startswith(("P", "S", "C", "Z")):
            continue
        out.append(ch)
    return "".join(out)


def _is_covered_by_compounds(text: str, idx: int, compounds: tuple[str, ...]) -> bool:
    for word in compounds:
        wlen = len(word)
        start_min = max(0, idx - wlen + 1)
        start_max = min(idx, len(text) - wlen)
        for st in range(start_min, start_max + 1):
            if text[st : st + wlen] == word:
                return True
    return False


def lint_sentence_text(
    scene_id: str,
    sent_idx: int,
    spoken_text: str,
    pronunciation_checked: bool = False,
) -> list[dict[str, Any]]:
    """Static pre-synthesis check for unprotected Chinese polyphones and acoustic traps."""
    warnings: list[dict[str, Any]] = []

    for pat, reason, suggestion in ACOUSTIC_TRAPS:
        for m in pat.finditer(spoken_text):
            warnings.append(
                {
                    "stage": "static",
                    "severity": "info" if pronunciation_checked else "high",
                    "code": "ACOUSTIC_TRAP",
                    "scene": scene_id,
                    "sentenceIndex": sent_idx,
                    "span": m.group(0),
                    "reason": reason,
                    "suggestion": suggestion,
                    "spokenText": spoken_text,
                    "checked": pronunciation_checked,
                }
            )

    for idx, ch in enumerate(spoken_text):
        rule = POLYPHONE_RULES.get(ch)
        if not rule:
            continue
        if _is_covered_by_compounds(spoken_text, idx, rule["safe_compounds"]):
            continue
        lo = max(0, idx - 2)
        hi = min(len(spoken_text), idx + 3)
        snippet = spoken_text[lo:hi]
        # High severity for the most notorious broadcast misreads (重/得/落/差/调/校/干), medium for the rest
        base_sev = "high" if ch in {"重", "得", "落", "校", "干"} else "medium"
        warnings.append(
            {
                "stage": "static",
                "severity": "info" if pronunciation_checked else base_sev,
                "code": "POLYPHONE_RISK",
                "scene": scene_id,
                "sentenceIndex": sent_idx,
                "char": ch,
                "readings": rule["readings"],
                "span": snippet,
                "reason": f"多音字“{ch}”（{rule['readings']}）出现在非安全固定词“{snippet}”中，TTS 可能读错声调/音节且字符级 ASR 无法检出",
                "suggestion": rule["hint"],
                "spokenText": spoken_text,
                "checked": pronunciation_checked,
            }
        )

    return warnings


def audit_word_boundaries(
    scene_id: str,
    sent_idx: int,
    spoken_text: str,
    word_boundaries: list[tuple[str, float, float]],
    trim_start: float,
    offset_sec: float,
    pronunciation_checked: bool = False,
) -> list[dict[str, Any]]:
    """Inspect real edge-tts WordBoundary tokens to catch cross-word mis-segmentation and risky polyphone tokens."""
    warnings: list[dict[str, Any]] = []
    tokens = [
        (
            strip_punct_and_space(wb_text),
            round(offset_sec + max(0.0, wb_start - trim_start), 2),
            round(offset_sec + max(0.0, wb_end - trim_start), 2),
        )
        for wb_text, wb_start, wb_end in word_boundaries
        if strip_punct_and_space(wb_text)
    ]

    for i, (tok, st, en) in enumerate(tokens):
        # 1) Catch classic noun-suffix cross-word gluing: e.g. 工资 | 单锁 | 定, 工艺 | 单原 | 版式, 智能 | 体同 | 步
        if (
            len(tok) == 2
            and tok[0] in GLUE_SUFFIX_CHARS
            and tok not in SAFE_SUFFIX_BIGRAMS
            and i > 0
            and len(tokens[i - 1][0]) >= 2
        ):
            prev_tok = tokens[i - 1][0]
            next_tok = tokens[i + 1][0] if i + 1 < len(tokens) else ""
            # Only flag when followed by a single leftover char or another CJK word (classic 3+2 -> 2+2+1 split)
            if (next_tok and len(next_tok) == 1) or (prev_tok.endswith(("工资", "工艺", "智能", "生产", "装箱", "报价"))):
                warnings.append(
                    {
                        "stage": "runtime",
                        "severity": "info" if pronunciation_checked else "high",
                        "code": "BOUNDARY_SPLIT",
                        "scene": scene_id,
                        "sentenceIndex": sent_idx,
                        "token": tok,
                        "contextTokens": [t[0] for t in tokens[max(0, i - 1) : min(len(tokens), i + 2)]],
                        "timeRange": [st, en],
                        "reason": f"TTS 实测把词切碎为 {' | '.join(t[0] for t in tokens[max(0, i - 1) : min(len(tokens), i + 2)])}（后缀“{tok[0]}”粘到了下一个词上）",
                        "suggestion": f"在 spokenText 的“{prev_tok}{tok[0]}”后加逗号停顿（字幕用 displayText 保持紧凑），或改写措辞。",
                        "checked": pronunciation_checked,
                    }
                )

        # 2) Catch unprotected polyphone emitted inside an isolated/rare WordBoundary token (e.g. "漏重", "把重")
        for ch in tok:
            rule = POLYPHONE_RULES.get(ch)
            if not rule:
                continue
            if any(w == tok or (len(tok) >= 2 and tok in w and len(w) == len(tok)) for w in rule["safe_compounds"]):
                continue
            # Also allow if the token is contained inside a safe compound in the full spoken text
            pos = spoken_text.find(tok)
            if pos >= 0:
                ch_offset = pos + tok.index(ch)
                if _is_covered_by_compounds(spoken_text, ch_offset, rule["safe_compounds"]):
                    continue
            if ch in {"重", "得", "落", "校", "干"} or len(tok) == 2:
                warnings.append(
                    {
                        "stage": "runtime",
                        "severity": "info" if pronunciation_checked else ("high" if ch in {"重", "得", "落", "校"} else "medium"),
                        "code": "POLYPHONE_TOKEN",
                        "scene": scene_id,
                        "sentenceIndex": sent_idx,
                        "char": ch,
                        "token": tok,
                        "timeRange": [st, en],
                        "reason": f"TTS 将多音字“{ch}”（{rule['readings']}）切在非常规词块“{tok}”中（{st:.2f}s..{en:.2f}s），必须亲耳复听或改写",
                        "suggestion": rule["hint"],
                        "checked": pronunciation_checked,
                    }
                )

    return warnings


def probe_duration_sec(audio_path: Path) -> float:
    result = subprocess.run(
        [
            "ffprobe",
            "-v",
            "error",
            "-show_entries",
            "format=duration",
            "-of",
            "default=noprint_wrappers=1:nokey=1",
            str(audio_path),
        ],
        check=True,
        capture_output=True,
        text=True,
    )
    dur = float(result.stdout.strip())
    if dur <= 0:
        raise RuntimeError(f"Invalid audio duration {dur} for {audio_path}")
    return dur


def load_script(
    script_path: Path, voice_override: Optional[str], preset_override: Optional[str]
) -> tuple[dict[str, Any], list[SceneSpec]]:
    raw = json.loads(script_path.read_text(encoding="utf-8"))
    preset_name = preset_override or raw.get("preset") or "official-keynote"
    if preset_name not in PRESETS:
        raise ValueError(f"Unknown preset {preset_name!r}; choose from {sorted(PRESETS)}")
    preset = PRESETS[preset_name]

    voice = voice_override or raw.get("voice") or preset["voice"]
    fps = int(raw.get("fps", 30))
    bgm_file = raw.get("bgmFile", "audio/bgm_ducked.mp3")
    master_filter = raw.get("masterFilter") or preset["master_filter"]

    scenes: list[SceneSpec] = []
    for s_raw in raw["scenes"]:
        sentences: list[SentenceSpec] = []
        for sent_raw in s_raw["sentences"]:
            role = sent_raw.get("role", "standard")
            role_cfg = preset["roles"].get(role, preset["roles"]["standard"])
            rate = sent_raw.get("rate", role_cfg["rate"])
            pitch = sent_raw.get("pitch", role_cfg["pitch"])
            pause_ms = int(sent_raw.get("pauseAfterMs", role_cfg["pause_ms"]))
            text = sent_raw["text"]
            spoken_text = sent_raw.get("spokenText") or text
            pronunciation_checked = bool(sent_raw.get("pronunciationChecked", False))

            raw_chunks = sent_raw.get("chunks")
            if raw_chunks:
                chunks = [
                    SubtitleSpec(
                        text=c["text"],
                        highlight=c.get("highlight"),
                        display_text=c.get("displayText"),
                    )
                    for c in raw_chunks
                ]
            else:
                chunks = [
                    SubtitleSpec(
                        text=spoken_text,
                        display_text=text if spoken_text != text else None,
                    )
                ]

            sentences.append(
                SentenceSpec(
                    text=text,
                    spoken_text=spoken_text,
                    rate=rate,
                    pitch=pitch,
                    pause_after_ms=pause_ms,
                    chunks=chunks,
                    pronunciation_checked=pronunciation_checked,
                )
            )

        scenes.append(
            SceneSpec(
                id=s_raw["id"],
                title=s_raw.get("title", s_raw["id"]),
                cinematic_title=s_raw.get("cinematicTitle"),
                cinematic_sub=s_raw.get("cinematicSub"),
                audio_delay_frames=int(s_raw.get("audioDelayFrames", 0)),
                tail_pad_sec=float(s_raw.get("tailPadSec", 0.35)),
                outro_extra_frames=int(s_raw.get("outroExtraFrames", 0)),
                sentences=sentences,
            )
        )

    meta = {
        "fps": fps,
        "voice": voice,
        "preset": preset_name,
        "bgmFile": bgm_file,
        "masterFilter": master_filter,
    }
    return meta, scenes


def validate_script_chunks(scenes: list[SceneSpec]) -> None:
    for scene in scenes:
        for idx, sent in enumerate(scene.sentences):
            joined_no_ws = "".join(c.text.replace(" ", "") for c in sent.chunks)
            expected_no_ws = sent.spoken_text.replace(" ", "")
            if joined_no_ws != expected_no_ws:
                raise ValueError(
                    f"{scene.id} sentence {idx} chunk mismatch against spokenText:\n"
                    f"  chunks:     {joined_no_ws}\n"
                    f"  spokenText: {expected_no_ws}"
                )
            for spec in sent.chunks:
                shown = spec.display_text if spec.display_text is not None else spec.text
                if spec.highlight and spec.highlight not in shown:
                    raise ValueError(
                        f"{scene.id} sentence {idx}: highlight {spec.highlight!r} not in displayed chunk {shown!r}"
                    )


async def synth_sentence(
    scene_id: str,
    sent: SentenceSpec,
    voice: str,
    tmp_dir: Path,
    idx: int,
    offset_sec: float,
) -> tuple[Path, float, list[dict[str, Any]], list[dict[str, Any]], list[str]]:
    import edge_tts

    comm = edge_tts.Communicate(
        sent.spoken_text,
        voice=voice,
        rate=sent.rate,
        pitch=sent.pitch,
        boundary="WordBoundary",
    )

    audio_bytes = bytearray()
    word_boundaries: list[tuple[str, float, float]] = []

    async for chunk in comm.stream():
        ctype = chunk.get("type")
        if ctype == "audio":
            audio_bytes.extend(chunk["data"])
        elif ctype == "WordBoundary":
            start_sec = chunk["offset"] / 10_000_000.0
            end_sec = (chunk["offset"] + chunk["duration"]) / 10_000_000.0
            word_boundaries.append((chunk["text"], start_sec, end_sec))

    if not audio_bytes or not word_boundaries:
        raise RuntimeError(f"{scene_id} sentence {idx}: empty audio or missing WordBoundary")

    raw_mp3 = tmp_dir / f"s{idx}_raw.mp3"
    raw_mp3.write_bytes(bytes(audio_bytes))
    raw_dur = probe_duration_sec(raw_mp3)

    wb_first = word_boundaries[0][1]
    wb_last = word_boundaries[-1][2]
    trim_start = max(0.0, wb_first - 0.025)
    trim_end = min(raw_dur, wb_last + 0.065)
    body_dur = max(0.08, trim_end - trim_start)
    pause_sec = sent.pause_after_ms / 1000.0

    clean_wav = tmp_dir / f"s{idx}_clean.wav"
    fade_out_st = max(0.0, body_dur - 0.018)
    af = (
        f"atrim=start={trim_start:.4f}:end={trim_end:.4f},"
        "asetpts=PTS-STARTPTS,"
        "afade=t=in:d=0.012,"
        f"afade=t=out:st={fade_out_st:.4f}:d=0.018,"
        f"apad=pad_dur={pause_sec:.4f}"
    )
    subprocess.run(
        ["ffmpeg", "-y", "-i", str(raw_mp3), "-af", af, "-ar", "44100", "-ac", "1", str(clean_wav)],
        check=True,
        capture_output=True,
        text=True,
    )
    seg_dur = probe_duration_sec(clean_wav)

    wb_concat = "".join(strip_punct_and_space(w[0]) for w in word_boundaries)
    spoken_concat = strip_punct_and_space(sent.spoken_text)
    if wb_concat != spoken_concat:
        raise RuntimeError(
            f"{scene_id} sentence {idx} WordBoundary mismatch:\n  wb:     {wb_concat}\n  spoken: {spoken_concat}"
        )

    runtime_warnings = audit_word_boundaries(
        scene_id,
        idx,
        sent.spoken_text,
        word_boundaries,
        trim_start,
        offset_sec,
        sent.pronunciation_checked,
    )

    char_spans: list[tuple[float, float]] = []
    for wb_text, wb_start, wb_end in word_boundaries:
        clean_wb = strip_punct_and_space(wb_text)
        n = len(clean_wb)
        dur = max(0.01, wb_end - wb_start)
        for i in range(n):
            c_start = max(0.0, wb_start - trim_start + (i / n) * dur)
            c_end = max(c_start + 0.005, wb_start - trim_start + ((i + 1) / n) * dur)
            char_spans.append((c_start, c_end))

    sub_entries: list[dict[str, Any]] = []
    cursor = 0
    for spec in sent.chunks:
        shown_text = spec.display_text if spec.display_text is not None else spec.text
        if spec.highlight and spec.highlight not in shown_text:
            raise ValueError(f"highlight {spec.highlight!r} not in {shown_text!r}")
        m = len(strip_punct_and_space(spec.text))
        slice_spans = char_spans[cursor : cursor + m]
        cursor += m
        sub_entries.append(
            {
                "text": shown_text,
                "highlight": spec.highlight,
                "startSec": slice_spans[0][0],
                "endSec": slice_spans[-1][1],
            }
        )
    assert cursor == len(char_spans)
    wb_tokens = [w[0] for w in word_boundaries]
    return clean_wav, seg_dur, sub_entries, runtime_warnings, wb_tokens


async def synthesize_scene(
    scene: SceneSpec,
    meta: dict[str, Any],
    audio_dir: Path,
    audio_url_prefix: str,
    timeline_start_frame: int,
) -> tuple[dict[str, Any], list[dict[str, Any]], list[list[str]]]:
    fps = meta["fps"]
    out_mp3 = audio_dir / f"{scene.id}.mp3"

    with tempfile.TemporaryDirectory() as tmpdir:
        tmp_dir = Path(tmpdir)
        wav_parts: list[Path] = []
        raw_subtitles: list[dict[str, Any]] = []
        runtime_warnings: list[dict[str, Any]] = []
        sentence_tokens: list[list[str]] = []
        offset_sec = 0.0

        for idx, sent in enumerate(scene.sentences):
            wav_p, seg_dur, sent_subs, rw, wb_toks = await synth_sentence(
                scene.id, sent, meta["voice"], tmp_dir, idx, offset_sec
            )
            wav_parts.append(wav_p)
            runtime_warnings.extend(rw)
            sentence_tokens.append(wb_toks)
            for sub in sent_subs:
                raw_subtitles.append(
                    {
                        "text": sub["text"],
                        "highlight": sub["highlight"],
                        "startSec": offset_sec + sub["startSec"],
                        "endSec": offset_sec + sub["endSec"],
                    }
                )
            offset_sec += seg_dur

        concat_list = tmp_dir / "list.txt"
        concat_list.write_text("\n".join(f"file '{p}'" for p in wav_parts), encoding="utf-8")
        merged_wav = tmp_dir / f"{scene.id}_merged.wav"
        subprocess.run(
            ["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", str(concat_list), "-c", "copy", str(merged_wav)],
            check=True,
            capture_output=True,
            text=True,
        )
        merged_dur = probe_duration_sec(merged_wav)

        subprocess.run(
            [
                "ffmpeg",
                "-y",
                "-i",
                str(merged_wav),
                "-af",
                meta["masterFilter"],
                "-codec:a",
                "libmp3lame",
                "-b:a",
                "192k",
                "-ar",
                "44100",
                "-ac",
                "1",
                str(out_mp3),
            ],
            check=True,
            capture_output=True,
            text=True,
        )

    audio_dur = probe_duration_sec(out_mp3)
    scale = audio_dur / merged_dur if merged_dur > 0 else 1.0
    delay_sec = scene.audio_delay_frames / fps

    subtitles: list[dict[str, Any]] = []
    for i, sub in enumerate(raw_subtitles):
        start_s = delay_sec + (0.0 if i == 0 else sub["startSec"] * scale)
        if i < len(raw_subtitles) - 1:
            next_start = delay_sec + raw_subtitles[i + 1]["startSec"] * scale
            end_s = min(next_start, delay_sec + sub["endSec"] * scale + 0.30)
            if next_start - end_s < 0.16:
                end_s = next_start
        else:
            end_s = delay_sec + min(audio_dur, sub["endSec"] * scale + 0.24)

        start_r = round(start_s, 3)
        end_r = round(end_s, 3)
        if i > 0 and start_r < subtitles[-1]["endSec"]:
            start_r = subtitles[-1]["endSec"]
        if end_r <= start_r:
            end_r = round(start_r + 0.1, 3)

        item: dict[str, Any] = {
            "startSec": start_r,
            "endSec": end_r,
            "text": sub["text"],
        }
        if sub["highlight"]:
            item["highlight"] = sub["highlight"]
        subtitles.append(item)

    spoken_plus_pad_frames = math.ceil((audio_dur + scene.tail_pad_sec) * fps)
    duration_frames = scene.audio_delay_frames + spoken_plus_pad_frames + scene.outro_extra_frames
    duration_sec = round(duration_frames / fps, 3)

    timeline_start_sec = round(timeline_start_frame / fps, 3)
    first_word_sec = raw_subtitles[0]["startSec"] * scale
    last_word_sec = min(audio_dur, raw_subtitles[-1]["endSec"] * scale + 0.08)
    voice_start_sec = round(timeline_start_sec + delay_sec + first_word_sec, 3)
    voice_end_sec = round(timeline_start_sec + delay_sec + last_word_sec, 3)

    prefix = audio_url_prefix.strip("/")
    audio_rel = f"{prefix}/{scene.id}.mp3" if prefix else f"{scene.id}.mp3"

    entry: dict[str, Any] = {
        "id": scene.id,
        "title": scene.title,
        "audioFile": audio_rel,
        "audioDelayFrames": scene.audio_delay_frames,
        "audioDelaySec": round(delay_sec, 3),
        "audioDurationSec": round(audio_dur, 3),
        "tailPadSec": scene.tail_pad_sec,
        "durationSec": duration_sec,
        "durationFrames": duration_frames,
        "timelineStartFrame": timeline_start_frame,
        "timelineStartSec": timeline_start_sec,
        "voiceStartSec": voice_start_sec,
        "voiceEndSec": voice_end_sec,
        "subtitles": subtitles,
    }
    if scene.cinematic_title:
        entry["cinematicTitle"] = scene.cinematic_title
    if scene.cinematic_sub:
        entry["cinematicSub"] = scene.cinematic_sub
    return entry, runtime_warnings, sentence_tokens


def write_manifest_ts(ts_path: Path, manifest_obj: dict[str, Any]) -> None:
    ts_path.parent.mkdir(parents=True, exist_ok=True)
    fps = manifest_obj["fps"]
    total_frames = manifest_obj["totalDurationFrames"]
    total_sec = manifest_obj["totalDurationSec"]
    bgm_file = manifest_obj["bgmFile"]
    scenes = manifest_obj["scenes"]

    lines = [
        "// Auto-generated by zh-keynote-voiceover/scripts/synthesize_keynote_voice.py",
        "",
        "export interface SubtitleCue {",
        "  startSec: number;",
        "  endSec: number;",
        "  text: string;",
        "  highlight?: string;",
        "}",
        "",
        "export interface SceneAudio {",
        "  id: string;",
        "  title: string;",
        "  cinematicTitle?: string;",
        "  cinematicSub?: string;",
        "  audioFile: string;",
        "  audioDelayFrames: number;",
        "  audioDelaySec: number;",
        "  audioDurationSec: number;",
        "  tailPadSec: number;",
        "  durationSec: number;",
        "  durationFrames: number;",
        "  timelineStartFrame: number;",
        "  timelineStartSec: number;",
        "  voiceStartSec: number;",
        "  voiceEndSec: number;",
        "  subtitles: SubtitleCue[];",
        "}",
        "",
        f"export const VIDEO_FPS = {fps} as const;",
        f"export const TOTAL_DURATION_FRAMES = {total_frames} as const;",
        f"export const TOTAL_DURATION_SEC = {total_sec} as const;",
        f'export const BGM_DUCKED_FILE = "{bgm_file}" as const;',
        "",
        "export const AUDIO_MANIFEST: SceneAudio[] = "
        + json.dumps(scenes, ensure_ascii=False, indent=2)
        + ";",
        "",
        "export const SCENE_AUDIO: Record<string, SceneAudio> = Object.fromEntries(",
        "  AUDIO_MANIFEST.map((scene) => [scene.id, scene])",
        ");",
        "",
    ]
    ts_path.write_text("\n".join(lines), encoding="utf-8")


def print_pronunciation_summary(warnings: list[dict[str, Any]]) -> tuple[int, int]:
    high = [w for w in warnings if w["severity"] == "high"]
    med = [w for w in warnings if w["severity"] == "medium"]
    if not warnings:
        print("[Pronunciation Lint] PASS: 0 polyphone / homophone / WordBoundary warnings.")
        return 0, 0

    print(
        f"\n[Pronunciation Lint] Found {len(high)} HIGH, {len(med)} MEDIUM "
        f"(total {len(warnings)} items; character-level ASR cannot catch polyphone errors — "
        f"rewrite or audition directly):"
    )
    for w in warnings:
        loc = f"{w['scene']}#s{w['sentenceIndex']}"
        tr = f" @{w['timeRange'][0]:.2f}s..{w['timeRange'][1]:.2f}s" if "timeRange" in w else ""
        print(f"  - [{w['severity'].upper()}][{w['code']}] {loc}{tr}: {w['reason']}")
        print(f"    -> 建议: {w['suggestion']}")
    return len(high), len(med)


async def run(args: argparse.Namespace) -> None:
    script_path = Path(args.script).resolve()
    meta, scenes = load_script(script_path, args.voice, args.preset)
    validate_script_chunks(scenes)

    all_warnings: list[dict[str, Any]] = []
    for scene in scenes:
        for idx, sent in enumerate(scene.sentences):
            all_warnings.extend(
                lint_sentence_text(scene.id, idx, sent.spoken_text, sent.pronunciation_checked)
            )

    if args.lint_only:
        high_n, _ = print_pronunciation_summary(all_warnings)
        if args.pronunciation_report:
            r_path = Path(args.pronunciation_report).resolve()
            r_path.parent.mkdir(parents=True, exist_ok=True)
            r_path.write_text(
                json.dumps({"warnings": all_warnings}, ensure_ascii=False, indent=2) + "\n",
                encoding="utf-8",
            )
        if args.strict_pronunciation and high_n > 0:
            sys.exit(2)
        return

    if not args.audio_dir:
        raise ValueError("--audio-dir is required unless --lint-only is set")

    audio_dir = Path(args.audio_dir).resolve()
    audio_dir.mkdir(parents=True, exist_ok=True)

    scenes_data: list[dict[str, Any]] = []
    wb_dump: dict[str, list[list[str]]] = {}
    cursor_frame = 0

    for scene in scenes:
        print(f"[{meta['preset']}] Synthesizing {scene.id} ({scene.title}) with {meta['voice']}...")
        data, rw, toks = await synthesize_scene(scene, meta, audio_dir, args.audio_url_prefix, cursor_frame)
        scenes_data.append(data)
        all_warnings.extend(rw)
        wb_dump[scene.id] = toks
        cursor_frame += data["durationFrames"]
        print(
            f"  -> {scene.id}.mp3: spoken={data['audioDurationSec']}s, "
            f"total={data['durationSec']}s ({data['durationFrames']}f)"
        )
        for sub in data["subtitles"]:
            print(f"     [{sub['startSec']:6.2f}..{sub['endSec']:6.2f}] {sub['text']}")

    high_n, _ = print_pronunciation_summary(all_warnings)

    total_frames = sum(s["durationFrames"] for s in scenes_data)
    total_sec = round(total_frames / meta["fps"], 3)

    manifest_obj = {
        "fps": meta["fps"],
        "voice": meta["voice"],
        "preset": meta["preset"],
        "bgmFile": meta["bgmFile"],
        "totalDurationFrames": total_frames,
        "totalDurationSec": total_sec,
        "scenes": scenes_data,
        "pronunciationWarnings": all_warnings,
    }

    if args.manifest_json:
        j_path = Path(args.manifest_json).resolve()
        j_path.parent.mkdir(parents=True, exist_ok=True)
        j_path.write_text(json.dumps(manifest_obj, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(f"Wrote JSON manifest: {j_path}")

    if args.manifest_ts:
        t_path = Path(args.manifest_ts).resolve()
        write_manifest_ts(t_path, manifest_obj)
        print(f"Wrote TS manifest:   {t_path}")

    if args.pronunciation_report:
        r_path = Path(args.pronunciation_report).resolve()
        r_path.parent.mkdir(parents=True, exist_ok=True)
        r_path.write_text(
            json.dumps(
                {"warnings": all_warnings, "wordBoundaries": wb_dump},
                ensure_ascii=False,
                indent=2,
            )
            + "\n",
            encoding="utf-8",
        )
        print(f"Wrote pronunciation report: {r_path}")

    print(f"\nDone! Total runtime: {total_sec}s ({total_frames} frames @ {meta['fps']}fps)")
    if args.strict_pronunciation and high_n > 0:
        print(
            f"ERROR: --strict-pronunciation failed with {high_n} unresolved HIGH warning(s). "
            "Rewrite spokenText or verify by listening and mark pronunciationChecked=true.",
            file=sys.stderr,
        )
        sys.exit(2)


def main() -> None:
    parser = argparse.ArgumentParser(description="Synthesize Official Keynote Chinese voiceover + manifests.")
    parser.add_argument("--script", required=True, help="Path to input script.json")
    parser.add_argument("--audio-dir", default="", help="Output directory for per-scene MP3 files")
    parser.add_argument("--audio-url-prefix", default="audio", help="Relative URL prefix recorded in manifest")
    parser.add_argument("--manifest-json", default="", help="Output JSON manifest path (for generate_ducked_bgm.py)")
    parser.add_argument("--manifest-ts", default="", help="Optional output TypeScript manifest path (for Remotion)")
    parser.add_argument("--pronunciation-report", default="", help="Optional JSON output for pronunciation & WordBoundary audit")
    parser.add_argument("--lint-only", action="store_true", help="Offline pre-synthesis polyphone & acoustic trap check only")
    parser.add_argument(
        "--strict-pronunciation",
        action="store_true",
        help="Exit with code 2 if any unresolved HIGH pronunciation/boundary warning exists",
    )
    parser.add_argument("--voice", default=None, help="Override edge-tts voice (e.g. zh-CN-XiaoxiaoNeural)")
    parser.add_argument(
        "--preset",
        default=None,
        choices=sorted(PRESETS.keys()),
        help="Voice pacing & mastering preset (default: official-keynote)",
    )
    args = parser.parse_args()
    asyncio.run(run(args))


if __name__ == "__main__":
    main()

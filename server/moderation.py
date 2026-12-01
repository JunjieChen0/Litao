import re
from typing import Optional

# 校园交易违禁品与高危欺诈关键词库
PROHIBITED_KEYWORDS = [
    "枪支",
    "气枪",
    "仿真枪",
    "弹药",
    "管制刀具",
    "海洛因",
    "冰毒",
    "大麻",
    "摇头丸",
    "迷药",
    "迷魂药",
    "代考",
    "替考",
    "助考",
    "考研答案",
    "四六级答案",
    "办假证",
    "刻章办证",
    "伪造学生证",
    "假钞",
    "假币",
    "刷单",
    "兼职日结",
    "刷信誉",
    "校园贷",
    "裸贷",
    "花呗套现",
    "白条套现",
    "洗钱",
    "赌博机",
    "六合彩",
    "时时彩",
    "外围赌球",
    "色情服务",
    "约炮",
    "代写论文",
    "毕业论文代写",
    "售卖发票",
    "增值税发票",
    "窃听器",
    "针孔摄像头",
]

_NOISE_RE = re.compile(r"[\s\u200b-\u200f\ufeff·•.\-_/\\|*#@~`^,，。！？!?]+")


def find_blocked_keyword(*texts: Optional[str]) -> Optional[str]:
    """Return matched prohibited keyword after stripping whitespace/separator obfuscation."""
    for raw in texts:
        if not raw:
            continue
        cleaned = _NOISE_RE.sub("", str(raw)).lower()
        for kw in PROHIBITED_KEYWORDS:
            if kw in cleaned:
                return kw
    return None

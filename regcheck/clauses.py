"""法规条款拆分与新旧版对比。

把法规全文按「第X章」「第X条」拆开，再给新版每一条找旧版里最接近的一条。
新旧版条款号整体错位，所以按内容找，不按条款号：
- 把每条切成三字片段，片段越少见权重越高（IDF），「企业应当」「并保存记录」这类套话几乎不计分；
- 按加权重合度挑出最接近的旧条款，再用逐字比对（difflib）判断是否基本未变；
- 分数落在中间段的，对错参半，标「可能对应，需确认」，不硬判。

相似度只是提示，判定结果仍需人工确认：条款拆分、合并时，一条新条款可能对应旧版好几条。
"""

import math
import re
from collections import Counter
from dataclasses import dataclass, field
from difflib import SequenceMatcher

CN_DIGIT = {"零": 0, "一": 1, "二": 2, "三": 3, "四": 4, "五": 5, "六": 6, "七": 7, "八": 8, "九": 9}
CN_UNIT = {"十": 10, "百": 100}

CHAPTER_RE = re.compile(r"^\s*第([一二三四五六七八九十]+)章\s*(.+?)\s*$")
ARTICLE_RE = re.compile(r"^\s*第([一二三四五六七八九十百零]+)条\s*")
PUNCT = re.compile(r"[\s，。；：、（）()“”\"'《》,.;:]")
REQUIREMENT_RE = re.compile(r"应当|不得|必须|禁止|至少")

SHINGLE = 3
SAME = 0.9
MATCHED = 0.15
MAYBE = 0.09


def cn2int(s: str) -> int:
    total, cur = 0, 0
    for ch in s:
        if ch in CN_DIGIT:
            cur = CN_DIGIT[ch]
        else:
            total += (cur or 1) * CN_UNIT[ch]
            cur = 0
    return total + cur


@dataclass
class Article:
    no: int
    chapter: str
    text: str

    @property
    def label(self) -> str:
        return f"第{self.no}条"

    @property
    def key(self) -> str:
        return PUNCT.sub("", self.text)


def parse(text: str) -> list[Article]:
    arts: list[Article] = []
    chapter = ""
    started = False
    for line in text.splitlines():
        m = CHAPTER_RE.match(line)
        if m and len(m.group(2)) <= 15:
            chapter = re.sub(r"\s+", "", m.group(2))
            started = True
            continue
        m = ARTICLE_RE.match(line)
        if m and started:
            arts.append(Article(cn2int(m.group(1)), chapter, line[m.end():].strip()))
        elif arts and line.strip():
            arts[-1].text += "\n" + line.strip()
    return arts


def shingles(s: str) -> set[str]:
    return {s[i:i + SHINGLE] for i in range(len(s) - SHINGLE + 1)}


class Scorer:
    """加权重合度：2 × 共有片段权重 ÷ (两条各自片段权重之和)，取值 0–1。"""

    def __init__(self, articles: list[Article]):
        self.sh = {id(a): shingles(a.key) for a in articles}
        df = Counter(g for s in self.sh.values() for g in s)
        n = len(articles)
        self.idf = {g: math.log(n / d) for g, d in df.items()}
        self.w = {k: self._weight(s) for k, s in self.sh.items()}

    def _weight(self, s: set[str]) -> float:
        return sum(self.idf[g] for g in s)

    def score(self, a: Article, b: Article) -> float:
        total = self.w[id(a)] + self.w[id(b)]
        return 2 * self._weight(self.sh[id(a)] & self.sh[id(b)]) / total if total else 0.0


def similarity(a: str, b: str) -> float:
    return SequenceMatcher(None, a, b, autojunk=False).ratio()


def diff_fragments(old: str, new: str) -> tuple[list[str], list[str]]:
    sm = SequenceMatcher(None, old, new, autojunk=False)
    added, removed = [], []
    for op, i1, i2, j1, j2 in sm.get_opcodes():
        if op in ("insert", "replace") and j2 - j1 >= 2:
            added.append(new[j1:j2])
        if op in ("delete", "replace") and i2 - i1 >= 2:
            removed.append(old[i1:i2])
    return added, removed


@dataclass
class Match:
    new: Article
    old: Article | None
    score: float
    status: str
    added: list[str] = field(default_factory=list)
    removed: list[str] = field(default_factory=list)


def compare(old_arts: list[Article], new_arts: list[Article]) -> tuple[list[Match], list[Article]]:
    """返回新版每条的对比结果，以及旧版中没有被任何新条款明确对应上的条款。"""
    sc = Scorer(old_arts + new_arts)
    matches = []
    used = set()
    for n in new_arts:
        score, best = max(((sc.score(o, n), o) for o in old_arts), key=lambda t: t[0])
        if score >= MATCHED:
            if similarity(best.key, n.key) >= SAME:
                m = Match(n, best, score, "基本未变")
            else:
                m = Match(n, best, score, "有修改", *diff_fragments(best.key, n.key))
            used.add(best.no)
        elif score >= MAYBE:
            m = Match(n, best, score, "可能对应，需确认")
        else:
            m = Match(n, None, score, "新增")
        matches.append(m)
    unmatched = [o for o in old_arts if o.no not in used]
    return matches, unmatched


DOC_RE = re.compile(r"(?:建立|制定|编制)(?:健全)?([^，。；、（）\s]{2,16}?(?:程序|制度|规程|计划|档案))")
VAGUE_DOC = re.compile(r"^(?:相应|相关)?的?(?:管理)?(?:程序|制度|规程|计划|档案)$")


def documents(text: str) -> list[str]:
    """条文里明确要求建立的程序、制度、规程等，例如「企业应当建立变更控制程序」→ 变更控制程序。"""
    found = []
    for m in DOC_RE.finditer(text):
        name = m.group(1)
        if not VAGUE_DOC.match(name) and name not in found:
            found.append(name)
    return found


def requirements(art: Article) -> list[str]:
    """把一条拆成可逐项自查的句子：含「应当 / 不得 / 必须」等的句子或分项。"""
    parts = re.split(r"(?<=[。；])|\n", art.text)
    reqs = [p.strip() for p in parts if p.strip() and REQUIREMENT_RE.search(p)]
    items = [p.strip() for p in parts if re.match(r"\s*（[一二三四五六七八九十]+）", p)]
    if items and not any(i in reqs for i in items):
        reqs += items
    return reqs or [art.text.strip()]

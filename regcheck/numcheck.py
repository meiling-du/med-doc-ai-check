"""百分比验算。

审评报告和说明书里大量出现「n 例（p%）」「p%（n/N）」。p 是作者自己除出来的，
分母口径（按人数还是按病变、按哪个分析集）不同时，同一句里的数字未必能直接除出来。这里把每一处都找出来重新除一遍：

- 显式分母：p%（n/N）或 n/N（p%），直接验算。
- 就近分母：n 例（p%），在前文同一页里找「N 例」作为候选分母，任一候选能对上即算一致；
  都对不上的，给出按 p 反推的分母，交给人结合上下文确认口径。

程序只标出按所写数字算不出来的地方，不判断原文对错。
"""

import re
from dataclasses import dataclass

PAGE_RE = re.compile(r"=+ PAGE (\d+) =+")

FRAC_PCT_FIRST = re.compile(r"(\d+(?:\.\d+)?)\s*%\s*[（(]\s*(\d+)\s*/\s*(\d+)\s*[）)]")
FRAC_PCT_LAST = re.compile(r"(\d+)\s*/\s*(\d+)\s*[（(]\s*(\d+(?:\.\d+)?)\s*%\s*[）)]")
IMPLICIT = re.compile(r"(?<![\d.])(\d+)\s*例?\s*[（(]\s*(\d+(?:\.\d+)?)\s*%\s*[）)]")
STRONG_DENOM = re.compile(
    r"(?<![\d.])(\d+)\s*例(?:患者|受试者)?中|共(?:入组|纳入)?了?\s*(\d+)\s*例|[Nn]\s*=\s*(\d+)"
)
WEAK_DENOM = re.compile(r"(?<![\d.])(\d+)\s*例")
PAGE_MARK_LINE = re.compile(r"^\s*(?:\d+|第\s*\d+\s*页\s*/\s*共\s*\d+\s*页)\s*$", re.M)

WINDOW = 400


@dataclass
class Finding:
    page: int
    kind: str
    snippet: str
    n: int
    pct: str
    denom: int | None
    calc: float | None
    status: str
    implied: float | None
    pos: int = 0


def flatten(s: str) -> str:
    """PDF 抽出的文本按版面断行，「有25\\n例（5.0%）」要先接回去；单独成行的页码先去掉，否则会和下一行拼成「12（21.0%）」。"""
    s = PAGE_MARK_LINE.sub("", s)
    return re.sub(r"[ \t]*\n[ \t]*", "", s)


def split_pages(text: str) -> list[tuple[int, str]]:
    parts = PAGE_RE.split(text)
    if len(parts) == 1:
        return [(1, flatten(text))]
    return [(int(parts[i]), flatten(parts[i + 1])) for i in range(1, len(parts), 2)]


def matches(n: int, denom: int, pct: str) -> bool:
    if denom <= 0:
        return False
    decimals = len(pct.split(".")[1]) if "." in pct else 0
    tol = 0.5 * 10 ** -decimals + 1e-9
    return abs(n / denom * 100 - float(pct)) <= tol


def _implied(n: int, pct: str) -> float | None:
    p = float(pct)
    return round(n / p * 100, 1) if p else None


def _snippet(page: str, start: int, end: int, pad: int = 30) -> str:
    return page[max(0, start - pad):min(len(page), end + pad)]


def check_page(page_no: int, page: str, prev: str = "") -> list[Finding]:
    """prev 是上一页文本：「497 例患者中」常在上一页，下一页接着写「10 例（2%）」。"""
    out: list[Finding] = []
    taken: list[tuple[int, int]] = []

    for m in FRAC_PCT_FIRST.finditer(page):
        pct, n, d = m.group(1), int(m.group(2)), int(m.group(3))
        out.append(_explicit(page_no, page, m, n, d, pct))
        taken.append(m.span())
    for m in FRAC_PCT_LAST.finditer(page):
        n, d, pct = int(m.group(1)), int(m.group(2)), m.group(3)
        out.append(_explicit(page_no, page, m, n, d, pct))
        taken.append(m.span())

    for m in IMPLICIT.finditer(page):
        if any(a <= m.start() < b for a, b in taken):
            continue
        n, pct = int(m.group(1)), m.group(2)
        cands = _denominators(prev + page, len(prev) + m.start(), n)
        hit = next((v for _, v in cands if matches(n, v, pct)), None)
        if hit is not None:
            status, denom = ("一致" if hit == cands[0][1] else "一致（分母不是最近的数字）"), hit
        elif cands:
            status, denom = "需确认口径", cands[0][1]
        else:
            status, denom = "未找到分母", None
        out.append(Finding(
            page=page_no,
            kind="就近分母",
            snippet=_snippet(page, m.start(), m.end()),
            n=n,
            pct=pct,
            denom=denom,
            calc=round(n / denom * 100, 2) if denom else None,
            status=status,
            implied=_implied(n, pct),
            pos=m.start(),
        ))

    out.sort(key=lambda f: f.pos)
    return out


def _denominators(page: str, pos: int, n: int) -> list[tuple[int, int]]:
    """候选分母按离命中位置由近到远排列：上一页起的「N 例患者中」「共入组 N 例」「N=」，加上附近的普通「N 例」。"""
    found = {}
    for c in STRONG_DENOM.finditer(page, 0, pos):
        val = int(next(g for g in c.groups() if g))
        found[c.start()] = val
    for c in WEAK_DENOM.finditer(page, max(0, pos - WINDOW), pos):
        found.setdefault(c.start(), int(c.group(1)))
    return sorted(((pos - p, v) for p, v in found.items() if v > n))


def _explicit(page_no, page, m, n, d, pct) -> Finding:
    return Finding(
        page=page_no,
        kind="显式分母",
        snippet=_snippet(page, m.start(), m.end()),
        n=n,
        pct=pct,
        denom=d,
        calc=round(n / d * 100, 2) if d else None,
        status="一致" if matches(n, d, pct) else "需确认口径",
        implied=_implied(n, pct),
        pos=m.start(),
    )


def check_text(text: str) -> list[Finding]:
    findings: list[Finding] = []
    prev = ""
    for page_no, page in split_pages(text):
        findings.extend(check_page(page_no, page, prev))
        prev = page
    return findings

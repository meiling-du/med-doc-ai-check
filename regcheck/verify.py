"""AI 提取结果的自动校验。

AI 按模板提取审评报告要点时，每一条都要给出页码和原文引句。这里逐条检查：
- 引句是否真的出现在报告里（防编造），是否在它说的那一页（防页码写错）；
- 提取值里的数字是否都能在引句里找到（防改数字）。

比对前去掉空白、换行、页眉页码和器审中心的水印行，PDF 断行不影响匹配。
"""

import json
import re
from dataclasses import dataclass
from pathlib import Path

PAGE_RE = re.compile(r"=+ PAGE (\d+) =+")
NOISE_LINE = re.compile(r"^\s*(?:\S*(?:器审|cmd|审评报告公开)\S*|w+|g\.cn|告公开|—\s*\d+\s*—)\s*$")
NUMBER = re.compile(r"\d+(?:\.\d+)?")


@dataclass
class Check:
    id: int
    field: str
    value: str
    page: int
    quote_status: str
    number_status: str

    @property
    def ok(self) -> bool:
        return self.quote_status == "已找到" and self.number_status == "一致"


def normalize(s: str) -> str:
    return re.sub(r"\s+", "", s)


def load_pages(text: str) -> dict[int, str]:
    parts = PAGE_RE.split(text)
    pages = {}
    for i in range(1, len(parts), 2):
        lines = [ln for ln in parts[i + 1].splitlines() if not NOISE_LINE.search(ln)]
        pages[int(parts[i])] = normalize("\n".join(lines))
    return pages


def locate(quote: str, pages: dict[int, str]) -> list[int]:
    q = normalize(quote)
    return [p for p, t in pages.items() if q in t]


def check_quote(quote: str, page: int, pages: dict[int, str]) -> str:
    q = normalize(quote)
    if q in pages.get(page, ""):
        return "已找到"
    if q in pages.get(page, "") + pages.get(page + 1, ""):
        return "已找到"
    found = locate(quote, pages)
    if found:
        return f"页码不对（实际在第 {'、'.join(map(str, found))} 页）"
    return "原文未找到"


def check_numbers(value: str, quote: str) -> str:
    q = normalize(quote)
    missing = [n for n in NUMBER.findall(value) if n not in q]
    return "一致" if not missing else f"引句里没有 {'、'.join(missing)}，可能是 AI 推算或归纳"


def verify(extraction: dict, report_text: str) -> list[Check]:
    pages = load_pages(report_text)
    return [
        Check(
            id=it["id"],
            field=it["field"],
            value=it["value"],
            page=it["page"],
            quote_status=check_quote(it["quote"], it["page"], pages),
            number_status=check_numbers(it["value"], it["quote"]),
        )
        for it in extraction["items"]
    ]


def load(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))

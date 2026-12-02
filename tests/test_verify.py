from pathlib import Path

from regcheck import verify

ROOT = Path(__file__).parent.parent
TEXT = """===== PAGE 1 =====
受理号：CQZ2500622
NMPA器审中心技术审评报告公开
www.cmde.org.cn
产品管理类别：第三类
===== PAGE 2 =====
— 2 —
成功率分别为100%（83/83）、97.7%（86/88），试验组和对照
组的率差
===== PAGE 3 =====
建议准予注册。
"""


def test_watermark_and_line_breaks_ignored():
    pages = verify.load_pages(TEXT)
    assert verify.check_quote("受理号：CQZ2500622 产品管理类别：第三类", 1, pages) == "已找到"
    assert verify.check_quote("试验组和对照组的率差", 2, pages) == "已找到"


def test_wrong_page_and_fabricated_quote():
    pages = verify.load_pages(TEXT)
    assert verify.check_quote("建议准予注册", 1, pages) == "页码不对（实际在第 3 页）"
    assert verify.check_quote("建议不予注册", 3, pages) == "原文未找到"


def test_quote_may_run_onto_next_page():
    pages = verify.load_pages(TEXT)
    assert verify.check_quote("组的率差建议准予注册", 2, pages) == "已找到"


def test_numbers_must_come_from_quote():
    assert verify.check_numbers("97.7%（86/88）", "97.7%（86/88）") == "一致"
    assert verify.check_numbers("97.8%", "97.7%（86/88）").startswith("引句里没有 97.8")
    assert verify.check_numbers("4 个型号", "JTX06110、JTX06135").startswith("引句里没有 4")


def test_real_extractions_all_quotes_found():
    for path in sorted((ROOT / "data" / "extractions").glob("*.json")):
        ex = verify.load(path)
        text = (ROOT / "source" / "_text" / f"{ex['report']}.txt").read_text(encoding="utf-8")
        assert all(c.quote_status == "已找到" for c in verify.verify(ex, text)), path.name

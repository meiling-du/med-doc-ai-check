from pathlib import Path

from regcheck import clauses

LAW = Path(__file__).parent.parent / "source" / "法规原文"
OLD = (LAW / "医疗器械生产质量管理规范_2014年第64号.txt").read_text(encoding="utf-8")
NEW = (LAW / "医疗器械生产质量管理规范_2025年第107号.txt").read_text(encoding="utf-8")


def test_cn2int():
    assert [clauses.cn2int(s) for s in ["一", "十", "十二", "二十", "八十四", "一百", "一百零七", "一百三十二"]] == [
        1, 10, 12, 20, 84, 100, 107, 132]


def test_parse_counts_and_chapters():
    old, new = clauses.parse(OLD), clauses.parse(NEW)
    assert [a.no for a in old] == list(range(1, 85))
    assert [a.no for a in new] == list(range(1, 133))
    assert old[0].chapter == "总则"
    assert {a.chapter for a in new} >= {"质量保证", "验证与确认", "委托生产与外协加工"}


def test_preamble_not_parsed_as_article():
    new = clauses.parse(NEW)
    assert new[0].text.startswith("为了规范医疗器械生产质量管理")


def test_items_stay_in_their_article():
    art = next(a for a in clauses.parse(NEW) if a.no == 9)
    assert "（九）委托研发" in art.text


def test_compare_known_cases():
    by_no = {m.new.no: m for m in clauses.compare(clauses.parse(OLD), clauses.parse(NEW))[0]}
    assert by_no[30].status == "基本未变" and by_no[30].old.no == 18
    assert by_no[125].old.no == 74
    assert by_no[123].old.no == 72
    for no in (86, 87, 91, 126):
        assert by_no[no].status == "新增"


def test_boilerplate_does_not_create_false_match():
    by_no = {m.new.no: m for m in clauses.compare(clauses.parse(OLD), clauses.parse(NEW))[0]}
    assert by_no[87].old is None


def test_documents_and_requirements():
    assert clauses.documents("企业应当结合产品生产工艺特点建立偏差处理程序，规定偏差的识别") == ["偏差处理程序"]
    assert clauses.documents("企业应当建立纠正措施程序……应当建立预防措施程序") == ["纠正措施程序", "预防措施程序"]
    assert clauses.documents("建立相应管理制度") == []
    art = clauses.Article(9, "质量保证", "企业应当建立质量保证系统。质量保证系统应当确保：\n（一）管理职责明确；\n（二）中间产品得到有效控制；")
    reqs = clauses.requirements(art)
    assert reqs[0] == "企业应当建立质量保证系统。"
    assert "（二）中间产品得到有效控制；" in reqs

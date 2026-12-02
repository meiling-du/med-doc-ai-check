from pathlib import Path

from regcheck.numcheck import check_text, flatten, matches

FIXTURES = Path(__file__).parent / "fixtures"


def statuses(text):
    return [(f.n, f.pct, f.denom, f.status) for f in check_text(text)]


def test_rounding_follows_decimals_written():
    assert matches(10, 497, "2")        # 2.01 → 2
    assert matches(10, 497, "2.0")
    assert not matches(10, 497, "2.1")
    assert matches(86, 88, "97.7")      # 97.73
    assert not matches(169, 497, "54.9")


def test_explicit_fraction_both_orders():
    assert statuses("成功率 97.7%（86/88）") == [(86, "97.7", 88, "一致")]
    assert statuses("成功率 86/88（97.7%）") == [(86, "97.7", 88, "一致")]
    assert statuses("成功率 97.7%（86/89）")[0][3] == "需确认口径"


def test_percentage_not_derivable_from_stated_population():
    text = "本品临床研究中，110mg 剂量水平的497 例患者中，有169 例（54.9%）患者的年龄≥65 岁。"
    [f] = check_text(text)
    assert f.status == "需确认口径"
    assert f.denom == 497
    assert f.implied == 307.8


def test_percent_of_total_not_of_subgroup_is_flagged_but_consistent():
    text = "接受本品治疗的497 例患者中，有133 例（26.8%）患者发生血肌酸磷酸激酶升高，其中1 级有58 例（11.7%）。"
    fs = check_text(text)
    assert [f.status for f in fs] == ["一致", "一致（分母不是最近的数字）"]
    assert fs[1].denom == 497


def test_denominator_on_previous_page():
    text = (
        "===== PAGE 8 =====\n接受本品110mg 治疗的497 例患者中，有41 例（8.2%）患者发生心电图异常。\n"
        "===== PAGE 9 =====\n伴随肌肉骨骼或关节疼痛（6 例2 级，其余为1 级）。10 例（2%）患者接受了对症治疗。\n"
    )
    f = check_text(text)[-1]
    assert (f.page, f.denom, f.status) == (9, 497, "一致（分母不是最近的数字）")


def test_no_denominator_found():
    [f] = check_text("共发生 58 例（38.9%）162 例次不良事件")
    assert f.status == "未找到分母"
    assert f.implied == 149.1


def test_line_breaks_inside_number_and_page_header():
    assert flatten("其中1 级有58 例（11.7%），3 级有25\n例（5.0%）") == "其中1 级有58 例（11.7%），3 级有25例（5.0%）"
    text = "===== PAGE 12 =====\n12 \n（21.0%）、中性粒细胞计数降低（12.6%）"
    assert check_text(text) == []


def test_device_report_excerpt_all_consistent():
    text = (FIXTURES / "CQZ2500622_临床结果节选.txt").read_text(encoding="utf-8")
    fs = check_text(text)
    assert len(fs) == 11
    assert all(f.kind == "显式分母" and f.status == "一致" for f in fs)
    assert {(f.n, f.denom) for f in fs} >= {(83, 83), (86, 88), (75, 75), (73, 75)}

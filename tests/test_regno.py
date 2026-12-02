import pytest

from regcheck.regno import parse

# 第一条是 CQZ2500622 审评报告里对照器械的真实注册证编号，其余为按第一百一十五、一百一十六条构造的编号。


def test_real_import_class3_from_review_report():
    p = parse("国械注进20143035278")
    assert p.ok
    assert p.fields == {
        "审批部门": "国家药监局",
        "注册形式": "进口",
        "首次注册年份": 2014,
        "管理类别": "第三类",
        "分类编码": "03",
        "首次注册流水号": "5278",
    }


def test_domestic_class2_by_province():
    p = parse("苏械注准20212140123")
    assert p.ok
    assert p.fields["审批部门"].startswith("苏")
    assert p.fields["管理类别"] == "第二类"


def test_domestic_class3_by_nmpa():
    assert parse("国械注准20233130456").ok


@pytest.mark.parametrize(
    "no, issue",
    [
        ("苏械注准20213140123", "省级药监部门只审批境内第二类"),
        ("国械注准20232140123", "境内产品由国家药监局注册的只有第三类"),
        ("苏械注进20213140123", "×1 应为「国」"),
        ("京械注准20211140123", "第一类医疗器械实行备案管理"),
        ("国械注准20134130456", "管理类别只有 1、2、3"),
        ("国械注准20123130456", "早于 2014"),
    ],
)
def test_internal_contradictions(no, issue):
    p = parse(no)
    assert not p.ok
    assert any(issue in i for i in p.issues), p.issues


def test_class1_filing_domestic_and_import():
    p = parse("苏锡械备20210123")
    assert p.kind == "第一类备案" and p.ok
    assert p.fields["备案部门"].startswith("苏锡")
    assert parse("国械备20210001").fields["备案部门"] == "国家药监局（进口）"


def test_spaces_are_ignored_and_garbage_rejected():
    assert parse("国械注进 2014 3 03 5278").ok
    with pytest.raises(ValueError):
        parse("国食药监械(进)字2012第3460001号")

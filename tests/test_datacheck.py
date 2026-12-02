from pathlib import Path

from regcheck import datacheck, mockdata, verify

ROOT = Path(__file__).parent.parent
SPEC = datacheck.load_rules(ROOT / "data" / "rules" / "CQZ2500622_核查规则.json")
RULES = {r["id"]: r for r in SPEC["rules"]}


def run(rule_id, **row):
    base = {"受试者编号": "S001", "中心": "01"}
    return datacheck.check([{**base, **row}], [RULES[rule_id]])


def test_range_and_boundaries():
    assert run("R01", 年龄="18") == [] and run("R01", 年龄="80") == []
    assert len(run("R01", 年龄="81")) == 1


def test_any_of_and_not_all():
    assert run("R02", **{"狭窄程度(%)": "40", "闭塞": "是"}) == []
    assert len(run("R02", **{"狭窄程度(%)": "40", "闭塞": "否"})) == 1
    assert run("R04", 缺血类型="慢性", Rutherford分级="Ⅲ") == []
    assert len(run("R04", 缺血类型="急性", Rutherford分级="Ⅲ")) == 1


def test_window_and_date_order():
    assert run("R09", **{"手术日期": "2024-05-01", "30天访视日期": "2024-06-03"}) == []
    assert len(run("R09", **{"手术日期": "2024-05-01", "30天访视日期": "2024-06-04"})) == 1
    assert len(run("G02", 知情同意日期="2024-05-02", 手术日期="2024-05-01")) == 1


def test_missing_value_only_reported_by_required_rules():
    assert run("R01", 年龄="") == []
    assert run("R09", **{"手术日期": "", "30天访视日期": "2024-06-04"}) == []
    assert len(run("G01", 组别="试验组", 年龄="60", 手术日期="")) == 1
    assert len(run("G04", 死亡="是", 死亡日期="")) == 1
    assert run("G04", 死亡="否", 死亡日期="") == []


def test_query_text_filled_from_row():
    [q] = run("R03", **{"血管直径(mm)": "2.5"})
    assert "S001" in q.text and "2.5 mm" in q.text
    assert q.source == "报告第 7 页：「血管直径小于3 mm」"


def test_all_planted_problems_found_without_false_alarms():
    rows, planted = mockdata.make(seed=2026)
    found = {(q.subject, q.rule_id) for q in datacheck.check(rows, SPEC["rules"])}
    assert found == {(p["受试者编号"], p["规则"]) for p in planted}
    assert len(planted) == 16


def test_other_seeds_too():
    for seed in (1, 7, 42):
        rows, planted = mockdata.make(seed=seed)
        found = {(q.subject, q.rule_id) for q in datacheck.check(rows, SPEC["rules"])}
        assert found == {(p["受试者编号"], p["规则"]) for p in planted}, seed


def test_rule_quotes_exist_in_report():
    text = (ROOT / "source" / "_text" / f"{SPEC['report']}.txt").read_text(encoding="utf-8")
    pages = verify.load_pages(text)
    for r in SPEC["rules"]:
        if r.get("quote"):
            assert verify.check_quote(r["quote"], r["page"], pages) == "已找到", r["id"]

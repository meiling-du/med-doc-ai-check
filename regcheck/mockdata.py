"""生成演示用的模拟受试者数据（与真实试验无关）。

先按入排标准生成 150 例全部合规的数据（试验组、对照组各 75 例，8 家中心），
再在其中 16 例里各埋一个已知问题，埋点清单单独保存，用来检验核查程序：
每个埋点都要被对应规则找出来，没埋点的受试者不应出现任何质疑。
"""

import csv
import json
import random
from datetime import date, timedelta
from pathlib import Path

FIELDS = [
    "受试者编号", "中心", "组别", "年龄", "性别", "知情同意日期", "手术日期",
    "狭窄程度(%)", "闭塞", "血管直径(mm)", "缺血类型", "Rutherford分级", "支架内病变", "造影剂过敏",
    "手术成功", "失败原因", "7天访视日期", "30天访视日期", "30天通畅", "死亡", "死亡日期", "截肢",
]
N = 150


def _d(x: date) -> str:
    return x.isoformat()


def clean_rows(rng: random.Random) -> list[dict]:
    rows = []
    start = date(2024, 3, 1)
    for i in range(N):
        op = start + timedelta(days=rng.randint(0, 360))
        occluded = rng.random() < 0.3
        acute = rng.random() < 0.4
        success = rng.random() > 0.03
        rows.append({
            "受试者编号": f"S{i + 1:03d}",
            "中心": f"{i % 8 + 1:02d}",
            "组别": "试验组" if i % 2 == 0 else "对照组",
            "年龄": str(rng.randint(38, 80)),
            "性别": rng.choice(["男", "女"]),
            "知情同意日期": _d(op - timedelta(days=rng.randint(1, 7))),
            "手术日期": _d(op),
            "狭窄程度(%)": "100" if occluded else str(rng.randint(50, 99)),
            "闭塞": "是" if occluded else "否",
            "血管直径(mm)": f"{rng.uniform(3.0, 8.0):.1f}",
            "缺血类型": "急性" if acute else "慢性",
            "Rutherford分级": rng.choice(["Ⅰ", "Ⅱa", "Ⅱb"]) if acute else rng.choice(["2", "3", "4", "5"]),
            "支架内病变": "否",
            "造影剂过敏": "否",
            "手术成功": "是" if success else "否",
            "失败原因": "" if success else "导管未能通过病变",
            "7天访视日期": _d(op + timedelta(days=rng.randint(1, 7))),
            "30天访视日期": _d(op + timedelta(days=rng.randint(27, 33))),
            "30天通畅": rng.choice(["是"] * 4 + ["否"]),
            "死亡": "否",
            "死亡日期": "",
            "截肢": "否",
        })
    return rows


def _shift(row: dict, field: str, days: int) -> str:
    return _d(date.fromisoformat(row["手术日期"]) + timedelta(days=days))


def plant(rows: list[dict], rng: random.Random) -> list[dict]:
    """在随机挑出的 16 例里各埋一个问题，返回埋点清单。"""
    edits = [
        ("R01", "年龄超过 80 岁", lambda r: r.update({"年龄": "82"})),
        ("R01", "年龄不足 18 岁", lambda r: r.update({"年龄": "17"})),
        ("R02", "狭窄 40% 且未闭塞", lambda r: r.update({"狭窄程度(%)": "40", "闭塞": "否"})),
        ("R03", "血管直径 2.5 mm", lambda r: r.update({"血管直径(mm)": "2.5"})),
        ("R04", "急性缺血 Rutherford Ⅲ 级", lambda r: r.update({"缺血类型": "急性", "Rutherford分级": "Ⅲ"})),
        ("R05", "慢性缺血 Rutherford 6 级", lambda r: r.update({"缺血类型": "慢性", "Rutherford分级": "6"})),
        ("R06", "支架内病变", lambda r: r.update({"支架内病变": "是"})),
        ("R07", "造影剂过敏", lambda r: r.update({"造影剂过敏": "是"})),
        ("R08", "7 天访视在术后第 10 天", lambda r: r.update({"7天访视日期": _shift(r, "手术日期", 10)})),
        ("R09", "30 天访视在术后第 41 天", lambda r: r.update({"30天访视日期": _shift(r, "手术日期", 41)})),
        ("G01", "手术日期缺失", lambda r: r.update({"手术日期": ""})),
        ("G02", "知情同意晚于手术 2 天", lambda r: r.update({"知情同意日期": _shift(r, "手术日期", 2)})),
        ("G03", "手术失败未填原因", lambda r: r.update({"手术成功": "否", "失败原因": ""})),
        ("G04", "死亡未填日期", lambda r: r.update({"死亡": "是", "死亡日期": "", "30天访视日期": "", "30天通畅": ""})),
        ("G05", "死亡日期早于手术 3 天", lambda r: r.update({
            "死亡": "是", "死亡日期": _shift(r, "手术日期", -3), "7天访视日期": "", "30天访视日期": "", "30天通畅": ""})),
        ("G06", "术后第 12 天死亡，仍有 30 天访视", lambda r: r.update({"死亡": "是", "死亡日期": _shift(r, "手术日期", 12)})),
    ]
    picked = rng.sample(range(N), len(edits))
    planted = []
    for idx, (rule, desc, edit) in zip(picked, edits):
        edit(rows[idx])
        planted.append({"受试者编号": rows[idx]["受试者编号"], "规则": rule, "埋入的问题": desc})
    clean_death = next(r for i, r in enumerate(rows) if i not in picked)
    clean_death.update({"死亡": "是", "死亡日期": _shift(clean_death, "手术日期", 5), "7天访视日期": _shift(clean_death, "手术日期", 3),
                        "30天访视日期": "", "30天通畅": ""})
    return sorted(planted, key=lambda p: p["受试者编号"])


def make(seed: int = 2026) -> tuple[list[dict], list[dict]]:
    rng = random.Random(seed)
    rows = clean_rows(rng)
    return rows, plant(rows, rng)


def write(csv_path: Path, answer_path: Path, seed: int = 2026) -> None:
    rows, planted = make(seed)
    csv_path.parent.mkdir(parents=True, exist_ok=True)
    with open(csv_path, "w", encoding="utf-8-sig", newline="") as fh:
        w = csv.DictWriter(fh, FIELDS)
        w.writeheader()
        w.writerows(rows)
    answer_path.write_text(json.dumps(planted, ensure_ascii=False, indent=2), encoding="utf-8")

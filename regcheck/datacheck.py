"""临床试验数据逻辑核查。

规则写在 JSON 里，每条规则带来源：来自方案（这里用审评报告公开的入排标准代替）的，附页码和原文引句，
执行前先核对引句确实在原文里；通用数据逻辑（如死亡日期不能早于手术日期）标「通用逻辑」。

规则类型：
- require：所有条件都要满足，例如 18 ≤ 年龄 ≤ 80；
- any_of：至少满足一个，例如 狭窄 ≥ 50% 或 闭塞；
- not_all：条件不能同时成立，例如 不能既是急性缺血又是 Rutherford Ⅲ 级；
- window：某日期距基准日期的天数要在范围内，例如 术后 30 天访视；
- date_order：日期先后，例如 知情同意日期 ≤ 手术日期；
- required / required_if：必填，或满足条件时必填。

字段为空时，除必填类规则外一律跳过，缺失只由必填规则报一次，避免同一问题重复发质疑。
"""

import csv
import json
import operator
from dataclasses import dataclass
from datetime import date
from pathlib import Path

OPS = {">=": operator.ge, "<=": operator.le, ">": operator.gt, "<": operator.lt, "==": operator.eq, "!=": operator.ne}


@dataclass
class Query:
    no: str
    subject: str
    site: str
    rule_id: str
    rule_name: str
    fields: str
    values: str
    text: str
    source: str


def _empty(v) -> bool:
    return v is None or str(v).strip() == ""


def _num(v):
    try:
        return float(v)
    except (TypeError, ValueError):
        return v


def _date(v) -> date | None:
    return None if _empty(v) else date.fromisoformat(str(v).strip())


def _cond(row: dict, c: dict) -> bool | None:
    v = row.get(c["field"])
    if _empty(v):
        return None
    a, b = _num(v), _num(c["value"])
    if type(a) is not type(b):
        a, b = str(v).strip(), str(c["value"])
    return OPS[c["op"]](a, b)


def _fails(rule: dict, row: dict) -> bool:
    t = rule["type"]
    if t in ("require", "any_of", "not_all"):
        res = [_cond(row, c) for c in rule["conditions"]]
        if t == "not_all":
            return all(r is True for r in res)
        if any(r is None for r in res):
            return False
        return not (all(res) if t == "require" else any(res))
    if t == "window":
        d, base = _date(row.get(rule["field"])), _date(row.get(rule["base"]))
        if d is None or base is None:
            return False
        return not (rule["min_days"] <= (d - base).days <= rule["max_days"])
    if t == "date_order":
        a, b = _date(row.get(rule["earlier"])), _date(row.get(rule["later"]))
        return a is not None and b is not None and a > b
    if t == "required":
        return any(_empty(row.get(f)) for f in rule["fields"])
    if t == "required_if":
        return _cond(row, rule["when"]) is True and any(_empty(row.get(f)) for f in rule["fields"])
    raise ValueError(f"未知规则类型：{t}")


def _fields(rule: dict) -> list[str]:
    t = rule["type"]
    if t in ("require", "any_of", "not_all"):
        return list(dict.fromkeys(c["field"] for c in rule["conditions"]))
    if t == "window":
        return [rule["base"], rule["field"]]
    if t == "date_order":
        return [rule["earlier"], rule["later"]]
    if t == "required_if":
        return [rule["when"]["field"], *rule["fields"]]
    return list(rule["fields"])


def source_of(rule: dict) -> str:
    if rule.get("quote"):
        return f"报告第 {rule['page']} 页：「{rule['quote']}」"
    return "通用数据逻辑"


def check(rows: list[dict], rules: list[dict], id_field: str = "受试者编号", site_field: str = "中心") -> list[Query]:
    queries = []
    for row in rows:
        for rule in rules:
            if not _fails(rule, row):
                continue
            fs = _fields(rule)
            values = "；".join(f"{f}={row.get(f) or '（空）'}" for f in fs)
            text = rule["query"].format_map({k: (v or "（空）") for k, v in row.items()})
            if rule.get("window_note"):
                text += f"（{rule['window_note']}）"
            queries.append(Query(
                no=f"Q{len(queries) + 1:03d}",
                subject=row[id_field],
                site=row.get(site_field, ""),
                rule_id=rule["id"],
                rule_name=rule["name"],
                fields="、".join(fs),
                values=values,
                text=text,
                source=source_of(rule),
            ))
    return queries


def load_rules(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def load_rows(path: Path) -> list[dict]:
    with open(path, encoding="utf-8-sig", newline="") as fh:
        return list(csv.DictReader(fh))

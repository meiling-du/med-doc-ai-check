"""医疗器械注册证编号、第一类备案编号解析。

依据《医疗器械注册与备案管理办法》（国家市场监督管理总局令第 47 号）：
- 第八条：第一类备案，第二类由省级药监部门注册，第三类和进口第二、三类由国家药监局注册。
- 第一百一十五条：注册证编号 ×1械注×2××××3×4××5××××6。
- 第一百一十六条：备案编号 ×1械备××××2××××3。

体外诊断试剂注册证编号格式相同（总局令第 48 号），这里不单独区分。
"""

import re
from dataclasses import dataclass, field

PROVINCES = set("京津沪渝冀晋辽吉黑苏浙皖闽赣鲁豫鄂湘粤琼川蜀黔贵滇云陕秦甘陇青蒙桂藏宁新")

REG_RE = re.compile(
    r"^(?P<dept>[\u4e00-\u9fa5])械注(?P<form>[准进许])"
    r"(?P<year>\d{4})(?P<cls>\d)(?P<code>\d{2})(?P<serial>\d{4})$"
)
FILING_RE = re.compile(r"^(?P<dept>[\u4e00-\u9fa5]{1,6})械备(?P<year>\d{4})(?P<serial>\d{4})$")

FORMS = {"准": "境内", "进": "进口", "许": "港澳台"}


@dataclass
class Parsed:
    raw: str
    kind: str
    fields: dict
    issues: list[str] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return not self.issues


def parse(no: str) -> Parsed:
    s = re.sub(r"\s+", "", no)
    m = REG_RE.match(s)
    if m:
        return _registration(s, m)
    m = FILING_RE.match(s)
    if m:
        return _filing(s, m)
    raise ValueError(f"不是注册证编号或第一类备案编号的格式：{no}")


def _registration(s: str, m: re.Match) -> Parsed:
    dept, form, cls = m["dept"], m["form"], int(m["cls"])
    p = Parsed(
        raw=s,
        kind="注册证",
        fields={
            "审批部门": "国家药监局" if dept == "国" else f"{dept}（省级药监部门）",
            "注册形式": FORMS[form],
            "首次注册年份": int(m["year"]),
            "管理类别": f"第{'一二三'[cls - 1]}类" if 1 <= cls <= 3 else str(cls),
            "分类编码": m["code"],
            "首次注册流水号": m["serial"],
        },
    )
    if cls not in (1, 2, 3):
        p.issues.append(f"管理类别只有 1、2、3，编号里是 {cls}（第四条）")
        return p
    if cls == 1:
        p.issues.append("第一类医疗器械实行备案管理，不发注册证（第八条）")
    if form in "进许" and dept != "国":
        p.issues.append(f"{FORMS[form]}医疗器械由国家药监局注册，×1 应为「国」（第八条、第一百一十五条）")
    if form == "准":
        if dept == "国" and cls != 3:
            p.issues.append("境内产品由国家药监局注册的只有第三类（第八条）")
        if dept != "国":
            if cls != 2:
                p.issues.append("省级药监部门只审批境内第二类（第八条）")
            if dept not in PROVINCES:
                p.issues.append(f"「{dept}」不是常见的省级行政区简称，请核对")
    if int(m["year"]) < 2014:
        p.issues.append("这种编号格式自 2014 年起使用，首次注册年份早于 2014 不合常理，请核对")
    return p


def _filing(s: str, m: re.Match) -> Parsed:
    dept = m["dept"]
    p = Parsed(
        raw=s,
        kind="第一类备案",
        fields={
            "备案部门": "国家药监局（进口）" if dept == "国" else f"{dept}（设区的市级药监部门）",
            "备案年份": int(m["year"]),
            "备案流水号": m["serial"],
        },
    )
    if dept != "国" and dept[0] not in PROVINCES:
        p.issues.append(f"境内备案编号应以省级简称开头，「{dept}」请核对（第一百一十六条）")
    return p


def explain(p: Parsed) -> str:
    lines = [f"{p.raw}（{p.kind}）"]
    lines += [f"  {k}：{v}" for k, v in p.fields.items()]
    lines += [f"  ⚠ {i}" for i in p.issues] or ["  编号内部各段一致"]
    return "\n".join(lines)

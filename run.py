"""一键运行，结果写到 output/：
- 注册：AI 提取审评报告要点的逐条核对、百分比验算、注册证编号解析；
- QA：医疗器械 GMP 新旧版对比与自查清单；
- 数据管理：按入排标准和随访安排核查模拟受试者数据，生成质疑清单。
"""

import csv
import json
import sys
from collections import Counter
from pathlib import Path

from regcheck import clauses, datacheck, mockdata, numcheck, regno, verify
from regcheck.pdftext import extract_all
from regcheck.xlsx import Book

sys.stdout.reconfigure(encoding="utf-8")

ROOT = Path(__file__).parent
SRC = ROOT / "source"
OUT = ROOT / "output"

REGNOS = [
    "国械注进20143035278",
]


def run_numcheck() -> list[str]:
    extract_all(SRC)
    lines = ["# 百分比验算结果", "", "由 `python run.py` 生成。程序只标出按所写分母算不出来的地方，常见原因是分母口径不同，需结合上下文确认。", ""]
    rows = []
    for txt in sorted((SRC / "_text").glob("*.txt")):
        fs = numcheck.check_text(txt.read_text(encoding="utf-8"))
        cnt = Counter(f.status for f in fs)
        lines += [f"## {txt.stem}", "", f"共 {len(fs)} 处：" + "，".join(f"{k} {v}" for k, v in cnt.items()), ""]
        bad = [f for f in fs if f.status in ("需确认口径", "未找到分母")]
        far = [f for f in fs if f.status.startswith("一致（")]
        if bad:
            lines += ["### 需结合上下文确认口径", "", "| 页 | 状态 | 原文 | n | 写的 % | 分母 | 实算 % | 按 % 反推分母 |", "| --- | --- | --- | --- | --- | --- | --- | --- |"]
            lines += [_row(f) for f in bad]
            lines.append("")
        if far:
            lines += [
                "### 算得通，但分母不是句子里最近的数字",
                "",
                "常见于「有 133 例（26.8%）……其中 1 级有 58 例（11.7%）」：百分比按总人数算，不是按句中的子组。读的时候先确认分母。",
                "",
                "| 页 | 原文 | n | 写的 % | 实际分母 |",
                "| --- | --- | --- | --- | --- |",
            ]
            lines += [f"| {f.page} | {_clean(f.snippet)} | {f.n} | {f.pct} | {f.denom} |" for f in far]
            lines.append("")
        for f in fs:
            rows.append([txt.stem, f.page, f.kind, f.status, f.n, f.pct, f.denom, f.calc, f.implied, _clean(f.snippet)])
    with open(OUT / "numcheck.csv", "w", encoding="utf-8-sig", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["文件", "页", "类型", "状态", "n", "写的%", "分母", "实算%", "反推分母", "原文"])
        w.writerows(rows)
    return lines


def _clean(s: str) -> str:
    return s.replace("|", "｜").strip()


def _row(f: numcheck.Finding) -> str:
    return f"| {f.page} | {f.status} | {_clean(f.snippet)} | {f.n} | {f.pct} | {f.denom or '—'} | {f.calc if f.calc is not None else '—'} | {f.implied or '—'} |"


def run_regno() -> list[str]:
    lines = ["# 注册证编号解析", "", "依据《医疗器械注册与备案管理办法》第八条、第一百一十五条、第一百一十六条。", "", "```"]
    for no in REGNOS:
        lines += [regno.explain(regno.parse(no)), ""]
    lines.append("```")
    return lines


GMP_OLD = SRC / "法规原文" / "医疗器械生产质量管理规范_2014年第64号.txt"
GMP_NEW = SRC / "法规原文" / "医疗器械生产质量管理规范_2025年第107号.txt"
CHANGE_COLOR = {"新增": "red", "有修改": "yellow", "可能对应，需确认": "yellow", "基本未变": "green"}


def run_gmp() -> list[str]:
    old = clauses.parse(GMP_OLD.read_text(encoding="utf-8"))
    new = clauses.parse(GMP_NEW.read_text(encoding="utf-8"))
    matches, unmatched = clauses.compare(old, new)
    cnt = Counter(m.status for m in matches)

    book = Book()
    summary = [
        "医疗器械 GMP 新旧版差距分析",
        f"旧版：2014 年第 64 号公告，{len(old)} 条；新版：2025 年第 107 号公告，{len(new)} 条，2026 年 11 月 1 日施行。",
        "新版逐条：" + "，".join(f"{k} {cnt[k]} 条" for k in CHANGE_COLOR if cnt[k]) + f"；旧版中未被明确对应的 {len(unmatched)} 条。",
        "",
        "判定方法：按内容而不是条款号找对应，罕见短语权重高、套话权重低；分数居中的标「可能对应，需确认」。",
        "程序只给出候选，对应关系和是否符合都要人工确认。条款拆分合并时，一条新条款可能对应旧版好几条。",
        "",
        "「自查清单」按新版逐句列出含「应当 / 不得 / 必须」的要求，「对应体系文件」以后几列由企业按本公司文件填写。",
        "「条文要求建立的文件」一列是程序从条文里直接摘出的，如「企业应当建立变更控制程序」。",
    ]
    book.notes("说明", summary)

    book.table(
        "逐条对比",
        [("新版条款", 9), ("章", 12), ("变化", 10), ("旧版条款", 9), ("重合度", 8), ("新版原文", 60), ("旧版原文", 50), ("新增文字", 30), ("删去文字", 30)],
        [
            [m.new.label, m.new.chapter, m.status, m.old.label if m.old else "", round(m.score, 2), m.new.text,
             m.old.text if m.old else "", "\n".join(m.added), "\n".join(m.removed)]
            for m in matches
        ],
        [CHANGE_COLOR[m.status] for m in matches],
    )

    rows, colors = [], []
    for m in matches:
        docs = "、".join(clauses.documents(m.new.text))
        for req in clauses.requirements(m.new):
            rows.append([len(rows) + 1, m.new.label, m.new.chapter, m.status, req, docs, "", "", "", "", ""])
            colors.append(CHANGE_COLOR[m.status] if m.status != "基本未变" else None)
    book.table(
        "自查清单",
        [("序号", 6), ("新版条款", 9), ("章", 12), ("变化", 10), ("要求原文", 60), ("条文要求建立的文件", 18),
         ("对应体系文件", 18), ("符合情况", 10), ("证据 / 记录", 18), ("整改措施", 20), ("责任人 / 期限", 14)],
        rows,
        colors,
        {"符合情况": ["符合", "部分符合", "不符合", "不适用"]},
    )

    book.table(
        "旧版未见对应",
        [("旧版条款", 9), ("章", 12), ("旧版原文", 80), ("说明", 30)],
        [[o.label, o.chapter, o.text, "可能被合并进新版其他条款，或内容已调整，需人工确认"] for o in unmatched],
        ["grey"] * len(unmatched),
    )
    book.save(OUT / "GMP新旧对比_自查清单.xlsx")

    return [
        "# 医疗器械 GMP 新旧版对比",
        "",
        *[f"- {s}" for s in summary[1:3]],
        f"- 自查清单共 {len(rows)} 项，详见 `output/GMP新旧对比_自查清单.xlsx`。",
        "",
        "## 新增条款（新版有、旧版找不到对应）",
        "",
        *[f"- {m.new.label}（{m.new.chapter}）：{m.new.text.splitlines()[0][:40]}……" for m in matches if m.status == "新增"],
    ]


EXTRACTIONS = ROOT / "data" / "extractions"


def run_extract() -> list[str]:
    rows, colors, notes, summary = [], [], [], []
    by_kind: dict[str, list[tuple[str, dict]]] = {}
    for path in sorted(EXTRACTIONS.glob("*.json")):
        ex = verify.load(path)
        text = (SRC / "_text" / f"{ex['report']}.txt").read_text(encoding="utf-8")
        checks = verify.verify(ex, text)
        quotes = {it["id"]: it["quote"] for it in ex["items"]}
        for c in checks:
            rows.append([ex["report"], ex.get("kind", ""), c.id, c.field, c.value, c.page, quotes[c.id],
                         c.quote_status, c.number_status, "已核实" if c.ok else "需人工确认"])
            colors.append(None if c.ok else "yellow")
        for n in ex.get("notes", []):
            notes.append([ex["report"], n["id"], n["type"], n["text"], "、".join(map(str, n["refs"]))])
        ok = sum(c.ok for c in checks)
        summary.append(f"- {ex['report']}：{len(checks)} 条，已核实 {ok} 条，需人工确认 {len(checks) - ok} 条")
        by_kind.setdefault(ex.get("kind", "其他"), []).append((path.stem, {it["field"]: it["value"] for it in ex["items"]}))

    book = Book()
    book.notes("说明", [
        "AI 提取结果自动核对",
        "AI 按模板提取审评报告要点，每条必须给出页码和原文引句。程序逐条检查三件事：",
        "1. 引句是否真的在报告里（防编造）；2. 是否在所写的那一页（防页码写错）；3. 提取值里的数字是否都出现在引句中（防改数字）。",
        "三项都通过记为「已核实」，否则为「需人工确认」，由人回原文判断。「阅读提示」是引用时需要注意的口径和术语。",
        "",
        *summary,
    ])
    book.table(
        "逐条核对",
        [("报告", 24), ("类型", 6), ("序号", 6), ("字段", 16), ("提取值", 36), ("页码", 6), ("原文引句", 50),
         ("引句核对", 14), ("数字核对", 20), ("结论", 10)],
        rows, colors,
    )
    book.table("阅读提示", [("报告", 24), ("编号", 6), ("类型", 10), ("内容", 80), ("相关条目", 10)], notes)
    for kind, reports in by_kind.items():
        fields = list(dict.fromkeys(f for _, d in reports for f in d))
        book.table(
            f"{kind}汇总",
            [("字段", 18)] + [(name, 40) for name, _ in reports],
            [[f] + [d.get(f, "") for _, d in reports] for f in fields],
        )
    book.save(OUT / "AI提取核对.xlsx")
    return ["# AI 提取结果核对", "", *summary, "", "详见 `output/AI提取核对.xlsx`。"]


DM_RULES = ROOT / "data" / "rules" / "CQZ2500622_核查规则.json"
DM_ANSWER = ROOT / "data" / "mock" / "CQZ2500622_埋点清单.json"


def run_datacheck() -> list[str]:
    spec = datacheck.load_rules(DM_RULES)
    data_path = ROOT / spec["data"]
    if not data_path.exists():
        mockdata.write(data_path, DM_ANSWER)
    rows = datacheck.load_rows(data_path)
    pages = verify.load_pages((SRC / "_text" / f"{spec['report']}.txt").read_text(encoding="utf-8"))

    rule_rows = []
    for r in spec["rules"]:
        status = verify.check_quote(r["quote"], r["page"], pages) if r.get("quote") else "—"
        rule_rows.append([r["id"], r["name"], r["type"], datacheck.source_of(r), status])
    queries = datacheck.check(rows, spec["rules"])

    planted = json.loads(DM_ANSWER.read_text(encoding="utf-8")) if DM_ANSWER.exists() else []
    found = {(q.subject, q.rule_id) for q in queries}
    expected = {(p["受试者编号"], p["规则"]) for p in planted}
    hit = len(expected & found)
    extra = len(found - expected)
    groups = Counter(r["组别"] for r in rows)

    book = Book()
    summary = [
        f"模拟受试者 {len(rows)} 例（" + "、".join(f"{k} {v} 例" for k, v in groups.items()) + "），数据为程序生成，与真实试验无关。",
        f"核查规则 {len(spec['rules'])} 条：来自报告的 {sum(1 for r in spec['rules'] if r.get('quote'))} 条均附原文引句，执行前已核对引句；其余为通用数据逻辑。",
        f"生成质疑 {len(queries)} 条。埋入已知问题 {len(planted)} 个，找出 {hit} 个，埋点以外的质疑 {extra} 条。",
    ]
    book.notes("说明", ["临床试验数据逻辑核查（演示）", spec["note"], "", *summary])
    book.table(
        "质疑清单",
        [("质疑编号", 9), ("受试者", 8), ("中心", 6), ("规则", 6), ("规则名称", 18), ("涉及字段", 18), ("当前值", 30),
         ("质疑内容", 60), ("规则来源", 36), ("状态", 9), ("研究中心回复", 24)],
        [[q.no, q.subject, q.site, q.rule_id, q.rule_name, q.fields, q.values, q.text, q.source, "待回复", ""] for q in queries],
        dropdowns={"状态": ["待回复", "已回复", "已关闭"]},
    )
    book.table("核查规则", [("编号", 6), ("名称", 22), ("类型", 10), ("来源", 50), ("引句核对", 12)], rule_rows)
    book.table(
        "埋点检验",
        [("受试者", 8), ("应触发规则", 10), ("埋入的问题", 30), ("是否找出", 10)],
        [[p["受试者编号"], p["规则"], p["埋入的问题"], "是" if (p["受试者编号"], p["规则"]) in found else "否"] for p in planted],
        ["green" if (p["受试者编号"], p["规则"]) in found else "red" for p in planted],
    )
    book.save(OUT / "数据核查_质疑清单.xlsx")
    return ["# 临床试验数据逻辑核查（演示）", "", *[f"- {s}" for s in summary], "", "详见 `output/数据核查_质疑清单.xlsx`。"]


def main() -> None:
    OUT.mkdir(exist_ok=True)
    parts = {
        "numcheck.md": run_numcheck,
        "regno.md": run_regno,
        "extract.md": run_extract,
        "gmp_diff.md": run_gmp,
        "datacheck.md": run_datacheck,
    }
    for name, fn in parts.items():
        (OUT / name).write_text("\n".join(fn()), encoding="utf-8")
    for name in ("extract.md", "datacheck.md", "regno.md"):
        print((OUT / name).read_text(encoding="utf-8"), "\n")
    print("\n".join((OUT / "gmp_diff.md").read_text(encoding="utf-8").splitlines()[:6]), "\n")
    print("全部结果在 output/ 目录：AI提取核对.xlsx、GMP新旧对比_自查清单.xlsx、数据核查_质疑清单.xlsx 等。")


if __name__ == "__main__":
    main()

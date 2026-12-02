"""把结果写成带格式的 Excel：表头冻结、自动换行、按状态上色、可选下拉框。"""

from pathlib import Path

from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.datavalidation import DataValidation

HEADER_FILL = PatternFill("solid", fgColor="1F4E78")
FILLS = {
    "red": PatternFill("solid", fgColor="F8CBAD"),
    "yellow": PatternFill("solid", fgColor="FFF2CC"),
    "green": PatternFill("solid", fgColor="E2EFDA"),
    "grey": PatternFill("solid", fgColor="EDEDED"),
}
THIN = Side(style="thin", color="BFBFBF")
BORDER = Border(left=THIN, right=THIN, top=THIN, bottom=THIN)
WRAP = Alignment(wrap_text=True, vertical="top")


class Book:
    def __init__(self):
        self.wb = Workbook()
        self.wb.remove(self.wb.active)

    def notes(self, title: str, lines: list[str]) -> None:
        ws = self.wb.create_sheet(title)
        ws.column_dimensions["A"].width = 110
        for i, line in enumerate(lines, 1):
            c = ws.cell(i, 1, line)
            c.alignment = Alignment(wrap_text=True, vertical="top")
            if i == 1:
                c.font = Font(bold=True, size=14)

    def table(
        self,
        title: str,
        headers: list[tuple[str, int]],
        rows: list[list],
        color: list[str | None] | None = None,
        dropdowns: dict[str, list[str]] | None = None,
    ) -> None:
        """headers 是 (列名, 列宽)；color 与 rows 等长，取 FILLS 的键；dropdowns 是 {列名: 选项}。"""
        ws = self.wb.create_sheet(title)
        for j, (name, width) in enumerate(headers, 1):
            c = ws.cell(1, j, name)
            c.font = Font(bold=True, color="FFFFFF")
            c.fill = HEADER_FILL
            c.alignment = Alignment(wrap_text=True, vertical="center", horizontal="center")
            c.border = BORDER
            ws.column_dimensions[get_column_letter(j)].width = width
        for i, row in enumerate(rows, 2):
            fill = FILLS.get(color[i - 2]) if color else None
            for j, v in enumerate(row, 1):
                c = ws.cell(i, j, v)
                c.alignment = WRAP
                c.border = BORDER
                if fill:
                    c.fill = fill
        ws.freeze_panes = "A2"
        ws.auto_filter.ref = f"A1:{get_column_letter(len(headers))}{max(len(rows) + 1, 2)}"
        names = [h for h, _ in headers]
        for col, options in (dropdowns or {}).items():
            letter = get_column_letter(names.index(col) + 1)
            dv = DataValidation(type="list", formula1='"' + ",".join(options) + '"', allow_blank=True)
            dv.add(f"{letter}2:{letter}{len(rows) + 1}")
            ws.add_data_validation(dv)

    def save(self, path: Path) -> None:
        self.wb.save(path)

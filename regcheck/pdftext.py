"""PDF 转文本，逐页加「===== PAGE n =====」标记，后续核对时能定位页码。"""

from pathlib import Path

import pymupdf


def extract(pdf: Path, out_dir: Path) -> Path:
    out_dir.mkdir(exist_ok=True)
    dest = out_dir / (pdf.stem + ".txt")
    if dest.exists() and dest.stat().st_mtime >= pdf.stat().st_mtime:
        return dest
    doc = pymupdf.open(pdf)
    text = "".join(f"\n\n===== PAGE {i} =====\n{page.get_text('text')}" for i, page in enumerate(doc, 1))
    dest.write_text(text, encoding="utf-8")
    return dest


def extract_all(src: Path) -> list[Path]:
    return [extract(pdf, src / "_text") for pdf in sorted(src.glob("*.pdf"))]

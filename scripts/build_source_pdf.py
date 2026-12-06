"""Create the complete, line-numbered source-code PDF for submission."""

from __future__ import annotations

from datetime import date
from pathlib import Path
import textwrap

from reportlab.lib.colors import HexColor
from reportlab.lib.pagesizes import landscape, letter
from reportlab.pdfbase.pdfmetrics import stringWidth
from reportlab.pdfgen import canvas


ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / "output" / "pdf" / "What_The_Fridge_Full_Source_Code.pdf"
PAGE_SIZE = landscape(letter)
INK = HexColor("#243d4b")
PURPLE = HexColor("#8b5cc7")
MUTED = HexColor("#667d87")
LINE = HexColor("#d7e2de")


def source_files() -> list[Path]:
    patterns = ("*.py", "*.toml", "*.txt", "*.command", "*.bat", "*.spec")
    files: set[Path] = set()
    for pattern in patterns:
        files.update(ROOT.glob(pattern))
        files.update((ROOT / "scripts").glob(pattern))
        files.update((ROOT / ".streamlit").glob(pattern))
    excluded = {"TEST_RESULTS.txt", "VERSION.txt"}
    return sorted((p for p in files if p.name not in excluded), key=lambda p: str(p.relative_to(ROOT)).lower())


def draw_header(pdf: canvas.Canvas, title: str, page_number: int) -> None:
    width, height = PAGE_SIZE
    pdf.setFillColor(INK)
    pdf.setFont("Helvetica-Bold", 9)
    pdf.drawString(28, height - 22, title[:105])
    pdf.setFillColor(MUTED)
    pdf.setFont("Helvetica", 8)
    pdf.drawRightString(width - 28, height - 22, f"Page {page_number}")
    pdf.setStrokeColor(LINE)
    pdf.line(28, height - 29, width - 28, height - 29)


def build() -> Path:
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    files = source_files()
    pdf = canvas.Canvas(str(OUTPUT), pagesize=PAGE_SIZE, pageCompression=1)
    width, height = PAGE_SIZE
    page = 1

    pdf.setFillColor(INK)
    pdf.setFont("Helvetica-Bold", 28)
    pdf.drawCentredString(width / 2, height - 150, "WHAT THE FRIDGE")
    pdf.setFillColor(PURPLE)
    pdf.setFont("Helvetica-Bold", 18)
    pdf.drawCentredString(width / 2, height - 184, "Complete Project Source Code")
    pdf.setFillColor(MUTED)
    pdf.setFont("Helvetica", 11)
    pdf.drawCentredString(width / 2, height - 220, f"Generated {date.today().isoformat()}")
    pdf.drawCentredString(width / 2, height - 240, f"{len(files)} source and configuration files")
    pdf.setFillColor(INK)
    pdf.setFont("Helvetica", 9)
    y = height - 285
    for path in files:
        pdf.drawString(95, y, str(path.relative_to(ROOT)))
        y -= 12
        if y < 40:
            pdf.showPage()
            page += 1
            draw_header(pdf, "Source File Index", page)
            y = height - 48
    pdf.showPage()
    page += 1

    font = "Courier"
    font_size = 6.4
    line_height = 7.6
    left = 28
    right = width - 28
    code_x = left + 37
    max_code_width = right - code_x
    char_width = stringWidth("M", font, font_size)
    wrap_width = max(40, int(max_code_width / char_width))

    for file_index, path in enumerate(files):
        relative = str(path.relative_to(ROOT))
        text = path.read_text(encoding="utf-8", errors="replace")
        lines = text.splitlines() or [""]
        draw_header(pdf, relative, page)
        y = height - 44
        pdf.setFont(font, font_size)
        for line_number, raw in enumerate(lines, start=1):
            expanded = raw.expandtabs(4)
            wrapped = textwrap.wrap(
                expanded,
                width=wrap_width,
                replace_whitespace=False,
                drop_whitespace=False,
                break_long_words=True,
                break_on_hyphens=False,
            ) or [""]
            for continuation, segment in enumerate(wrapped):
                if y < 30:
                    pdf.showPage()
                    page += 1
                    draw_header(pdf, relative, page)
                    y = height - 44
                    pdf.setFont(font, font_size)
                pdf.setFillColor(MUTED)
                number = f"{line_number:5d}" if continuation == 0 else "     "
                pdf.drawRightString(code_x - 8, y, number)
                pdf.setFillColor(INK)
                pdf.drawString(code_x, y, segment)
                y -= line_height
        if file_index < len(files) - 1:
            pdf.showPage()
            page += 1

    pdf.save()
    return OUTPUT


if __name__ == "__main__":
    print(build())

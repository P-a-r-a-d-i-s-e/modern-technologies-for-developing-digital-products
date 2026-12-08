from __future__ import annotations

import os
import re
from pathlib import Path

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen import canvas
from reportlab.platypus import (
    HRFlowable,
    Image,
    KeepTogether,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

_IMAGE_RE = re.compile(r"^!\[(.*?)\]\((.*?)\)$")
_BOLD_RE = re.compile(r"\*\*(.+?)\*\*")
_CODE_SPAN_RE = re.compile(r"`([^`]+)`")
_ORDERED_RE = re.compile(r"^(\d+\.)\s+(.*)$")
_URL_RE = re.compile(r"(https?://[^\s,)<\"']+)")

_NAVY = colors.HexColor("#0f172a")
_SLATE_DARK = colors.HexColor("#1e3a5f")
_SLATE_TEXT = colors.HexColor("#1e293b")
_MUTED_TEXT = colors.HexColor("#64748b")
_ACCENT_BLUE = colors.HexColor("#2563eb")
_BG_TINT = colors.HexColor("#f8fafc")
_BG_SECTION = colors.HexColor("#f1f5f9")
_BG_CALLOUT = colors.HexColor("#eff6ff")
_BORDER_LIGHT = colors.HexColor("#cbd5e1")
_BORDER_MED = colors.HexColor("#94a3b8")


def _find_cyrillic_fonts() -> tuple[Path, Path, Path]:
    candidates = [
        (
            Path("C:/Windows/Fonts/arial.ttf"),
            Path("C:/Windows/Fonts/arialbd.ttf"),
            Path("C:/Windows/Fonts/cour.ttf"),
        ),
        (
            Path("C:/Windows/Fonts/segoeui.ttf"),
            Path("C:/Windows/Fonts/segoeuib.ttf"),
            Path("C:/Windows/Fonts/consola.ttf"),
        ),
        (
            Path("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"),
            Path("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"),
            Path("/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf"),
        ),
        (
            Path("/usr/share/fonts/truetype/noto/NotoSans-Regular.ttf"),
            Path("/usr/share/fonts/truetype/noto/NotoSans-Bold.ttf"),
            Path("/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf"),
        ),
    ]
    win_dir = os.environ.get("WINDIR")
    if win_dir:
        candidates.insert(
            0,
            (
                Path(win_dir) / "Fonts/arial.ttf",
                Path(win_dir) / "Fonts/arialbd.ttf",
                Path(win_dir) / "Fonts/cour.ttf",
            ),
        )

    for reg, bold, mono in candidates:
        if reg.exists():
            return reg, bold if bold.exists() else reg, mono if mono.exists() else reg

    raise RuntimeError(
        "No Cyrillic-capable system TrueType font found (checked Windows Fonts and /usr/share/fonts). "
        "Install Arial or DejaVu Sans on the host OS before running `incident-analyst report build`."
    )


def _escape_xml(text: str, linkify: bool = False, code_color: str = "#0f172a") -> str:
    escaped = text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
    escaped = _BOLD_RE.sub(r"<b>\1</b>", escaped)
    escaped = _CODE_SPAN_RE.sub(rf"<font name='CyrMono' color='{code_color}'>\1</font>", escaped)
    if linkify:
        escaped = _URL_RE.sub(r"<a href='\1' color='#1d4ed8'>\1</a>", escaped)
    return escaped


def _wrap_code_lines(lines: list[str], max_chars: int = 104) -> str:
    wrapped: list[str] = []
    for line in lines:
        if len(line) <= max_chars:
            wrapped.append(line)
            continue
        remaining = line
        while len(remaining) > max_chars:
            split_at = remaining.rfind(" ", 0, max_chars)
            if split_at <= 20:
                split_at = max_chars
            wrapped.append(remaining[:split_at])
            remaining = "  " + remaining[split_at:].lstrip()
        if remaining:
            wrapped.append(remaining)
    return "\n".join(wrapped)


class _NumberedCanvas(canvas.Canvas):
    def __init__(self, *args: object, doc_title: str = "", **kwargs: object) -> None:
        super().__init__(*args, **kwargs)
        self._saved_page_states: list[dict[str, object]] = []
        self._doc_title = doc_title

    def showPage(self) -> None:
        self._saved_page_states.append(dict(self.__dict__))
        self._startPage()

    def save(self) -> None:
        total_pages = len(self._saved_page_states)
        for state in self._saved_page_states:
            self.__dict__.update(state)
            self._draw_chrome(total_pages)
            super().showPage()
        super().save()

    def _draw_chrome(self, total_pages: int) -> None:
        page_num = self._pageNumber
        width, height = A4
        margin_x = 16 * mm

        self.saveState()
        if page_num > 1:
            self.setFont("CyrSans", 7.8)
            self.setFillColor(_MUTED_TEXT)
            self.drawString(margin_x, height - 10.5 * mm, self._doc_title)
            self.setStrokeColor(_BORDER_LIGHT)
            self.setLineWidth(0.5)
            self.line(margin_x, height - 12.5 * mm, width - margin_x, height - 12.5 * mm)

        self.setStrokeColor(_BORDER_LIGHT)
        self.setLineWidth(0.5)
        self.line(margin_x, 12.5 * mm, width - margin_x, 12.5 * mm)
        self.setFont("CyrSans", 7.8)
        self.setFillColor(_MUTED_TEXT)
        self.drawString(margin_x, 8.5 * mm, "Incident Analyst — Local Multi-Agent CLI")
        self.drawRightString(width - margin_x, 8.5 * mm, f"Страница {page_num} из {total_pages}")
        self.restoreState()


def build_project_pdf(markdown_path: Path, pdf_path: Path) -> Path:
    if not markdown_path.exists():
        raise FileNotFoundError(f"Source report markdown not found: {markdown_path}")

    reg_font, bold_font, mono_font = _find_cyrillic_fonts()
    pdfmetrics.registerFont(TTFont("CyrSans", str(reg_font)))
    pdfmetrics.registerFont(TTFont("CyrSansBold", str(bold_font)))
    pdfmetrics.registerFont(TTFont("CyrMono", str(mono_font)))
    pdfmetrics.registerFontFamily(
        "CyrSans",
        normal="CyrSans",
        bold="CyrSansBold",
        italic="CyrSans",
        boldItalic="CyrSansBold",
    )
    pdfmetrics.registerFontFamily(
        "CyrMono",
        normal="CyrMono",
        bold="CyrMono",
        italic="CyrMono",
        boldItalic="CyrMono",
    )

    styles = getSampleStyleSheet()
    usable_w = A4[0] - 32 * mm

    style_banner_title = ParagraphStyle(
        "CyrBannerTitle",
        parent=styles["Title"],
        fontName="CyrSansBold",
        fontSize=17.5,
        leading=22,
        textColor=colors.white,
        spaceAfter=2,
    )
    style_banner_sub = ParagraphStyle(
        "CyrBannerSub",
        parent=styles["Normal"],
        fontName="CyrSans",
        fontSize=9.5,
        leading=13,
        textColor=colors.HexColor("#cbd5e1"),
        spaceAfter=0,
    )
    style_meta = ParagraphStyle(
        "CyrMeta",
        parent=styles["Normal"],
        fontName="CyrSans",
        fontSize=8.8,
        leading=12.5,
        textColor=_SLATE_TEXT,
        spaceAfter=1,
    )
    style_h2_text = ParagraphStyle(
        "CyrH2Text",
        parent=styles["Heading2"],
        fontName="CyrSansBold",
        fontSize=12.0,
        leading=15.5,
        textColor=_NAVY,
        spaceBefore=0,
        spaceAfter=0,
    )
    style_h3 = ParagraphStyle(
        "CyrH3",
        parent=styles["Heading3"],
        fontName="CyrSansBold",
        fontSize=10.3,
        leading=14,
        textColor=_SLATE_DARK,
        spaceBefore=7,
        spaceAfter=3,
        keepWithNext=True,
    )
    style_body = ParagraphStyle(
        "CyrBody",
        parent=styles["Normal"],
        fontName="CyrSans",
        fontSize=9.3,
        leading=13.5,
        textColor=_SLATE_TEXT,
        spaceAfter=4,
    )
    style_bullet = ParagraphStyle(
        "CyrBullet",
        parent=style_body,
        leftIndent=13,
        firstLineIndent=-9,
        spaceAfter=3,
    )
    style_ordered = ParagraphStyle(
        "CyrOrdered",
        parent=style_body,
        leftIndent=15,
        firstLineIndent=-15,
        spaceAfter=3.5,
    )
    style_callout = ParagraphStyle(
        "CyrCallout",
        parent=style_body,
        fontSize=9.0,
        leading=13,
        textColor=_SLATE_DARK,
        spaceAfter=0,
    )
    style_tbl_hdr = ParagraphStyle(
        "CyrTblHdr",
        parent=styles["Normal"],
        fontName="CyrSansBold",
        fontSize=7.8,
        leading=10.0,
        textColor=colors.white,
        spaceAfter=0,
    )
    style_tbl_hdr_dense = ParagraphStyle(
        "CyrTblHdrDense",
        parent=style_tbl_hdr,
        fontSize=7.2,
        leading=9.2,
    )
    style_table = ParagraphStyle(
        "CyrTable",
        parent=styles["Normal"],
        fontName="CyrSans",
        fontSize=8.0,
        leading=10.5,
        textColor=_SLATE_TEXT,
        spaceAfter=0,
    )
    style_table_dense = ParagraphStyle(
        "CyrTableDense",
        parent=style_table,
        fontSize=7.3,
        leading=9.6,
    )
    style_code = ParagraphStyle(
        "CyrCode",
        parent=styles["Normal"],
        fontName="CyrMono",
        fontSize=7.3,
        leading=10.0,
        textColor=_NAVY,
        spaceAfter=0,
    )
    style_caption = ParagraphStyle(
        "CyrCaption",
        parent=styles["Normal"],
        fontName="CyrSans",
        fontSize=8.2,
        leading=11,
        textColor=_MUTED_TEXT,
        spaceBefore=2,
        spaceAfter=7,
    )

    lines = markdown_path.read_text(encoding="utf-8").splitlines()
    story: list[object] = []
    in_code = False
    code_buf: list[str] = []
    table_buf: list[list[str]] = []
    meta_buf: list[str] = []
    seen_title = False
    collecting_meta = False

    def _flush_meta() -> None:
        nonlocal meta_buf, collecting_meta
        if not meta_buf:
            collecting_meta = False
            return
        meta_rows = [[Paragraph(_escape_xml(item, linkify=True), style_meta)] for item in meta_buf]
        meta_tbl = Table(meta_rows, colWidths=[usable_w])
        meta_tbl.setStyle(
            TableStyle(
                [
                    ("BACKGROUND", (0, 0), (-1, -1), _BG_TINT),
                    ("BOX", (0, 0), (-1, -1), 0.6, _BORDER_LIGHT),
                    ("LEFTPADDING", (0, 0), (-1, -1), 10),
                    ("RIGHTPADDING", (0, 0), (-1, -1), 10),
                    ("TOPPADDING", (0, 0), (0, 0), 7),
                    ("BOTTOMPADDING", (0, -1), (-1, -1), 7),
                    ("TOPPADDING", (0, 1), (-1, -1), 2),
                    ("BOTTOMPADDING", (0, 0), (-1, -2), 2),
                ]
            )
        )
        story.append(meta_tbl)
        story.append(Spacer(1, 8))
        meta_buf = []
        collecting_meta = False

    def _compute_col_widths(rows: list[list[str]], col_count: int, total_w: float) -> list[float]:
        font_body = "CyrSans"
        font_hdr = "CyrSansBold"
        f_size = 7.3 if col_count >= 7 else 8.0
        pad_pt = 11.0

        min_widths: list[float] = []
        pref_widths: list[float] = []

        for col_idx in range(col_count):
            col_cells = [r[col_idx].strip() if col_idx < len(r) else "" for r in rows]
            hdr_clean = col_cells[0].replace("**", "").replace("`", "") if col_cells else ""
            hdr_toks = [t for t in hdr_clean.split() if t]
            hdr_max_tok = max((pdfmetrics.stringWidth(t, font_hdr, f_size) for t in hdr_toks), default=24.0)

            cell_tok_widths: list[float] = []
            for c in col_cells[1:]:
                has_code = "`" in c
                clean = c.replace("**", "").replace("`", "")
                tok_font = "CyrMono" if has_code else font_body
                for tok in clean.split():
                    if tok:
                        cell_tok_widths.append(pdfmetrics.stringWidth(tok, tok_font, f_size))
            cell_max_tok = max(cell_tok_widths, default=20.0)
            min_w = max(hdr_max_tok, min(cell_max_tok, 108.0), 26.0) + pad_pt

            cell_full_widths = sorted(
                pdfmetrics.stringWidth(
                    c.replace("**", "").replace("`", ""),
                    "CyrMono" if "`" in c else font_body,
                    f_size,
                )
                + pad_pt
                for c in col_cells[1:]
            )
            if cell_full_widths:
                p85_w = cell_full_widths[min(len(cell_full_widths) - 1, int(0.85 * len(cell_full_widths)))]
            else:
                p85_w = 40.0
            hdr_full_w = pdfmetrics.stringWidth(hdr_clean, font_hdr, f_size) + pad_pt
            pref_w = max(min_w, min(max(hdr_full_w, p85_w), 210.0))

            min_widths.append(min_w)
            pref_widths.append(pref_w)

        sum_min = sum(min_widths)
        if sum_min >= total_w:
            scale = total_w / sum_min
            return [w * scale for w in min_widths]

        extra_avail = total_w - sum_min
        extras = [max(0.0, p - m) for p, m in zip(pref_widths, min_widths, strict=True)]
        sum_extras = sum(extras)
        if sum_extras <= 0:
            return [w + extra_avail / col_count for w in min_widths]
        return [m + extra_avail * (ex / sum_extras) for m, ex in zip(min_widths, extras, strict=True)]

    def _flush_table() -> None:
        nonlocal table_buf
        if not table_buf:
            return
        rows = [r for r in table_buf if not all(set(cell.strip()) <= {"-", ":"} for cell in r)]
        if rows:
            col_count = max(len(r) for r in rows)
            col_widths = _compute_col_widths(rows, col_count, usable_w)
            hdr_style = style_tbl_hdr_dense if col_count >= 7 else style_tbl_hdr
            cell_style = style_table_dense if col_count >= 7 else style_table

            styled_rows: list[list[Paragraph]] = []
            for r_idx, row in enumerate(rows):
                padded = row + [""] * (col_count - len(row))
                p_style = hdr_style if r_idx == 0 else cell_style
                c_color = "#e2e8f0" if r_idx == 0 else "#0f172a"
                styled_rows.append(
                    [Paragraph(_escape_xml(cell.strip(), code_color=c_color), p_style) for cell in padded]
                )

            tbl = Table(styled_rows, colWidths=col_widths, repeatRows=1)
            style_cmds: list[tuple[object, ...]] = [
                ("BACKGROUND", (0, 0), (-1, 0), _SLATE_DARK),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("BOX", (0, 0), (-1, -1), 0.6, _BORDER_MED),
                ("LINEBELOW", (0, 0), (-1, -2), 0.4, _BORDER_LIGHT),
                ("LINEAFTER", (0, 0), (-2, -1), 0.35, colors.HexColor("#e2e8f0")),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("LEFTPADDING", (0, 0), (-1, -1), 4.5),
                ("RIGHTPADDING", (0, 0), (-1, -1), 4.5),
                ("TOPPADDING", (0, 0), (-1, -1), 4),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
            ]
            for r_idx in range(1, len(styled_rows)):
                bg = _BG_TINT if r_idx % 2 == 0 else colors.white
                style_cmds.append(("BACKGROUND", (0, r_idx), (-1, r_idx), bg))
            tbl.setStyle(TableStyle(style_cmds))
            story.append(tbl)
            story.append(Spacer(1, 6))
        table_buf = []

    def _make_h2_block(text: str) -> Table:
        tbl = Table([[Paragraph(_escape_xml(text), style_h2_text)]], colWidths=[usable_w])
        tbl.setStyle(
            TableStyle(
                [
                    ("BACKGROUND", (0, 0), (-1, -1), _BG_SECTION),
                    ("LINEBEFORE", (0, 0), (0, -1), 3.0, _ACCENT_BLUE),
                    ("LEFTPADDING", (0, 0), (-1, -1), 8),
                    ("RIGHTPADDING", (0, 0), (-1, -1), 8),
                    ("TOPPADDING", (0, 0), (-1, -1), 5),
                    ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
                ]
            )
        )
        return tbl

    base_dir = markdown_path.parent
    max_img_w = usable_w - 4 * mm
    max_img_h = 104 * mm
    pending_heading: object | None = None

    def _flush_pending_heading() -> None:
        nonlocal pending_heading
        if pending_heading is not None:
            story.append(pending_heading)
            pending_heading = None

    def _emit_flowable(flow: object) -> None:
        nonlocal pending_heading
        if pending_heading is not None:
            story.append(KeepTogether([pending_heading, Spacer(1, 3), flow]))
            pending_heading = None
        else:
            story.append(flow)

    for raw_line in lines:
        line = raw_line.rstrip()
        if line.startswith("```"):
            _flush_meta()
            _flush_table()
            if in_code:
                wrapped_text = (
                    _wrap_code_lines(code_buf)
                    .replace("&", "&amp;")
                    .replace("<", "&lt;")
                    .replace(">", "&gt;")
                )
                wrapped_html = wrapped_text.replace("\n", "<br/>").replace(" ", "&nbsp;")
                code_tbl = Table([[Paragraph(wrapped_html, style_code)]], colWidths=[usable_w])
                code_tbl.setStyle(
                    TableStyle(
                        [
                            ("BACKGROUND", (0, 0), (-1, -1), _BG_TINT),
                            ("BOX", (0, 0), (-1, -1), 0.6, _BORDER_LIGHT),
                            ("LEFTPADDING", (0, 0), (-1, -1), 8),
                            ("RIGHTPADDING", (0, 0), (-1, -1), 8),
                            ("TOPPADDING", (0, 0), (-1, -1), 6),
                            ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
                        ]
                    )
                )
                _emit_flowable(KeepTogether([code_tbl, Spacer(1, 5)]))
                code_buf = []
                in_code = False
            else:
                in_code = True
            continue

        if in_code:
            code_buf.append(line)
            continue

        if line.startswith("|") and line.endswith("|"):
            _flush_meta()
            _flush_pending_heading()
            cells = [c.strip() for c in line.strip("|").split("|")]
            table_buf.append(cells)
            continue
        _flush_table()

        stripped = line.strip()
        if not stripped:
            if collecting_meta:
                _flush_meta()
            continue

        if stripped == "---":
            _flush_meta()
            _flush_pending_heading()
            story.append(Spacer(1, 4))
            story.append(HRFlowable(width="100%", thickness=0.5, color=_BORDER_LIGHT, spaceAfter=6))
            continue

        if not seen_title and stripped.startswith("# "):
            seen_title = True
            collecting_meta = True
            title_text = stripped[2:].strip()
            banner = Table(
                [
                    [Paragraph(_escape_xml(title_text), style_banner_title)],
                    [
                        Paragraph(
                            "Локальная мультиагентная система анализа IT-инцидентов (Python CLI)",
                            style_banner_sub,
                        )
                    ],
                ],
                colWidths=[usable_w],
            )
            banner.setStyle(
                TableStyle(
                    [
                        ("BACKGROUND", (0, 0), (-1, -1), _SLATE_DARK),
                        ("LINEBEFORE", (0, 0), (0, -1), 4.0, _ACCENT_BLUE),
                        ("LEFTPADDING", (0, 0), (-1, -1), 12),
                        ("RIGHTPADDING", (0, 0), (-1, -1), 12),
                        ("TOPPADDING", (0, 0), (0, 0), 11),
                        ("BOTTOMPADDING", (0, 0), (0, 0), 2),
                        ("TOPPADDING", (0, 1), (0, 1), 0),
                        ("BOTTOMPADDING", (0, 1), (0, 1), 10),
                    ]
                )
            )
            story.append(banner)
            story.append(Spacer(1, 6))
            continue

        if collecting_meta and stripped.startswith("**") and ":" in stripped:
            meta_buf.append(stripped)
            continue
        if collecting_meta:
            _flush_meta()

        img_match = _IMAGE_RE.match(stripped)
        if img_match:
            caption, rel_img = img_match.group(1), img_match.group(2)
            img_path = (base_dir / rel_img).resolve()
            block: list[object] = []
            if pending_heading is not None:
                block.append(pending_heading)
                pending_heading = None

            if img_path.exists() and img_path.suffix.lower() in {".png", ".jpg", ".jpeg"}:
                img = Image(str(img_path))
                iw, ih = img.imageWidth, img.imageHeight
                if ih > iw:
                    eff_max_w = min(max_img_w, 138 * mm)
                    eff_max_h = 158 * mm
                elif iw < 1000:
                    # Keep native relative text scale on narrower terminal crops
                    eff_max_w = min(max_img_w, iw * 0.175 * mm)
                    eff_max_h = max_img_h
                else:
                    eff_max_w = max_img_w
                    eff_max_h = max_img_h
                scale = min(eff_max_w / iw, eff_max_h / ih, 1.0)
                img.drawWidth = iw * scale
                img.drawHeight = ih * scale
                img.hAlign = "CENTER"
                block.append(Spacer(1, 2))
                block.append(img)
                if caption:
                    cap_p = Paragraph(_escape_xml(caption), style_caption)
                    block.append(cap_p)
                story.append(KeepTogether(block))
            else:
                block.append(Paragraph(_escape_xml(f"[Missing image: {rel_img}] {caption}"), style_caption))
                story.append(KeepTogether(block))
            continue

        if stripped.startswith("# "):
            _flush_pending_heading()
            story.append(Paragraph(_escape_xml(stripped[2:].strip()), style_h2_text))
        elif stripped.startswith("## "):
            _flush_pending_heading()
            story.append(Spacer(1, 7))
            pending_heading = _make_h2_block(stripped[3:].strip())
        elif stripped.startswith("### "):
            if pending_heading is not None:
                h2_prev = pending_heading
                h3_p = Paragraph(_escape_xml(stripped[4:].strip()), style_h3)
                pending_heading = KeepTogether([h2_prev, Spacer(1, 3), h3_p])
            else:
                pending_heading = Paragraph(_escape_xml(stripped[4:].strip()), style_h3)
        elif stripped.startswith("- ") or stripped.startswith("* "):
            bullet_html = "<font color='#2563eb'>•</font>&nbsp;&nbsp;" + _escape_xml(
                stripped[2:].strip(), linkify=True
            )
            _emit_flowable(Paragraph(bullet_html, style_bullet))
        elif _ORDERED_RE.match(stripped):
            ord_m = _ORDERED_RE.match(stripped)
            assert ord_m is not None
            num_lbl, rest = ord_m.group(1), ord_m.group(2)
            ord_html = f"<b><font color='#1e3a5f'>{num_lbl}</font></b> " + _escape_xml(rest, linkify=True)
            _emit_flowable(Paragraph(ord_html, style_ordered))
        elif stripped.startswith("> "):
            callout_tbl = Table([[Paragraph(_escape_xml(stripped[2:].strip()), style_callout)]], colWidths=[usable_w])
            callout_tbl.setStyle(
                TableStyle(
                    [
                        ("BACKGROUND", (0, 0), (-1, -1), _BG_CALLOUT),
                        ("LINEBEFORE", (0, 0), (0, -1), 3.0, _ACCENT_BLUE),
                        ("LEFTPADDING", (0, 0), (-1, -1), 9),
                        ("RIGHTPADDING", (0, 0), (-1, -1), 9),
                        ("TOPPADDING", (0, 0), (-1, -1), 6),
                        ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
                    ]
                )
            )
            _emit_flowable(KeepTogether([callout_tbl, Spacer(1, 5)]))
        else:
            _emit_flowable(Paragraph(_escape_xml(stripped, linkify=True), style_body))

    _flush_meta()
    _flush_table()
    _flush_pending_heading()

    pdf_path.parent.mkdir(parents=True, exist_ok=True)
    doc_title = "Incident Analyst — Технический отчёт по проекту"
    doc = SimpleDocTemplate(
        str(pdf_path),
        pagesize=A4,
        leftMargin=16 * mm,
        rightMargin=16 * mm,
        topMargin=17 * mm,
        bottomMargin=17 * mm,
        title="Incident Analyst Project Report",
    )
    doc.build(
        story,
        canvasmaker=lambda *args, **kwargs: _NumberedCanvas(*args, doc_title=doc_title, **kwargs),
    )
    return pdf_path

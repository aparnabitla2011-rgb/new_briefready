"""Zero-dependency pure-Python PDF 1.4 generator for BriefReady project briefs.

Produces a clean, readable, paginated PDF document with:
- Header banner & metadata summary
- Trust-model counts (Confirmed / Unclear / Missing / Inferred)
- All structured brief sections ("To be confirmed" preserved clearly)
- Outstanding client clarification questions
- Explicit human-controlled approval policy footer
"""

from datetime import datetime, timezone
from typing import Dict, List, Any
import textwrap


def _pdf_escape(text: str) -> str:
    # Replace common Unicode punctuation with ASCII equivalents for standard Helvetica
    replacements = {
        "\u2014": "--",
        "\u2013": "-",
        "\u2018": "'",
        "\u2019": "'",
        "\u201c": '"',
        "\u201d": '"',
        "\u2022": "-",
        "\u2026": "...",
        "\u20b9": "INR ",
    }
    for k, v in replacements.items():
        text = text.replace(k, v)
    text = text.encode("latin-1", "replace").decode("latin-1")
    return text.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")


def generate_brief_pdf(
    project: Any,
    brief_version: Any,
    findings: List[Any],
    questions: List[Any],
) -> bytes:
    """Return raw PDF bytes representing the formatted project brief."""
    page_w, page_h = 595, 842  # A4
    margin_x = 46
    content_w = page_w - 2 * margin_x

    pages_ops: List[List[str]] = [[]]
    y = page_h - 48

    def new_page():
        nonlocal y
        pages_ops.append([])
        y = page_h - 52
        # Subtle running header
        ops = pages_ops[-1]
        ops.append("0.39 0.45 0.55 rg")
        ops.append(f"BT /F1 8 Tf {margin_x} {page_h - 28} Td (BRIEFREADY  |  {_pdf_escape(project.title)}  |  v{brief_version.version_number}) Tj ET")
        ops.append("0.88 0.91 0.94 RG 0.5 w")
        ops.append(f"{margin_x} {page_h - 34} m {page_w - margin_x} {page_h - 34} l S")

    def ensure_space(needed: float):
        if y - needed < 56:
            new_page()

    def draw_text(x: float, y_pos: float, text: str, font: str = "F1", size: float = 9.5, rgb=(0.12, 0.16, 0.23)):
        ops = pages_ops[-1]
        ops.append(f"{rgb[0]:.2f} {rgb[1]:.2f} {rgb[2]:.2f} rg")
        ops.append(f"BT /{font} {size} Tf {x:.1f} {y_pos:.1f} Td ({_pdf_escape(text)}) Tj ET")

    def draw_rect(x: float, y_pos: float, w: float, h: float, fill_rgb=None, stroke_rgb=None, lw: float = 0.7):
        ops = pages_ops[-1]
        if fill_rgb:
            ops.append(f"{fill_rgb[0]:.2f} {fill_rgb[1]:.2f} {fill_rgb[2]:.2f} rg")
        if stroke_rgb:
            ops.append(f"{stroke_rgb[0]:.2f} {stroke_rgb[1]:.2f} {stroke_rgb[2]:.2f} RG {lw} w")
        op = "B" if (fill_rgb and stroke_rgb) else ("f" if fill_rgb else "S")
        ops.append(f"{x:.1f} {y_pos:.1f} {w:.1f} {h:.1f} re {op}")

    def wrap_line(line: str, max_chars: int = 94) -> List[str]:
        if not line.strip():
            return [""]
        return textwrap.wrap(line, width=max_chars, break_long_words=True, break_on_hyphens=True) or [""]

    # ---- Top Banner ----
    draw_rect(margin_x, y - 58, content_w, 60, fill_rgb=(0.06, 0.09, 0.16))
    draw_text(margin_x + 16, y - 22, "BRIEFREADY", font="F2", size=10, rgb=(0.38, 0.65, 0.98))
    draw_text(margin_x + 16, y - 42, project.title, font="F2", size=16, rgb=(1, 1, 1))
    right_tag = f"Brief v{brief_version.version_number}  |  Approval: {brief_version.approval_status}"
    draw_text(page_w - margin_x - 190, y - 22, right_tag, font="F1", size=8.5, rgb=(0.82, 0.87, 0.94))
    y -= 74

    # ---- Metadata Bar ----
    draw_rect(margin_x, y - 34, content_w, 34, fill_rgb=(0.96, 0.97, 0.99), stroke_rgb=(0.88, 0.91, 0.94))
    date_str = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    draw_text(margin_x + 12, y - 14, f"Client: {project.client_name or 'To be confirmed'}", font="F2", size=8.5)
    draw_text(margin_x + 210, y - 14, f"Type: {project.project_type}", font="F2", size=8.5)
    draw_text(margin_x + 390, y - 14, f"Exported: {date_str}", font="F1", size=8.5, rgb=(0.39, 0.45, 0.55))

    counts = {"Confirmed": 0, "Unclear": 0, "Missing": 0, "Inferred": 0}
    for f in findings:
        counts[f.classification] = counts.get(f.classification, 0) + 1
    draw_text(
        margin_x + 12,
        y - 26,
        f"Requirement Trust Summary:  {counts['Confirmed']} Confirmed   |   {counts['Unclear']} Unclear   |   {counts['Missing']} Missing   |   {counts['Inferred']} Inferred",
        font="F1",
        size=8.2,
        rgb=(0.28, 0.33, 0.41),
    )
    y -= 50

    # ---- Brief Sections ----
    sections: Dict[str, str] = brief_version.sections or {}
    for heading, body in sections.items():
        ensure_space(46)
        draw_text(margin_x, y, heading.upper(), font="F2", size=9.5, rgb=(0.15, 0.39, 0.92))
        y -= 4
        pages_ops[-1].append("0.15 0.39 0.92 RG 1.0 w")
        pages_ops[-1].append(f"{margin_x} {y} m {page_w - margin_x} {y} l S")
        y -= 13

        for raw_line in str(body or "To be confirmed.").splitlines():
            for wrapped in wrap_line(raw_line, max_chars=96):
                ensure_space(14)
                rgb = (0.12, 0.16, 0.23)
                if "To be confirmed" in wrapped:
                    rgb = (0.70, 0.25, 0.04)
                elif "[Confirmed]" in wrapped:
                    rgb = (0.02, 0.42, 0.30)
                elif "[Assumption" in wrapped or "[Inferred]" in wrapped:
                    rgb = (0.26, 0.22, 0.79)
                draw_text(margin_x, y, wrapped, font="F1", size=9.0, rgb=rgb)
                y -= 12.5
        y -= 10

    # ---- Outstanding Client Questions ----
    open_qs = [q for q in questions if q.status == "open"]
    ensure_space(54)
    draw_text(margin_x, y, f"OUTSTANDING CLIENT QUESTIONS ({len(open_qs)})", font="F2", size=9.5, rgb=(0.15, 0.39, 0.92))
    y -= 4
    pages_ops[-1].append("0.15 0.39 0.92 RG 1.0 w")
    pages_ops[-1].append(f"{margin_x} {y} m {page_w - margin_x} {y} l S")
    y -= 14

    if not open_qs:
        draw_text(margin_x, y, "No outstanding clarification questions at this time.", font="F1", size=9.0, rgb=(0.39, 0.45, 0.55))
        y -= 16
    else:
        for idx, q in enumerate(open_qs, 1):
            ensure_space(34)
            color = (0.74, 0.07, 0.23) if q.priority == "Blocker" else ((0.70, 0.32, 0.04) if q.priority == "Important" else (0.28, 0.33, 0.41))
            head = f"{idx}. [{q.priority.upper()}] {q.dimension}"
            draw_text(margin_x, y, head, font="F2", size=8.5, rgb=color)
            y -= 11.5
            for wrapped in wrap_line(q.text, max_chars=94):
                ensure_space(13)
                draw_text(margin_x + 12, y, wrapped, font="F1", size=8.8)
                y -= 11.5
            if q.why_it_matters:
                for wrapped in wrap_line(f"Why it matters: {q.why_it_matters}", max_chars=92):
                    ensure_space(12)
                    draw_text(margin_x + 12, y, wrapped, font="F1", size=7.8, rgb=(0.39, 0.45, 0.55))
                    y -= 10.5
            y -= 5

    # ---- Approval Policy Footer Box ----
    ensure_space(48)
    y -= 8
    draw_rect(margin_x, y - 34, content_w, 36, fill_rgb=(0.93, 0.99, 0.96), stroke_rgb=(0.65, 0.95, 0.82))
    draw_text(margin_x + 10, y - 13, "MANUAL CLIENT APPROVAL POLICY", font="F2", size=7.8, rgb=(0.02, 0.47, 0.34))
    draw_text(
        margin_x + 10,
        y - 25,
        f"Current status for Brief v{brief_version.version_number}: {brief_version.approval_status}. Sending, opening, or viewing this PDF never implies client approval.",
        font="F1",
        size=7.8,
        rgb=(0.12, 0.16, 0.23),
    )

    # Add page numbers to every page
    total_pages = len(pages_ops)
    for i, ops in enumerate(pages_ops, 1):
        ops.append("0.58 0.64 0.72 rg")
        ops.append(f"BT /F1 7.5 Tf {margin_x} 24 Td (Generated by BriefReady -- From unclear client requests to verified project briefs.) Tj ET")
        ops.append(f"BT /F1 7.5 Tf {page_w - margin_x - 52} 24 Td (Page {i} of {total_pages}) Tj ET")

    # Assemble PDF binary objects
    objects: List[bytes] = []

    def add_obj(data: bytes) -> int:
        objects.append(data)
        return len(objects)

    catalog_id = add_obj(b"")  # placeholder
    pages_id = add_obj(b"")    # placeholder
    font_reg_id = add_obj(b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>")
    font_bold_id = add_obj(b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica-Bold >>")

    page_ids = []
    for ops in pages_ops:
        stream = "\n".join(ops).encode("latin-1", "replace")
        content_id = add_obj(
            f"<< /Length {len(stream)} >>\nstream\n".encode("latin-1") + stream + b"\nendstream"
        )
        page_id = add_obj(
            f"<< /Type /Page /Parent {pages_id} 0 R /MediaBox [0 0 {page_w} {page_h}] "
            f"/Resources << /Font << /F1 {font_reg_id} 0 R /F2 {font_bold_id} 0 R >> >> "
            f"/Contents {content_id} 0 R >>".encode("latin-1")
        )
        page_ids.append(page_id)

    kids = " ".join(f"{pid} 0 R" for pid in page_ids)
    objects[pages_id - 1] = f"<< /Type /Pages /Kids [{kids}] /Count {len(page_ids)} >>".encode("latin-1")
    objects[catalog_id - 1] = f"<< /Type /Catalog /Pages {pages_id} 0 R >>".encode("latin-1")

    out = bytearray(b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n")
    offsets = [0]
    for idx, obj in enumerate(objects, 1):
        offsets.append(len(out))
        out.extend(f"{idx} 0 obj\n".encode("latin-1"))
        out.extend(obj)
        out.extend(b"\nendobj\n")

    xref_pos = len(out)
    out.extend(f"xref\n0 {len(objects) + 1}\n".encode("latin-1"))
    out.extend(b"0000000000 65535 f \n")
    for off in offsets[1:]:
        out.extend(f"{off:010d} 00000 n \n".encode("latin-1"))

    out.extend(
        f"trailer\n<< /Size {len(objects) + 1} /Root {catalog_id} 0 R >>\n"
        f"startxref\n{xref_pos}\n%%EOF\n".encode("latin-1")
    )
    return bytes(out)

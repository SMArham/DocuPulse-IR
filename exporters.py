"""
Custom Multi-Format File Exporters (.txt, .csv, .pdf, .docx).
100% custom builders using only Python standard built-ins (no python-docx, reportlab, or pandas).
"""

import io
import zipfile
from datetime import datetime


def _xml_escape(text):
    """Escape XML special characters manually."""
    out = []
    for ch in str(text):
        if ch == "&":
            out.append("&amp;")
        elif ch == "<":
            out.append("&lt;")
        elif ch == ">":
            out.append("&gt;")
        elif ch == '"':
            out.append("&quot;")
        elif ch == "'":
            out.append("&apos;")
        else:
            out.append(ch)
    return "".join(out)


def _csv_escape(value):
    """RFC-4180 CSV field escaping without csv module."""
    s = str(value).replace("\r", " ").replace("\n", " ")
    if any(c in s for c in (",", '"', "\n")):
        s = '"' + s.replace('"', '""') + '"'
    return s


def _pdf_escape(text):
    """Sanitize to printable ASCII and escape PDF string literals."""
    out = []
    for ch in str(text):
        code = ord(ch)
        if ch in ("\\", "(", ")"):
            out.append("\\" + ch)
        elif 32 <= code <= 126:
            out.append(ch)
        elif ch in ("\n", "\r", "\t"):
            out.append(" ")
        else:
            out.append("?")
    return "".join(out)


def _wrap_line(text, max_chars=85):
    """Wrap a long string into lines of at most max_chars, splitting oversized words cleanly."""
    words = str(text).split(" ")
    lines = []
    current = ""
    for w in words:
        while len(w) > max_chars:
            if current:
                lines.append(current)
                current = ""
            lines.append(w[:max_chars])
            w = w[max_chars:]
        if not current:
            current = w
        elif len(current) + 1 + len(w) <= max_chars:
            current += " " + w
        else:
            lines.append(current)
            current = w
    if current:
        lines.append(current)
    return lines if lines else [""]


def build_txt(title, query, results):
    """Build a plain-text (.txt) report."""
    lines = [
        "====================================================================",
        f"  {title}",
        f"  Query: {query or 'All / Summary'}",
        f"  Generated: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}",
        f"  Total Results: {len(results)}",
        "====================================================================",
        "",
    ]

    for idx, item in enumerate(results, start=1):
        lines.append(f"[{idx}] {item.get('doc_id', '')} | {item.get('filename', '')}")
        if "score" in item and item["score"] is not None:
            lines.append(f"    Relevance Score : {item['score']}")
        lines.append(f"    Top Keywords    : {item.get('keywords', '')}")
        lines.append(f"    Summary         : {item.get('summary', '')}")
        lines.append("-" * 68)

    return "\n".join(lines).encode("utf-8")


def build_csv(title, query, results):
    """Build a .csv report."""
    rows = [
        ",".join(["Rank", "Doc_ID", "Filename", "Score", "Keywords", "Summary"])
    ]
    for idx, item in enumerate(results, start=1):
        row = [
            _csv_escape(idx),
            _csv_escape(item.get("doc_id", "")),
            _csv_escape(item.get("filename", "")),
            _csv_escape(item.get("score", "")),
            _csv_escape(item.get("keywords", "")),
            _csv_escape(item.get("summary", "")),
        ]
        rows.append(",".join(row))
    return ("\r\n".join(rows) + "\r\n").encode("utf-8")


def build_pdf(title, query, results):
    """
    Raw PDF 1.4 builder from scratch (no reportlab/fpdf).
    Supports multi-page pagination with exact xref byte offsets.
    """
    all_lines = [
        title,
        f"Query: {query or 'All / Summary'}   |   Results: {len(results)}   |   {datetime.now().strftime('%Y-%m-%d %H:%M')}",
        "-" * 85,
        "",
    ]

    for idx, item in enumerate(results, start=1):
        score_str = f"  |  Score: {item['score']}" if item.get("score") is not None else ""
        all_lines.append(f"{idx}. {item.get('doc_id', '')} - {item.get('filename', '')}{score_str}")
        for kw_line in _wrap_line(f"   Keywords: {item.get('keywords', '')}", 85):
            all_lines.append(kw_line)
        for sum_line in _wrap_line(f"   Summary: {item.get('summary', '')}", 85):
            all_lines.append(sum_line)
        all_lines.append("")

    # Split into pages (46 lines per page)
    lines_per_page = 46
    pages = []
    for i in range(0, len(all_lines), lines_per_page):
        pages.append(all_lines[i:i + lines_per_page])
    if not pages:
        pages = [[title, "No results."]]

    # Build PDF objects
    # Obj 1: Catalog, Obj 2: Pages, Obj 3: Font (/Helvetica)
    # Then for each page: Page obj + Content stream obj
    objects = []
    page_obj_ids = []
    next_id = 4

    page_streams = []
    for page_lines in pages:
        page_id = next_id
        content_id = next_id + 1
        next_id += 2
        page_obj_ids.append(page_id)

        stream_cmds = ["BT", "/F1 10 Tf", "45 755 Td", "15 TL"]
        for line_idx, line in enumerate(page_lines):
            escaped = _pdf_escape(line)
            if line_idx == 0:
                stream_cmds.append(f"({escaped}) Tj")
            else:
                stream_cmds.append(f"T* ({escaped}) Tj")
        stream_cmds.append("ET")
        stream_bytes = ("\n".join(stream_cmds)).encode("latin-1", errors="replace")
        page_streams.append((page_id, content_id, stream_bytes))

    kids_str = " ".join(f"{pid} 0 R" for pid in page_obj_ids)
    objects.append((1, b"<< /Type /Catalog /Pages 2 0 R >>"))
    objects.append((2, f"<< /Type /Pages /Kids [{kids_str}] /Count {len(page_obj_ids)} >>".encode("ascii")))
    objects.append((3, b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>"))

    for page_id, content_id, stream_bytes in page_streams:
        page_dict = (
            f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] "
            f"/Resources << /Font << /F1 3 0 R >> >> /Contents {content_id} 0 R >>"
        ).encode("ascii")
        objects.append((page_id, page_dict))
        content_obj = (
            f"<< /Length {len(stream_bytes)} >>\nstream\n".encode("ascii")
            + stream_bytes
            + b"\nendstream"
        )
        objects.append((content_id, content_obj))

    # Assemble PDF with exact xref byte offsets
    buf = bytearray()
    buf.extend(b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n")
    offsets = {}

    for obj_id, body in objects:
        offsets[obj_id] = len(buf)
        buf.extend(f"{obj_id} 0 obj\n".encode("ascii"))
        buf.extend(body)
        buf.extend(b"\nendobj\n")

    xref_pos = len(buf)
    total_objs = len(objects) + 1
    buf.extend(f"xref\n0 {total_objs}\n".encode("ascii"))
    buf.extend(b"0000000000 65535 f \n")
    for obj_id in range(1, total_objs):
        buf.extend(f"{offsets[obj_id]:010d} 00000 n \n".encode("ascii"))

    buf.extend(
        f"trailer\n<< /Size {total_objs} /Root 1 0 R >>\nstartxref\n{xref_pos}\n%%EOF\n".encode("ascii")
    )
    return bytes(buf)


def build_docx(title, query, results):
    """
    Raw Word (.docx) OOXML ZIP archive builder (no python-docx).
    """
    content_types_xml = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
        '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
        '<Default Extension="xml" ContentType="application/xml"/>'
        '<Override PartName="/word/document.xml" '
        'ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/>'
        "</Types>"
    )

    rels_xml = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        '<Relationship Id="rId1" '
        'Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" '
        'Target="word/document.xml"/>'
        "</Relationships>"
    )

    def para(text, bold=False, size_half_pt=22):
        rpr = f'<w:rPr><w:sz w:val="{size_half_pt}"/>' + ("<w:b/>" if bold else "") + "</w:rPr>"
        return (
            f"<w:p><w:r>{rpr}"
            f'<w:t xml:space="preserve">{_xml_escape(text)}</w:t>'
            "</w:r></w:p>"
        )

    paragraphs = [
        para(title, bold=True, size_half_pt=32),
        para(
            f"Query: {query or 'All / Summary'}   |   Total Results: {len(results)}   |   Generated: {datetime.now().strftime('%Y-%m-%d %H:%M')}",
            bold=False,
            size_half_pt=20,
        ),
        para(""),
    ]

    for idx, item in enumerate(results, start=1):
        score_str = f" (Score: {item['score']})" if item.get("score") is not None else ""
        paragraphs.append(para(f"{idx}. {item.get('doc_id', '')} - {item.get('filename', '')}{score_str}", bold=True, size_half_pt=24))
        paragraphs.append(para(f"Keywords: {item.get('keywords', '')}", bold=False, size_half_pt=20))
        paragraphs.append(para(f"Summary: {item.get('summary', '')}", bold=False, size_half_pt=20))
        paragraphs.append(para(""))

    document_xml = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
        f"<w:body>{''.join(paragraphs)}<w:sectPr/></w:body>"
        "</w:document>"
    )

    mem = io.BytesIO()
    with zipfile.ZipFile(mem, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("[Content_Types].xml", content_types_xml)
        zf.writestr("_rels/.rels", rels_xml)
        zf.writestr("word/document.xml", document_xml)
    return mem.getvalue()

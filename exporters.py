"""
Custom Multi-Format Presentable File Exporters (.txt, .csv, .pdf, .docx).
100% custom builders using only Python standard built-ins (no python-docx, reportlab, or pandas).
Includes full corpus/account metadata across every format.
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
    s = "" if value is None else str(value).replace("\r", " ").replace("\n", " ")
    if any(c in s for c in (",", '"', "\n")):
        s = '"' + s.replace('"', '""') + '"'
    return s


_ASCII_MAP = {
    "\u2014": "-",
    "\u2013": "-",
    "\u2018": "'",
    "\u2019": "'",
    "\u201c": '"',
    "\u201d": '"',
    "\u2022": "*",
    "\u2026": "...",
    "\u02c8": "'",
    "\u02cc": ",",
    "\u00a0": " ",
}


def _pdf_escape(text):
    """Map common Unicode punctuation cleanly to ASCII and escape PDF string literals."""
    out = []
    for ch in str(text):
        if ch in _ASCII_MAP:
            ch = _ASCII_MAP[ch]
        for sub in ch:
            code = ord(sub)
            if sub in ("\\", "(", ")"):
                out.append("\\" + sub)
            elif 32 <= code <= 126:
                out.append(sub)
            elif sub in ("\n", "\r", "\t"):
                out.append(" ")
            else:
                out.append("?")
    return "".join(out)


def _wrap_line(text, max_chars=82):
    """Wrap a long string into lines of at most max_chars, splitting oversized words cleanly."""
    clean = str(text or "").replace("\r", " ").replace("\n", " ")
    words = clean.split(" ")
    lines = []
    current = ""
    for w in words:
        if w == "":
            continue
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


def _normalize_metadata(metadata, results, query):
    meta = metadata or {}
    return {
        "account": meta.get("account") or "Unknown",
        "generated_at": meta.get("generated_at") or datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "query": query or meta.get("query") or "All Stored Documents",
        "total_results": len(results),
        "total_documents": meta.get("total_documents", len(results)),
        "unique_keywords": meta.get("unique_keywords", 0),
        "total_postings": meta.get("total_postings", 0),
        "avg_keywords_per_doc": meta.get("avg_keywords_per_doc", 0),
        "binary_format": meta.get("binary_format") or "IRDB01",
    }


def build_txt(title, query, results, metadata=None):
    """Build a structured, presentable plain-text (.txt) report with metadata."""
    m = _normalize_metadata(metadata, results, query)
    sep = "=" * 76
    thin = "-" * 76

    lines = [
        sep,
        f"  {title}",
        sep,
        "  REPORT METADATA",
        thin,
        f"  Account              : {m['account']}",
        f"  Generated At         : {m['generated_at']}",
        f"  Query / Scope        : {m['query']}",
        f"  Results Included     : {m['total_results']}",
        f"  Total Stored Docs    : {m['total_documents']}",
        f"  Unique Keywords      : {m['unique_keywords']}",
        f"  Total Index Postings : {m['total_postings']}",
        f"  Avg Keywords / Doc   : {m['avg_keywords_per_doc']}",
        f"  Binary Index Format  : {m['binary_format']}",
        sep,
        "",
    ]

    if not results:
        lines.append("  No documents available yet. Generate 120 Docs or summarize a document first.")
    else:
        for idx, item in enumerate(results, start=1):
            lines.append(f"[{idx}] {item.get('doc_id', '')} | {item.get('filename', '')}")
            if item.get("filepath"):
                lines.append(f"    Source          : {item['filepath']}")
            if item.get("score") is not None:
                lines.append(f"    Relevance Score : {item['score']}")
            lines.append(f"    Top 5 Keywords  : {item.get('keywords', '')}")
            for i, sline in enumerate(_wrap_line(item.get("summary", ""), 64)):
                prefix = "    Summary         : " if i == 0 else "                      "
                lines.append(prefix + sline)
            lines.append(thin)

    return ("\n".join(lines) + "\n").encode("utf-8")


def build_csv(title, query, results, metadata=None):
    """Build a metadata-rich RFC-4180 .csv report."""
    m = _normalize_metadata(metadata, results, query)
    rows = [
        ",".join([
            "Rank",
            "Doc_ID",
            "Filename",
            "Source",
            "Relevance_Score",
            "Top_Keywords",
            "Summary",
            "Account",
            "Query",
            "Total_Docs",
            "Unique_Keywords",
            "Generated_At",
        ])
    ]
    for idx, item in enumerate(results, start=1):
        row = [
            _csv_escape(idx),
            _csv_escape(item.get("doc_id", "")),
            _csv_escape(item.get("filename", "")),
            _csv_escape(item.get("filepath", "")),
            _csv_escape(item.get("score", "")),
            _csv_escape(item.get("keywords", "")),
            _csv_escape(item.get("summary", "")),
            _csv_escape(m["account"]),
            _csv_escape(m["query"]),
            _csv_escape(m["total_documents"]),
            _csv_escape(m["unique_keywords"]),
            _csv_escape(m["generated_at"]),
        ]
        rows.append(",".join(row))
    return ("\r\n".join(rows) + "\r\n").encode("utf-8")


def build_pdf(title, query, results, metadata=None):
    """
    Presentable raw PDF 1.4 builder from scratch (no reportlab/fpdf).
    Features:
      - Royal blue header banner with white bold title
      - Shaded metadata summary card
      - Clean bold/regular typography (Helvetica & Helvetica-Bold)
      - Multi-page pagination with running footers ('Page X of Y')
      - Exact xref byte offsets
    """
    m = _normalize_metadata(metadata, results, query)

    page_w, page_h = 612, 792
    margin_x = 40
    content_w = page_w - margin_x * 2  # 532 pt
    bottom_limit = 56

    pages_cmds = []
    cur_cmds = []
    y = 0

    def start_first_page():
        nonlocal cur_cmds, y
        cur_cmds = []
        # Header banner
        cur_cmds.append("0.145 0.388 0.922 rg")  # #2563eb
        cur_cmds.append(f"0 {page_h - 78} {page_w} 78 re f")
        # Title text (white bold)
        cur_cmds.append("1 1 1 rg")
        cur_cmds.append(f"BT /F2 17 Tf {margin_x} {page_h - 38} Td ({_pdf_escape(title)}) Tj ET")
        cur_cmds.append(
            f"BT /F1 9.5 Tf {margin_x} {page_h - 58} Td "
            f"({_pdf_escape('Generated: ' + m['generated_at'] + '   |   Account: ' + m['account'])}) Tj ET"
        )
        # Metadata card
        box_top = page_h - 94
        box_h = 68
        cur_cmds.append("0.929 0.949 0.973 rg")  # #edf2f8
        cur_cmds.append("0.737 0.788 0.863 RG 0.8 w")  # #bcc9dc
        cur_cmds.append(f"{margin_x} {box_top - box_h} {content_w} {box_h} re B")
        # Left accent bar on metadata box
        cur_cmds.append("0.051 0.580 0.533 rg")  # #0d9488
        cur_cmds.append(f"{margin_x} {box_top - box_h} 4 {box_h} re f")
        # Metadata text
        cur_cmds.append("0.118 0.161 0.231 rg")  # #1e293b
        cur_cmds.append(f"BT /F2 9.5 Tf {margin_x + 14} {box_top - 18} Td (REPORT METADATA) Tj ET")
        cur_cmds.append(
            f"BT /F1 9 Tf {margin_x + 14} {box_top - 34} Td "
            f"({_pdf_escape('Query / Scope: ' + str(m['query'])[:62])}) Tj ET"
        )
        stats_line = (
            f"Results: {m['total_results']}  |  Stored Docs: {m['total_documents']}  |  "
            f"Unique Keywords: {m['unique_keywords']}  |  Postings: {m['total_postings']}  |  "
            f"Binary: {m['binary_format']}"
        )
        cur_cmds.append(
            f"BT /F1 9 Tf {margin_x + 14} {box_top - 48} Td "
            f"({_pdf_escape(stats_line)}) Tj ET"
        )
        y = box_top - box_h - 24

    def start_next_page():
        nonlocal cur_cmds, y
        pages_cmds.append(cur_cmds)
        cur_cmds = []
        # Slim running header
        cur_cmds.append("0.118 0.161 0.231 rg")
        cur_cmds.append(f"BT /F2 9 Tf {margin_x} {page_h - 32} Td ({_pdf_escape(title)}) Tj ET")
        cur_cmds.append("0.835 0.871 0.918 RG 0.6 w")
        cur_cmds.append(f"{margin_x} {page_h - 40} m {page_w - margin_x} {page_h - 40} l S")
        y = page_h - 62

    start_first_page()

    if not results:
        cur_cmds.append("0.322 0.376 0.455 rg")
        cur_cmds.append(
            f"BT /F1 10.5 Tf {margin_x} {y} Td "
            f"(No documents stored yet. Generate 120 Docs or summarize a document first.) Tj ET"
        )
    else:
        for idx, item in enumerate(results, start=1):
            kw_lines = _wrap_line(f"Keywords: {item.get('keywords', '')}", 86)
            sum_lines = _wrap_line(f"Summary: {item.get('summary', '')}", 86)
            meta_line = f"Source: {item.get('filepath', 'database')}"
            if item.get("score") is not None:
                meta_line += f"   |   Relevance Score: {item['score']}"

            needed_h = 18 + 14 + (len(kw_lines) * 12) + (len(sum_lines) * 12) + 18
            if y - needed_h < bottom_limit:
                start_next_page()

            # Document header row
            doc_heading = f"{idx}. {item.get('doc_id', '')}  -  {item.get('filename', '')}"
            cur_cmds.append("0.114 0.306 0.847 rg")  # #1d4ed8
            cur_cmds.append(f"BT /F2 10.5 Tf {margin_x} {y} Td ({_pdf_escape(doc_heading)}) Tj ET")
            y -= 13

            cur_cmds.append("0.322 0.376 0.455 rg")  # #526074
            cur_cmds.append(f"BT /F1 8.5 Tf {margin_x} {y} Td ({_pdf_escape(meta_line[:95])}) Tj ET")
            y -= 13

            cur_cmds.append("0.059 0.463 0.431 rg")  # #0f766e
            for line in kw_lines:
                cur_cmds.append(f"BT /F2 9 Tf {margin_x} {y} Td ({_pdf_escape(line)}) Tj ET")
                y -= 12

            cur_cmds.append("0.118 0.161 0.231 rg")  # #1e293b
            for line in sum_lines:
                cur_cmds.append(f"BT /F1 9.5 Tf {margin_x} {y} Td ({_pdf_escape(line)}) Tj ET")
                y -= 12.5

            # Divider line
            y -= 3
            cur_cmds.append("0.835 0.871 0.918 RG 0.5 w")
            cur_cmds.append(f"{margin_x} {y} m {page_w - margin_x} {y} l S")
            y -= 15

    pages_cmds.append(cur_cmds)

    # Add page footers ('Page X of Y')
    total_pages = len(pages_cmds)
    for p_idx, cmds in enumerate(pages_cmds, start=1):
        cmds.append("0.835 0.871 0.918 RG 0.5 w")
        cmds.append(f"{margin_x} 38 m {page_w - margin_x} 38 l S")
        cmds.append("0.322 0.376 0.455 rg")
        footer_left = f"DocuPulse IR  |  {m['account']}"
        footer_right = f"Page {p_idx} of {total_pages}"
        cmds.append(f"BT /F1 8 Tf {margin_x} 24 Td ({_pdf_escape(footer_left)}) Tj ET")
        cmds.append(f"BT /F1 8 Tf {page_w - margin_x - 52} 24 Td ({_pdf_escape(footer_right)}) Tj ET")

    # Assemble PDF objects
    # 1: Catalog, 2: Pages, 3: Helvetica, 4: Helvetica-Bold
    objects = []
    page_obj_ids = []
    next_id = 5
    page_streams = []

    for cmds in pages_cmds:
        page_id = next_id
        content_id = next_id + 1
        next_id += 2
        page_obj_ids.append(page_id)
        stream_bytes = ("\n".join(cmds)).encode("latin-1", errors="replace")
        page_streams.append((page_id, content_id, stream_bytes))

    kids_str = " ".join(f"{pid} 0 R" for pid in page_obj_ids)
    objects.append((1, b"<< /Type /Catalog /Pages 2 0 R >>"))
    objects.append((2, f"<< /Type /Pages /Kids [{kids_str}] /Count {len(page_obj_ids)} >>".encode("ascii")))
    objects.append((3, b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>"))
    objects.append((4, b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica-Bold >>"))

    for page_id, content_id, stream_bytes in page_streams:
        page_dict = (
            f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 {page_w} {page_h}] "
            f"/Resources << /Font << /F1 3 0 R /F2 4 0 R >> >> /Contents {content_id} 0 R >>"
        ).encode("ascii")
        objects.append((page_id, page_dict))
        content_obj = (
            f"<< /Length {len(stream_bytes)} >>\nstream\n".encode("ascii")
            + stream_bytes
            + b"\nendstream"
        )
        objects.append((content_id, content_obj))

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


def build_docx(title, query, results, metadata=None):
    """
    Presentable raw Word (.docx) OOXML ZIP archive builder (no python-docx).
    Includes styled title, shaded metadata table, and structured document entries.
    """
    m = _normalize_metadata(metadata, results, query)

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

    def para(text, bold=False, size_half_pt=21, color="1E293B", space_after=80):
        b_tag = "<w:b/>" if bold else ""
        return (
            f'<w:p><w:pPr><w:spacing w:after="{space_after}"/></w:pPr>'
            f'<w:r><w:rPr><w:rFonts w:ascii="Calibri" w:hAnsi="Calibri"/>'
            f'{b_tag}<w:color w:val="{color}"/><w:sz w:val="{size_half_pt}"/></w:rPr>'
            f'<w:t xml:space="preserve">{_xml_escape(text)}</w:t></w:r></w:p>'
        )

    def meta_row(label, value):
        return (
            "<w:tr>"
            '<w:tc><w:tcPr><w:shd w:val="clear" w:color="auto" w:fill="EDF2F8"/>'
            '<w:tcW w:w="2800" w:type="dxa"/></w:tcPr>'
            + para(label, bold=True, size_half_pt=19, color="1E293B", space_after=40)
            + "</w:tc>"
            '<w:tc><w:tcPr><w:tcW w:w="6200" w:type="dxa"/></w:tcPr>'
            + para(str(value), bold=False, size_half_pt=19, color="334155", space_after=40)
            + "</w:tc></w:tr>"
        )

    meta_table = (
        '<w:tbl><w:tblPr><w:tblW w:w="9000" w:type="dxa"/>'
        '<w:tblBorders>'
        '<w:top w:val="single" w:sz="6" w:space="0" w:color="CBD5E1"/>'
        '<w:left w:val="single" w:sz="6" w:space="0" w:color="CBD5E1"/>'
        '<w:bottom w:val="single" w:sz="6" w:space="0" w:color="CBD5E1"/>'
        '<w:right w:val="single" w:sz="6" w:space="0" w:color="CBD5E1"/>'
        '<w:insideH w:val="single" w:sz="4" w:space="0" w:color="E2E8F0"/>'
        '<w:insideV w:val="single" w:sz="4" w:space="0" w:color="E2E8F0"/>'
        '</w:tblBorders></w:tblPr>'
        + meta_row("Account", m["account"])
        + meta_row("Generated At", m["generated_at"])
        + meta_row("Query / Scope", m["query"])
        + meta_row("Results Included", m["total_results"])
        + meta_row("Total Stored Docs", m["total_documents"])
        + meta_row("Unique Keywords", m["unique_keywords"])
        + meta_row("Total Index Postings", m["total_postings"])
        + meta_row("Avg Keywords / Doc", m["avg_keywords_per_doc"])
        + meta_row("Binary Index Format", m["binary_format"])
        + "</w:tbl>"
    )

    body_parts = [
        para(title, bold=True, size_half_pt=34, color="1D4ED8", space_after=40),
        para("DocuPulse IR - Advanced Database Systems (Project 10)", bold=False, size_half_pt=20, color="526074", space_after=140),
        para("Report Metadata", bold=True, size_half_pt=24, color="1E293B", space_after=60),
        meta_table,
        para("", space_after=140),
        para("Document Summaries & Keywords", bold=True, size_half_pt=24, color="1E293B", space_after=80),
    ]

    if not results:
        body_parts.append(para("No documents stored yet. Generate 120 Docs or summarize a document first.", color="64748B"))
    else:
        for idx, item in enumerate(results, start=1):
            score_str = f"  |  Relevance Score: {item['score']}" if item.get("score") is not None else ""
            body_parts.append(
                para(f"{idx}. {item.get('doc_id', '')} - {item.get('filename', '')}{score_str}", bold=True, size_half_pt=22, color="1D4ED8", space_after=30)
            )
            if item.get("filepath"):
                body_parts.append(para(f"Source: {item['filepath']}", size_half_pt=18, color="64748B", space_after=30))
            body_parts.append(para(f"Top 5 Keywords: {item.get('keywords', '')}", bold=True, size_half_pt=19, color="0F766E", space_after=30))
            body_parts.append(para(f"Summary: {item.get('summary', '')}", size_half_pt=20, color="1E293B", space_after=140))

    document_xml = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
        f"<w:body>{''.join(body_parts)}<w:sectPr/></w:body>"
        "</w:document>"
    )

    mem = io.BytesIO()
    with zipfile.ZipFile(mem, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("[Content_Types].xml", content_types_xml)
        zf.writestr("_rels/.rels", rels_xml)
        zf.writestr("word/document.xml", document_xml)
    return mem.getvalue()

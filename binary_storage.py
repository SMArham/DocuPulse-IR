"""
Custom Binary File Persistence (ir_database.bin).
Uses a 6-byte magic header ('IRDB01') and 4-byte length-prefixed UTF-8 encoding.
Does NOT use pickle or any external serialization library.
"""

import os
import struct

MAGIC_HEADER = b"IRDB01"


def _write_lp_string(file_obj, value):
    """Write a 4-byte big-endian length prefix followed by UTF-8 bytes."""
    encoded = value.encode("utf-8")
    file_obj.write(struct.pack(">I", len(encoded)))
    file_obj.write(encoded)


def _read_lp_string(file_obj):
    """Read a 4-byte big-endian length-prefixed UTF-8 string."""
    raw_len = file_obj.read(4)
    if len(raw_len) < 4:
        raise ValueError("Unexpected EOF while reading string length from binary DB.")
    (length,) = struct.unpack(">I", raw_len)
    raw_bytes = file_obj.read(length)
    if len(raw_bytes) < length:
        raise ValueError("Unexpected EOF while reading string payload from binary DB.")
    return raw_bytes.decode("utf-8")


def write_binary_db(filepath, records):
    """
    Serialize document records (doc_id, filename, keywords, summary)
    into a custom binary file with IRDB01 header.
    """
    parent = os.path.dirname(filepath)
    if parent and not os.path.exists(parent):
        os.makedirs(parent, exist_ok=True)

    with open(filepath, "wb") as f:
        f.write(MAGIC_HEADER)
        f.write(struct.pack(">I", len(records)))
        for rec in records:
            _write_lp_string(f, str(rec.get("doc_id", "")))
            _write_lp_string(f, str(rec.get("filename", "")))
            _write_lp_string(f, str(rec.get("keywords", "")))
            _write_lp_string(f, str(rec.get("summary", "")))

    return os.path.getsize(filepath)


def read_binary_db(filepath):
    """
    Deserialize and verify records from ir_database.bin.
    Returns a dict with header, record_count, file_size, and records list.
    """
    if not os.path.exists(filepath):
        return {
            "exists": False,
            "header": None,
            "record_count": 0,
            "file_size": 0,
            "records": [],
        }

    file_size = os.path.getsize(filepath)
    with open(filepath, "rb") as f:
        header = f.read(6)
        if header != MAGIC_HEADER:
            raise ValueError(f"Invalid binary header: {header!r}, expected {MAGIC_HEADER!r}")

        raw_count = f.read(4)
        if len(raw_count) < 4:
            raise ValueError("Missing record count in binary DB.")
        (count,) = struct.unpack(">I", raw_count)

        records = []
        for _ in range(count):
            doc_id = _read_lp_string(f)
            filename = _read_lp_string(f)
            keywords = _read_lp_string(f)
            summary = _read_lp_string(f)
            records.append({
                "doc_id": doc_id,
                "filename": filename,
                "keywords": keywords,
                "summary": summary,
            })

    return {
        "exists": True,
        "header": header.decode("ascii"),
        "record_count": count,
        "file_size": file_size,
        "records": records,
    }

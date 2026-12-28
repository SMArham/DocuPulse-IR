"""
Pure Local Custom Binary File Database Engine — DocuPulse IR.
ZERO PostgreSQL, ZERO SQL, ZERO pickle, ZERO external database libraries.

Stores primary data in 3 custom binary files inside data/binary/:
  1. users.bin          (Magic: 'IRUS01') — salted PBKDF2-SHA256 accounts
  2. documents.bin      (Magic: 'IRDB01') — document metadata, keywords & 512B spanned blocks
  3. inverted_index.bin (Magic: 'IRIX01') — sorted postings searched via Binary Search O(log K)

Automatically mirrors readable inspection artifacts after every write (no commands needed):
  - data/docupulse.db                 — browsable SQLite snapshot (built-in sqlite3)
  - data/reports/binary_report.txt    — human-readable report (blocks, pointers, bytes, records)
  - data/reports/hex_preview.txt      — formatted 16-byte Hex + ASCII dump of all .bin files

All writes are atomic (temp file + os.replace) and guarded by a threading.Lock.
"""

import hashlib
import hmac
import os
import sqlite3
import struct
import threading
from datetime import datetime

from ir_engine import merge_sort

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
IS_VERCEL = bool(os.environ.get("VERCEL"))
DATA_DIR = os.path.join("/tmp", "docupulse_binary") if IS_VERCEL else os.path.join(BASE_DIR, "data")
BINARY_DIR = os.path.join(DATA_DIR, "binary")
REPORTS_DIR = os.path.join(DATA_DIR, "reports")

USERS_BIN = os.path.join(BINARY_DIR, "users.bin")
DOCS_BIN = os.path.join(BINARY_DIR, "documents.bin")
INDEX_BIN = os.path.join(BINARY_DIR, "inverted_index.bin")

SNAPSHOT_DB = os.path.join(DATA_DIR, "docupulse.db")
READABLE_REPORT = os.path.join(REPORTS_DIR, "binary_report.txt")
HEX_PREVIEW_REPORT = os.path.join(REPORTS_DIR, "hex_preview.txt")

MAGIC_USERS = b"IRUS01"
MAGIC_DOCS = b"IRDB01"
MAGIC_INDEX = b"IRIX01"
BLOCK_SIZE = 512  # Classic 512-byte logical disk block size

_lock = threading.Lock()


def _block_info(byte_offset):
    """Compute logical disk block id, hex address, and in-block offset."""
    block_id = byte_offset // BLOCK_SIZE
    block_start = block_id * BLOCK_SIZE
    return {
        "block_id": block_id,
        "block_addr": f"0x{block_start:06X}",
        "offset_in_block": byte_offset % BLOCK_SIZE,
    }


def _build_block_map(all_docs_with_offsets, file_size):
    """
    Build a 512-byte logical block map showing how many records & bytes
    sit in each block (exact used bytes, free bytes, utilization %, and doc_ids).
    """
    if file_size <= 0:
        return []

    total_blocks = (file_size + BLOCK_SIZE - 1) // BLOCK_SIZE
    blocks = []
    for bid in range(total_blocks):
        b_start = bid * BLOCK_SIZE
        b_end = b_start + BLOCK_SIZE - 1
        actual_used = max(0, min(file_size, b_start + BLOCK_SIZE) - b_start)
        blocks.append({
            "block_id": bid,
            "block_addr": f"0x{b_start:06X}",
            "byte_range": f"{b_start} - {b_end}",
            "block_size": BLOCK_SIZE,
            "used_bytes": actual_used,
            "free_bytes": BLOCK_SIZE - actual_used,
            "utilization_pct": round((actual_used / BLOCK_SIZE) * 100, 1),
            "record_count": 0,
            "doc_ids": [],
        })

    for d in all_docs_with_offsets:
        bid = d["byte_offset"] // BLOCK_SIZE
        if 0 <= bid < total_blocks:
            blocks[bid]["record_count"] += 1
            blocks[bid]["doc_ids"].append(d["doc_id"])

    return blocks


def _ensure_data_dir():
    os.makedirs(DATA_DIR, exist_ok=True)
    os.makedirs(BINARY_DIR, exist_ok=True)
    os.makedirs(REPORTS_DIR, exist_ok=True)


def _migrate_legacy_bin_files():
    """Move legacy data/*.bin files into data/binary/*.bin once with zero data loss."""
    _ensure_data_dir()
    for name in ("users.bin", "documents.bin", "inverted_index.bin"):
        old_path = os.path.join(DATA_DIR, name)
        new_path = os.path.join(BINARY_DIR, name)
        if os.path.exists(old_path) and not os.path.exists(new_path):
            os.replace(old_path, new_path)


def _atomic_write(filepath, data_bytes):
    """Write bytes atomically via temp file + os.replace to prevent corruption."""
    _ensure_data_dir()
    tmp_path = f"{filepath}.tmp"
    with open(tmp_path, "wb") as f:
        f.write(data_bytes)
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp_path, filepath)
    return len(data_bytes)


def _pack_lp_string(value):
    """4-byte big-endian length prefix + UTF-8 payload."""
    encoded = str(value).encode("utf-8")
    return struct.pack(">I", len(encoded)) + encoded


def _unpack_lp_string(buf, offset):
    """Read a 4-byte big-endian length-prefixed UTF-8 string from bytes buffer."""
    if offset + 4 > len(buf):
        raise ValueError("Unexpected EOF while reading string length from binary file.")
    (length,) = struct.unpack_from(">I", buf, offset)
    offset += 4
    end = offset + length
    if end > len(buf):
        raise ValueError("Unexpected EOF while reading string payload from binary file.")
    return buf[offset:end].decode("utf-8"), end


def _read_header(filepath, expected_magic):
    """Read and validate 6-byte magic header + 4-byte unsigned record count."""
    if not os.path.exists(filepath):
        return None, 0
    with open(filepath, "rb") as f:
        buf = f.read()
    if len(buf) < 10:
        raise ValueError(f"Binary file {os.path.basename(filepath)} is corrupted (too short).")
    header = buf[:6]
    if header != expected_magic:
        raise ValueError(
            f"Invalid magic header in {os.path.basename(filepath)}: "
            f"{header!r}, expected {expected_magic!r}"
        )
    (count,) = struct.unpack_from(">I", buf, 6)
    return buf, count


def _hex_header(magic_bytes):
    return " ".join(f"{b:02X}" for b in magic_bytes)


# ============ PASSWORD HASHING (PBKDF2-HMAC-SHA256) ============
def hash_password(password):
    salt = os.urandom(16).hex()
    dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt.encode("ascii"), 100000).hex()
    return f"{salt}:{dk}"


def verify_password(password, stored_hash):
    if not stored_hash or ":" not in stored_hash:
        return False
    salt, expected_dk = stored_hash.split(":", 1)
    dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt.encode("ascii"), 100000).hex()
    return hmac.compare_digest(dk, expected_dk)


# ============ USERS.BIN (IRUS01) ============
def _read_users_unlocked():
    buf, count = _read_header(USERS_BIN, MAGIC_USERS)
    if buf is None:
        return []
    offset = 10
    users = []
    for _ in range(count):
        if offset + 4 > len(buf):
            raise ValueError("Unexpected EOF reading user_id.")
        (user_id,) = struct.unpack_from(">I", buf, offset)
        offset += 4
        username, offset = _unpack_lp_string(buf, offset)
        pw_hash, offset = _unpack_lp_string(buf, offset)
        created_at, offset = _unpack_lp_string(buf, offset)
        users.append({
            "user_id": user_id,
            "username": username,
            "password_hash": pw_hash,
            "created_at": created_at,
        })
    return users


def _write_users_unlocked(users):
    out = bytearray()
    out.extend(MAGIC_USERS)
    out.extend(struct.pack(">I", len(users)))
    for u in users:
        out.extend(struct.pack(">I", int(u["user_id"])))
        out.extend(_pack_lp_string(u["username"]))
        out.extend(_pack_lp_string(u["password_hash"]))
        out.extend(_pack_lp_string(u["created_at"]))
    return _atomic_write(USERS_BIN, bytes(out))


def create_user(username, password):
    clean_user = username.strip().lower()
    if len(clean_user) < 3:
        raise ValueError("Username or email must be at least 3 characters.")
    if len(clean_user) > 120:
        raise ValueError("Username or email must be 120 characters or fewer.")
    if len(password) < 4:
        raise ValueError("Password must be at least 4 characters.")

    with _lock:
        users = _read_users_unlocked()
        for u in users:
            if u["username"] == clean_user:
                raise ValueError("Account already exists. Please log in or choose another email/username.")
        next_id = max((u["user_id"] for u in users), default=0) + 1
        record = {
            "user_id": next_id,
            "username": clean_user,
            "password_hash": hash_password(password),
            "created_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        }
        users.append(record)
        _write_users_unlocked(users)
        _sync_readable_artifacts_unlocked()
        return {"user_id": next_id, "username": clean_user}


def authenticate_user(username, password):
    clean_user = username.strip().lower()
    with _lock:
        users = _read_users_unlocked()
        for u in users:
            if u["username"] == clean_user:
                if verify_password(password, u["password_hash"]):
                    return {"user_id": u["user_id"], "username": u["username"]}
                return None
    return None


# ============ DOCUMENTS.BIN (IRDB01) ============
def _read_docs_unlocked(with_offsets=False):
    buf, count = _read_header(DOCS_BIN, MAGIC_DOCS)
    if buf is None:
        return []
    offset = 10
    docs = []
    for _ in range(count):
        rec_start = offset
        if offset + 4 > len(buf):
            raise ValueError("Unexpected EOF reading document user_id.")
        (user_id,) = struct.unpack_from(">I", buf, offset)
        offset += 4
        doc_id, offset = _unpack_lp_string(buf, offset)
        filename, offset = _unpack_lp_string(buf, offset)
        filepath, offset = _unpack_lp_string(buf, offset)
        keywords, offset = _unpack_lp_string(buf, offset)
        summary, offset = _unpack_lp_string(buf, offset)
        rec = {
            "user_id": user_id,
            "doc_id": doc_id,
            "filename": filename,
            "filepath": filepath,
            "keywords": keywords,
            "summary": summary,
        }
        if with_offsets:
            rec["byte_offset"] = rec_start
            rec["record_bytes"] = offset - rec_start
            binfo = _block_info(rec_start)
            rec["block_id"] = binfo["block_id"]
            rec["block_addr"] = binfo["block_addr"]
            rec["offset_in_block"] = binfo["offset_in_block"]
        docs.append(rec)
    return docs


def _write_docs_unlocked(docs):
    out = bytearray()
    out.extend(MAGIC_DOCS)
    out.extend(struct.pack(">I", len(docs)))
    for d in docs:
        out.extend(struct.pack(">I", int(d["user_id"])))
        out.extend(_pack_lp_string(d["doc_id"]))
        out.extend(_pack_lp_string(d["filename"]))
        out.extend(_pack_lp_string(d["filepath"]))
        out.extend(_pack_lp_string(d["keywords"]))
        out.extend(_pack_lp_string(d["summary"]))
    return _atomic_write(DOCS_BIN, bytes(out))


# ============ INVERTED_INDEX.BIN (IRIX01 — SORTED FOR BINARY SEARCH) ============
def _read_index_unlocked():
    """
    Each sorted entry:
      { "user_id": int, "keyword": str, "postings": [{"doc_id": str, "tfidf_score": float}, ...] }
    """
    buf, count = _read_header(INDEX_BIN, MAGIC_INDEX)
    if buf is None:
        return []
    offset = 10
    entries = []
    for _ in range(count):
        if offset + 4 > len(buf):
            raise ValueError("Unexpected EOF reading index user_id.")
        (user_id,) = struct.unpack_from(">I", buf, offset)
        offset += 4
        keyword, offset = _unpack_lp_string(buf, offset)
        if offset + 4 > len(buf):
            raise ValueError("Unexpected EOF reading postings count.")
        (post_count,) = struct.unpack_from(">I", buf, offset)
        offset += 4
        postings = []
        for _ in range(post_count):
            doc_id, offset = _unpack_lp_string(buf, offset)
            if offset + 8 > len(buf):
                raise ValueError("Unexpected EOF reading tfidf_score.")
            (score,) = struct.unpack_from(">d", buf, offset)
            offset += 8
            postings.append({
                "doc_id": doc_id,
                "tfidf_score": round(float(score), 6),
            })
        entries.append({
            "user_id": user_id,
            "keyword": keyword,
            "postings": postings,
        })
    return entries


def _write_index_unlocked(entries):
    """Sort entries by (user_id, keyword) via custom Merge Sort and write atomically."""
    sortable = [((e["user_id"], e["keyword"]), (e["user_id"], e["keyword"]), e) for e in entries]
    sorted_entries = [row[2] for row in merge_sort(sortable, key_index=1, descending=False)]

    out = bytearray()
    out.extend(MAGIC_INDEX)
    out.extend(struct.pack(">I", len(sorted_entries)))
    for e in sorted_entries:
        out.extend(struct.pack(">I", int(e["user_id"])))
        out.extend(_pack_lp_string(e["keyword"]))
        # Sort postings descending by tfidf_score
        p_sortable = [(p["doc_id"], float(p["tfidf_score"]), p) for p in e["postings"]]
        sorted_posts = [row[2] for row in merge_sort(p_sortable, key_index=1, descending=True)]
        out.extend(struct.pack(">I", len(sorted_posts)))
        for p in sorted_posts:
            out.extend(_pack_lp_string(p["doc_id"]))
            out.extend(struct.pack(">d", float(p["tfidf_score"])))
    return _atomic_write(INDEX_BIN, bytes(out))


def _binary_search_entry(sorted_entries, user_id, keyword):
    """Custom iterative Binary Search O(log K) on sorted inverted_index.bin entries."""
    target = (int(user_id), keyword)
    low = 0
    high = len(sorted_entries) - 1
    while low <= high:
        mid = (low + high) // 2
        mid_key = (sorted_entries[mid]["user_id"], sorted_entries[mid]["keyword"])
        if mid_key == target:
            return sorted_entries[mid]
        if mid_key < target:
            low = mid + 1
        else:
            high = mid - 1
    return None


def _rebuild_index_entries_for_user(all_entries, user_id, user_postings):
    """Replace postings for user_id inside index entries and keep global structure clean."""
    remaining = [e for e in all_entries if e["user_id"] != user_id]
    grouped = {}
    for p in user_postings:
        kw = p["keyword"]
        if kw not in grouped:
            grouped[kw] = []
        grouped[kw].append({
            "doc_id": p["doc_id"],
            "tfidf_score": float(p["tfidf_score"]),
        })
    for kw, posts in grouped.items():
        remaining.append({
            "user_id": int(user_id),
            "keyword": kw,
            "postings": posts,
        })
    return remaining


# ============ PUBLIC CORPUS / DOCUMENT / SEARCH OPERATIONS ============
def get_next_doc_id(user_id):
    with _lock:
        docs = _read_docs_unlocked()
    max_num = 0
    for d in docs:
        if d["user_id"] == user_id:
            did = d["doc_id"]
            if did.startswith("doc_") and did[4:].isdigit():
                val = int(did[4:])
                if val > max_num:
                    max_num = val
    return f"doc_{max_num + 1:03d}"


def replace_corpus(user_id, docs, postings):
    with _lock:
        all_docs = [d for d in _read_docs_unlocked() if d["user_id"] != user_id]
        for d in docs:
            all_docs.append({
                "user_id": int(user_id),
                "doc_id": d["doc_id"],
                "filename": d["filename"],
                "filepath": d["filepath"],
                "keywords": d["keywords"],
                "summary": d["summary"],
            })
        doc_bytes = _write_docs_unlocked(all_docs)

        all_entries = _read_index_unlocked()
        updated_entries = _rebuild_index_entries_for_user(all_entries, user_id, postings)
        idx_bytes = _write_index_unlocked(updated_entries)
        _sync_readable_artifacts_unlocked()
        return doc_bytes, idx_bytes


def add_single_document(user_id, doc, postings):
    with _lock:
        all_docs = [
            d for d in _read_docs_unlocked()
            if not (d["user_id"] == user_id and d["doc_id"] == doc["doc_id"])
        ]
        all_docs.append({
            "user_id": int(user_id),
            "doc_id": doc["doc_id"],
            "filename": doc["filename"],
            "filepath": doc["filepath"],
            "keywords": doc["keywords"],
            "summary": doc["summary"],
        })
        doc_bytes = _write_docs_unlocked(all_docs)

        # Merge new postings into existing user index entries
        all_entries = _read_index_unlocked()
        kept_entries = []
        existing_map = {}
        for e in all_entries:
            if e["user_id"] != user_id:
                kept_entries.append(e)
            else:
                filtered_posts = [p for p in e["postings"] if p["doc_id"] != doc["doc_id"]]
                if filtered_posts:
                    existing_map[e["keyword"]] = filtered_posts

        for p in postings:
            kw = p["keyword"]
            if kw not in existing_map:
                existing_map[kw] = []
            existing_map[kw].append({
                "doc_id": doc["doc_id"],
                "tfidf_score": float(p["tfidf_score"]),
            })

        for kw, posts in existing_map.items():
            kept_entries.append({
                "user_id": int(user_id),
                "keyword": kw,
                "postings": posts,
            })

        idx_bytes = _write_index_unlocked(kept_entries)
        _sync_readable_artifacts_unlocked()
        return doc_bytes, idx_bytes


def delete_document(user_id, doc_id):
    with _lock:
        all_docs = _read_docs_unlocked()
        new_docs = [d for d in all_docs if not (d["user_id"] == user_id and d["doc_id"] == doc_id)]
        if len(new_docs) == len(all_docs):
            return False
        _write_docs_unlocked(new_docs)

        all_entries = _read_index_unlocked()
        new_entries = []
        for e in all_entries:
            if e["user_id"] != user_id:
                new_entries.append(e)
            else:
                kept_posts = [p for p in e["postings"] if p["doc_id"] != doc_id]
                if kept_posts:
                    new_entries.append({
                        "user_id": user_id,
                        "keyword": e["keyword"],
                        "postings": kept_posts,
                    })
        _write_index_unlocked(new_entries)
        _sync_readable_artifacts_unlocked()
        return True


def search_keywords(user_id, query_tokens):
    """
    Search user's sorted inverted_index.bin via custom Binary Search O(log K).
    Deduplicates query tokens, sums TF-IDF scores, and ranks via recursive Merge Sort.
    """
    if not query_tokens:
        return []

    unique_tokens = []
    seen = set()
    for tok in query_tokens:
        if tok not in seen:
            seen.add(tok)
            unique_tokens.append(tok)

    with _lock:
        entries = _read_index_unlocked()
        all_docs = _read_docs_unlocked()

    doc_lookup = {d["doc_id"]: d for d in all_docs if d["user_id"] == user_id}
    doc_scores = {}

    for kw in unique_tokens:
        entry = _binary_search_entry(entries, user_id, kw)
        if not entry:
            continue
        for post in entry["postings"]:
            did = post["doc_id"]
            doc = doc_lookup.get(did)
            if not doc:
                continue
            if did not in doc_scores:
                doc_scores[did] = {
                    "doc_id": did,
                    "filename": doc["filename"],
                    "filepath": doc["filepath"],
                    "keywords": doc["keywords"],
                    "summary": doc["summary"],
                    "score": 0.0,
                    "matched_terms": [],
                }
            doc_scores[did]["score"] += float(post["tfidf_score"])
            if kw not in doc_scores[did]["matched_terms"]:
                doc_scores[did]["matched_terms"].append(kw)

    sortable = []
    for did, info in doc_scores.items():
        info["score"] = round(info["score"], 6)
        sortable.append((did, info["score"], info))

    return [row[2] for row in merge_sort(sortable, key_index=1, descending=True)]


def get_all_documents(user_id):
    with _lock:
        docs = _read_docs_unlocked()
    return [
        {
            "doc_id": d["doc_id"],
            "filename": d["filename"],
            "filepath": d["filepath"],
            "keywords": d["keywords"],
            "summary": d["summary"],
        }
        for d in docs
        if d["user_id"] == user_id
    ]


def get_inverted_index(user_id):
    with _lock:
        entries = _read_index_unlocked()
        all_docs = _read_docs_unlocked(with_offsets=True)
    doc_blocks = {
        d["doc_id"]: {"block_id": d["block_id"], "block_addr": d["block_addr"], "byte_offset": d["byte_offset"]}
        for d in all_docs
        if d["user_id"] == user_id
    }
    return [
        {
            "keyword": e["keyword"],
            "doc_count": len(e["postings"]),
            "postings": [
                {
                    "doc_id": p["doc_id"],
                    "tfidf_score": p["tfidf_score"],
                    "block_id": doc_blocks[p["doc_id"]]["block_id"] if p["doc_id"] in doc_blocks else None,
                    "block_addr": doc_blocks[p["doc_id"]]["block_addr"] if p["doc_id"] in doc_blocks else None,
                    "byte_offset": doc_blocks[p["doc_id"]]["byte_offset"] if p["doc_id"] in doc_blocks else None,
                }
                for p in e["postings"]
            ],
        }
        for e in entries
        if e["user_id"] == user_id
    ]


def get_corpus_stats(user_id):
    with _lock:
        docs = _read_docs_unlocked()
        entries = _read_index_unlocked()
    total_docs = sum(1 for d in docs if d["user_id"] == user_id)
    doc_freq = {e["keyword"]: len(e["postings"]) for e in entries if e["user_id"] == user_id}
    return doc_freq, total_docs


def get_analytics(user_id):
    with _lock:
        docs = _read_docs_unlocked()
        entries = _read_index_unlocked()

    total_docs = sum(1 for d in docs if d["user_id"] == user_id)
    user_entries = [e for e in entries if e["user_id"] == user_id]
    unique_keywords = len(user_entries)
    total_postings = sum(len(e["postings"]) for e in user_entries)

    freq_items = []
    max_items = []
    for e in user_entries:
        cnt = len(e["postings"])
        avg_s = sum(p["tfidf_score"] for p in e["postings"]) / cnt if cnt else 0.0
        max_s = max((p["tfidf_score"] for p in e["postings"]), default=0.0)
        freq_items.append((e["keyword"], cnt, {"keyword": e["keyword"], "doc_count": cnt, "avg_score": round(avg_s, 4)}))
        max_items.append((e["keyword"], max_s, {"keyword": e["keyword"], "max_score": round(max_s, 4)}))

    top_keywords = [row[2] for row in merge_sort(freq_items, key_index=1, descending=True)[:10]]
    top_tfidf_terms = [row[2] for row in merge_sort(max_items, key_index=1, descending=True)[:8]]

    return {
        "total_documents": total_docs,
        "total_postings": total_postings,
        "unique_keywords": unique_keywords,
        "avg_keywords_per_doc": round(total_postings / total_docs, 2) if total_docs else 0.0,
        "top_keywords": top_keywords,
        "top_tfidf_terms": top_tfidf_terms,
    }


def get_binary_inspector(user_id):
    """Return full metadata & decoded record table for all 3 binary files."""
    with _lock:
        users = _read_users_unlocked()
        all_docs_with_offsets = _read_docs_unlocked(with_offsets=True)
        all_entries = _read_index_unlocked()

    def file_meta(path, magic, record_count, desc):
        exists = os.path.exists(path)
        return {
            "name": os.path.basename(path),
            "header": magic.decode("ascii"),
            "header_hex": _hex_header(magic),
            "record_count": record_count,
            "file_size": os.path.getsize(path) if exists else 0,
            "exists": exists,
            "description": desc,
        }

    user_docs = [
        {
            "doc_id": d["doc_id"],
            "filename": d["filename"],
            "block_id": d["block_id"],
            "block_addr": d["block_addr"],
            "offset_in_block": d["offset_in_block"],
            "byte_offset": d["byte_offset"],
            "record_bytes": d["record_bytes"],
            "keywords": d["keywords"],
            "summary": d["summary"],
        }
        for d in all_docs_with_offsets
        if d["user_id"] == user_id
    ]

    docs_file_size = os.path.getsize(DOCS_BIN) if os.path.exists(DOCS_BIN) else 0
    block_map = _build_block_map(all_docs_with_offsets, docs_file_size)

    return {
        "exists": os.path.exists(DOCS_BIN),
        "header": MAGIC_DOCS.decode("ascii"),
        "block_size": BLOCK_SIZE,
        "total_blocks": len(block_map),
        "record_count": len(user_docs),
        "file_size": docs_file_size,
        "files": [
            file_meta(USERS_BIN, MAGIC_USERS, len(users), "Accounts & PBKDF2-SHA256 hashes"),
            file_meta(DOCS_BIN, MAGIC_DOCS, len(all_docs_with_offsets), f"Documents ({len(block_map)} x {BLOCK_SIZE}B blocks)"),
            file_meta(INDEX_BIN, MAGIC_INDEX, len(all_entries), "Sorted postings + block pointers"),
        ],
        "blocks": block_map,
        "records": user_docs,
    }


def _format_hex_dump(raw_bytes, base_offset):
    """Format raw binary bytes into classic 16-byte-per-line hex + ASCII dump."""
    lines = []
    for i in range(0, len(raw_bytes), 16):
        chunk = raw_bytes[i:i + 16]
        hex_part = " ".join(f"{b:02X}" for b in chunk).ljust(47)
        ascii_part = "".join(chr(b) if 32 <= b <= 126 else "." for b in chunk)
        lines.append(f"{base_offset + i:06d}  {hex_part}  |{ascii_part}|")
    return "\n".join(lines)


def seek_binary_block(user_id, query):
    """
    Search a user's binary record by doc_id, filename, block number (1-based),
    or exact byte_offset, then read its raw bytes via direct f.seek(offset).
    """
    q = (query or "").strip().lower()
    if not q:
        return None

    with _lock:
        all_docs = _read_docs_unlocked(with_offsets=True)
        user_docs = [d for d in all_docs if d["user_id"] == user_id]
        if not user_docs:
            return None

        target = None
        target_block_num = None

        # Match exact doc_id, filename, or hex block_addr (e.g. 0x000000) / B0
        for idx, d in enumerate(user_docs, start=1):
            if (
                d["doc_id"].lower() == q
                or d["filename"].lower() == q
                or d["block_addr"].lower() == q
                or f"b{d['block_id']}" == q
            ):
                target = d
                target_block_num = d["block_id"]
                break

        # Match exact byte_offset or 1-based record index
        if target is None and q.isdigit():
            num = int(q)
            for d in user_docs:
                if d["byte_offset"] == num:
                    target = d
                    target_block_num = d["block_id"]
                    break
            if target is None and 1 <= num <= len(user_docs):
                target = user_docs[num - 1]
                target_block_num = target["block_id"]

        # Match partial filename/doc_id
        if target is None:
            for d in user_docs:
                if q in d["doc_id"].lower() or q in d["filename"].lower():
                    target = d
                    target_block_num = d["block_id"]
                    break

        if target is None:
            return None

        # Direct random-access binary seek!
        with open(DOCS_BIN, "rb") as f:
            f.seek(target["byte_offset"])
            raw = f.read(target["record_bytes"])

    return {
        "block_number": target_block_num,
        "block_addr": target["block_addr"],
        "offset_in_block": target["offset_in_block"],
        "doc_id": target["doc_id"],
        "filename": target["filename"],
        "byte_offset": target["byte_offset"],
        "record_bytes": target["record_bytes"],
        "end_offset": target["byte_offset"] + target["record_bytes"],
        "keywords": target["keywords"],
        "summary": target["summary"],
        "hex_dump": _format_hex_dump(raw, target["byte_offset"]),
    }


# ============ AUTO-SYNCED READABLE VIEWS (.DB + .TXT REPORTS) ============
def _sync_readable_artifacts_unlocked():
    """
    Auto-generate human-readable inspection views directly from the primary .bin files:
      1. data/docupulse.db               (browsable SQLite snapshot, hashes masked)
      2. data/reports/binary_report.txt  (tables: files, 512B blocks, pointers, records, index)
      3. data/reports/hex_preview.txt    (16-byte-per-line Hex + ASCII dump of all .bin files)
    Never throws on transient viewer locks so primary binary writes remain rock-solid.
    """
    _ensure_data_dir()
    users = _read_users_unlocked()
    docs = _read_docs_unlocked(with_offsets=True)
    entries = _read_index_unlocked()

    docs_size = os.path.getsize(DOCS_BIN) if os.path.exists(DOCS_BIN) else 0
    users_size = os.path.getsize(USERS_BIN) if os.path.exists(USERS_BIN) else 0
    index_size = os.path.getsize(INDEX_BIN) if os.path.exists(INDEX_BIN) else 0
    blocks = _build_block_map(docs, docs_size)
    now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    file_rows = [
        ("users.bin", "IRUS01", _hex_header(MAGIC_USERS), len(users), users_size, "Accounts & PBKDF2-SHA256 hashes"),
        ("documents.bin", "IRDB01", _hex_header(MAGIC_DOCS), len(docs), docs_size, f"Spanned docs ({len(blocks)} x {BLOCK_SIZE}B blocks)"),
        ("inverted_index.bin", "IRIX01", _hex_header(MAGIC_INDEX), len(entries), index_size, "Sorted postings (Binary Search O(log K))"),
    ]

    doc_ptr = {(d["user_id"], d["doc_id"]): d for d in docs}

    # 1. Human-readable report (data/reports/binary_report.txt)
    sep = "=" * 92
    thin = "-" * 92
    lines = [
        sep,
        "  DOCUPULSE IR - BINARY STORAGE & BLOCK ADDRESS REPORT (AUTO-GENERATED)",
        f"  Updated: {now_str}   |   Logical Block Size: {BLOCK_SIZE} B (Spanned)",
        "  Primary Source of Truth: data/binary/*.bin  (Zero external DBMS)",
        sep,
        "",
        "1. BINARY FILES OVERVIEW",
        thin,
        f"{'FILE':<20} {'MAGIC':<8} {'RECORDS':<9} {'BYTES':<10} {'HEX SIGNATURE':<20} PURPOSE",
        thin,
    ]
    for name, magic, hex_sig, cnt, sz, desc in file_rows:
        lines.append(f"{name:<20} {magic:<8} {cnt:<9} {sz:<10} {hex_sig:<20} {desc}")

    lines.extend([
        "",
        f"2. BLOCK ADDRESS MAP (documents.bin - {len(blocks)} x {BLOCK_SIZE} B blocks)",
        thin,
        f"{'BLOCK':<7} {'HEX ADDR':<10} {'BYTE RANGE':<15} {'RECS':<6} {'USED / FREE':<18} {'FILL':<8} DOC IDs",
        thin,
    ])
    for b in blocks:
        doc_str = ", ".join(b["doc_ids"]) if b["doc_ids"] else "-"
        lines.append(
            f"B{b['block_id']:<6} {b['block_addr']:<10} {b['byte_range']:<15} "
            f"{b['record_count']:<6} {str(b['used_bytes']) + ' / ' + str(b['free_bytes']) + ' B':<18} "
            f"{str(b['utilization_pct']) + '%':<8} {doc_str}"
        )

    lines.extend([
        "",
        f"3. USERS ({len(users)} records in users.bin - password hashes masked)",
        thin,
        f"{'USER_ID':<9} {'USERNAME':<32} {'CREATED_AT':<22} PASSWORD_HASH",
        thin,
    ])
    for u in users:
        lines.append(f"{u['user_id']:<9} {u['username']:<32} {u['created_at']:<22} <PBKDF2-SHA256>")

    lines.extend([
        "",
        f"4. DECODED DOCUMENTS ({len(docs)} records in documents.bin)",
        thin,
        f"{'USER':<5} {'DOC_ID':<9} {'BLOCK':<6} {'HEX ADDR':<10} {'OFFSET':<8} {'SIZE':<7} {'FILE':<22} KEYWORDS",
        thin,
    ])
    for d in docs:
        lines.append(
            f"{d['user_id']:<5} {d['doc_id']:<9} B{d['block_id']:<5} {d['block_addr']:<10} "
            f"{d['byte_offset']:<8} {str(d['record_bytes']) + ' B':<7} {d['filename'][:21]:<22} {d['keywords']}"
        )
        lines.append(f"      Summary: {d['summary']}")

    lines.extend([
        "",
        f"5. SORTED INVERTED INDEX ({len(entries)} entries in inverted_index.bin)",
        thin,
    ])
    for e in entries:
        p_parts = []
        for p in e["postings"]:
            target = doc_ptr.get((e["user_id"], p["doc_id"]))
            if target:
                p_parts.append(f"{p['doc_id']} @ B{target['block_id']}[{target['block_addr']}] ({p['tfidf_score']})")
            else:
                p_parts.append(f"{p['doc_id']} ({p['tfidf_score']})")
        lines.append(f"u{e['user_id']} | {e['keyword']:<20} -> {', '.join(p_parts)}")

    _atomic_write(READABLE_REPORT, ("\n".join(lines) + "\n").encode("utf-8"))

    # 2. Raw Hex + ASCII dump (data/reports/hex_preview.txt)
    hex_sections = [
        sep,
        "  DOCUPULSE IR - RAW BINARY HEX & ASCII PREVIEW (AUTO-GENERATED)",
        f"  Updated: {now_str}   |   No Format-Hex command needed",
        sep,
    ]
    for label, fpath in (
        ("users.bin (IRUS01)", USERS_BIN),
        ("documents.bin (IRDB01)", DOCS_BIN),
        ("inverted_index.bin (IRIX01)", INDEX_BIN),
    ):
        hex_sections.append(f"\n=== {label} ===")
        if os.path.exists(fpath):
            raw = open(fpath, "rb").read()
            hex_sections.append(f"Total Size: {len(raw)} bytes")
            # Cap preview at first 4096 bytes per file so report stays snappy
            preview = raw[:4096]
            hex_sections.append(_format_hex_dump(preview, 0))
            if len(raw) > 4096:
                hex_sections.append(f"... ({len(raw) - 4096} more bytes; use Seek Block in UI for any offset)")
        else:
            hex_sections.append("(File not created yet)")
    _atomic_write(HEX_PREVIEW_REPORT, ("\n".join(hex_sections) + "\n").encode("utf-8"))

    # 3. Auto-synced browsable SQLite mirror (data/docupulse.db)
    tmp_db = f"{SNAPSHOT_DB}.tmp"
    if os.path.exists(tmp_db):
        os.remove(tmp_db)
    conn = sqlite3.connect(tmp_db)
    try:
        cur = conn.cursor()
        cur.executescript(
            """
            CREATE TABLE binary_files (
                filename TEXT PRIMARY KEY,
                magic_header TEXT,
                hex_signature TEXT,
                record_count INTEGER,
                file_size_bytes INTEGER,
                purpose TEXT
            );
            CREATE TABLE blocks (
                block_id INTEGER PRIMARY KEY,
                block_addr TEXT,
                byte_range TEXT,
                block_size_bytes INTEGER,
                used_bytes INTEGER,
                free_bytes INTEGER,
                utilization_pct REAL,
                record_count INTEGER,
                doc_ids TEXT
            );
            CREATE TABLE users (
                user_id INTEGER PRIMARY KEY,
                username TEXT,
                created_at TEXT,
                password_hash TEXT
            );
            CREATE TABLE documents (
                user_id INTEGER,
                doc_id TEXT,
                filename TEXT,
                block_id INTEGER,
                block_addr TEXT,
                offset_in_block INTEGER,
                byte_offset INTEGER,
                record_bytes INTEGER,
                keywords TEXT,
                summary TEXT,
                PRIMARY KEY (user_id, doc_id)
            );
            CREATE TABLE inverted_index (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER,
                keyword TEXT,
                doc_id TEXT,
                block_id INTEGER,
                block_addr TEXT,
                byte_offset INTEGER,
                tfidf_score REAL
            );
            """
        )
        cur.executemany("INSERT INTO binary_files VALUES (?, ?, ?, ?, ?, ?)", file_rows)
        cur.executemany(
            "INSERT INTO blocks VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
            [
                (
                    b["block_id"], b["block_addr"], b["byte_range"], b["block_size"],
                    b["used_bytes"], b["free_bytes"], b["utilization_pct"],
                    b["record_count"], ", ".join(b["doc_ids"]),
                )
                for b in blocks
            ],
        )
        cur.executemany(
            "INSERT INTO users VALUES (?, ?, ?, ?)",
            [(u["user_id"], u["username"], u["created_at"], "<PBKDF2-SHA256>") for u in users],
        )
        cur.executemany(
            "INSERT INTO documents VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            [
                (
                    d["user_id"], d["doc_id"], d["filename"], d["block_id"],
                    d["block_addr"], d["offset_in_block"], d["byte_offset"],
                    d["record_bytes"], d["keywords"], d["summary"],
                )
                for d in docs
            ],
        )
        idx_rows = []
        for e in entries:
            for p in e["postings"]:
                target = doc_ptr.get((e["user_id"], p["doc_id"]))
                idx_rows.append((
                    e["user_id"], e["keyword"], p["doc_id"],
                    target["block_id"] if target else None,
                    target["block_addr"] if target else None,
                    target["byte_offset"] if target else None,
                    p["tfidf_score"],
                ))
        cur.executemany(
            "INSERT INTO inverted_index (user_id, keyword, doc_id, block_id, block_addr, byte_offset, tfidf_score) "
            "VALUES (?, ?, ?, ?, ?, ?, ?)",
            idx_rows,
        )
        conn.commit()
    finally:
        conn.close()
    try:
        os.replace(tmp_db, SNAPSHOT_DB)
    except OSError:
        # On Windows, if VS Code SQLite viewer temporarily holds the file, keep primary .bin safe
        if os.path.exists(tmp_db):
            os.remove(tmp_db)


def initialize_storage():
    """Migrate legacy data/*.bin files into data/binary/ and refresh readable views."""
    with _lock:
        _migrate_legacy_bin_files()
        if any(os.path.exists(p) for p in (USERS_BIN, DOCS_BIN, INDEX_BIN)):
            _sync_readable_artifacts_unlocked()


initialize_storage()

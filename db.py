"""
PostgreSQL (pgAdmin / Neon / Supabase) Persistence, Auth & Per-User Search Layer.
Supports both DATABASE_URL (cloud PostgreSQL) and PG_* env vars (local pgAdmin).
Tables: users, documents, inverted_index + B-Tree index idx_inverted_keyword(user_id, keyword).
"""

import os
import hashlib
import hmac
import psycopg2
from psycopg2.extras import execute_values
from ir_engine import merge_sort

_schema_initialized = False


def load_db_config():
    """Load PostgreSQL config from .env file (custom parser) and environment variables."""
    env_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), ".env")
    file_vars = {}
    if os.path.exists(env_path):
        with open(env_path, "r", encoding="utf-8") as f:
            for raw_line in f:
                line = raw_line.strip()
                if not line or line.startswith("#") or "=" not in line:
                    continue
                eq_idx = line.index("=")
                k = line[:eq_idx].strip()
                v = line[eq_idx + 1:].strip().strip('"').strip("'")
                file_vars[k] = v

    def get_val(key, default):
        return os.environ.get(key, file_vars.get(key, default))

    database_url = (
        get_val("DATABASE_URL", "")
        or get_val("POSTGRES_URL", "")
        or get_val("POSTGRES_URL_NON_POOLING", "")
    )
    if database_url.startswith("postgres://"):
        database_url = "postgresql://" + database_url[len("postgres://"):]

    return {
        "database_url": database_url,
        "host": get_val("PG_HOST", "localhost"),
        "port": int(get_val("PG_PORT", "5432")),
        "dbname": get_val("PG_DB", "adbms project"),
        "user": get_val("PG_USER", "postgres"),
        "password": get_val("PG_PASSWORD", ""),
    }


def get_connection():
    """Open a new PostgreSQL connection using DATABASE_URL (cloud) or PG_* vars (local)."""
    cfg = load_db_config()
    if cfg["database_url"]:
        return psycopg2.connect(cfg["database_url"], connect_timeout=10)
    if os.environ.get("VERCEL"):
        raise RuntimeError(
            "Cloud PostgreSQL is not configured on Vercel. "
            "Add DATABASE_URL (from Neon or Supabase) in Vercel -> Settings -> Environment Variables, then redeploy."
        )
    return psycopg2.connect(
        host=cfg["host"],
        port=cfg["port"],
        dbname=cfg["dbname"],
        user=cfg["user"],
        password=cfg["password"],
        connect_timeout=10,
    )


def hash_password(password):
    """Hash password with PBKDF2-HMAC-SHA256 and a random 16-byte salt (stdlib only)."""
    salt = os.urandom(16).hex()
    dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt.encode("ascii"), 100000).hex()
    return f"{salt}:{dk}"


def verify_password(password, stored_hash):
    """Verify password against stored salt:hash using constant-time comparison."""
    if not stored_hash or ":" not in stored_hash:
        return False
    salt, expected_dk = stored_hash.split(":", 1)
    dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt.encode("ascii"), 100000).hex()
    return hmac.compare_digest(dk, expected_dk)


def _ensure_schema(conn):
    """Run DDL once per process/cold start on an existing connection."""
    global _schema_initialized
    if _schema_initialized:
        return
    with conn.cursor() as cur:
        cur.execute(
            """
            CREATE TABLE IF NOT EXISTS users (
                user_id SERIAL PRIMARY KEY,
                username VARCHAR(120) UNIQUE NOT NULL,
                password_hash TEXT NOT NULL,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            );
            """
        )
        cur.execute(
            """
            CREATE TABLE IF NOT EXISTS documents (
                id SERIAL PRIMARY KEY,
                user_id INTEGER NOT NULL REFERENCES users(user_id) ON DELETE CASCADE,
                doc_id VARCHAR(20) NOT NULL,
                filename TEXT NOT NULL,
                filepath TEXT NOT NULL,
                keywords TEXT NOT NULL,
                summary TEXT NOT NULL,
                UNIQUE (user_id, doc_id)
            );
            """
        )
        cur.execute(
            """
            CREATE TABLE IF NOT EXISTS inverted_index (
                id SERIAL PRIMARY KEY,
                user_id INTEGER NOT NULL REFERENCES users(user_id) ON DELETE CASCADE,
                keyword VARCHAR(100) NOT NULL,
                doc_id VARCHAR(20) NOT NULL,
                tfidf_score DOUBLE PRECISION NOT NULL,
                FOREIGN KEY (user_id, doc_id) REFERENCES documents(user_id, doc_id) ON DELETE CASCADE
            );
            """
        )
        cur.execute(
            """
            CREATE INDEX IF NOT EXISTS idx_inverted_keyword
            ON inverted_index(user_id, keyword);
            """
        )
    conn.commit()
    _schema_initialized = True


def init_schema():
    """Explicitly ensure tables & B-Tree index exist."""
    conn = get_connection()
    try:
        _ensure_schema(conn)
    finally:
        conn.close()


def create_user(username, password):
    """Register a new user account. Raises ValueError if invalid or already exists."""
    clean_user = username.strip().lower()
    if len(clean_user) < 3:
        raise ValueError("Username or email must be at least 3 characters.")
    if len(clean_user) > 120:
        raise ValueError("Username or email must be 120 characters or fewer.")
    if len(password) < 4:
        raise ValueError("Password must be at least 4 characters.")

    pw_hash = hash_password(password)
    conn = get_connection()
    try:
        _ensure_schema(conn)
        with conn:
            with conn.cursor() as cur:
                cur.execute(
                    "INSERT INTO users (username, password_hash) VALUES (%s, %s) RETURNING user_id;",
                    (clean_user, pw_hash),
                )
                user_id = cur.fetchone()[0]
                return {"user_id": user_id, "username": clean_user}
    except psycopg2.IntegrityError:
        raise ValueError("Account already exists. Please log in or choose another email/username.")
    finally:
        conn.close()


def authenticate_user(username, password):
    """Verify credentials and return {'user_id', 'username'} or None."""
    clean_user = username.strip().lower()
    conn = get_connection()
    try:
        _ensure_schema(conn)
        with conn.cursor() as cur:
            cur.execute(
                "SELECT user_id, username, password_hash FROM users WHERE username = %s;",
                (clean_user,),
            )
            row = cur.fetchone()
            if not row:
                return None
            user_id, uname, stored_hash = row
            if verify_password(password, stored_hash):
                return {"user_id": user_id, "username": uname}
            return None
    finally:
        conn.close()


def get_next_doc_id(user_id):
    """Return the next non-colliding doc_NNN identifier for a user (pure Python parsing)."""
    conn = get_connection()
    try:
        _ensure_schema(conn)
        with conn.cursor() as cur:
            cur.execute("SELECT doc_id FROM documents WHERE user_id = %s;", (user_id,))
            rows = cur.fetchall()
    finally:
        conn.close()

    max_num = 0
    for (did,) in rows:
        if did and did.startswith("doc_"):
            suffix = did[4:]
            if suffix.isdigit():
                val = int(suffix)
                if val > max_num:
                    max_num = val
    return f"doc_{max_num + 1:03d}"


def replace_corpus(user_id, docs, postings):
    """
    Replace all documents and inverted_index rows for a specific user_id in a single transaction.
    Uses execute_values bulk inserts (2 queries total instead of 720+) for fast cloud performance.
    """
    conn = get_connection()
    try:
        _ensure_schema(conn)
        with conn:
            with conn.cursor() as cur:
                cur.execute("DELETE FROM inverted_index WHERE user_id = %s;", (user_id,))
                cur.execute("DELETE FROM documents WHERE user_id = %s;", (user_id,))

                if docs:
                    doc_rows = [
                        (
                            user_id,
                            doc["doc_id"],
                            doc["filename"],
                            doc["filepath"],
                            doc["keywords"],
                            doc["summary"],
                        )
                        for doc in docs
                    ]
                    execute_values(
                        cur,
                        """
                        INSERT INTO documents (user_id, doc_id, filename, filepath, keywords, summary)
                        VALUES %s;
                        """,
                        doc_rows,
                        page_size=200,
                    )

                if postings:
                    post_rows = [
                        (user_id, post["keyword"], post["doc_id"], post["tfidf_score"])
                        for post in postings
                    ]
                    execute_values(
                        cur,
                        """
                        INSERT INTO inverted_index (user_id, keyword, doc_id, tfidf_score)
                        VALUES %s;
                        """,
                        post_rows,
                        page_size=500,
                    )
    finally:
        conn.close()


def add_single_document(user_id, doc, postings):
    """Insert or update a single summarized document and its postings for user_id."""
    conn = get_connection()
    try:
        _ensure_schema(conn)
        with conn:
            with conn.cursor() as cur:
                cur.execute(
                    "DELETE FROM inverted_index WHERE user_id = %s AND doc_id = %s;",
                    (user_id, doc["doc_id"]),
                )
                cur.execute(
                    """
                    INSERT INTO documents (user_id, doc_id, filename, filepath, keywords, summary)
                    VALUES (%s, %s, %s, %s, %s, %s)
                    ON CONFLICT (user_id, doc_id) DO UPDATE SET
                        filename = EXCLUDED.filename,
                        filepath = EXCLUDED.filepath,
                        keywords = EXCLUDED.keywords,
                        summary = EXCLUDED.summary;
                    """,
                    (
                        user_id,
                        doc["doc_id"],
                        doc["filename"],
                        doc["filepath"],
                        doc["keywords"],
                        doc["summary"],
                    ),
                )
                if postings:
                    post_rows = [
                        (user_id, post["keyword"], doc["doc_id"], post["tfidf_score"])
                        for post in postings
                    ]
                    execute_values(
                        cur,
                        """
                        INSERT INTO inverted_index (user_id, keyword, doc_id, tfidf_score)
                        VALUES %s;
                        """,
                        post_rows,
                    )
    finally:
        conn.close()


def search_keywords(user_id, query_tokens):
    """
    Search a specific user's PostgreSQL inverted_index using B-Tree index idx_inverted_keyword.
    Deduplicates query terms, aggregates TF-IDF scores, and ranks via custom Merge Sort.
    """
    if not query_tokens:
        return []

    # Preserve order while deduplicating query tokens
    unique_tokens = []
    seen = set()
    for tok in query_tokens:
        if tok not in seen:
            seen.add(tok)
            unique_tokens.append(tok)

    conn = get_connection()
    try:
        _ensure_schema(conn)
        with conn.cursor() as cur:
            placeholders = ", ".join(["%s"] * len(unique_tokens))
            sql = f"""
                SELECT i.keyword, i.tfidf_score,
                       d.doc_id, d.filename, d.filepath, d.keywords, d.summary
                FROM inverted_index i
                JOIN documents d
                  ON i.doc_id = d.doc_id AND i.user_id = d.user_id
                WHERE i.user_id = %s AND i.keyword IN ({placeholders});
            """
            cur.execute(sql, (user_id, *unique_tokens))
            rows = cur.fetchall()
    finally:
        conn.close()

    doc_scores = {}
    for kw, score, doc_id, filename, filepath, keywords, summary in rows:
        if doc_id not in doc_scores:
            doc_scores[doc_id] = {
                "doc_id": doc_id,
                "filename": filename,
                "filepath": filepath,
                "keywords": keywords,
                "summary": summary,
                "score": 0.0,
                "matched_terms": [],
            }
        doc_scores[doc_id]["score"] += float(score)
        if kw not in doc_scores[doc_id]["matched_terms"]:
            doc_scores[doc_id]["matched_terms"].append(kw)

    sortable = []
    for doc_id, info in doc_scores.items():
        info["score"] = round(info["score"], 6)
        sortable.append((doc_id, info["score"], info))

    sorted_items = merge_sort(sortable, key_index=1, descending=True)
    return [item[2] for item in sorted_items]


def get_all_documents(user_id):
    """Return all stored documents for a specific user ordered chronologically."""
    conn = get_connection()
    try:
        _ensure_schema(conn)
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT doc_id, filename, filepath, keywords, summary
                FROM documents
                WHERE user_id = %s
                ORDER BY id ASC;
                """,
                (user_id,),
            )
            rows = cur.fetchall()
    finally:
        conn.close()

    return [
        {
            "doc_id": r[0],
            "filename": r[1],
            "filepath": r[2],
            "keywords": r[3],
            "summary": r[4],
        }
        for r in rows
    ]


def get_inverted_index(user_id):
    """Return all inverted index postings for a specific user grouped by keyword."""
    conn = get_connection()
    try:
        _ensure_schema(conn)
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT keyword, doc_id, tfidf_score
                FROM inverted_index
                WHERE user_id = %s
                ORDER BY keyword ASC, tfidf_score DESC;
                """,
                (user_id,),
            )
            rows = cur.fetchall()
    finally:
        conn.close()

    grouped = {}
    for keyword, doc_id, score in rows:
        if keyword not in grouped:
            grouped[keyword] = []
        grouped[keyword].append({
            "doc_id": doc_id,
            "tfidf_score": round(float(score), 6),
        })

    return [
        {"keyword": kw, "postings": postings, "doc_count": len(postings)}
        for kw, postings in grouped.items()
    ]


def get_corpus_stats(user_id):
    """Return total document count and keyword document frequencies for a specific user."""
    conn = get_connection()
    try:
        _ensure_schema(conn)
        with conn.cursor() as cur:
            cur.execute("SELECT COUNT(*) FROM documents WHERE user_id = %s;", (user_id,))
            total_docs = cur.fetchone()[0]
            cur.execute(
                """
                SELECT keyword, COUNT(DISTINCT doc_id)
                FROM inverted_index
                WHERE user_id = %s
                GROUP BY keyword;
                """,
                (user_id,),
            )
            freq_rows = cur.fetchall()
    finally:
        conn.close()

    doc_freq = {}
    for kw, cnt in freq_rows:
        doc_freq[kw] = cnt
    return doc_freq, total_docs


def delete_document(user_id, doc_id):
    """Delete a single document (and cascaded inverted_index postings) for a specific user."""
    conn = get_connection()
    try:
        _ensure_schema(conn)
        with conn:
            with conn.cursor() as cur:
                cur.execute(
                    "DELETE FROM documents WHERE user_id = %s AND doc_id = %s;",
                    (user_id, doc_id),
                )
                return cur.rowcount > 0
    finally:
        conn.close()


def get_analytics(user_id):
    """Return lightweight corpus analytics & chart datasets for a specific user."""
    conn = get_connection()
    try:
        _ensure_schema(conn)
        with conn.cursor() as cur:
            cur.execute("SELECT COUNT(*) FROM documents WHERE user_id = %s;", (user_id,))
            total_docs = cur.fetchone()[0]

            cur.execute(
                """
                SELECT COUNT(*), COUNT(DISTINCT keyword)
                FROM inverted_index
                WHERE user_id = %s;
                """,
                (user_id,),
            )
            total_postings, unique_keywords = cur.fetchone()

            cur.execute(
                """
                SELECT keyword, COUNT(DISTINCT doc_id) AS doc_cnt, AVG(tfidf_score) AS avg_score
                FROM inverted_index
                WHERE user_id = %s
                GROUP BY keyword
                ORDER BY doc_cnt DESC, avg_score DESC
                LIMIT 10;
                """,
                (user_id,),
            )
            top_freq_rows = cur.fetchall()

            cur.execute(
                """
                SELECT keyword, MAX(tfidf_score) AS max_score
                FROM inverted_index
                WHERE user_id = %s
                GROUP BY keyword
                ORDER BY max_score DESC
                LIMIT 8;
                """,
                (user_id,),
            )
            top_tfidf_rows = cur.fetchall()
    finally:
        conn.close()

    return {
        "total_documents": total_docs,
        "total_postings": total_postings,
        "unique_keywords": unique_keywords,
        "avg_keywords_per_doc": round(total_postings / total_docs, 2) if total_docs else 0.0,
        "top_keywords": [
            {
                "keyword": r[0],
                "doc_count": int(r[1]),
                "avg_score": round(float(r[2]), 4),
            }
            for r in top_freq_rows
        ],
        "top_tfidf_terms": [
            {
                "keyword": r[0],
                "max_score": round(float(r[1]), 4),
            }
            for r in top_tfidf_rows
        ],
    }

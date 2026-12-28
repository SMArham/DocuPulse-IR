"""
Flask Web Server & API Router — DocuPulse IR (Pure Local Binary Database Edition).
Zero PostgreSQL, zero SQL, zero external database dependencies.
All data is persisted locally inside data/ using custom binary files:
  - users.bin          (IRUS01)
  - documents.bin      (IRDB01)
  - inverted_index.bin (IRIX01 — sorted for Binary Search O(log K))
"""

import os
from datetime import timedelta
from functools import wraps
from flask import Flask, render_template, request, jsonify, Response, session, send_from_directory

import binary_storage as store
import ir_engine
import corpus_generator
import exporters

BASE_DIR = os.path.dirname(os.path.abspath(__file__))


def _resolve_secret_key():
    """Persist a stable secret key in data/.secret_key so sessions survive restarts."""
    explicit = (os.environ.get("FLASK_SECRET_KEY") or "").strip()
    if explicit:
        return explicit
    os.makedirs(store.DATA_DIR, exist_ok=True)
    key_path = os.path.join(store.DATA_DIR, ".secret_key")
    if os.path.exists(key_path):
        with open(key_path, "r", encoding="ascii") as f:
            existing = f.read().strip()
            if len(existing) >= 32:
                return existing
    generated = os.urandom(32).hex()
    with open(key_path, "w", encoding="ascii") as f:
        f.write(generated)
    return generated


app = Flask(__name__)
app.secret_key = _resolve_secret_key()
app.config["MAX_CONTENT_LENGTH"] = 5 * 1024 * 1024  # 5 MB upload guard
app.config["PERMANENT_SESSION_LIFETIME"] = timedelta(days=30)
app.config["SESSION_COOKIE_HTTPONLY"] = True
app.config["SESSION_COOKIE_SAMESITE"] = "Lax"
app.config["SESSION_COOKIE_NAME"] = "docupulse_session"


def _sanitize_txt_filename(name):
    """Prevent path traversal and enforce a safe .txt filename without regex."""
    base = os.path.basename((name or "").replace("\\", "/")).strip()
    cleaned = []
    for ch in base:
        if ch.isalnum() or ch in ("-", "_", ".", " "):
            cleaned.append(ch)
    safe = "".join(cleaned).strip(". ")
    if not safe:
        safe = "document.txt"
    if not safe.lower().endswith(".txt"):
        safe += ".txt"
    return safe[:120]


def login_required(fn):
    @wraps(fn)
    def wrapper(*args, **kwargs):
        if "user_id" not in session:
            return jsonify({"ok": False, "error": "Authentication required. Please log in."}), 401
        return fn(*args, **kwargs)
    return wrapper


def _run_full_pipeline(user_id, raw_docs):
    """Compute summaries + TF-IDF + Merge Sort and save to documents.bin & inverted_index.bin."""
    processed_docs, postings = ir_engine.compute_corpus_tfidf(raw_docs)
    doc_bytes, idx_bytes = store.replace_corpus(user_id, processed_docs, postings)
    return {
        "documents_indexed": len(processed_docs),
        "postings_created": len(postings),
        "binary_file": "data/documents.bin",
        "binary_bytes": doc_bytes,
        "index_bytes": idx_bytes,
    }


@app.errorhandler(413)
def handle_file_too_large(_err):
    return jsonify({"ok": False, "error": "File is too large. Maximum allowed size is 5 MB."}), 413


@app.errorhandler(404)
def handle_not_found(_err):
    if request.path.startswith("/api/"):
        return jsonify({"ok": False, "error": "API endpoint not found."}), 404
    return render_template("index.html"), 404


@app.errorhandler(500)
def handle_server_error(_err):
    if request.path.startswith("/api/"):
        return jsonify({"ok": False, "error": "Internal server error. Please try again."}), 500
    return "Internal server error", 500


@app.route("/")
def home():
    return render_template("index.html")


@app.route("/favicon.ico")
def favicon():
    return send_from_directory(
        os.path.join(BASE_DIR, "static"),
        "favicon.svg",
        mimetype="image/svg+xml",
    )


@app.route("/api/auth/me", methods=["GET"])
def api_auth_me():
    if "user_id" in session:
        return jsonify({
            "ok": True,
            "authenticated": True,
            "user": {"user_id": session["user_id"], "username": session["username"]},
        })
    return jsonify({"ok": True, "authenticated": False, "user": None})


@app.route("/api/auth/register", methods=["POST"])
def api_register():
    try:
        data = request.get_json(silent=True) or {}
        username = (data.get("username") or "").strip()
        password = data.get("password") or ""
        user = store.create_user(username, password)
        session.permanent = True
        session["user_id"] = user["user_id"]
        session["username"] = user["username"]
        return jsonify({"ok": True, "user": user})
    except ValueError as ve:
        return jsonify({"ok": False, "error": str(ve)}), 400
    except Exception as exc:
        return jsonify({"ok": False, "error": str(exc)}), 500


@app.route("/api/auth/login", methods=["POST"])
def api_login():
    try:
        data = request.get_json(silent=True) or {}
        username = (data.get("username") or "").strip()
        password = data.get("password") or ""
        user = store.authenticate_user(username, password)
        if not user:
            return jsonify({"ok": False, "error": "Invalid username or password."}), 401
        session.permanent = True
        session["user_id"] = user["user_id"]
        session["username"] = user["username"]
        return jsonify({"ok": True, "user": user})
    except Exception as exc:
        return jsonify({"ok": False, "error": str(exc)}), 500


@app.route("/api/auth/logout", methods=["POST"])
def api_logout():
    session.clear()
    return jsonify({"ok": True})


@app.route("/api/generate", methods=["POST"])
@login_required
def api_generate():
    try:
        user_id = session["user_id"]
        raw_docs = corpus_generator.generate_corpus_docs(count=120)
        stats = _run_full_pipeline(user_id, raw_docs)
        stats["message"] = (
            f"Generated 120 documents for '{session['username']}' "
            f"and saved to local binary files (documents.bin & inverted_index.bin)."
        )
        return jsonify({"ok": True, **stats})
    except Exception as exc:
        return jsonify({"ok": False, "error": str(exc)}), 500


@app.route("/api/index-folder", methods=["POST"])
@login_required
def api_index_folder():
    try:
        user_id = session["user_id"]
        data = request.get_json(silent=True) or {}
        folder_path = (data.get("folder_path") or "").strip()
        if not folder_path:
            return jsonify({"ok": False, "error": "Please provide a valid folder_path."}), 400

        raw_docs = corpus_generator.load_txt_folder(folder_path)
        if not raw_docs:
            return jsonify({"ok": False, "error": "No .txt files found in that folder."}), 400

        stats = _run_full_pipeline(user_id, raw_docs)
        stats["message"] = f"Indexed {stats['documents_indexed']} .txt files from {folder_path}."
        return jsonify({"ok": True, **stats})
    except FileNotFoundError as exc:
        return jsonify({"ok": False, "error": str(exc)}), 400
    except Exception as exc:
        return jsonify({"ok": False, "error": str(exc)}), 500


@app.route("/api/search", methods=["GET"])
@login_required
def api_search():
    try:
        user_id = session["user_id"]
        raw_query = (request.args.get("q") or "").strip()
        if not raw_query:
            return jsonify({"ok": True, "query": "", "tokens": [], "results": []})

        query_tokens = ir_engine.filter_tokens(ir_engine.tokenize(raw_query))
        if not query_tokens:
            return jsonify({"ok": True, "query": raw_query, "tokens": [], "results": []})

        results = store.search_keywords(user_id, query_tokens)
        return jsonify({
            "ok": True,
            "query": raw_query,
            "tokens": query_tokens,
            "results": results,
        })
    except Exception as exc:
        return jsonify({"ok": False, "error": str(exc)}), 500


@app.route("/api/documents", methods=["GET"])
@login_required
def api_documents():
    try:
        user_id = session["user_id"]
        docs = store.get_all_documents(user_id)
        return jsonify({"ok": True, "count": len(docs), "documents": docs})
    except Exception as exc:
        return jsonify({"ok": False, "error": str(exc)}), 500


@app.route("/api/documents/<doc_id>", methods=["DELETE"])
@login_required
def api_delete_document(doc_id):
    try:
        user_id = session["user_id"]
        deleted = store.delete_document(user_id, doc_id)
        if not deleted:
            return jsonify({"ok": False, "error": "Document not found."}), 404
        remaining = len(store.get_all_documents(user_id))
        return jsonify({"ok": True, "deleted_doc_id": doc_id, "remaining": remaining})
    except Exception as exc:
        return jsonify({"ok": False, "error": str(exc)}), 500


@app.route("/api/analytics", methods=["GET"])
@login_required
def api_analytics():
    try:
        user_id = session["user_id"]
        return jsonify({"ok": True, **store.get_analytics(user_id)})
    except Exception as exc:
        return jsonify({"ok": False, "error": str(exc)}), 500


@app.route("/api/index", methods=["GET"])
@login_required
def api_index():
    try:
        user_id = session["user_id"]
        entries = store.get_inverted_index(user_id)
        return jsonify({"ok": True, "keyword_count": len(entries), "index": entries})
    except Exception as exc:
        return jsonify({"ok": False, "error": str(exc)}), 500


@app.route("/api/binary", methods=["GET"])
@login_required
def api_binary():
    try:
        user_id = session["user_id"]
        return jsonify({"ok": True, **store.get_binary_inspector(user_id)})
    except Exception as exc:
        return jsonify({"ok": False, "error": str(exc)}), 500


@app.route("/api/binary/block", methods=["GET"])
@login_required
def api_binary_block():
    try:
        user_id = session["user_id"]
        q = (request.args.get("q") or "").strip()
        if not q:
            return jsonify({"ok": False, "error": "Enter a block #, doc_id, filename, or byte offset."}), 400
        block = store.seek_binary_block(user_id, q)
        if not block:
            return jsonify({"ok": False, "error": f"No binary block found for '{q}'."}), 404
        return jsonify({"ok": True, "block": block})
    except Exception as exc:
        return jsonify({"ok": False, "error": str(exc)}), 500


@app.route("/api/summarize", methods=["POST"])
@login_required
def api_summarize():
    """Summarize pasted text or an uploaded .txt file and save to local binary DB."""
    try:
        user_id = session["user_id"]
        text = ""
        filename = "pasted_text.txt"
        save_to_db = True

        if request.content_type and "multipart/form-data" in request.content_type:
            uploaded = request.files.get("file")
            if uploaded and uploaded.filename:
                filename = uploaded.filename
                if not filename.lower().endswith(".txt"):
                    return jsonify({"ok": False, "error": "Only .txt files are supported."}), 400
                text = uploaded.read().decode("utf-8", errors="replace")
            if not text:
                text = request.form.get("text", "")
            raw_save = request.form.get("save_to_db")
            save_to_db = True if raw_save is None else (raw_save.lower() == "true")
        else:
            data = request.get_json(silent=True) or {}
            text = data.get("text", "")
            filename = (data.get("filename") or "pasted_text.txt").strip()
            save_to_db = bool(data.get("save_to_db", True))

        if not text.strip():
            return jsonify({"ok": False, "error": "Please paste text or upload a .txt file."}), 400

        doc_freq, total_docs = store.get_corpus_stats(user_id)
        result = ir_engine.summarize_single_text(text, doc_freq, total_docs)

        saved_doc = None
        if save_to_db:
            doc_id = store.get_next_doc_id(user_id)
            kw_str = ", ".join(result["keywords"])
            safe_name = _sanitize_txt_filename(filename)

            doc_record = {
                "doc_id": doc_id,
                "filename": safe_name,
                "filepath": f"uploaded://{safe_name}",
                "keywords": kw_str,
                "summary": result["summary"],
            }
            postings = [
                {"keyword": item["keyword"], "doc_id": doc_id, "tfidf_score": item["score"]}
                for item in result["scored_keywords"]
            ]
            store.add_single_document(user_id, doc_record, postings)
            saved_doc = doc_record

        return jsonify({
            "ok": True,
            "filename": filename,
            "saved_doc": saved_doc,
            **result,
        })
    except Exception as exc:
        return jsonify({"ok": False, "error": str(exc)}), 500


@app.route("/api/export", methods=["POST"])
@login_required
def api_export():
    """Export authoritative local binary DB records & metadata in DOCX, PDF, TXT, or CSV."""
    try:
        user_id = session["user_id"]
        username = session["username"]
        data = request.get_json(silent=True) or {}
        fmt = (data.get("format") or "txt").lower().strip()
        title = data.get("title") or "DocuPulse IR - Complete User Report"
        query = (data.get("query") or "").strip()
        client_results = data.get("results") or []

        db_docs = store.get_all_documents(user_id)
        stats = store.get_analytics(user_id)

        score_map = {}
        for item in client_results:
            did = item.get("doc_id")
            if did and item.get("score") is not None:
                score_map[did] = item["score"]

        results = []
        existing_ids = set()
        for doc in db_docs:
            did = doc["doc_id"]
            existing_ids.add(did)
            results.append({
                "doc_id": did,
                "filename": doc["filename"],
                "filepath": doc["filepath"],
                "keywords": doc["keywords"],
                "summary": doc["summary"],
                "score": score_map.get(did),
            })

        for item in client_results:
            did = item.get("doc_id")
            if did == "custom_doc" and did not in existing_ids:
                results.insert(0, item)

        metadata = {
            "account": username,
            "query": query or f"All Stored Data ({len(results)} docs)",
            "total_documents": stats["total_documents"],
            "unique_keywords": stats["unique_keywords"],
            "total_postings": stats["total_postings"],
            "avg_keywords_per_doc": stats["avg_keywords_per_doc"],
            "binary_format": "IRUS01 / IRDB01 / IRIX01",
        }

        if fmt == "docx":
            payload = exporters.build_docx(title, metadata["query"], results, metadata=metadata)
            mime = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
            ext = "docx"
        elif fmt == "pdf":
            payload = exporters.build_pdf(title, metadata["query"], results, metadata=metadata)
            mime = "application/pdf"
            ext = "pdf"
        elif fmt == "csv":
            payload = exporters.build_csv(title, metadata["query"], results, metadata=metadata)
            mime = "text/csv; charset=utf-8"
            ext = "csv"
        elif fmt == "txt":
            payload = exporters.build_txt(title, metadata["query"], results, metadata=metadata)
            mime = "text/plain; charset=utf-8"
            ext = "txt"
        else:
            return jsonify({"ok": False, "error": f"Unsupported format: {fmt}"}), 400

        return Response(
            payload,
            mimetype=mime,
            headers={
                "Content-Disposition": f'attachment; filename="docupulse_report.{ext}"',
                "Content-Length": str(len(payload)),
            },
        )
    except Exception as exc:
        return jsonify({"ok": False, "error": str(exc)}), 500


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5000, debug=True, use_reloader=False)

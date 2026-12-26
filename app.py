"""
Flask Web Server & API Router — Project 10: Document Searching Using Keywords and Summaries.
Supports multi-user Login / Sign Up with strict per-user data & binary file isolation.
"""

import os
import hashlib
from datetime import timedelta
from functools import wraps
from flask import Flask, render_template, request, jsonify, Response, session, send_from_directory

import db
import ir_engine
import binary_storage
import corpus_generator
import exporters

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
IS_VERCEL = bool(os.environ.get("VERCEL"))
DATA_ROOT = os.path.join("/tmp", "docupulse_data") if IS_VERCEL else os.path.join(BASE_DIR, "data")


def _resolve_secret_key():
    """
    Use FLASK_SECRET_KEY if set.
    Otherwise derive a deterministic signing key from the configured DB URL so
    Vercel serverless cold starts / multiple lambda instances never log users out.
    """
    explicit = (os.environ.get("FLASK_SECRET_KEY") or "").strip()
    if explicit:
        return explicit
    cfg = db.load_db_config()
    seed = cfg["database_url"] or f"{cfg['host']}:{cfg['port']}:{cfg['dbname']}:{cfg['user']}"
    if seed:
        return hashlib.sha256(f"docupulse-ir-session-v1::{seed}".encode("utf-8")).hexdigest()
    return os.urandom(32).hex()


app = Flask(__name__)
app.secret_key = _resolve_secret_key()
app.config["MAX_CONTENT_LENGTH"] = 5 * 1024 * 1024  # 5 MB upload guard
app.config["PERMANENT_SESSION_LIFETIME"] = timedelta(days=30)
app.config["SESSION_COOKIE_HTTPONLY"] = True
app.config["SESSION_COOKIE_SAMESITE"] = "Lax"
app.config["SESSION_COOKIE_NAME"] = "docupulse_session"
if IS_VERCEL:
    app.config["SESSION_COOKIE_SECURE"] = True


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


def _user_binary_path(user_id):
    return os.path.join(DATA_ROOT, "users", f"user_{user_id}", "ir_database.bin")


def login_required(fn):
    """Ensure API endpoint is called by an authenticated user."""
    @wraps(fn)
    def wrapper(*args, **kwargs):
        if "user_id" not in session:
            return jsonify({"ok": False, "error": "Authentication required. Please log in."}), 401
        return fn(*args, **kwargs)
    return wrapper


def _run_full_pipeline(user_id, raw_docs):
    """Run TF-IDF + Summary pipeline, write user's ir_database.bin, and persist to PostgreSQL."""
    processed_docs, postings = ir_engine.compute_corpus_tfidf(raw_docs)
    bin_path = _user_binary_path(user_id)
    bin_size = binary_storage.write_binary_db(bin_path, processed_docs)
    db.replace_corpus(user_id, processed_docs, postings)
    return {
        "documents_indexed": len(processed_docs),
        "postings_created": len(postings),
        "binary_file": f"user_{user_id}/ir_database.bin",
        "binary_bytes": bin_size,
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
        user = db.create_user(username, password)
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
        user = db.authenticate_user(username, password)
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


@app.route("/api/health")
@login_required
def api_health():
    try:
        user_id = session["user_id"]
        doc_freq, total_docs = db.get_corpus_stats(user_id)
        bin_info = binary_storage.read_binary_db(_user_binary_path(user_id))
        return jsonify({
            "ok": True,
            "db_connected": True,
            "username": session["username"],
            "total_documents": total_docs,
            "unique_keywords": len(doc_freq),
            "binary_exists": bin_info["exists"],
            "binary_records": bin_info["record_count"],
            "binary_bytes": bin_info["file_size"],
        })
    except Exception as exc:
        return jsonify({"ok": False, "db_connected": False, "error": str(exc)}), 500


@app.route("/api/generate", methods=["POST"])
@login_required
def api_generate():
    try:
        user_id = session["user_id"]
        raw_docs = corpus_generator.generate_corpus_docs(count=120)
        stats = _run_full_pipeline(user_id, raw_docs)
        stats["message"] = (
            f"Generated 120 documents for '{session['username']}' "
            f"and saved directly to PostgreSQL & your binary index."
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
        msg = str(exc)
        if IS_VERCEL:
            msg += " (On cloud hosting, use 'Generate 120 Docs' or upload .txt files in the Summarize tab.)"
        return jsonify({"ok": False, "error": msg}), 400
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

        results = db.search_keywords(user_id, query_tokens)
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
        docs = db.get_all_documents(user_id)
        return jsonify({"ok": True, "count": len(docs), "documents": docs})
    except Exception as exc:
        return jsonify({"ok": False, "error": str(exc)}), 500


@app.route("/api/documents/<doc_id>", methods=["DELETE"])
@login_required
def api_delete_document(doc_id):
    try:
        user_id = session["user_id"]
        deleted = db.delete_document(user_id, doc_id)
        if not deleted:
            return jsonify({"ok": False, "error": "Document not found."}), 404
        all_docs = db.get_all_documents(user_id)
        binary_storage.write_binary_db(_user_binary_path(user_id), all_docs)
        return jsonify({"ok": True, "deleted_doc_id": doc_id, "remaining": len(all_docs)})
    except Exception as exc:
        return jsonify({"ok": False, "error": str(exc)}), 500


@app.route("/api/analytics", methods=["GET"])
@login_required
def api_analytics():
    try:
        user_id = session["user_id"]
        stats = db.get_analytics(user_id)
        return jsonify({"ok": True, **stats})
    except Exception as exc:
        return jsonify({"ok": False, "error": str(exc)}), 500


@app.route("/api/index", methods=["GET"])
@login_required
def api_index():
    try:
        user_id = session["user_id"]
        entries = db.get_inverted_index(user_id)
        return jsonify({"ok": True, "keyword_count": len(entries), "index": entries})
    except Exception as exc:
        return jsonify({"ok": False, "error": str(exc)}), 500


@app.route("/api/binary", methods=["GET"])
@login_required
def api_binary():
    try:
        user_id = session["user_id"]
        bin_path = _user_binary_path(user_id)
        if not os.path.exists(bin_path):
            docs = db.get_all_documents(user_id)
            if docs:
                binary_storage.write_binary_db(bin_path, docs)
        info = binary_storage.read_binary_db(bin_path)
        return jsonify({"ok": True, **info})
    except Exception as exc:
        return jsonify({"ok": False, "error": str(exc)}), 500


@app.route("/api/summarize", methods=["POST"])
@login_required
def api_summarize():
    """
    Summarize pasted multi-paragraph text or an uploaded .txt file.
    Optionally saves to the logged-in user's PostgreSQL & binary space.
    """
    try:
        user_id = session["user_id"]
        text = ""
        filename = "pasted_text.txt"
        save_to_db = False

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

        doc_freq, total_docs = db.get_corpus_stats(user_id)
        result = ir_engine.summarize_single_text(text, doc_freq, total_docs)

        saved_doc = None
        if save_to_db:
            doc_id = db.get_next_doc_id(user_id)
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
            db.add_single_document(user_id, doc_record, postings)

            all_docs = db.get_all_documents(user_id)
            binary_storage.write_binary_db(_user_binary_path(user_id), all_docs)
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
    try:
        user_id = session["user_id"]
        username = session["username"]
        data = request.get_json(silent=True) or {}
        fmt = (data.get("format") or "txt").lower().strip()
        title = data.get("title") or "DocuPulse IR - Complete User Report"
        query = (data.get("query") or "").strip()
        client_results = data.get("results") or []

        # Always read authoritative corpus & metadata directly from PostgreSQL
        # so exports can NEVER be empty due to client-side timing/races.
        db_docs = db.get_all_documents(user_id)
        stats = db.get_analytics(user_id)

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

        # Include any unsaved single summary passed by the client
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
            "binary_format": "IRDB01",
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

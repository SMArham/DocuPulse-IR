# DocuPulse IR

![Python](https://img.shields.io/badge/Python-3.13-2563EB?style=flat-square&logo=python&logoColor=white)
![Flask](https://img.shields.io/badge/Flask-3.x-1E293B?style=flat-square&logo=flask&logoColor=white)
![Storage](https://img.shields.io/badge/Storage-RAM%20%2B%20Local%20Binary%20(.bin)-0D9488?style=flat-square)
![License: MIT](https://img.shields.io/badge/License-MIT-2563EB?style=flat-square)

**DocuPulse IR** is a **local-first Information Retrieval (IR)** web application built for **Advanced Database Systems — Project 10: Document Searching Using Keywords and Summaries** *(Chapters 25 & 27: Information Retrieval and Document Storage)*.

All indexing, searching, summarization, analytics, and report generation run **100% locally on your computer** using an **in-memory RAM cache (`_RAM_CACHE`)** backed by **custom binary files on hard disk** — with **zero external databases** (no PostgreSQL, no SQLite, no SQL, no `pickle`, no `nltk`, no `scikit-learn`, no `re`, no `python-docx`, no `reportlab`).

> Because all data is stored directly inside your local machine (`data/binary/*.bin`), this application is designed to run locally on `http://127.0.0.1:5000` rather than as a hosted cloud deployment.

---

## What It Does

1. **Collects & Indexes Plain-Text Documents:** Generate 120 sample computer-science documents across 6 domains, import any local folder of `.txt` files, or upload/paste individual documents (up to 5 MB).
2. **Extracts Top 5 Keywords:** Computes normalized term frequency and smoothed TF-IDF weights from scratch, then selects the Top 5 keywords per document using custom recursive Merge Sort.
3. **Generates First-Sentence Summaries:** Uses a manual character boundary scanner to extract each document's opening sentence (`.`, `!`, or `?`).
4. **Stores Everything in Custom Binary Files + RAM:** Loads data into `_RAM_CACHE` on startup for fast reads and atomically persists updates (`temp file → flush → fsync → os.replace`) to three custom binary files with 6-byte magic headers and 4-byte big-endian length-prefixed UTF-8 strings.
5. **Fast Sorted Keyword Search:** Keeps `inverted_index.bin` sorted by `(user_id, keyword)` so searches run iterative **Binary Search `O(log K)`** and rank matches descending via Merge Sort.
6. **512-Byte Spanned Block Inspector:** Maps variable-length records across 512-byte logical blocks (`B0 [0x000000]`, `B1 [0x000200]`, ...) with exact byte offsets, utilization percentages, and direct `f.seek()` Hex + ASCII lookup.
7. **Analytics & Multi-Format Exports:** Displays KPI cards, keyword frequency and TF-IDF bar charts, 10-per-page pagination, and exports reports in **`.docx`**, **`.pdf`**, **`.txt`**, and **`.csv`**.

---

## System Architecture

```text
Web Browser (HTML5 / CSS3 / Vanilla JS)
   │  HTTP / JSON API + Native Save-As File Picker
   ▼
Flask Server (Python — http://127.0.0.1:5000)
   ├── app.py               # Routes, 30-day sessions, validation & error handlers
   ├── ir_engine.py         # ASCII tokenizer, stop-word filter, summary, TF-IDF, Merge Sort
   ├── corpus_generator.py  # 120-doc generator & local .txt folder loader
   ├── exporters.py         # Pure-Python DOCX (OOXML), PDF 1.4, TXT & CSV builders
   └── binary_storage.py    # _RAM_CACHE + threading.Lock() + Binary Search O(log K)
           │
           ▼
Local Disk Storage (data/ — auto-created on first run, gitignored)
├── .secret_key                    # Auto-generated Flask session signing key
├── binary/                        # Authoritative custom binary storage (ZERO DBMS)
│   ├── users.bin                  # Magic: IRUS01 — salted PBKDF2-SHA256 accounts
│   ├── documents.bin              # Magic: IRDB01 — spanned 512B blocks & metadata
│   └── inverted_index.bin         # Magic: IRIX01 — Merge-Sorted postings + block pointers
└── reports/                       # Auto-updated human-readable inspection views
    ├── binary_report.txt          # File summary, 512B block map, pointers & records
    └── hex_preview.txt            # Formatted 16-byte Hex + ASCII dump of .bin files
```

---

## How to Run Locally

### Prerequisites
- Python 3.10 or higher

### Steps

1. **Clone the repository**
   ```bash
   git clone https://github.com/SMArham/DocuPulse-IR.git
   cd DocuPulse-IR
   ```

2. **Install the single dependency**
   ```bash
   pip install -r requirements.txt
   ```
   *(Only `Flask>=3.0` is required — all IR, binary storage, and export features use the Python standard library.)*

3. **Start the local server**
   ```bash
   python app.py
   ```

4. **Open in your browser**
   Go to `http://127.0.0.1:5000`.

### Quick Walkthrough After Opening
1. **Sign Up** to create your private local account (includes a 4-slide quick tour).
2. Click **Generate 120 Docs** (or paste a local folder path containing `.txt` files and click **Index Folder**).
3. Use the **Search** tab to query keywords (e.g., `software`, `databases`, `cloud`, `retrieval`).
4. Use **Summarize** to paste text or upload a `.txt` file and auto-save it to your binary files.
5. Check **Documents** (10/page pagination) and **Analytics** (live KPIs & bar charts).
6. Open **Index & Binary** to inspect magic headers, the **512 B Block Address Map**, sorted postings, and **Seek Block** (`0x000000`, `B0`, or `doc_001`).
7. Click **Export** in the top bar to save a metadata-rich `.docx`, `.pdf`, `.txt`, or `.csv` report.

> All data stays on your PC in `data/binary/*.bin`. Stopping and restarting `python app.py` reloads everything cleanly from disk back into RAM.

---

## Project Structure

```text
DocuPulse-IR/
├── app.py                # Flask server, sessions, API routes & JSON error handlers
├── binary_storage.py     # RAM cache + custom .bin storage + Binary Search + reports
├── ir_engine.py          # Character tokenizer, summary scanner, TF-IDF & Merge Sort
├── corpus_generator.py   # 120-document generator & local .txt folder loader
├── exporters.py          # Custom DOCX, PDF 1.4, TXT & CSV report builders
├── requirements.txt      # Single dependency: Flask>=3.0
├── templates/
│   └── index.html        # Auth screen, 5-tab workspace, onboarding tour & export modal
└── static/
    ├── favicon.svg       # Application favicon
    ├── style.css         # Responsive light-theme styles
    └── app.js            # Client logic, pagination, binary inspector & Save-As
```

---

## REST API Reference

| Method | Route | Description |
| :--- | :--- | :--- |
| `GET` | `/` | Render authentication & dashboard interface |
| `GET` | `/api/auth/me` | Check active user session |
| `POST` | `/api/auth/register` | Register account in `users.bin` |
| `POST` | `/api/auth/login` | Authenticate against `users.bin` |
| `POST` | `/api/auth/logout` | Clear active session |
| `POST` | `/api/generate` | Generate & index 120 CS documents into `.bin` |
| `POST` | `/api/index-folder` | Index all `.txt` files from a local folder path |
| `GET` | `/api/search?q=<terms>` | Ranked search via Binary Search on `inverted_index.bin` |
| `POST` | `/api/summarize` | Summarize text / `.txt` upload & save to `.bin` |
| `GET` | `/api/documents` | List current user's stored documents |
| `DELETE` | `/api/documents/<doc_id>` | Delete a document & update binary index |
| `GET` | `/api/analytics` | KPI totals & bar chart datasets |
| `GET` | `/api/index` | Sorted inverted index with logical block pointers |
| `GET` | `/api/binary` | Binary file metadata, hex headers, 512 B block map & records |
| `GET` | `/api/binary/block?q=<key>` | Direct `f.seek()` lookup with Hex + ASCII dump |
| `POST` | `/api/export` | Stream DOCX, PDF, TXT, or CSV report |

---

## Security & Privacy

- Passwords are stored as salted **`PBKDF2-HMAC-SHA256`** hashes (100,000 iterations) and verified in constant time with `hmac.compare_digest()`.
- All user data is strictly isolated by `user_id` across every endpoint and binary file.
- File uploads are restricted to `.txt` files (max 5 MB) with filename sanitization against path traversal.
- Runtime files (`data/`, `.secret_key`, `*.bin`), environment files (`.env`), and local submission packages are excluded via `.gitignore` so no sensitive information is ever committed.

---

## Authors & License

Built for **Advanced Database Systems (Project 10)** by **Syed M. Arham** and **Syed Maaz Ahmed**.  
Released under the [MIT License](LICENSE).

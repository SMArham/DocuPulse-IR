# DocuPulse IR

![Python](https://img.shields.io/badge/Python-3.13-2563EB?style=flat-square&logo=python&logoColor=white)
![Flask](https://img.shields.io/badge/Flask-3.x-1E293B?style=flat-square&logo=flask&logoColor=white)
![Storage](https://img.shields.io/badge/Storage-Custom%20Binary%20(.bin)-0D9488?style=flat-square)
![License: MIT](https://img.shields.io/badge/License-MIT-2563EB?style=flat-square)

A full-stack **Information Retrieval (IR)** web application for indexing, searching, summarizing, analyzing, and exporting plain-text documents — powered by **100% local custom binary files** (`users.bin`, `documents.bin`, `inverted_index.bin`) and **pure Python algorithms** with **zero external databases** (no PostgreSQL, no SQL, no `pickle`, no `nltk`, no `scikit-learn`, no `re`, no `python-docx`, no `reportlab`).

> Looking for the cloud PostgreSQL (Neon) + Vercel edition? Check the [`postgres-version`](../../tree/postgres-version) branch.

---

## Architecture

```text
Browser (HTML / CSS / Vanilla JS)
   │  REST API + OS Save-As File Picker
   ▼
Flask Backend (Python — Localhost)
   ├── ir_engine.py       (ASCII Tokenizer, Stop-Word Filter, TF-IDF, Merge Sort)
   ├── binary_storage.py  (Custom .bin DB + Atomic Writes + Binary Search O(log K))
   ├── corpus_generator.py (120-doc generator & local .txt folder loader)
   └── exporters.py       (Custom DOCX, PDF 1.4, TXT, CSV builders)
        │
        ▼
```text
Local Storage Layout (data/ — auto-created on first run)
├── .secret_key                    # Flask session cookie signing key
├── binary/                        # PRIMARY SOURCE OF TRUTH (custom binary engine)
│   ├── users.bin                  # Magic: IRUS01 — accounts & PBKDF2-SHA256 hashes
│   ├── documents.bin              # Magic: IRDB01 — spanned 512B blocks & metadata
│   └── inverted_index.bin         # Magic: IRIX01 — Merge-Sorted postings (Binary Search)
├── docupulse.db                   # Auto-synced browsable SQLite snapshot (hashes masked)
└── reports/                       # Auto-generated human-readable views (no CLI needed)
    ├── binary_report.txt          # Files, 512B block map, pointers, bytes & records
    └── hex_preview.txt            # Formatted 16-byte Hex + ASCII dump of all .bin files
```

---

## Core Features

- **100% Local Binary Database (Atomic & Thread-Safe):**
  - 3 custom length-prefixed binary files with 6-byte magic headers (`IRUS01`, `IRDB01`, `IRIX01`)
  - Written atomically (`temp file → os.replace`) with `threading.Lock()`
  - **Binary Table Inspector** UI showing file metadata, hex magic headers, decoded `documents.bin` records with exact **byte offsets & record sizes**, and sorted postings
- **Per-User Auth & Strict Isolation:** Salted `PBKDF2-HMAC-SHA256` password hashing stored in `users.bin` with persistent 30-day HTTP-only sessions (signing key persisted in `data/.secret_key`). Every document, keyword, chart, binary record, and export is isolated per user.
- **Custom IR Engine:**
  - Character-level ASCII tokenization (`'a' <= ch <= 'z'`)
  - Stop-word & short-token (`< 3` chars) filtering
  - First-sentence boundary summary scanner (`.`, `!`, `?`)
  - Manual smoothed TF-IDF scoring: `TF = count / total`, `IDF = ln((N + 1) / (df + 1)) + 1.0`
  - Recursive Merge Sort for Top 5 keyword selection, sorted index building, and query ranking
  - Iterative **Binary Search (`O(log K)`)** on sorted `inverted_index.bin`
- **Search, Pagination & Visual Analytics:**
  - Ranked search with keyword highlighting, quick-search suggestion chips, and inline relative relevance bars
  - 10-per-page pagination on **Documents**, **Decoded Binary Records**, and **Inverted Index** tables
  - Pure HTML/CSS KPI cards & bar charts (**Top 10 Keywords** & **Highest TF-IDF Terms**)
  - First-time **4-slide onboarding tour** shown once on sign up
- **Metadata-Rich Multi-Format Exports:** One-click topbar export in **`.docx`**, **`.pdf`**, **`.txt`**, and **`.csv`** with full report metadata and native folder selection via `showSaveFilePicker()`.

---

## Project Structure

```text
DocuPulse-IR/
├── app.py                # Flask server, sessions, API routes & error handlers
├── binary_storage.py     # Pure binary DB engine (users/docs/index .bin + Binary Search)
├── ir_engine.py          # Custom tokenizer, summary scanner, TF-IDF & Merge Sort
├── corpus_generator.py   # 120-doc in-memory generator & local .txt folder loader
├── exporters.py          # Custom DOCX, PDF 1.4, TXT & CSV report builders
├── requirements.txt      # Single dependency: Flask
├── templates/
│   └── index.html        # Split-screen auth, 5-tab dashboard, tour & export modals
└── static/
    ├── favicon.svg       # App favicon
    ├── style.css         # Responsive 3-color soft light theme
    └── app.js            # Fetch client, pagination, binary tables, charts & Save-As
```

---

## Quick Start

1. **Install the only dependency**
   ```bash
   pip install -r requirements.txt
   ```

2. **Run locally**
   ```bash
   python app.py
   ```

3. Open **`http://127.0.0.1:5000`**, create an account, click **Generate 120 Docs**, and explore **Search**, **Summarize**, **Documents**, **Analytics**, **Index & Binary**, and **Export**. All data persists locally in `data/*.bin`.

---

## API Reference

| Method | Route | Description |
| :--- | :--- | :--- |
| `GET` | `/` | Render login & dashboard interface |
| `GET` | `/api/auth/me` | Check active session |
| `POST` | `/api/auth/register` | Create user in `users.bin` |
| `POST` | `/api/auth/login` | Authenticate against `users.bin` |
| `POST` | `/api/auth/logout` | Clear session |
| `POST` | `/api/generate` | Generate & index 120 sample documents into `.bin` |
| `POST` | `/api/index-folder` | Index a custom local folder of `.txt` files |
| `GET` | `/api/search?q=<terms>` | Ranked search via Binary Search on `inverted_index.bin` |
| `POST` | `/api/summarize` | Summarize text or `.txt` file & save to `.bin` |
| `GET` | `/api/documents` | List current user's documents |
| `DELETE` | `/api/documents/<doc_id>` | Delete a document & rebuild index |
| `GET` | `/api/analytics` | KPI stats & bar chart datasets |
| `GET` | `/api/index` | Sorted inverted index postings |
| `GET` | `/api/binary` | Binary file metadata, hex headers & byte offsets |
| `POST` | `/api/export` | Stream styled DOCX, PDF, TXT, or CSV report |

---

## Authors & License

Built for **Advanced Database Systems (Project 10)** by **Syed M. Arham** and **Syed Maaz Ahmed**.  
Released under the [MIT License](LICENSE).

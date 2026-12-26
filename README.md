# DocuPulse IR

![Python](https://img.shields.io/badge/Python-3.13-2563EB?style=flat-square&logo=python&logoColor=white)
![Flask](https://img.shields.io/badge/Flask-3.x-1E293B?style=flat-square&logo=flask&logoColor=white)
![PostgreSQL](https://img.shields.io/badge/PostgreSQL-B--Tree%20Index-0D9488?style=flat-square&logo=postgresql&logoColor=white)
![Deployed on Vercel](https://img.shields.io/badge/Vercel-Live%20Demo-1E293B?style=flat-square&logo=vercel&logoColor=white)
![License: MIT](https://img.shields.io/badge/License-MIT-2563EB?style=flat-square)

A full-stack **Information Retrieval (IR)** web application for indexing, searching, summarizing, analyzing, and exporting plain-text documents — built with **Flask**, **PostgreSQL**, a custom binary storage format (`IRDB01`), and **pure Python algorithms** without external NLP, regex, or document-export libraries.

**Live Demo:** https://docupulse-ir.vercel.app

---

## Architecture

```text
Browser (HTML / CSS / Vanilla JS)
   │  REST API + OS Save-As File Picker
   ▼
Flask Backend (Python on Vercel / Local)
   ├── Custom IR Engine      (ASCII Tokenizer, Stop-Word Filter, TF-IDF, Merge Sort)
   ├── Binary Serializer     (IRDB01 header + 4-byte length-prefixed UTF-8)
   ├── Custom File Builders  (DOCX, PDF 1.4, TXT, CSV — zero export libraries)
   └── PostgreSQL Layer      (PBKDF2-SHA256 Auth + B-Tree Inverted Index)
```

---

## Core Features

- **Per-User Authentication & Data Isolation:** Sign up / login with salted `PBKDF2-HMAC-SHA256` password hashing and persistent 30-day HTTP-only sessions. Every query, summary, document, chart, binary index, and export is strictly scoped to the signed-in user.
- **Corpus Generation & Text Summarization:** Generate 120 multi-sentence sample documents across 6 CS domains in one click, index a local `.txt` folder, or upload/paste any `.txt` document to extract its first-sentence summary and Top 5 keywords.
- **Custom IR Engine (No External NLP/Regex Libraries):**
  - Character-level ASCII tokenization (`'a' <= ch <= 'z'`)
  - Stop-word and short-token (`< 3` chars) filtering
  - First-sentence boundary summary scanner (`.`, `!`, `?`)
  - Manual smoothed TF-IDF scoring: `TF = count / total`, `IDF = ln((N + 1) / (df + 1)) + 1.0`
  - Recursive Merge Sort for keyword selection and multi-term query ranking
- **PostgreSQL B-Tree Inverted Index & Binary Persistence:** Normalized `users`, `documents`, and `inverted_index` tables with composite foreign keys (`ON DELETE CASCADE`) and a composite B-Tree index `idx_inverted_keyword(user_id, keyword)`, paired with a custom `IRDB01` binary index file.
- **Search, Pagination & Visual Analytics:**
  - Ranked search results with highlighted keywords, quick-search suggestion chips, and inline relative relevance bars
  - 10-per-page pagination on both **Documents** and **Inverted Index & Binary** tabs
  - Pure HTML/CSS KPI cards and bar charts (**Top 10 Frequent Keywords** & **Highest TF-IDF Terms**)
  - First-time **4-slide onboarding tour** shown once on sign up
  - Responsive 3-color light theme with a no-scroll split-screen login page
- **Metadata-Rich Multi-Format Exports:** One-click topbar export backed directly by PostgreSQL in **`.docx`**, **`.pdf`**, **`.txt`**, and **`.csv`**, complete with report metadata (account, timestamp, query, totals, binary format) and native folder selection via `showSaveFilePicker()`.

---

## Project Structure

```text
DocuPulse-IR/
├── app.py                # Flask server, sessions, API routes & error handlers
├── db.py                 # PostgreSQL connection, auth, bulk inserts & B-Tree queries
├── ir_engine.py          # Custom tokenizer, summary scanner, TF-IDF & Merge Sort
├── binary_storage.py     # Custom IRDB01 binary file serializer/deserializer
├── corpus_generator.py   # 120-doc in-memory generator & local .txt folder loader
├── exporters.py          # Custom DOCX, PDF 1.4, TXT & CSV report builders
├── schema.sql            # Canonical PostgreSQL schema & B-Tree index DDL
├── requirements.txt      # Python dependencies (Flask, psycopg2-binary)
├── vercel.json           # Vercel Python deployment configuration
├── .env.example          # Environment variable template (no real secrets)
├── templates/
│   └── index.html        # Split-screen auth, 5-tab dashboard, tour & export modals
└── static/
    ├── favicon.svg       # App favicon
    ├── style.css         # Responsive 3-color soft light theme
    └── app.js            # Fetch client, pagination, bar charts & Save-As picker
```

---

## Quick Start (Local)

1. **Install dependencies**
   ```bash
   pip install -r requirements.txt
   ```

2. **Create a PostgreSQL database**
   Create a database (e.g. via pgAdmin) and optionally run `schema.sql` — tables and indexes are also created automatically on first request.

3. **Configure environment variables**
   Copy `.env.example` to `.env` and fill in your own credentials:
   ```env
   PG_HOST=localhost
   PG_PORT=5432
   PG_DB=your_database_name
   PG_USER=your_db_user
   PG_PASSWORD=your_db_password
   FLASK_SECRET_KEY=replace_with_a_long_random_secret
   ```
   *(Alternatively, set a single `DATABASE_URL=postgresql://...` for a cloud PostgreSQL database.)*

4. **Run the server**
   ```bash
   python app.py
   ```
   Open `http://127.0.0.1:5000`.

---

## Deploy on Vercel

1. Import this repository into [Vercel](https://vercel.com).
2. Provision a cloud PostgreSQL database (e.g. Neon or Supabase).
3. Add these **Environment Variables** in Vercel Project Settings:
   - `DATABASE_URL` — your cloud PostgreSQL connection string (`postgresql://...?sslmode=require`)
   - `FLASK_SECRET_KEY` — a long random string (`python -c "import secrets; print(secrets.token_hex(24))"`)
4. Deploy — `vercel.json` serves the Flask app and static assets automatically.

> **Note:** On serverless cloud hosting, local desktop folder paths cannot be read by the server. Use **Generate 120 Docs** or upload `.txt` files directly in the **Summarize** tab.

---

## API Reference

| Method | Route | Description |
| :--- | :--- | :--- |
| `GET` | `/` | Render login & dashboard interface |
| `GET` | `/api/auth/me` | Check active session |
| `POST` | `/api/auth/register` | Create user account |
| `POST` | `/api/auth/login` | Sign in and start persistent session |
| `POST` | `/api/auth/logout` | Sign out and clear session |
| `POST` | `/api/generate` | Generate & index 120 sample documents |
| `POST` | `/api/index-folder` | Index a local folder of `.txt` files |
| `GET` | `/api/search?q=<terms>` | Ranked search via B-Tree inverted index |
| `POST` | `/api/summarize` | Summarize text or uploaded `.txt` file |
| `GET` | `/api/documents` | List current user's documents |
| `DELETE` | `/api/documents/<doc_id>` | Delete a document & cascade its postings |
| `GET` | `/api/analytics` | Corpus KPI stats & bar chart datasets |
| `GET` | `/api/index` | Inspect inverted index postings lists |
| `GET` | `/api/binary` | Inspect `IRDB01` binary index metadata |
| `POST` | `/api/export` | Generate & stream DOCX, PDF, TXT, or CSV report |

---

## Authors & License

Built for **Advanced Database Systems (Project 10)** by **Syed M. Arham** and **Syed Maaz Ahmed**.  
Released under the [MIT License](LICENSE).

# DocuPulse IR — Document Searching Using Keywords & Summaries

**Course:** Advanced Database Systems (Project 10)  
**Group Members:** Syed M. Arham (0124-0124) & Syed Maaz Ahmed (0124-0150)

DocuPulse IR is a full-stack Information Retrieval (IR) web application built with **Flask**, **PostgreSQL**, a **custom binary storage file (`ir_database.bin`)**, and **100% custom Python IR & export algorithms** (without `nltk`, `scikit-learn`, `re`, `pickle`, `collections`, `python-docx`, or `reportlab`).

---

## Key Features

- **Multi-User Authentication & Isolation:** Sign Up / Login with PBKDF2-HMAC-SHA256 password hashing (salted). Each user gets isolated PostgreSQL rows (`users`, `documents`, `inverted_index`), a separate `docs/` directory, and a private `ir_database.bin`.
- **120-Document Corpus Generator & Custom Folder Indexing:** Generate 120 multi-sentence `.txt` files across 6 CS domains (`Databases`, `Information Retrieval`, `Cybersecurity`, `AI`, `Cloud Computing`, `Software Engineering`) or index any local `.txt` folder.
- **Custom IR Engine (`ir_engine.py`):**
  - Character-level ASCII tokenization (no regex)
  - Stop-word & short-token (< 3 chars) filtering
  - First-sentence boundary summary extraction (`.`, `!`, `?`)
  - Manual TF-IDF scoring (`TF = count / total`, `IDF = ln((N + 1) / (df + 1)) + 1.0`)
  - Recursive Merge Sort for Top 5 keyword selection & query ranking
- **Dual Persistence:**
  - **PostgreSQL (`adbms project`):** Normalized `documents` and `inverted_index` tables accelerated by a B-Tree index `idx_inverted_keyword(user_id, keyword)`.
  - **Binary File (`ir_database.bin`):** Custom `IRDB01` 6-byte magic header + 4-byte big-endian length-prefixed UTF-8 encoding.
- **Single Text / `.txt` File Summarizer:** Upload a `.txt` file or paste multi-paragraph text to extract its first-sentence summary and Top 5 keywords, with optional saving to PostgreSQL & `ir_database.bin`.
- **Multi-Format Export (OS Folder Picker):** Export reports in **`.docx`** (raw OOXML ZIP), **`.pdf`** (raw PDF 1.4 with `xref` offsets), **`.txt`**, or **`.csv`** using the browser's `showSaveFilePicker()` dialog (with download fallback).
- **Responsive Dark-Mode UI:** Clean mobile-friendly HTML5/CSS3/Vanilla JS interface.

---

## Project Structure

```text
DocuPulse-IR/
├── app.py                  # Flask server, auth guards & REST API routes
├── db.py                   # PostgreSQL connection, PBKDF2 auth & B-Tree queries
├── ir_engine.py            # Custom tokenizer, summary, TF-IDF & Merge Sort
├── binary_storage.py       # Custom IRDB01 binary serializer/deserializer
├── corpus_generator.py     # 120 .txt corpus generator & local folder loader
├── exporters.py            # Custom .docx, .pdf, .txt & .csv builders
├── schema.sql              # PostgreSQL schema & B-Tree index DDL
├── requirements.txt        # Python dependencies (Flask, psycopg2-binary)
├── .env.example            # Environment variable template
├── templates/
│   └── index.html          # Auth screen, 4-tab dashboard & export modal
└── static/
    ├── style.css           # Dark-mode mobile-responsive styles
    └── app.js              # Fetch API, highlighting & Save-As picker
```

---

## Setup & Run Locally

### 1. Install dependencies
```bash
pip install -r requirements.txt
```

### 2. Create PostgreSQL database & schema
Create a database named **`adbms project`** in pgAdmin (PostgreSQL), then run `schema.sql` in the Query Tool (tables are also auto-created on first run).

### 3. Configure `.env`
Copy `.env.example` to `.env` and fill in your PostgreSQL password:
```env
PG_HOST=localhost
PG_PORT=5432
PG_DB=adbms project
PG_USER=postgres
PG_PASSWORD=your_pgadmin_password_here
```

### 4. Start the Flask server
```bash
python app.py
```
Open `http://127.0.0.1:5000` in your browser, create an account, click **Generate 120 Docs**, and start searching, summarizing, inspecting the inverted index/binary file, and exporting reports.

---

## Deploy on Vercel

1. Import this GitHub repository into [Vercel](https://vercel.com).
2. Create a cloud PostgreSQL database (e.g., [Neon](https://neon.tech) or [Supabase](https://supabase.com)) — local `localhost` pgAdmin cannot be reached from Vercel.
3. Add these **Environment Variables** in Vercel Project Settings:
   - `DATABASE_URL` — your cloud PostgreSQL connection string (`postgresql://...?sslmode=require`)
   - `FLASK_SECRET_KEY` — any long random secret string (keeps user sessions consistent across requests)
4. Click **Deploy** — `vercel.json` automatically serves the Flask app and static files, and uses `/tmp/docupulse_data` for writable serverless storage (auto-rebuilding `ir_database.bin` from PostgreSQL on cold starts).

> **Note:** On cloud hosting, local Windows folder paths (like `C:\docs`) cannot be accessed by the server. Use **Generate 120 Docs** or upload `.txt` files in the **Summarize** tab.

---

## API Routes

| Method | Route | Description |
| :--- | :--- | :--- |
| `GET` | `/` | Serve web dashboard & login UI |
| `GET` | `/api/auth/me` | Check current login session |
| `POST` | `/api/auth/register` | Create user account (PBKDF2-SHA256) |
| `POST` | `/api/auth/login` | Authenticate & start session |
| `POST` | `/api/auth/logout` | Clear session |
| `POST` | `/api/generate` | Generate 120 `.txt` docs & build DB + binary index |
| `POST` | `/api/index-folder` | Index a custom local `.txt` folder |
| `GET` | `/api/search?q=<terms>` | Ranked search via PostgreSQL B-Tree inverted index |
| `POST` | `/api/summarize` | Summarize pasted text or uploaded `.txt` file |
| `GET` | `/api/documents` | List current user's stored documents |
| `GET` | `/api/index` | Inspect current user's inverted index postings |
| `GET` | `/api/binary` | Inspect current user's `ir_database.bin` metadata |
| `POST` | `/api/export` | Stream `.docx`, `.pdf`, `.txt`, or `.csv` report |

---

## License

Licensed under the [MIT License](LICENSE).

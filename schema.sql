-- DocuPulse IR (Project 10: Document Searching Using Keywords and Summaries)
-- Run in PostgreSQL (pgAdmin local "adbms project" or cloud Neon/Supabase).
-- Note: db.py also auto-creates these tables safely on first run.

CREATE TABLE IF NOT EXISTS users (
    user_id SERIAL PRIMARY KEY,
    username VARCHAR(120) UNIQUE NOT NULL,
    password_hash TEXT NOT NULL,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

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

CREATE TABLE IF NOT EXISTS inverted_index (
    id SERIAL PRIMARY KEY,
    user_id INTEGER NOT NULL REFERENCES users(user_id) ON DELETE CASCADE,
    keyword VARCHAR(100) NOT NULL,
    doc_id VARCHAR(20) NOT NULL,
    tfidf_score DOUBLE PRECISION NOT NULL,
    FOREIGN KEY (user_id, doc_id) REFERENCES documents(user_id, doc_id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_inverted_keyword
ON inverted_index(user_id, keyword);

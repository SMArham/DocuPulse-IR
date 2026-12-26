#### **COURSE: ADVANCED DATABASE SYSTEMS** 

## **PROJECT PROPOSAL** 

**PROJECT 10** 

# **Document Searching Using Keywords and Summaries** 

#### **SUBMITTED BY (GROUP MEMBERS)** 

|**S. No.**|**Student Name**|**Odoo ID / Registration ID**|
|---|---|---|
|01|**Syed M. Arham**|**0124-0124**|
|02|**Syed Maaz Ahmed**|**0124-0150**|



|**Course Title**|Advanced Database Systems|
|---|---|
|**Frontend (GUI)**|HTML5, CSS3, Vanilla JavaScript (with Directory &<br>Format Export Picker)|
|**Backend Framework**|Python 3 with Flask Micro-Framework + Custom IR &<br>Export Algorithms|
|**Database & Storage**|PostgreSQL (Relational Tables + B-Tree Index) &<br>Binary File (ir_database.bin)|
|**Submission Date**|November 19, 2026|



Advanced Database Systems  |  Project 10: Document Searching Using Keywords and Summaries 

Syed M. Arham (0124-0124)  •  Syed Maaz Ahmed (0124-0150)  •  Flask + PostgreSQL + Custom IR Engine 

Advanced Database Systems  |  Project 10: Document Searching Using Keywords and Summaries 

### **1.  Project Purpose & Problem Statement** 

As digital repositories expand across academic, corporate, and research environments, the vast majority of organizational knowledge resides inside unstructured plain-text documents. Unlike structured relational tables with predefined columns, raw text files lack native queryable attributes. Performing a linear, sequential scan across hundreds of text files for every user query incurs high I/O overhead (O(N × M) time complexity) and forces users to open entire documents manually just to determine relevance. 

The primary purpose of this project is to build a full-stack Information Retrieval (IR) and Document Storage web application that converts a raw collection of at least 100 unstructured text documents into an indexed, searchable, and summarized knowledge base. Grounded in Chapters 25 and 27 of Fundamentals of Database Systems, the system extracts representative document surrogates (Top 5 TF-IDF keywords and first-sentence summaries), stores records in both a raw binary file and a PostgreSQL database, serves ranked search results through a Flask-powered web interface, and enables users to export reports in multiple file formats (.docx, .pdf, .txt, .csv) directly into any chosen local directory. 

##### **Core Value Proposition** 

Rather than scanning full text files on every search, the system pre-computes each document's Top 5 keywords via custom TF-IDF scoring and extracts its opening sentence as a summary. Users can query via Flask REST APIs, inspect relevance scores, and save exported reports to any chosen folder in Word, PDF, Text, or CSV format. 

### **2.  System Architecture, Flask Role & Libraries Used** 

The application adopts a 3-Tier Web Architecture separating the browser-based presentation layer, the Python Flask application layer containing custom IR algorithms, and the PostgreSQL + binary storage persistence layer. 

|**Architecture Layer**|**Technologies / Libraries**|**Role & Justification**|
|---|---|---|
|**Frontend (Web GUI)**|HTML5, CSS3, Vanilla JavaScript<br>(Fetch API + File System Access API)|Renders the interactive 3-tab web<br>dashboard, sends asynchronous<br>HTTP requests to Flask, highlights<br>matched keywords, and opens an<br>OS directory picker for saving<br>exported files.|
|**Backend Web Framework**|Python 3 with Flask (Flask,<br>render_template, request, jsonify,<br>Response)|Acts as the central web server and<br>API router—handling GET/POST<br>routes, receiving search queries,<br>invoking custom IR functions, and<br>streaming downloadable files back<br>to the browser.|



Syed M. Arham (0124-0124)  •  Syed Maaz Ahmed (0124-0150)  •  Flask + PostgreSQL + Custom IR Engine 

Advanced Database Systems  |  Project 10: Document Searching Using Keywords and Summaries 

|**Custom Core Algorithms**|100% Custom Python Logic (No nltk,<br>scikit-learn, re, pickle, or<br>collections)|Implements character-level<br>tokenization, stop-word filtering,<br>first-sentence summary extraction,<br>manual TF-IDF scoring, recursive<br>Merge Sort, binary serialization, and<br>raw DOCX/PDF builders.|
|---|---|---|
|**Database & Persistent Storage**|PostgreSQL + Custom Binary File<br>(ir_database.bin)|Stores normalized document<br>records and postings lists in<br>PostgreSQL accelerated by a B-Tree<br>index, while simultaneously<br>maintaining a length-prefixed<br>binary file.|



#### **How Flask Works in This Application** 

Flask serves as the lightweight Python web controller bridging the browser GUI with our custom Information Retrieval engine and PostgreSQL database. Rather than writing low-level TCP socket parsing manually, Flask cleanly maps URL routes to Python functions: 

- **Route 1 — GET / (GUI Delivery):** When the user opens http://127.0.0.1:5000 in a browser, Flask serves the index.html interface. 

- **Route 2 — GET /api/search?q=<keywords> (Ranked Retrieval):** Flask extracts the query string via request.args.get('q'), passes it to our custom tokenizer and PostgreSQL inverted-index search engine, and returns ranked JSON results using jsonify(). 

- **Route 3 — GET /api/documents & GET /api/index (Corpus & Index Inspection):** Fetches all stored document summaries and inverted-index postings lists from PostgreSQL so users can inspect how keywords map to Document IDs. 

- **Route 4 — POST /api/generate & POST /api/index-folder (Corpus Ingestion):** Triggers the 120-document generator or indexes a custom local folder of .txt files into both ir_database.bin and PostgreSQL. 

- **Route 5 — POST /api/export (Multi-Format File Streaming):** Receives the user's chosen extension (.docx, .pdf, .txt, or .csv) via request.get_json(), generates the file bytes using our custom Python builders, and returns a binary Response with Content-Disposition attachment headers so the browser's directory picker can save it to the user's chosen folder. 

### **3.  End-to-End Working Mechanism (7-Stage Pipeline)** 

- **Stage 1 — Document Collection (100+ Text Files):** The system ensures a corpus of at least 100 documents by generating 120 distinct multi-sentence .txt files (doc_001.txt to doc_120.txt) across six CS domains (Databases, Information Retrieval, Cybersecurity, AI, Cloud Computing, and Software Engineering), while also supporting custom .txt folders. 

- **Stage 2 — Custom Tokenization & Stop-Word Filtering:** Each document is scanned character-by-character using a manual ASCII loop ('a' <= ch <= 'z') without regular expressions. Words shorter than 3 letters and common stop words ('the', 'and', 'with', etc.) are eliminated. 

Syed M. Arham (0124-0124)  •  Syed Maaz Ahmed (0124-0150)  •  Flask + PostgreSQL + Custom IR Engine 

Advanced Database Systems  |  Project 10: Document Searching Using Keywords and Summaries 

- **Stage 3 — Automatic First-Sentence Summarization:** A manual boundary scanner extracts characters from the beginning of the cleaned text up to the first terminal punctuation mark ('.', '!', or '?'), creating a concise summary for every document. 

- **Stage 4 — TF-IDF Keyword Extraction (Top 5 Terms):** For each term t in document d across N total documents, the engine computes TF(t, d) = count(t, d) / total_terms(d) and smoothed IDF(t) = ln((N + 1) / (df(t) + 1)) + 1.0. A custom recursive Merge Sort ranks terms by TF × IDF descending and extracts the Top 5 keywords. 

- **Stage 5 — Dual Persistence (Binary File & PostgreSQL):** Extracted doc_id, filename, summary, and Top 5 keywords are written to ir_database.bin using a 6-byte magic header ('IRDB01') and 4-byte length-prefixed binary encoding. Simultaneously, Flask persists the structured records into PostgreSQL's documents and inverted_index tables. 

- **Stage 6 — Indexed Keyword Search & Ranked Display:** PostgreSQL uses a B-Tree index (idx_inverted_keyword) on the inverted_index table to retrieve matching document postings rapidly. Multiword queries aggregate TF-IDF scores, rank results via Merge Sort, and display summaries with highlighted matches. 

- **Stage 7 — Format Selection & Directory Export (iLovePDF-Style):** Clicking 'Download / Export' opens an interactive modal allowing the user to pick Word (.docx), PDF (.pdf), Plain Text (.txt), or CSV (.csv). Flask streams the generated file to JavaScript's showSaveFilePicker() API, opening the native OS Save-As dialog so the user chooses the exact target folder. 

### **4.  PostgreSQL Schema & Requirement Mapping** 

To support relational integrity and sub-linear keyword lookup, PostgreSQL stores data across two normalized tables linked by doc_id and indexed on keyword: 

- **Table 1 — documents (doc_id VARCHAR(20) PRIMARY KEY, filename, filepath, keywords, summary):** Stores each document's unique identifier, file location, comma-separated Top 5 TF-IDF keywords, and first-sentence summary. 

- **Table 2 — inverted_index (id SERIAL PRIMARY KEY, keyword, doc_id REFERENCES documents, tfidf_score):** Maps every extracted keyword to its corresponding document IDs and TF-IDF weights, accelerated by CREATE INDEX idx_inverted_keyword ON inverted_index(keyword). 

|**Project Requirement**|**Implementation in Our System**|**Textbook Concept (Ch. 25 & 27)**|
|---|---|---|
|**1. Collect at least 100 text**|Auto-generates 120 multi-|Document Corpus & Unstructured|
|**documents**|sentence .txt files across 6 CS<br>domains + custom folder indexing.|Text Storage|
|**2. Extract Top 5 keywords via TF-**<br>**IDF**|Custom TF-IDF scorer + recursive<br>Merge Sort selecting top 5<br>discriminative terms per file.|Term Weighting & Automatic<br>Feature Extraction|



Syed M. Arham (0124-0124)  •  Syed Maaz Ahmed (0124-0150)  •  Flask + PostgreSQL + Custom IR Engine 

Advanced Database Systems  |  Project 10: Document Searching Using Keywords and Summaries 

|**3. Generate summary using first**<br>**sentence**|Manual character boundary scanner<br>extracting the opening sentence of<br>each file.|Document Surrogate Generation|
|---|---|---|
|**4. Store IDs, keywords &**<br>**summaries in binary file**|Custom binary serializer writing<br>IRDB01 header & 4-byte length-<br>prefixed records to ir_database.bin.|Persistent Binary File Organization|
|**5. Create an index for keyword**<br>**searching**|PostgreSQL inverted_index table<br>with B-Tree index + Flask Inverted<br>Index Inspector view.|Inverted Index & Postings Lists|
|**6. Display relevant documents for**<br>**search terms**|Ranked HTML/JS table sorted by<br>cumulative TF-IDF score + keyword<br>highlighting + directory export.|Ranked Information Retrieval &<br>Relevance Scoring|



### **5.  Expected Outcomes & Conclusion** 

By integrating a responsive HTML/CSS/JavaScript frontend, a clean Python Flask routing layer, transparent custom IR and file-export algorithms, binary file persistence, and PostgreSQL B-Tree inverted indexing, the proposed application fulfills every academic and technical requirement of Project 10. It demonstrates how theoretical information retrieval concepts from Chapters 25 and 27 translate into a practical, user-friendly search and document management system. 

Syed M. Arham (0124-0124)  •  Syed Maaz Ahmed (0124-0150)  •  Flask + PostgreSQL + Custom IR Engine 


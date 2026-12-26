"""
Custom Information Retrieval (IR) Engine — 100% pure Python.
No external IR/NLP/regex/collections libraries (no nltk, scikit-learn, re, pickle, collections).
Implements:
  - Character-level ASCII tokenization
  - Stop-word & short-token filtering
  - First-sentence boundary summary extraction
  - Manual TF-IDF scoring
  - Recursive Merge Sort
"""

import math

STOP_WORDS = {
    "the", "and", "for", "with", "that", "this", "from", "are", "was", "were",
    "have", "has", "had", "not", "but", "can", "will", "would", "could",
    "should", "into", "their", "there", "these", "those", "they", "them",
    "then", "than", "when", "where", "which", "while", "who", "whom", "what",
    "how", "why", "all", "any", "both", "each", "few", "more", "most", "other",
    "some", "such", "only", "own", "same", "too", "very", "just", "also",
    "about", "above", "after", "again", "against", "between", "during",
    "before", "below", "through", "under", "over", "its", "our", "out",
    "off", "one", "two", "may", "might", "must", "shall", "being", "been",
    "does", "did", "doing", "her", "him", "his", "she", "you", "your",
    "use", "used", "using", "via", "per", "well", "many", "much",
}


def to_lowercase_ascii(text):
    """Convert uppercase ASCII characters A-Z to a-z manually."""
    chars = []
    for ch in text:
        code = ord(ch)
        if 65 <= code <= 90:
            chars.append(chr(code + 32))
        else:
            chars.append(ch)
    return "".join(chars)


def tokenize(text):
    """
    Character-by-character tokenizer without regular expressions.
    Extracts contiguous lowercase alphabetic sequences ('a' <= ch <= 'z').
    """
    lowered = to_lowercase_ascii(text)
    tokens = []
    current = []

    for ch in lowered:
        if "a" <= ch <= "z":
            current.append(ch)
        else:
            if len(current) > 0:
                tokens.append("".join(current))
                current = []

    if len(current) > 0:
        tokens.append("".join(current))

    return tokens


def filter_tokens(tokens):
    """Remove tokens shorter than 3 characters and common stop words."""
    filtered = []
    for tok in tokens:
        if len(tok) >= 3 and tok not in STOP_WORDS:
            filtered.append(tok)
    return filtered


def extract_summary(text):
    """
    Manual character boundary scanner extracting the opening sentence
    up to the first terminal punctuation mark ('.', '!', or '?').
    Collapses internal newlines/extra spaces cleanly.
    """
    if not text:
        return ""

    # Trim leading whitespace manually
    start = 0
    n = len(text)
    while start < n and text[start] in (" ", "\t", "\r", "\n"):
        start += 1

    if start >= n:
        return ""

    summary_chars = []
    prev_space = False

    for i in range(start, n):
        ch = text[i]
        if ch in ("\r", "\n", "\t", " "):
            if not prev_space:
                summary_chars.append(" ")
                prev_space = True
            continue

        prev_space = False
        summary_chars.append(ch)

        if ch in (".", "!", "?"):
            break

    return "".join(summary_chars).strip()


def count_terms(tokens):
    """Manual frequency dictionary without collections.Counter."""
    counts = {}
    for tok in tokens:
        if tok in counts:
            counts[tok] += 1
        else:
            counts[tok] = 1
    return counts


def merge_sort(items, key_index=1, descending=True):
    """
    Custom recursive Merge Sort on a list of tuples/lists.
    Default sorts by index 1 (score) in descending order.
    """
    length = len(items)
    if length <= 1:
        return list(items)

    mid = length // 2
    left = merge_sort(items[:mid], key_index=key_index, descending=descending)
    right = merge_sort(items[mid:], key_index=key_index, descending=descending)

    return _merge(left, right, key_index, descending)


def _merge(left, right, key_index, descending):
    merged = []
    i = 0
    j = 0
    len_l = len(left)
    len_r = len(right)

    while i < len_l and j < len_r:
        if descending:
            take_left = left[i][key_index] >= right[j][key_index]
        else:
            take_left = left[i][key_index] <= right[j][key_index]

        if take_left:
            merged.append(left[i])
            i += 1
        else:
            merged.append(right[j])
            j += 1

    while i < len_l:
        merged.append(left[i])
        i += 1

    while j < len_r:
        merged.append(right[j])
        j += 1

    return merged


def compute_corpus_tfidf(raw_docs):
    """
    Process a list of dicts: [{'doc_id', 'filename', 'filepath', 'text'}, ...]
    Computes:
      - First-sentence summary
      - Filtered tokens & term counts
      - Smoothed IDF(t) = ln((N + 1) / (df(t) + 1)) + 1.0
      - TF(t, d) = count(t, d) / total_terms(d)
      - Top 5 keywords per document via recursive Merge Sort
    Returns (processed_docs, postings_list)
    """
    total_docs = len(raw_docs)
    if total_docs == 0:
        return [], []

    doc_term_data = []
    doc_freq = {}

    for doc in raw_docs:
        text = doc["text"]
        summary = extract_summary(text)
        tokens = filter_tokens(tokenize(text))
        term_counts = count_terms(tokens)

        for term in term_counts:
            if term in doc_freq:
                doc_freq[term] += 1
            else:
                doc_freq[term] = 1

        doc_term_data.append({
            "doc_id": doc["doc_id"],
            "filename": doc["filename"],
            "filepath": doc["filepath"],
            "summary": summary,
            "total_terms": len(tokens),
            "term_counts": term_counts,
        })

    # Precompute smoothed IDF for every term in corpus
    idf_map = {}
    for term, df in doc_freq.items():
        idf_map[term] = math.log((total_docs + 1.0) / (df + 1.0)) + 1.0

    processed_docs = []
    postings = []

    for item in doc_term_data:
        total_terms = item["total_terms"]
        scored_terms = []

        if total_terms > 0:
            for term, count in item["term_counts"].items():
                tf = count / float(total_terms)
                score = tf * idf_map[term]
                scored_terms.append((term, score))

        sorted_terms = merge_sort(scored_terms, key_index=1, descending=True)
        top_5 = sorted_terms[:5]

        keyword_names = [pair[0] for pair in top_5]
        for term, score in top_5:
            postings.append({
                "keyword": term,
                "doc_id": item["doc_id"],
                "tfidf_score": round(score, 6),
            })

        processed_docs.append({
            "doc_id": item["doc_id"],
            "filename": item["filename"],
            "filepath": item["filepath"],
            "keywords": ", ".join(keyword_names),
            "top_keywords": top_5,
            "summary": item["summary"],
        })

    return processed_docs, postings


def summarize_single_text(text, corpus_doc_freq=None, total_corpus_docs=0):
    """
    Summarize an arbitrary single .txt file or pasted multi-paragraph text.
    Extracts first-sentence summary and Top 5 keywords via custom TF-IDF + Merge Sort.
    If corpus_doc_freq is provided, uses corpus IDF; otherwise uses local TF scoring.
    """
    summary = extract_summary(text)
    tokens = filter_tokens(tokenize(text))
    term_counts = count_terms(tokens)
    total_terms = len(tokens)

    scored_terms = []
    if total_terms > 0:
        for term, count in term_counts.items():
            tf = count / float(total_terms)
            if corpus_doc_freq is not None and total_corpus_docs > 0:
                df = corpus_doc_freq.get(term, 0)
                idf = math.log((total_corpus_docs + 1.0) / (df + 1.0)) + 1.0
                score = tf * idf
            else:
                score = tf
            scored_terms.append((term, round(score, 6)))

    sorted_terms = merge_sort(scored_terms, key_index=1, descending=True)
    top_5 = sorted_terms[:5]

    return {
        "summary": summary,
        "keywords": [t for t, _ in top_5],
        "scored_keywords": [{"keyword": t, "score": s} for t, s in top_5],
        "total_tokens": total_terms,
        "unique_tokens": len(term_counts),
    }

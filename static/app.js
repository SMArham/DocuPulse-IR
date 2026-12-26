// Frontend Controller — Project 10 (Multi-User Isolated)

let authMode = "login";
let lastSearchResults = [];
let lastSearchQuery = "";
let lastDocsList = [];
let lastSingleSummary = null;
let exportContext = { title: "IR Search Report", query: "", results: [] };

const $ = (id) => document.getElementById(id);

function showFeedback(el, msg, isError = false) {
  el.textContent = msg;
  el.classList.remove("hidden", "error");
  if (isError) el.classList.add("error");
}

function escapeHtml(str) {
  return String(str)
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;");
}

function highlightText(text, terms) {
  const raw = String(text || "");
  const cleanTerms = (terms || []).filter(Boolean);
  if (cleanTerms.length === 0) return escapeHtml(raw);
  const pattern = cleanTerms
    .map((t) => t.replace(/[.*+?^${}()|[\]\\]/g, "\\$&"))
    .join("|");
  const regex = new RegExp(`(${pattern})`, "gi");
  const parts = raw.split(regex);
  return parts
    .map((part, idx) => (idx % 2 === 1 ? `<mark>${escapeHtml(part)}</mark>` : escapeHtml(part)))
    .join("");
}

function clearUserState() {
  lastSearchResults = [];
  lastSearchQuery = "";
  lastDocsList = [];
  lastSingleSummary = null;
  $("searchResults").innerHTML = "";
  $("searchMeta").textContent = "";
  $("searchInput").value = "";
  $("summarizeTextarea").value = "";
  $("summarizeFilename").value = "";
  $("selectedFileName").textContent = "No file selected";
  $("txtFileInput").value = "";
  $("summarizeOutput").classList.add("hidden");
  $("docsTableBody").innerHTML = "";
  $("indexTableBody").innerHTML = "";
  $("binaryMetaBox").textContent = "";
  $("setupFeedback").classList.add("hidden");
  $("customFolderInput").value = "";
}

function showAuthScreen() {
  clearUserState();
  $("appShell").classList.add("hidden");
  $("authScreen").classList.remove("hidden");
}

async function showAppShell(user) {
  $("authScreen").classList.add("hidden");
  $("appShell").classList.remove("hidden");
  $("userBadge").textContent = user.username;
}

// Auth UI handlers
$("authTabLogin").addEventListener("click", () => {
  authMode = "login";
  $("authTabLogin").classList.add("active");
  $("authTabRegister").classList.remove("active");
  $("authSubmitBtn").textContent = "Login";
  $("authFeedback").classList.add("hidden");
});

$("authTabRegister").addEventListener("click", () => {
  authMode = "register";
  $("authTabRegister").classList.add("active");
  $("authTabLogin").classList.remove("active");
  $("authSubmitBtn").textContent = "Create Account";
  $("authFeedback").classList.add("hidden");
});

$("authForm").addEventListener("submit", async (e) => {
  e.preventDefault();
  const username = $("authUsername").value.trim();
  const password = $("authPassword").value;
  const fb = $("authFeedback");
  const submitBtn = $("authSubmitBtn");
  const endpoint = authMode === "login" ? "/api/auth/login" : "/api/auth/register";

  submitBtn.disabled = true;
  try {
    const res = await fetch(endpoint, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ username, password }),
    });
    const data = await res.json();
    if (!data.ok) throw new Error(data.error || "Authentication failed.");
    $("authPassword").value = "";
    fb.classList.add("hidden");
    await showAppShell(data.user);
  } catch (err) {
    showFeedback(fb, err.message, true);
  } finally {
    submitBtn.disabled = false;
  }
});

$("btnLogout").addEventListener("click", async () => {
  await fetch("/api/auth/logout", { method: "POST" });
  showAuthScreen();
});

async function checkSession() {
  try {
    const res = await fetch("/api/auth/me");
    const data = await res.json();
    if (data.authenticated && data.user) {
      await showAppShell(data.user);
    } else {
      showAuthScreen();
    }
  } catch {
    showAuthScreen();
  }
}

async function refreshHealth() {
  // Status badges removed for a cleaner UI; health check kept lightweight if needed.
}

// Tabs
document.querySelectorAll(".tab-btn").forEach((btn) => {
  btn.addEventListener("click", () => {
    document.querySelectorAll(".tab-btn").forEach((b) => b.classList.remove("active"));
    document.querySelectorAll(".tab-panel").forEach((p) => p.classList.remove("active"));
    btn.classList.add("active");
    $(btn.dataset.tab).classList.add("active");

    if (btn.dataset.tab === "tab-documents") loadDocuments();
    if (btn.dataset.tab === "tab-index") loadIndexAndBinary();
  });
});

// Generate 120 docs
$("btnGenerate120").addEventListener("click", async () => {
  const btn = $("btnGenerate120");
  const fb = $("setupFeedback");
  btn.disabled = true;
  showFeedback(fb, "Generating 120 .txt documents, computing TF-IDF, writing your private ir_database.bin & PostgreSQL...");
  try {
    const res = await fetch("/api/generate", { method: "POST" });
    if (res.status === 401) return showAuthScreen();
    const data = await res.json();
    if (!data.ok) throw new Error(data.error || "Failed to generate corpus.");
    showFeedback(
      fb,
      `${data.message} (${data.documents_indexed} docs, ${data.postings_created} postings, ${data.binary_bytes} bytes in ${data.binary_file})`
    );
    await refreshHealth();
  } catch (err) {
    showFeedback(fb, `Error: ${err.message}`, true);
  } finally {
    btn.disabled = false;
  }
});

// Index custom folder
$("btnIndexFolder").addEventListener("click", async () => {
  const folderPath = $("customFolderInput").value.trim();
  const fb = $("setupFeedback");
  if (!folderPath) {
    showFeedback(fb, "Please enter a valid folder path containing .txt files.", true);
    return;
  }
  showFeedback(fb, `Indexing .txt files from ${folderPath}...`);
  try {
    const res = await fetch("/api/index-folder", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ folder_path: folderPath }),
    });
    if (res.status === 401) return showAuthScreen();
    const data = await res.json();
    if (!data.ok) throw new Error(data.error || "Indexing failed.");
    showFeedback(fb, `${data.message} (${data.postings_created} postings, ${data.binary_bytes} bytes)`);
    await refreshHealth();
  } catch (err) {
    showFeedback(fb, `Error: ${err.message}`, true);
  }
});

// Search
async function performSearch() {
  const q = $("searchInput").value.trim();
  const meta = $("searchMeta");
  const list = $("searchResults");
  if (!q) {
    meta.textContent = "Please enter one or more keywords to search.";
    return;
  }

  meta.textContent = "Searching your PostgreSQL B-Tree inverted index...";
  try {
    const res = await fetch(`/api/search?q=${encodeURIComponent(q)}`);
    if (res.status === 401) return showAuthScreen();
    const data = await res.json();
    if (!data.ok) throw new Error(data.error || "Search failed.");

    lastSearchQuery = q;
    lastSearchResults = data.results || [];

    meta.textContent = `Query tokens: [${(data.tokens || []).join(", ")}] — Found ${lastSearchResults.length} matching document(s).`;

    if (lastSearchResults.length === 0) {
      list.innerHTML = `<div class="card">No matching documents found in your account. Try generating your 120-document corpus or searching another term.</div>`;
      return;
    }

    list.innerHTML = lastSearchResults
      .map((item, idx) => {
        const kwList = (item.keywords || "").split(",").map((k) => k.trim()).filter(Boolean);
        const matched = item.matched_terms || [];
        const chips = kwList
          .map((kw) => `<span class="kw-chip ${matched.includes(kw) ? "matched" : ""}">${escapeHtml(kw)}</span>`)
          .join("");
        return `
          <div class="result-card">
            <div class="result-head">
              <span class="result-title">#${idx + 1} &bull; ${escapeHtml(item.doc_id)} (${escapeHtml(item.filename)})</span>
              <span class="score-pill">TF-IDF Score: ${item.score}</span>
            </div>
            <div class="kw-row">${chips}</div>
            <p>${highlightText(item.summary, matched)}</p>
          </div>
        `;
      })
      .join("");
  } catch (err) {
    meta.textContent = `Search error: ${err.message}`;
  }
}

$("btnSearch").addEventListener("click", performSearch);
$("searchInput").addEventListener("keydown", (e) => {
  if (e.key === "Enter") performSearch();
});

// Summarize single .txt or multi-paragraph text
$("txtFileInput").addEventListener("change", (e) => {
  const file = e.target.files[0];
  if (!file) return;
  if (!file.name.toLowerCase().endsWith(".txt")) {
    $("selectedFileName").textContent = "Only .txt files are supported";
    e.target.value = "";
    return;
  }
  $("selectedFileName").textContent = file.name;
  $("summarizeFilename").value = file.name;
  const reader = new FileReader();
  reader.onload = () => {
    $("summarizeTextarea").value = reader.result;
  };
  reader.readAsText(file);
});

$("btnSummarize").addEventListener("click", async () => {
  const btn = $("btnSummarize");
  const text = $("summarizeTextarea").value.trim();
  const filename = $("summarizeFilename").value.trim() || "pasted_text.txt";
  const saveToDb = $("saveToDbCheckbox").checked;
  const out = $("summarizeOutput");

  if (!text) {
    out.classList.remove("hidden");
    out.innerHTML = `<p style="color:#fca5a5;">Please paste text or choose a .txt file first.</p>`;
    return;
  }

  btn.disabled = true;
  try {
    const res = await fetch("/api/summarize", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ text, filename, save_to_db: saveToDb }),
    });
    if (res.status === 401) return showAuthScreen();
    const data = await res.json();
    if (!data.ok) throw new Error(data.error || "Summarization failed.");

    lastSingleSummary = {
      doc_id: data.saved_doc ? data.saved_doc.doc_id : "custom_doc",
      filename: data.filename,
      score: null,
      keywords: (data.keywords || []).join(", "),
      summary: data.summary,
    };

    const kwChips = (data.scored_keywords || [])
      .map((k) => `<span class="kw-chip matched">${escapeHtml(k.keyword)} (${k.score})</span>`)
      .join("");

    out.classList.remove("hidden");
    out.innerHTML = `
      <p><strong>First-Sentence Summary:</strong> ${escapeHtml(data.summary)}</p>
      <p><strong>Top 5 Keywords (TF-IDF + Merge Sort):</strong></p>
      <div class="kw-row">${kwChips}</div>
      <p class="hint">Filtered tokens: ${data.total_tokens} | Unique terms: ${data.unique_tokens}
        ${data.saved_doc ? ` | Saved to your PostgreSQL &amp; ir_database.bin as <strong>${escapeHtml(data.saved_doc.doc_id)}</strong>` : ""}
      </p>
    `;
    if (data.saved_doc) await refreshHealth();
  } catch (err) {
    out.classList.remove("hidden");
    out.innerHTML = `<p style="color:#fca5a5;">Error: ${escapeHtml(err.message)}</p>`;
  } finally {
    btn.disabled = false;
  }
});

// Documents Tab
async function loadDocuments() {
  const tbody = $("docsTableBody");
  tbody.innerHTML = `<tr><td colspan="4">Loading your documents...</td></tr>`;
  try {
    const res = await fetch("/api/documents");
    if (res.status === 401) return showAuthScreen();
    const data = await res.json();
    if (!data.ok) throw new Error(data.error || "Failed to load documents.");
    lastDocsList = data.documents || [];
    if (lastDocsList.length === 0) {
      tbody.innerHTML = `<tr><td colspan="4">No documents stored for your account yet.</td></tr>`;
      return;
    }
    tbody.innerHTML = lastDocsList
      .map(
        (d) => `
        <tr>
          <td><strong>${escapeHtml(d.doc_id)}</strong></td>
          <td>${escapeHtml(d.filename)}</td>
          <td>${escapeHtml(d.keywords)}</td>
          <td>${escapeHtml(d.summary)}</td>
        </tr>`
      )
      .join("");
  } catch (err) {
    tbody.innerHTML = `<tr><td colspan="4">Error: ${escapeHtml(err.message)}</td></tr>`;
  }
}

$("btnRefreshDocs").addEventListener("click", loadDocuments);

// Inverted Index & Binary Tab
async function loadIndexAndBinary() {
  const tbody = $("indexTableBody");
  const binBox = $("binaryMetaBox");
  tbody.innerHTML = `<tr><td colspan="3">Loading your inverted index...</td></tr>`;
  try {
    const [idxRes, binRes] = await Promise.all([fetch("/api/index"), fetch("/api/binary")]);
    if (idxRes.status === 401 || binRes.status === 401) return showAuthScreen();
    const idxData = await idxRes.json();
    const binData = await binRes.json();
    if (!idxData.ok) throw new Error(idxData.error || "Failed to load inverted index.");

    if (binData.ok && binData.exists) {
      binBox.innerHTML = `
        <strong>Private Binary File (ir_database.bin)</strong> &bull;
        Header: <code>${escapeHtml(binData.header)}</code> &bull;
        Records: <strong>${binData.record_count}</strong> &bull;
        Size: <strong>${binData.file_size} bytes</strong>
      `;
    } else {
      binBox.textContent = "Your private ir_database.bin has not been generated yet.";
    }

    const entries = idxData.index || [];
    if (entries.length === 0) {
      tbody.innerHTML = `<tr><td colspan="3">Inverted index is empty for your account.</td></tr>`;
      return;
    }
    tbody.innerHTML = entries
      .map((entry) => {
        const postingsStr = entry.postings
          .map((p) => `${p.doc_id} (${p.tfidf_score})`)
          .join(", ");
        return `
          <tr>
            <td><strong>${escapeHtml(entry.keyword)}</strong></td>
            <td>${entry.doc_count}</td>
            <td>${escapeHtml(postingsStr)}</td>
          </tr>`;
      })
      .join("");
  } catch (err) {
    tbody.innerHTML = `<tr><td colspan="3">Error: ${escapeHtml(err.message)}</td></tr>`;
  }
}

$("btnRefreshIndex").addEventListener("click", loadIndexAndBinary);

// Unified Global Export Modal + File System Access API
$("btnGlobalExport").addEventListener("click", async () => {
  $("exportStatus").classList.add("hidden");
  $("exportModal").classList.remove("hidden");
  $("exportSummaryInfo").textContent = "Preparing your data...";

  let allDocs = [];
  try {
    const res = await fetch("/api/documents");
    if (res.status === 401) return showAuthScreen();
    const data = await res.json();
    if (data.ok) allDocs = data.documents || [];
  } catch {
    allDocs = lastDocsList || [];
  }

  // Merge any unsaved single summary or search scores
  const scoreMap = {};
  for (const r of lastSearchResults) {
    scoreMap[r.doc_id] = r.score;
  }

  let combined = allDocs.map((d) => ({
    ...d,
    score: scoreMap[d.doc_id] !== undefined ? scoreMap[d.doc_id] : null,
  }));

  if (lastSingleSummary && !combined.some((d) => d.doc_id === lastSingleSummary.doc_id)) {
    combined.unshift(lastSingleSummary);
  }

  exportContext = {
    title: "DocuPulse IR - Complete User Report",
    query: lastSearchQuery ? `Search: ${lastSearchQuery} | Total Docs: ${combined.length}` : `All Stored Data (${combined.length} docs)`,
    results: combined,
  };

  $("exportSummaryInfo").textContent =
    combined.length > 0
      ? `Ready to export ${combined.length} document(s). Select format & save folder.`
      : "No documents stored yet. Generate or summarize a document first.";
});

$("btnCloseModal").addEventListener("click", () => $("exportModal").classList.add("hidden"));

document.querySelectorAll(".format-card").forEach((card) => {
  card.addEventListener("click", async () => {
    const format = card.dataset.format;
    const status = $("exportStatus");
    showFeedback(status, `Generating .${format} file...`);
    try {
      const res = await fetch("/api/export", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          format,
          title: exportContext.title,
          query: exportContext.query,
          results: exportContext.results,
        }),
      });
      if (res.status === 401) return showAuthScreen();
      if (!res.ok) throw new Error("Export failed on server.");
      const blob = await res.blob();
      const suggestedName = `ir_report.${format}`;

      if (window.showSaveFilePicker) {
        const mimeTypes = {
          docx: "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
          pdf: "application/pdf",
          txt: "text/plain",
          csv: "text/csv",
        };
        const handle = await window.showSaveFilePicker({
          suggestedName,
          types: [{ description: `${format.toUpperCase()} File`, accept: { [mimeTypes[format]]: [`.${format}`] } }],
        });
        const writable = await handle.createWritable();
        await writable.write(blob);
        await writable.close();
        showFeedback(status, `Saved ${suggestedName} to your chosen folder!`);
      } else {
        const url = URL.createObjectURL(blob);
        const a = document.createElement("a");
        a.href = url;
        a.download = suggestedName;
        a.click();
        URL.revokeObjectURL(url);
        showFeedback(status, `Downloaded ${suggestedName}!`);
      }
    } catch (err) {
      if (err.name === "AbortError") {
        showFeedback(status, "Save cancelled.", false);
      } else {
        showFeedback(status, `Export error: ${err.message}`, true);
      }
    }
  });
});

// Check login session on startup
checkSession();

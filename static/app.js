// Frontend Controller — DocuPulse IR
// Persistent Sessions, 3-Color Light Palette, 10/page Pagination, Sign-Up Tour & Visualizations

let authMode = "login";
let lastSearchResults = [];
let lastSearchQuery = "";
let lastDocsList = [];
let lastSingleSummary = null;
let exportContext = { title: "DocuPulse IR - Report", query: "", results: [] };

const DOCS_PER_PAGE = 10;
let docsCurrentPage = 1;
const INDEX_PER_PAGE = 10;
let indexCurrentPage = 1;
let lastIndexEntries = [];
const BINARY_PER_PAGE = 10;
let binaryCurrentPage = 1;
let lastBinaryRecords = [];
const BLOCKS_PER_PAGE = 10;
let blockMapCurrentPage = 1;
let lastBlockMap = [];

const TOUR_SLIDES = [
  {
    title: "Welcome to DocuPulse IR",
    body: "Your private workspace to store, search, summarize, and export plain-text documents.",
    icon: `<svg width="28" height="28" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z"/><polyline points="14 2 14 8 20 8"/><line x1="16" y1="13" x2="8" y2="13"/><line x1="16" y1="17" x2="8" y2="17"/></svg>`,
  },
  {
    title: "Generate or Upload Docs",
    body: "Click 'Generate 120 Docs' to build a ready corpus, or upload .txt files and paste text in Summarize.",
    icon: `<svg width="28" height="28" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4"/><polyline points="17 8 12 3 7 8"/><line x1="12" y1="3" x2="12" y2="15"/></svg>`,
  },
  {
    title: "Search & Visual Analytics",
    body: "Search via Binary Search on sorted inverted_index.bin with relevance bars and keyword bar charts.",
    icon: `<svg width="28" height="28" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><line x1="18" y1="20" x2="18" y2="10"/><line x1="12" y1="20" x2="12" y2="4"/><line x1="6" y1="20" x2="6" y2="14"/></svg>`,
  },
  {
    title: "Export in Any Format",
    body: "Use the top Export button anytime to save reports as DOCX, PDF, TXT, or CSV to any folder.",
    icon: `<svg width="28" height="28" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4"/><polyline points="7 10 12 15 17 10"/><line x1="12" y1="15" x2="12" y2="3"/></svg>`,
  },
];
let tourIndex = 0;
let currentUserId = null;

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
  currentUserId = null;
  lastSearchResults = [];
  lastSearchQuery = "";
  lastDocsList = [];
  lastSingleSummary = null;
  docsCurrentPage = 1;
  indexCurrentPage = 1;
  lastIndexEntries = [];
  binaryCurrentPage = 1;
  lastBinaryRecords = [];
  blockMapCurrentPage = 1;
  lastBlockMap = [];
  $("searchResults").innerHTML = "";
  $("searchMeta").textContent = "";
  $("searchInput").value = "";
  $("quickKeywords").innerHTML = "";
  $("quickKeywords").classList.add("hidden");
  $("summarizeTextarea").value = "";
  $("summarizeFilename").value = "";
  $("selectedFileName").textContent = "No file selected";
  $("txtFileInput").value = "";
  $("summarizeOutput").classList.add("hidden");
  $("docsTableBody").innerHTML = "";
  $("docsPagination").classList.add("hidden");
  $("chartTopFreq").innerHTML = "";
  $("chartTopTfidf").innerHTML = "";
  $("kpiDocs").textContent = "0";
  $("kpiKeywords").textContent = "0";
  $("kpiPostings").textContent = "0";
  $("kpiAvgKw").textContent = "0";
  $("indexTableBody").innerHTML = "";
  $("indexPagination").classList.add("hidden");
  $("binaryFilesBody").innerHTML = "";
  $("blockMapBody").innerHTML = "";
  $("blockMapPagination").classList.add("hidden");
  $("binaryRecordsBody").innerHTML = "";
  $("binaryRecordsPagination").classList.add("hidden");
  $("blockSearchInput").value = "";
  $("blockSearchOutput").classList.add("hidden");
  $("blockSearchOutput").innerHTML = "";
  $("setupFeedback").classList.add("hidden");
  $("customFolderInput").value = "";
  $("tourModal").classList.add("hidden");
}

function showAuthScreen() {
  clearUserState();
  $("appShell").classList.add("hidden");
  $("authScreen").classList.remove("hidden");
}

async function showAppShell(user, isNewSignup = false) {
  currentUserId = user.user_id;
  $("authScreen").classList.add("hidden");
  $("appShell").classList.remove("hidden");
  $("userBadge").textContent = user.username;
  loadQuickSuggestions();

  if (isNewSignup) {
    const seenKey = `docupulse_tour_seen_${user.user_id}`;
    if (!localStorage.getItem(seenKey)) {
      openTour();
    }
  }
}

// ============ ONBOARDING TOUR CAROUSEL ============
function renderTourSlide() {
  const slide = TOUR_SLIDES[tourIndex];
  $("tourSlideIcon").innerHTML = slide.icon;
  $("tourTitle").textContent = slide.title;
  $("tourBody").textContent = slide.body;

  $("tourDots").innerHTML = TOUR_SLIDES.map(
    (_, idx) =>
      `<button class="tour-dot ${idx === tourIndex ? "active" : ""}" data-slide="${idx}" type="button" aria-label="Slide ${idx + 1}"></button>`
  ).join("");

  $("tourDots").querySelectorAll(".tour-dot").forEach((dot) => {
    dot.addEventListener("click", () => {
      tourIndex = Number(dot.dataset.slide);
      renderTourSlide();
    });
  });

  $("btnTourPrev").disabled = tourIndex === 0;
  $("btnTourNext").textContent = tourIndex === TOUR_SLIDES.length - 1 ? "Get Started" : "Next";
}

function openTour() {
  tourIndex = 0;
  renderTourSlide();
  $("tourModal").classList.remove("hidden");
}

function closeTour() {
  if (currentUserId !== null) {
    localStorage.setItem(`docupulse_tour_seen_${currentUserId}`, "1");
  }
  $("tourModal").classList.add("hidden");
}

$("btnTourSkip").addEventListener("click", closeTour);
$("btnTourPrev").addEventListener("click", () => {
  if (tourIndex > 0) {
    tourIndex -= 1;
    renderTourSlide();
  }
});
$("btnTourNext").addEventListener("click", () => {
  if (tourIndex < TOUR_SLIDES.length - 1) {
    tourIndex += 1;
    renderTourSlide();
  } else {
    closeTour();
  }
});

// ============ AUTH ============
function setAuthMode(mode) {
  authMode = mode;
  const isLogin = mode === "login";
  $("authTabLogin").classList.toggle("active", isLogin);
  $("authTabRegister").classList.toggle("active", !isLogin);
  $("authHeadingTitle").textContent = isLogin ? "Welcome back" : "Create your account";
  $("authHeadingSub").textContent = isLogin
    ? "Sign in to your private document workspace."
    : "Start searching and summarizing your own documents.";
  $("authSubmitBtn").textContent = isLogin ? "Login" : "Create Account";
  $("authPassword").setAttribute("autocomplete", isLogin ? "current-password" : "new-password");
  $("authFeedback").classList.add("hidden");
}

$("authTabLogin").addEventListener("click", () => setAuthMode("login"));
$("authTabRegister").addEventListener("click", () => setAuthMode("register"));

$("authForm").addEventListener("submit", async (e) => {
  e.preventDefault();
  const username = $("authUsername").value.trim();
  const password = $("authPassword").value;
  const fb = $("authFeedback");
  const submitBtn = $("authSubmitBtn");
  const isRegister = authMode === "register";
  const endpoint = isRegister ? "/api/auth/register" : "/api/auth/login";

  submitBtn.disabled = true;
  try {
    const res = await fetch(endpoint, {
      method: "POST",
      credentials: "same-origin",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ username, password }),
    });
    const data = await res.json();
    if (!data.ok) throw new Error(data.error || "Authentication failed.");
    $("authPassword").value = "";
    fb.classList.add("hidden");
    await showAppShell(data.user, isRegister);
  } catch (err) {
    showFeedback(fb, err.message, true);
  } finally {
    submitBtn.disabled = false;
  }
});

$("btnLogout").addEventListener("click", async () => {
  try {
    await fetch("/api/auth/logout", { method: "POST", credentials: "same-origin" });
  } finally {
    showAuthScreen();
  }
});

async function checkSession() {
  try {
    const res = await fetch("/api/auth/me", { credentials: "same-origin" });
    if (!res.ok) return; // Don't forcibly log out on transient 5xx responses
    const data = await res.json();
    if (data.authenticated && data.user) {
      await showAppShell(data.user, false);
    } else {
      showAuthScreen();
    }
  } catch {
    // Keep current screen intact on transient network failure
  }
}

// ============ TABS ============
document.querySelectorAll(".tab-btn").forEach((btn) => {
  btn.addEventListener("click", () => {
    document.querySelectorAll(".tab-btn").forEach((b) => b.classList.remove("active"));
    document.querySelectorAll(".tab-panel").forEach((p) => p.classList.remove("active"));
    btn.classList.add("active");
    $(btn.dataset.tab).classList.add("active");

    if (btn.dataset.tab === "tab-documents") loadDocuments(false);
    if (btn.dataset.tab === "tab-analytics") loadAnalytics();
    if (btn.dataset.tab === "tab-index") loadIndexAndBinary();
  });
});

// ============ BAR CHART RENDERER (PURE HTML/CSS) ============
function renderBarChart(container, items, labelKey, valueKey, isTeal = false) {
  if (!items || items.length === 0) {
    container.innerHTML = `<p class="muted" style="margin:0;">No data yet. Generate 120 docs or summarize a document first.</p>`;
    return;
  }
  const maxVal = Math.max(...items.map((it) => Number(it[valueKey]) || 0), 0.0001);
  container.innerHTML = items
    .map((it) => {
      const val = Number(it[valueKey]) || 0;
      const pct = Math.max(4, Math.round((val / maxVal) * 100));
      return `
        <div class="bar-row">
          <span class="bar-label" title="${escapeHtml(it[labelKey])}">${escapeHtml(it[labelKey])}</span>
          <div class="bar-track">
            <div class="bar-fill ${isTeal ? "teal" : ""}" style="width:${pct}%"></div>
          </div>
          <span class="bar-val">${val}</span>
        </div>
      `;
    })
    .join("");
}

// ============ QUICK KEYWORD SUGGESTIONS ============
async function loadQuickSuggestions() {
  try {
    const res = await fetch("/api/analytics", { credentials: "same-origin" });
    if (!res.ok) return;
    const data = await res.json();
    const wrap = $("quickKeywords");
    const top = (data.top_keywords || []).slice(0, 6);
    if (top.length === 0) {
      wrap.classList.add("hidden");
      return;
    }
    wrap.innerHTML =
      `<span>Quick try:</span>` +
      top
        .map(
          (k) =>
            `<button class="quick-kw-chip" type="button" data-kw="${escapeHtml(k.keyword)}">${escapeHtml(k.keyword)}</button>`
        )
        .join("");
    wrap.querySelectorAll(".quick-kw-chip").forEach((chip) => {
      chip.addEventListener("click", () => {
        $("searchInput").value = chip.dataset.kw;
        performSearch();
      });
    });
    wrap.classList.remove("hidden");
  } catch {
    // Non-critical helper; silently skip on error
  }
}

// ============ CORPUS ACTIONS ============
$("btnGenerate120").addEventListener("click", async () => {
  const btn = $("btnGenerate120");
  const fb = $("setupFeedback");
  btn.disabled = true;
  showFeedback(fb, "Generating 120 documents, computing TF-IDF, and writing local binary files...");
  try {
    const res = await fetch("/api/generate", { method: "POST", credentials: "same-origin" });
    if (res.status === 401) return showAuthScreen();
    const data = await res.json();
    if (!data.ok) throw new Error(data.error || "Failed to generate corpus.");
    docsCurrentPage = 1;
    indexCurrentPage = 1;
    binaryCurrentPage = 1;
    blockMapCurrentPage = 1;
    showFeedback(
      fb,
      `${data.message} (${data.documents_indexed} docs, ${data.postings_created} postings, ${data.binary_bytes} B docs / ${data.index_bytes} B index)`
    );
    loadQuickSuggestions();
  } catch (err) {
    showFeedback(fb, `Error: ${err.message}`, true);
  } finally {
    btn.disabled = false;
  }
});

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
      credentials: "same-origin",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ folder_path: folderPath }),
    });
    if (res.status === 401) return showAuthScreen();
    const data = await res.json();
    if (!data.ok) throw new Error(data.error || "Indexing failed.");
    docsCurrentPage = 1;
    indexCurrentPage = 1;
    binaryCurrentPage = 1;
    blockMapCurrentPage = 1;
    showFeedback(fb, `${data.message} (${data.postings_created} postings, ${data.binary_bytes} B docs / ${data.index_bytes} B index)`);
    loadQuickSuggestions();
  } catch (err) {
    showFeedback(fb, `Error: ${err.message}`, true);
  }
});

// ============ SEARCH (WITH INLINE RELEVANCE BARS) ============
async function performSearch() {
  const q = $("searchInput").value.trim();
  const meta = $("searchMeta");
  const list = $("searchResults");
  if (!q) {
    meta.textContent = "Please enter one or more keywords to search.";
    return;
  }

  meta.textContent = "Searching sorted inverted_index.bin via Binary Search O(log K)...";
  try {
    const res = await fetch(`/api/search?q=${encodeURIComponent(q)}`, { credentials: "same-origin" });
    if (res.status === 401) return showAuthScreen();
    const data = await res.json();
    if (!data.ok) throw new Error(data.error || "Search failed.");

    lastSearchQuery = q;
    lastSearchResults = data.results || [];

    meta.textContent = `Query tokens: [${(data.tokens || []).join(", ")}] — Found ${lastSearchResults.length} matching document(s).`;

    if (lastSearchResults.length === 0) {
      list.innerHTML = `<div class="card">No matching documents found in your account. Try generating 120 docs or clicking a quick keyword above.</div>`;
      return;
    }

    const maxScore = Math.max(...lastSearchResults.map((r) => Number(r.score) || 0), 0.0001);

    list.innerHTML = lastSearchResults
      .map((item, idx) => {
        const kwList = (item.keywords || "").split(",").map((k) => k.trim()).filter(Boolean);
        const matched = item.matched_terms || [];
        const pct = Math.max(6, Math.round(((Number(item.score) || 0) / maxScore) * 100));
        const chips = kwList
          .map((kw) => `<span class="kw-chip ${matched.includes(kw) ? "matched" : ""}">${escapeHtml(kw)}</span>`)
          .join("");
        return `
          <div class="result-card">
            <div class="result-head">
              <span class="result-title">#${idx + 1} &bull; ${escapeHtml(item.doc_id)} (${escapeHtml(item.filename)})</span>
              <span class="score-pill">TF-IDF: ${item.score}</span>
            </div>
            <div class="relevance-track" title="Relative relevance: ${pct}%">
              <div class="relevance-fill" style="width:${pct}%"></div>
            </div>
            <div class="kw-row">${chips}</div>
            <p style="margin:0;">${highlightText(item.summary, matched)}</p>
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

// ============ SUMMARIZE (WITH MINI KEYWORD BAR CHART) ============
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
  const out = $("summarizeOutput");

  if (!text) {
    out.classList.remove("hidden");
    out.innerHTML = `<p style="color:#dc2626;margin:0;">Please paste text or choose a .txt file first.</p>`;
    return;
  }

  btn.disabled = true;
  try {
    const res = await fetch("/api/summarize", {
      method: "POST",
      credentials: "same-origin",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ text, filename, save_to_db: true }),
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

    out.classList.remove("hidden");
    out.innerHTML = `
      <p style="margin-top:0;"><strong>First-Sentence Summary:</strong> ${escapeHtml(data.summary)}</p>
      <p style="margin-bottom:8px;"><strong>Top 5 Keyword Weights (TF-IDF + Merge Sort):</strong></p>
      <div id="singleKwChart" class="bar-chart"></div>
      <p class="muted" style="margin-top:10px;margin-bottom:0;">Filtered tokens: ${data.total_tokens} | Unique terms: ${data.unique_tokens}
        ${data.saved_doc ? ` | Saved as <strong>${escapeHtml(data.saved_doc.doc_id)}</strong>` : ""}
      </p>
    `;
    renderBarChart($("singleKwChart"), data.scored_keywords || [], "keyword", "score", true);
    if (data.saved_doc) loadQuickSuggestions();
  } catch (err) {
    out.classList.remove("hidden");
    out.innerHTML = `<p style="color:#dc2626;margin:0;">Error: ${escapeHtml(err.message)}</p>`;
  } finally {
    btn.disabled = false;
  }
});

// ============ DOCUMENTS TAB (10/PAGE PAGINATION + DELETE) ============
function buildPageNumbers(current, total) {
  if (total <= 7) {
    return Array.from({ length: total }, (_, i) => i + 1);
  }
  const pages = [1];
  if (current > 3) pages.push("...");
  const start = Math.max(2, current - 1);
  const end = Math.min(total - 1, current + 1);
  for (let p = start; p <= end; p++) pages.push(p);
  if (current < total - 2) pages.push("...");
  pages.push(total);
  return pages;
}

function renderDocumentsPage() {
  const tbody = $("docsTableBody");
  const pagEl = $("docsPagination");
  const infoEl = $("docsPageInfo");
  const ctrlEl = $("docsPageControls");

  const total = lastDocsList.length;
  if (total === 0) {
    tbody.innerHTML = `<tr><td colspan="5">No documents stored for your account yet.</td></tr>`;
    pagEl.classList.add("hidden");
    return;
  }

  const totalPages = Math.ceil(total / DOCS_PER_PAGE);
  if (docsCurrentPage > totalPages) docsCurrentPage = totalPages;
  if (docsCurrentPage < 1) docsCurrentPage = 1;

  const startIdx = (docsCurrentPage - 1) * DOCS_PER_PAGE;
  const endIdx = Math.min(startIdx + DOCS_PER_PAGE, total);
  const slice = lastDocsList.slice(startIdx, endIdx);

  tbody.innerHTML = slice
    .map(
      (d) => `
      <tr>
        <td><strong>${escapeHtml(d.doc_id)}</strong></td>
        <td>${escapeHtml(d.filename)}</td>
        <td>${escapeHtml(d.keywords)}</td>
        <td>${escapeHtml(d.summary)}</td>
        <td><button class="btn-danger-outline btn-delete-doc" data-doc-id="${escapeHtml(d.doc_id)}" type="button">Delete</button></td>
      </tr>`
    )
    .join("");

  tbody.querySelectorAll(".btn-delete-doc").forEach((btn) => {
    btn.addEventListener("click", async () => {
      const docId = btn.dataset.docId;
      btn.disabled = true;
      try {
        const res = await fetch(`/api/documents/${encodeURIComponent(docId)}`, {
          method: "DELETE",
          credentials: "same-origin",
        });
        if (res.status === 401) return showAuthScreen();
        const data = await res.json();
        if (!data.ok) throw new Error(data.error || "Delete failed.");
        lastDocsList = lastDocsList.filter((item) => item.doc_id !== docId);
        renderDocumentsPage();
        loadQuickSuggestions();
      } catch (err) {
        btn.disabled = false;
        alert(`Delete error: ${err.message}`);
      }
    });
  });

  infoEl.textContent = `Showing ${startIdx + 1}-${endIdx} of ${total} documents (Page ${docsCurrentPage} of ${totalPages})`;

  if (totalPages <= 1) {
    ctrlEl.innerHTML = "";
  } else {
    const nums = buildPageNumbers(docsCurrentPage, totalPages);
    const numButtons = nums
      .map((n) =>
        n === "..."
          ? `<span class="page-ellipsis">...</span>`
          : `<button class="page-btn ${n === docsCurrentPage ? "active" : ""}" data-page="${n}" type="button">${n}</button>`
      )
      .join("");

    ctrlEl.innerHTML = `
      <button class="page-btn" data-page="${docsCurrentPage - 1}" type="button" ${docsCurrentPage === 1 ? "disabled" : ""}>Prev</button>
      ${numButtons}
      <button class="page-btn" data-page="${docsCurrentPage + 1}" type="button" ${docsCurrentPage === totalPages ? "disabled" : ""}>Next</button>
    `;

    ctrlEl.querySelectorAll(".page-btn").forEach((btn) => {
      btn.addEventListener("click", () => {
        const target = Number(btn.dataset.page);
        if (target >= 1 && target <= totalPages && target !== docsCurrentPage) {
          docsCurrentPage = target;
          renderDocumentsPage();
        }
      });
    });
  }

  pagEl.classList.remove("hidden");
}

async function loadDocuments(resetPage = false) {
  const tbody = $("docsTableBody");
  if (resetPage) docsCurrentPage = 1;
  tbody.innerHTML = `<tr><td colspan="5">Loading your documents...</td></tr>`;
  try {
    const res = await fetch("/api/documents", { credentials: "same-origin" });
    if (res.status === 401) return showAuthScreen();
    const data = await res.json();
    if (!data.ok) throw new Error(data.error || "Failed to load documents.");
    lastDocsList = data.documents || [];
    renderDocumentsPage();
  } catch (err) {
    tbody.innerHTML = `<tr><td colspan="5">Error: ${escapeHtml(err.message)}</td></tr>`;
    $("docsPagination").classList.add("hidden");
  }
}

$("btnRefreshDocs").addEventListener("click", () => loadDocuments(true));

// ============ ANALYTICS TAB ============
async function loadAnalytics() {
  try {
    const res = await fetch("/api/analytics", { credentials: "same-origin" });
    if (res.status === 401) return showAuthScreen();
    const data = await res.json();
    if (!data.ok) throw new Error(data.error || "Failed to load analytics.");

    $("kpiDocs").textContent = data.total_documents;
    $("kpiKeywords").textContent = data.unique_keywords;
    $("kpiPostings").textContent = data.total_postings;
    $("kpiAvgKw").textContent = data.avg_keywords_per_doc;

    renderBarChart($("chartTopFreq"), data.top_keywords || [], "keyword", "doc_count", false);
    renderBarChart($("chartTopTfidf"), data.top_tfidf_terms || [], "keyword", "max_score", true);
  } catch (err) {
    $("chartTopFreq").innerHTML = `<p style="color:#dc2626;margin:0;">Error: ${escapeHtml(err.message)}</p>`;
  }
}

$("btnRefreshAnalytics").addEventListener("click", loadAnalytics);

// ============ INDEX & BINARY TAB (10/PAGE PAGINATION) ============
function renderIndexPage() {
  const tbody = $("indexTableBody");
  const pagEl = $("indexPagination");
  const infoEl = $("indexPageInfo");
  const ctrlEl = $("indexPageControls");

  const total = lastIndexEntries.length;
  if (total === 0) {
    tbody.innerHTML = `<tr><td colspan="3">Inverted index is empty for your account.</td></tr>`;
    pagEl.classList.add("hidden");
    return;
  }

  const totalPages = Math.ceil(total / INDEX_PER_PAGE);
  if (indexCurrentPage > totalPages) indexCurrentPage = totalPages;
  if (indexCurrentPage < 1) indexCurrentPage = 1;

  const startIdx = (indexCurrentPage - 1) * INDEX_PER_PAGE;
  const endIdx = Math.min(startIdx + INDEX_PER_PAGE, total);
  const slice = lastIndexEntries.slice(startIdx, endIdx);

  tbody.innerHTML = slice
    .map((entry) => {
      const postingsStr = entry.postings
        .map((p) =>
          p.block_addr
            ? `${p.doc_id} @ B${p.block_id} [${p.block_addr}] (${p.tfidf_score})`
            : `${p.doc_id} (${p.tfidf_score})`
        )
        .join(", ");
      return `
        <tr>
          <td><strong>${escapeHtml(entry.keyword)}</strong></td>
          <td>${entry.doc_count}</td>
          <td>${escapeHtml(postingsStr)}</td>
        </tr>`;
    })
    .join("");

  infoEl.textContent = `Showing ${startIdx + 1}-${endIdx} of ${total} keywords (Page ${indexCurrentPage} of ${totalPages})`;

  if (totalPages <= 1) {
    ctrlEl.innerHTML = "";
  } else {
    const nums = buildPageNumbers(indexCurrentPage, totalPages);
    const numButtons = nums
      .map((n) =>
        n === "..."
          ? `<span class="page-ellipsis">...</span>`
          : `<button class="page-btn ${n === indexCurrentPage ? "active" : ""}" data-page="${n}" type="button">${n}</button>`
      )
      .join("");

    ctrlEl.innerHTML = `
      <button class="page-btn" data-page="${indexCurrentPage - 1}" type="button" ${indexCurrentPage === 1 ? "disabled" : ""}>Prev</button>
      ${numButtons}
      <button class="page-btn" data-page="${indexCurrentPage + 1}" type="button" ${indexCurrentPage === totalPages ? "disabled" : ""}>Next</button>
    `;

    ctrlEl.querySelectorAll(".page-btn").forEach((btn) => {
      btn.addEventListener("click", () => {
        const target = Number(btn.dataset.page);
        if (target >= 1 && target <= totalPages && target !== indexCurrentPage) {
          indexCurrentPage = target;
          renderIndexPage();
        }
      });
    });
  }

  pagEl.classList.remove("hidden");
}

function renderBlockMapPage() {
  const tbody = $("blockMapBody");
  const pagEl = $("blockMapPagination");
  const infoEl = $("blockMapPageInfo");
  const ctrlEl = $("blockMapPageControls");

  const total = lastBlockMap.length;
  if (total === 0) {
    tbody.innerHTML = `<tr><td colspan="7">No binary blocks allocated yet.</td></tr>`;
    pagEl.classList.add("hidden");
    return;
  }

  const totalPages = Math.ceil(total / BLOCKS_PER_PAGE);
  if (blockMapCurrentPage > totalPages) blockMapCurrentPage = totalPages;
  if (blockMapCurrentPage < 1) blockMapCurrentPage = 1;

  const startIdx = (blockMapCurrentPage - 1) * BLOCKS_PER_PAGE;
  const endIdx = Math.min(startIdx + BLOCKS_PER_PAGE, total);
  const slice = lastBlockMap.slice(startIdx, endIdx);

  tbody.innerHTML = slice
    .map(
      (b) => `
      <tr>
        <td><strong>B${b.block_id}</strong></td>
        <td><code>${escapeHtml(b.block_addr)}</code></td>
        <td><code>${escapeHtml(b.byte_range)}</code></td>
        <td><strong>${b.record_count}</strong></td>
        <td>${b.used_bytes} B / ${b.free_bytes} B</td>
        <td>
          <div style="display:flex;align-items:center;gap:6px;min-width:90px;">
            <div class="bar-track" style="flex:1;height:8px;"><div class="bar-fill teal" style="width:${b.utilization_pct}%"></div></div>
            <span style="font-size:0.74rem;font-weight:600;color:#526074;">${b.utilization_pct}%</span>
          </div>
        </td>
        <td>${b.doc_ids.length ? escapeHtml(b.doc_ids.join(", ")) : "-"}</td>
      </tr>`
    )
    .join("");

  infoEl.textContent = `Showing blocks ${startIdx + 1}-${endIdx} of ${total} (Page ${blockMapCurrentPage} of ${totalPages})`;

  if (totalPages <= 1) {
    ctrlEl.innerHTML = "";
  } else {
    const nums = buildPageNumbers(blockMapCurrentPage, totalPages);
    const numButtons = nums
      .map((n) =>
        n === "..."
          ? `<span class="page-ellipsis">...</span>`
          : `<button class="page-btn ${n === blockMapCurrentPage ? "active" : ""}" data-page="${n}" type="button">${n}</button>`
      )
      .join("");

    ctrlEl.innerHTML = `
      <button class="page-btn" data-page="${blockMapCurrentPage - 1}" type="button" ${blockMapCurrentPage === 1 ? "disabled" : ""}>Prev</button>
      ${numButtons}
      <button class="page-btn" data-page="${blockMapCurrentPage + 1}" type="button" ${blockMapCurrentPage === totalPages ? "disabled" : ""}>Next</button>
    `;

    ctrlEl.querySelectorAll(".page-btn").forEach((btn) => {
      btn.addEventListener("click", () => {
        const target = Number(btn.dataset.page);
        if (target >= 1 && target <= totalPages && target !== blockMapCurrentPage) {
          blockMapCurrentPage = target;
          renderBlockMapPage();
        }
      });
    });
  }

  pagEl.classList.remove("hidden");
}

function renderBinaryRecordsPage() {
  const tbody = $("binaryRecordsBody");
  const pagEl = $("binaryRecordsPagination");
  const infoEl = $("binaryRecordsPageInfo");
  const ctrlEl = $("binaryRecordsPageControls");

  const total = lastBinaryRecords.length;
  if (total === 0) {
    tbody.innerHTML = `<tr><td colspan="7">No binary records stored for your account yet.</td></tr>`;
    pagEl.classList.add("hidden");
    return;
  }

  const totalPages = Math.ceil(total / BINARY_PER_PAGE);
  if (binaryCurrentPage > totalPages) binaryCurrentPage = totalPages;
  if (binaryCurrentPage < 1) binaryCurrentPage = 1;

  const startIdx = (binaryCurrentPage - 1) * BINARY_PER_PAGE;
  const endIdx = Math.min(startIdx + BINARY_PER_PAGE, total);
  const slice = lastBinaryRecords.slice(startIdx, endIdx);

  tbody.innerHTML = slice
    .map(
      (r) => `
      <tr>
        <td><strong>${escapeHtml(r.doc_id)}</strong></td>
        <td><code>B${r.block_id} &bull; ${escapeHtml(r.block_addr)}</code></td>
        <td>${escapeHtml(r.filename)}</td>
        <td><code>${r.byte_offset}</code></td>
        <td><code>${r.record_bytes} B</code></td>
        <td>${escapeHtml(r.keywords)}</td>
        <td>${escapeHtml(r.summary)}</td>
      </tr>`
    )
    .join("");

  infoEl.textContent = `Showing ${startIdx + 1}-${endIdx} of ${total} binary records (Page ${binaryCurrentPage} of ${totalPages})`;

  if (totalPages <= 1) {
    ctrlEl.innerHTML = "";
  } else {
    const nums = buildPageNumbers(binaryCurrentPage, totalPages);
    const numButtons = nums
      .map((n) =>
        n === "..."
          ? `<span class="page-ellipsis">...</span>`
          : `<button class="page-btn ${n === binaryCurrentPage ? "active" : ""}" data-page="${n}" type="button">${n}</button>`
      )
      .join("");

    ctrlEl.innerHTML = `
      <button class="page-btn" data-page="${binaryCurrentPage - 1}" type="button" ${binaryCurrentPage === 1 ? "disabled" : ""}>Prev</button>
      ${numButtons}
      <button class="page-btn" data-page="${binaryCurrentPage + 1}" type="button" ${binaryCurrentPage === totalPages ? "disabled" : ""}>Next</button>
    `;

    ctrlEl.querySelectorAll(".page-btn").forEach((btn) => {
      btn.addEventListener("click", () => {
        const target = Number(btn.dataset.page);
        if (target >= 1 && target <= totalPages && target !== binaryCurrentPage) {
          binaryCurrentPage = target;
          renderBinaryRecordsPage();
        }
      });
    });
  }

  pagEl.classList.remove("hidden");
}

async function loadIndexAndBinary(resetPage = false) {
  const filesBody = $("binaryFilesBody");
  const blockMapBody = $("blockMapBody");
  const recordsBody = $("binaryRecordsBody");
  const tbody = $("indexTableBody");
  if (resetPage) {
    indexCurrentPage = 1;
    binaryCurrentPage = 1;
    blockMapCurrentPage = 1;
  }
  filesBody.innerHTML = `<tr><td colspan="6">Loading binary file metadata...</td></tr>`;
  blockMapBody.innerHTML = `<tr><td colspan="7">Loading block map...</td></tr>`;
  recordsBody.innerHTML = `<tr><td colspan="7">Loading binary records...</td></tr>`;
  tbody.innerHTML = `<tr><td colspan="3">Loading inverted index...</td></tr>`;
  try {
    const [idxRes, binRes] = await Promise.all([
      fetch("/api/index", { credentials: "same-origin" }),
      fetch("/api/binary", { credentials: "same-origin" }),
    ]);
    if (idxRes.status === 401 || binRes.status === 401) return showAuthScreen();
    const idxData = await idxRes.json();
    const binData = await binRes.json();
    if (!idxData.ok) throw new Error(idxData.error || "Failed to load inverted index.");

    const files = binData.files || [];
    if (files.length === 0) {
      filesBody.innerHTML = `<tr><td colspan="6">No binary files created yet.</td></tr>`;
    } else {
      filesBody.innerHTML = files
        .map(
          (f) => `
          <tr>
            <td><strong>${escapeHtml(f.name)}</strong></td>
            <td><code>${escapeHtml(f.header)}</code></td>
            <td><code>${escapeHtml(f.header_hex)}</code></td>
            <td>${f.record_count}</td>
            <td><strong>${f.file_size}</strong></td>
            <td>${escapeHtml(f.description)}</td>
          </tr>`
        )
        .join("");
    }

    lastBlockMap = binData.blocks || [];
    renderBlockMapPage();

    lastBinaryRecords = binData.records || [];
    renderBinaryRecordsPage();

    lastIndexEntries = idxData.index || [];
    renderIndexPage();
  } catch (err) {
    filesBody.innerHTML = `<tr><td colspan="6">Error: ${escapeHtml(err.message)}</td></tr>`;
    blockMapBody.innerHTML = `<tr><td colspan="7">Error: ${escapeHtml(err.message)}</td></tr>`;
    recordsBody.innerHTML = `<tr><td colspan="7">Error: ${escapeHtml(err.message)}</td></tr>`;
    tbody.innerHTML = `<tr><td colspan="3">Error: ${escapeHtml(err.message)}</td></tr>`;
    $("indexPagination").classList.add("hidden");
    $("binaryRecordsPagination").classList.add("hidden");
    $("blockMapPagination").classList.add("hidden");
  }
}

$("btnRefreshIndex").addEventListener("click", () => loadIndexAndBinary(true));

async function seekBinaryBlock() {
  const q = $("blockSearchInput").value.trim();
  const out = $("blockSearchOutput");
  if (!q) {
    out.classList.remove("hidden");
    out.innerHTML = `<p style="color:#dc2626;margin:0;">Enter a block #, doc_id, filename, or byte offset.</p>`;
    return;
  }
  try {
    const res = await fetch(`/api/binary/block?q=${encodeURIComponent(q)}`, { credentials: "same-origin" });
    if (res.status === 401) return showAuthScreen();
    const data = await res.json();
    if (!data.ok) throw new Error(data.error || "Block not found.");
    const b = data.block;
    out.classList.remove("hidden");
    out.innerHTML = `
      <div class="block-meta">
        <strong>Block B${b.block_number}</strong> (<code>${escapeHtml(b.block_addr)}</code>, +${b.offset_in_block} B) &bull;
        <code>${escapeHtml(b.doc_id)}</code> (${escapeHtml(b.filename)}) &bull;
        File Offset: <code>${b.byte_offset}</code>&ndash;<code>${b.end_offset}</code> &bull;
        Size: <strong>${b.record_bytes} B</strong>
      </div>
      <p class="block-detail"><strong>Keywords:</strong> ${escapeHtml(b.keywords)}</p>
      <p class="block-detail"><strong>Summary:</strong> ${escapeHtml(b.summary)}</p>
      <pre class="hex-dump">${escapeHtml(b.hex_dump)}</pre>
    `;
  } catch (err) {
    out.classList.remove("hidden");
    out.innerHTML = `<p style="color:#dc2626;margin:0;">${escapeHtml(err.message)}</p>`;
  }
}

$("btnBlockSearch").addEventListener("click", seekBinaryBlock);
$("blockSearchInput").addEventListener("keydown", (e) => {
  if (e.key === "Enter") seekBinaryBlock();
});

// ============ UNIFIED GLOBAL EXPORT MODAL ============
function setExportButtonsDisabled(disabled) {
  document.querySelectorAll(".format-card").forEach((card) => {
    card.disabled = disabled;
    card.style.opacity = disabled ? "0.5" : "1";
    card.style.pointerEvents = disabled ? "none" : "auto";
  });
}

$("btnGlobalExport").addEventListener("click", async () => {
  $("exportStatus").classList.add("hidden");
  $("exportModal").classList.remove("hidden");
  $("exportSummaryInfo").textContent = "Loading your latest database records...";
  setExportButtonsDisabled(true);

  let allDocs = [];
  try {
    const res = await fetch("/api/documents", { credentials: "same-origin" });
    if (res.status === 401) return showAuthScreen();
    const data = await res.json();
    if (data.ok) allDocs = data.documents || [];
  } catch {
    allDocs = lastDocsList || [];
  } finally {
    setExportButtonsDisabled(false);
  }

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
    query: lastSearchQuery
      ? `Search: ${lastSearchQuery} | Total Docs: ${combined.length}`
      : `All Stored Data (${combined.length} docs)`,
    results: combined,
  };

  $("exportSummaryInfo").textContent =
    combined.length > 0
      ? `Ready to export ${combined.length} document(s) with full metadata. Select format & folder.`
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
        credentials: "same-origin",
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

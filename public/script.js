const state = {
  category: "All",
  query: "",
  items: [],
  selectedId: null,
  loading: false,
  newsRequest: 0,
  analysisRequest: 0,
};

const newsList = document.querySelector("#newsList");
const countText = document.querySelector("#countText");
const statusText = document.querySelector("#statusText");
const sourceText = document.querySelector("#sourceText");
const savedList = document.querySelector("#savedList");
const savedCountText = document.querySelector("#savedCountText");
const searchInput = document.querySelector("#searchInput");
const refreshButton = document.querySelector("#refreshButton");
const categoryButtons = document.querySelectorAll("[data-category]");

function escapeHtml(value) {
  return String(value || "")
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;")
    .replaceAll("'", "&#039;");
}

function routeLabel(route) {
  if (route === "premium") return "Interview ready";
  if (route === "cheap") return "Fast brief";
  return "Context";
}

function relevanceLabel(score) {
  if (score >= 88) return "Must know";
  if (score >= 76) return "High relevance";
  return "Context";
}

function safeList(value) {
  return Array.isArray(value) ? value : [];
}

async function fetchNews({ force = false } = {}) {
  const requestId = ++state.newsRequest;
  state.loading = true;
  newsList.innerHTML = '<div class="loading">Refreshing the brief...</div>';
  statusText.textContent = "Fetching today's news from the backend...";

  const params = new URLSearchParams({
    category: state.category,
    q: state.query,
  });
  try {
    if (force) {
      await fetch("/api/news/refresh", { method: "POST" });
    }
    const response = await fetch(`/api/news?${params.toString()}`);
    if (!response.ok) throw new Error(`Backend returned ${response.status}`);
    const payload = await response.json();
    if (requestId !== state.newsRequest) return;
    state.items = payload.items || [];
    countText.textContent = `${payload.count} ${payload.count === 1 ? "story" : "stories"}`;
    statusText.textContent = `Showing ${payload.count} stories from ${payload.date}`;
    sourceText.textContent = payload.sourceNote || "Live RSS backend";
    renderNews();
    fetchSaved();

    /* No auto-select — user clicks to navigate to detail page */
  } catch (error) {
    newsList.innerHTML = `<div class="error">Could not refresh the feed. Try again.</div>`;
    statusText.textContent = "Backend unavailable";
    sourceText.textContent = error.message;
  } finally {
    state.loading = false;
  }
}

function renderNews() {
  if (!state.items.length) {
    newsList.innerHTML = '<div class="loading">No stories found for this filter yet.</div>';
    return;
  }

  newsList.innerHTML = state.items
    .map(
      (item) => `
        <button class="news-item ${item.id === state.selectedId ? "is-selected" : ""}" type="button" data-id="${escapeHtml(item.id)}">
          <span>
            <span class="meta">
              <span>${escapeHtml(relevanceLabel(item.score))}</span>
              <span>${escapeHtml(item.category)}</span>
              <span>${escapeHtml(item.source)}</span>
              <span>${escapeHtml(item.publishedLabel)}</span>
              <span>${escapeHtml(item.sourceQuality)}</span>
              ${item.saved ? "<span>Saved</span>" : ""}
            </span>
            <h3>${escapeHtml(item.title)}</h3>
            <p>${escapeHtml(item.summary)}</p>
            <p class="prep-reason">${escapeHtml(item.prepReason)}</p>
          </span>
          <span class="score" title="MBA relevance score">MBA ${escapeHtml(item.score)}</span>
        </button>
      `,
    )
    .join("");

  document.querySelectorAll("[data-id]").forEach((button) => {
    button.setAttribute("aria-current", button.dataset.id === state.selectedId ? "true" : "false");
    button.addEventListener("click", () => selectNews(button.dataset.id));
  });
}

function selectNews(id) {
  window.location.href = `/article?id=${encodeURIComponent(id)}`;
}

/* Analysis rendering is now handled by article.html detail page */

async function toggleSave(id, saved) {
  try {
    const response = await fetch(`/api/news/${encodeURIComponent(id)}/save`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ saved }),
    });
    if (!response.ok) return;
    state.items = state.items.map((item) => (item.id === id ? { ...item, saved } : item));
    renderNews();
    fetchSaved();
    // C2: Do NOT call selectNews here — user stays on the feed
  } catch { /* silently ignore save errors */ }
}

async function fetchSaved() {
  try {
    const response = await fetch("/api/saved");
    if (!response.ok) throw new Error("Could not load saved stories");
    const payload = await response.json();
    renderSaved(payload.items || []);
  } catch {
    savedList.innerHTML = "<p>Saved stories unavailable.</p>";
  }
}

function renderSaved(items) {
  savedCountText.textContent = `${items.length} ${items.length === 1 ? "story" : "stories"}`;
  if (!items.length) {
    savedList.innerHTML = "<p>No saved stories yet.</p>";
    return;
  }

  savedList.innerHTML = items
    .map(
      (item) => `
        <button class="saved-card" type="button" data-saved-id="${escapeHtml(item.id)}">
          <span>${escapeHtml(item.category)} / ${escapeHtml(item.source)}</span>
          <h3>${escapeHtml(item.title)}</h3>
        </button>
      `,
    )
    .join("");

  document.querySelectorAll("[data-saved-id]").forEach((button) => {
    button.addEventListener("click", () => selectNews(button.dataset.savedId));
  });
}

categoryButtons.forEach((button) => {
  button.addEventListener("click", () => {
    state.category = button.dataset.category;
    state.selectedId = null;
    categoryButtons.forEach((item) => item.classList.toggle("is-active", item === button));
    categoryButtons.forEach((item) => item.setAttribute("aria-pressed", item === button ? "true" : "false"));
    fetchNews();
  });
});

categoryButtons.forEach((button) => {
  button.setAttribute("aria-pressed", button.classList.contains("is-active") ? "true" : "false");
});

// C4: Module-scoped search debounce timer
let _searchTimer = null;
searchInput.addEventListener("input", () => {
  state.query = searchInput.value.trim();
  state.selectedId = null;
  clearTimeout(_searchTimer);
  _searchTimer = setTimeout(() => fetchNews(), 250);
});

refreshButton.addEventListener("click", () => {
  state.selectedId = null;
  fetchNews({ force: true });
});

fetchNews({ force: true });

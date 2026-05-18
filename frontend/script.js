const state = {
  category: "All",
  query: "",
  items: [],
  selectedId: null,
  loading: false,
  newsRequest: 0,
  analysisRequest: 0,
  user: null,
  stats: { savedCount: 0 },
  accountOpen: false,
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
const accountMenu = document.querySelector("#accountMenu");
const accountButton = document.querySelector("#accountButton");
const accountDropdown = document.querySelector("#accountDropdown");
const accountAvatar = document.querySelector("#accountAvatar");
const accountAvatarLarge = document.querySelector("#accountAvatarLarge");
const accountName = document.querySelector("#accountName");
const accountMode = document.querySelector("#accountMode");
const accountDropdownName = document.querySelector("#accountDropdownName");
const accountDropdownEmail = document.querySelector("#accountDropdownEmail");
const accountInterestText = document.querySelector("#accountInterestText");
const accountSavedText = document.querySelector("#accountSavedText");
const logoutButton = document.querySelector("#logoutButton");

function escapeHtml(value) {
  return String(value || "")
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;")
    .replaceAll("'", "&#039;");
}

function routeLabel(route) {
  if (route === "premium" || route === "deep-reasoning") return "Interview ready";
  if (route === "strategic-editorial") return "Strategic editorial";
  if (route === "cheap" || route === "fast-mba-brief") return "Fast brief";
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

function initials(name) {
  const parts = String(name || "MBAIntel")
    .trim()
    .split(/\s+/)
    .filter(Boolean);
  const letters = parts.length > 1 ? `${parts[0][0]}${parts[1][0]}` : String(parts[0] || "MI").slice(0, 2);
  return letters.toUpperCase();
}

function learningLabel(value) {
  const labels = {
    interview: "Interview prep",
    finance: "Finance lens",
    strategy: "Strategy lens",
    operations: "Operator lens",
    product: "Product lens",
  };
  return labels[value] || "Personalized brief";
}

function setAccountMenu(open) {
  state.accountOpen = Boolean(open);
  if (accountDropdown) accountDropdown.hidden = !state.accountOpen;
  if (accountButton) accountButton.setAttribute("aria-expanded", state.accountOpen ? "true" : "false");
}

function renderUser() {
  const user = state.user || {};
  const displayName = user.displayName || "Loading account";
  const userInitials = initials(displayName);
  const interests = safeList(user.interests);
  const interestCopy = interests.length ? interests.slice(0, 2).join(" + ") : "Personalized feed";
  const savedCount = Number(state.stats?.savedCount || 0);
  const savedCopy = `${savedCount} saved for prep`;

  if (accountAvatar) accountAvatar.textContent = userInitials;
  if (accountAvatarLarge) accountAvatarLarge.textContent = userInitials;
  if (accountName) accountName.textContent = displayName;
  if (accountMode) accountMode.textContent = learningLabel(user.learningPreference);
  if (accountDropdownName) accountDropdownName.textContent = displayName;
  if (accountDropdownEmail) accountDropdownEmail.textContent = user.email || "Secure MBAIntel session";
  if (accountInterestText) accountInterestText.textContent = interestCopy;
  if (accountSavedText) accountSavedText.textContent = savedCopy;
}

async function loadUser() {
  try {
    const response = await fetch("/api/auth/me");
    if (!response.ok) throw new Error("Could not load user");
    const payload = await response.json();
    if (!payload.authenticated) {
      window.location.href = "/login";
      return;
    }
    state.user = payload.user;
    state.stats = payload.stats || { savedCount: 0 };
  } catch {
    window.location.href = "/login";
    return;
  }
  renderUser();
}

async function logoutUser() {
  const response = await fetch("/api/auth/logout", { method: "POST" });
  if (!response.ok) return;
  window.location.href = "/login";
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
      const refreshResponse = await fetch("/api/news/refresh", { method: "POST" });
      if (refreshResponse.status === 401) {
        window.location.href = "/login";
        return;
      }
    }
    const response = await fetch(`/api/news?${params.toString()}`);
    if (response.status === 401) {
      window.location.href = "/login";
      return;
    }
    if (!response.ok) throw new Error(`Backend returned ${response.status}`);
    const payload = await response.json();
    if (requestId !== state.newsRequest) return;
    state.items = payload.items || [];
    state.user = payload.user || state.user;
    state.stats = payload.stats || state.stats;
    renderUser();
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
    if (response.status === 401) {
      window.location.href = "/login";
      return;
    }
    if (!response.ok) throw new Error("Could not load saved stories");
    const payload = await response.json();
    state.stats = payload.stats || { savedCount: (payload.items || []).length };
    renderUser();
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

if (logoutButton) logoutButton.addEventListener("click", logoutUser);
if (accountButton) {
  accountButton.addEventListener("click", () => setAccountMenu(!state.accountOpen));
}

document.addEventListener("click", (event) => {
  if (!state.accountOpen || !accountMenu) return;
  if (!accountMenu.contains(event.target)) setAccountMenu(false);
});

document.addEventListener("keydown", (event) => {
  if (event.key === "Escape") setAccountMenu(false);
});

loadUser().then(() => fetchNews({ force: true }));

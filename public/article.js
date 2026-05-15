/* MBAIntel AI — Business Intelligence Card (Article Detail Page) */

const articlePage = document.getElementById("articlePage");
const articleLoader = document.getElementById("articleLoader");
let _currentObserver = null;  // C3: track observer for cleanup

function escapeHtml(v) {
  return String(v || "")
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;")
    .replaceAll("'", "&#039;");
}

function safeList(v) { return Array.isArray(v) ? v : []; }
function safeObj(v) { return v && typeof v === "object" && !Array.isArray(v) ? v : {}; }

function routeLabel(r) {
  if (r === "premium") return "Interview Ready";
  if (r === "cheap") return "Fast Brief";
  return "Context";
}

function relevanceLabel(s) {
  if (s >= 88) return "Must Know";
  if (s >= 76) return "High Relevance";
  return "Context";
}

function getArticleId() {
  const params = new URLSearchParams(window.location.search);
  return params.get("id");
}

async function loadArticle() {
  const id = getArticleId();
  if (!id) {
    articlePage.innerHTML = '<div class="art-loader"><p>No article ID provided. <a href="/">Return to feed</a></p></div>';
    return;
  }
  try {
    const res = await fetch(`/api/article/${encodeURIComponent(id)}`);
    if (!res.ok) throw new Error(`Server returned ${res.status}`);
    const data = await res.json();
    if (data.error) throw new Error(data.error);
    document.title = `${data.title} — MBAIntel`;
    try {
      renderArticle(data);  // C6: error boundary
    } catch (renderErr) {
      articlePage.innerHTML = `<div class="art-loader"><p>Error rendering article. <a href="/">Return to feed</a></p></div>`;
      console.error("[MBAIntel] Render error:", renderErr);
      return;
    }
    observeSections();
  } catch (err) {
    articlePage.innerHTML = `<div class="art-loader"><p>Could not load article: ${escapeHtml(err.message)}. <a href="/">Return to feed</a></p></div>`;
  }
}

function renderArticle(d) {
  const ai = safeObj(d.aiSummary);
  const mba = safeObj(d.mbaInsights);
  const gd = safeObj(d.gdDebate);
  const saved = Boolean(d.saved);

  articlePage.innerHTML = `
    <section class="art-hero">
      <div class="art-hero-meta">
        <span class="art-badge art-badge--category">${escapeHtml(d.category)}</span>
        <span class="art-badge art-badge--score">MBA ${escapeHtml(d.score)} · ${escapeHtml(relevanceLabel(d.score))}</span>
        <span class="art-badge art-badge--route">${escapeHtml(routeLabel(d.route))}</span>
        <span class="art-meta-text">${escapeHtml(d.source)}</span>
        <span class="art-meta-text">· ${escapeHtml(d.publishedLabel)}</span>
      </div>
      <h1>${escapeHtml(d.title)}</h1>
      <div class="art-hero-sub">
        <a class="art-btn-primary" href="${escapeHtml(d.url)}" target="_blank" rel="noopener">Read Original Source ↗</a>
        <button class="art-btn-outline" type="button" id="saveBtn">${saved ? "★ Saved" : "☆ Save for Prep"}</button>
        <button class="art-btn-accent" type="button" id="regenBtn">↻ Regenerate Analysis</button>
      </div>
    </section>

    <!-- 1. Core News Info + Actual Content -->
    <section class="art-section" data-reveal>
      <span class="art-section-number">1</span>
      <span class="art-section-label">Core News Information</span>
      <h2>What's the Story</h2>
      <div class="art-news-content">
        <p>${escapeHtml(d.summary)}</p>
      </div>
      <div class="art-ai-grid" style="margin-top:16px">
        <div class="art-ai-card"><h4>Source</h4><p>${escapeHtml(d.source)}</p></div>
        <div class="art-ai-card"><h4>Published</h4><p>${escapeHtml(d.publishedLabel)}</p></div>
        <div class="art-ai-card"><h4>Category</h4><p>${escapeHtml(d.category)}</p></div>
        <div class="art-ai-card"><h4>Relevance</h4><p>MBA ${escapeHtml(d.score)} — ${escapeHtml(relevanceLabel(d.score))}</p></div>
      </div>
    </section>

    <!-- 2. Source Snippet -->
    <section class="art-section" data-reveal>
      <span class="art-section-number">2</span>
      <span class="art-section-label">Source Snippet</span>
      <h2>Key Extract</h2>
      <blockquote class="art-snippet">"${escapeHtml(d.sourceSnippet || d.summary)}"</blockquote>
    </section>

    <!-- 3. AI Summary -->
    <section class="art-section" data-reveal>
      <span class="art-section-number">3</span>
      <span class="art-section-label">AI Summary Layer</span>
      <h2>Quick Intelligence Breakdown</h2>
      <div class="art-ai-grid">
        <div class="art-ai-card"><h4>What Happened</h4><p>${escapeHtml(ai.whatHappened)}</p></div>
        <div class="art-ai-card"><h4>Who Is Affected</h4><p>${escapeHtml(ai.whoIsAffected)}</p></div>
        <div class="art-ai-card"><h4>Why Now</h4><p>${escapeHtml(ai.whyNow)}</p></div>
        <div class="art-ai-card"><h4>Context</h4><p>${escapeHtml(ai.shortContext)}</p></div>
      </div>
    </section>

    <!-- 4. Why It Matters -->
    <section class="art-section" data-reveal>
      <span class="art-section-number">4</span>
      <span class="art-section-label">Why It Matters</span>
      <h2>Impact Analysis</h2>
      <p>${escapeHtml(d.whyItMatters)}</p>
      <table class="art-impact-table">
        <thead><tr><th>Event / Signal</th><th>Business Impact</th></tr></thead>
        <tbody>${safeList(d.whyItMattersTable).map(r => `<tr><td>${escapeHtml(r.event)}</td><td>${escapeHtml(r.impact)}</td></tr>`).join("")}</tbody>
      </table>
    </section>

    <!-- 5. MBA Insight Engine -->
    <section class="art-section" data-reveal>
      <span class="art-section-number">5</span>
      <span class="art-section-label">MBA Insight Engine — Core USP</span>
      <h2>Multi-Dimensional Business Impact</h2>
      <div class="art-insights-grid">
        <div class="art-insight-card art-insight--business"><h4>Business Impact</h4><p>${escapeHtml(mba.businessImpact)}</p></div>
        <div class="art-insight-card art-insight--strategic"><h4>Strategic Impact</h4><p>${escapeHtml(mba.strategicImpact)}</p></div>
        <div class="art-insight-card art-insight--financial"><h4>Financial Impact</h4><p>${escapeHtml(mba.financialImpact)}</p></div>
        <div class="art-insight-card art-insight--operational"><h4>Operational Impact</h4><p>${escapeHtml(mba.operationalImpact)}</p></div>
        <div class="art-insight-card art-insight--market"><h4>Market Impact</h4><p>${escapeHtml(mba.marketImpact)}</p></div>
      </div>
    </section>

    <!-- 6. Framework Mapping -->
    <section class="art-section" data-reveal>
      <span class="art-section-number">6</span>
      <span class="art-section-label">MBA Framework Mapping</span>
      <h2>Applicable Frameworks</h2>
      <div class="art-fw-list">
        ${safeList(d.frameworkMapping).map(f => `
          <div class="art-fw-item">
            <span class="art-fw-name">${escapeHtml(f.framework || f.event)}</span>
            <span class="art-fw-relevance">${escapeHtml(f.relevance || f.impact)}</span>
          </div>`).join("")}
      </div>
    </section>

    <!-- 7. Strategic Thinking -->
    <section class="art-section" data-reveal>
      <span class="art-section-number">7</span>
      <span class="art-section-label">Strategic Thinking Layer</span>
      <h2>Questions That Differentiate Thinkers</h2>
      <div class="art-sq-list">
        ${safeList(d.strategicQuestions).map(q => `<div class="art-sq-item"><span>${escapeHtml(q)}</span></div>`).join("")}
      </div>
    </section>

    <!-- 8. Interview Questions -->
    <section class="art-section" data-reveal>
      <span class="art-section-number">8</span>
      <span class="art-section-label">Interview Preparation</span>
      <h2>Possible PI Questions</h2>
      <div class="art-iq-grid">
        ${safeList(d.interviewQuestions).map(q => `<div class="art-iq-card">${escapeHtml(q)}</div>`).join("")}
      </div>
    </section>

    <!-- 9. GD / Debate Angles -->
    <section class="art-section" data-reveal>
      <span class="art-section-number">9</span>
      <span class="art-section-label">GD / Debate Angles</span>
      <h2>Group Discussion Framework</h2>
      <div class="art-gd-topic"><h3>${escapeHtml(gd.topic)}</h3></div>
      <div class="art-gd-columns">
        <div class="art-gd-col art-gd-col--for">
          <h4>✓ Arguments For</h4>
          <ul>${safeList(gd.forPoints).map(p => `<li>${escapeHtml(p)}</li>`).join("")}</ul>
        </div>
        <div class="art-gd-col art-gd-col--against">
          <h4>✗ Arguments Against</h4>
          <ul>${safeList(gd.againstPoints).map(p => `<li>${escapeHtml(p)}</li>`).join("")}</ul>
        </div>
      </div>
    </section>

    <!-- 60-Second Answer -->
    <section class="art-section" data-reveal>
      <span class="art-section-number">★</span>
      <span class="art-section-label">60-Second Answer Framework</span>
      <h2>Your Interview Hook</h2>
      <div class="art-sixty"><p>${escapeHtml(d.sixtySecondAnswer)}</p></div>
    </section>

    <!-- Strategic Analysis -->
    <section class="art-section" data-reveal>
      <span class="art-section-number">⚡</span>
      <span class="art-section-label">Deep Dive</span>
      <h2>Strategic Analysis</h2>
      <p>${escapeHtml(d.strategicAnalysis)}</p>
    </section>

    <!-- Counterarguments -->
    <section class="art-section" data-reveal>
      <span class="art-section-number">⚖</span>
      <span class="art-section-label">Critical Thinking</span>
      <h2>Counterarguments to Consider</h2>
      <div class="art-counter-list">
        ${safeList(d.counterArguments).map(c => `<div class="art-counter-item"><span>${escapeHtml(c)}</span></div>`).join("")}
      </div>
    </section>

    <!-- Factual Brief -->
    <section class="art-section" data-reveal>
      <span class="art-section-number">📋</span>
      <span class="art-section-label">Factual Brief</span>
      <h2>Key Facts at a Glance</h2>
      <ul>${safeList(d.factualBrief).map(f => `<li>${escapeHtml(f)}</li>`).join("")}</ul>
    </section>
  `;

  /* Save button */
  document.getElementById("saveBtn").addEventListener("click", async () => {
    const newState = !saved;
    const res = await fetch(`/api/news/${encodeURIComponent(d.id)}/save`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ saved: newState }),
    });
    if (res.ok) {
      d.saved = newState;
      renderArticle(d);
      observeSections();
    }
  });

  /* Regenerate button */
  document.getElementById("regenBtn").addEventListener("click", async () => {
    articlePage.innerHTML = '<div class="art-loader"><div class="loader-pulse"></div><p>Regenerating analysis…</p></div>';
    try {
      const res = await fetch(`/api/article/${encodeURIComponent(d.id)}?refresh=1`);
      if (!res.ok) throw new Error(`Server returned ${res.status}`);
      const fresh = await res.json();
      renderArticle(fresh);
      observeSections();
    } catch (err) {
      articlePage.innerHTML = `<div class="art-loader"><p>Regeneration failed: ${escapeHtml(err.message)}</p></div>`;
    }
  });
}

function observeSections() {
  // C3: Disconnect previous observer to prevent memory leak
  if (_currentObserver) {
    _currentObserver.disconnect();
    _currentObserver = null;
  }
  const sections = document.querySelectorAll("[data-reveal]");
  if (!("IntersectionObserver" in window)) {
    sections.forEach(s => s.classList.add("is-visible"));
    return;
  }
  _currentObserver = new IntersectionObserver(
    (entries) => {
      entries.forEach(entry => {
        if (entry.isIntersecting) {
          entry.target.classList.add("is-visible");
          _currentObserver.unobserve(entry.target);
        }
      });
    },
    { threshold: 0.08, rootMargin: "0px 0px -40px 0px" }
  );
  sections.forEach(s => _currentObserver.observe(s));
}

loadArticle();

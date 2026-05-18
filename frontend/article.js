const articlePage = document.getElementById("articlePage");
let currentObserver = null;
let currentArticleData = null;
let analysisPollTimer = null;
let analysisPollAttempts = 0;
const ANALYSIS_POLL_INTERVAL_MS = 6000;
const ANALYSIS_MAX_POLLS = 70;

function escapeHtml(value) {
  return String(value || "")
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;")
    .replaceAll("'", "&#039;");
}

function safeList(value) {
  return Array.isArray(value) ? value : [];
}

function safeObj(value) {
  return value && typeof value === "object" && !Array.isArray(value) ? value : {};
}

function routeLabel(route) {
  if (route === "deep-reasoning" || route === "premium") return "Interview Ready";
  if (route === "strategic-editorial") return "Strategic Editorial";
  if (route === "fast-mba-brief" || route === "cheap") return "Fast Brief";
  return "Context";
}

function relevanceLabel(score) {
  if (score >= 88) return "Must Know";
  if (score >= 76) return "High Relevance";
  return "Context";
}

function getArticleId() {
  return new URLSearchParams(window.location.search).get("id");
}

async function loadArticle({ refresh = false } = {}) {
  const id = getArticleId();
  if (!id) {
    articlePage.innerHTML = '<div class="art-loader"><p>No article ID provided. <a href="/">Return to feed</a></p></div>';
    return;
  }

  stopAnalysisPolling();
  articlePage.innerHTML = '<div class="art-loader"><div class="loader-pulse"></div><p>Opening intelligence card...</p></div>';
  try {
    const suffix = refresh ? "?refresh=1" : "";
    const response = await fetch(`/api/article/${encodeURIComponent(id)}${suffix}`, { cache: "no-store" });
    if (!response.ok) throw new Error(`Server returned ${response.status}`);
    const data = await response.json();
    if (data.error) throw new Error(data.error);
    document.title = `${data.title} - MBAIntel`;
    renderArticle(normalizeArticleForView(data));
    observeSections();
    if (isDeepAnalysisPending(data)) scheduleAnalysisPolling(data.id);
    window.dispatchEvent(new CustomEvent("mbaintel:article-rendered"));
  } catch (error) {
    articlePage.innerHTML = `<div class="art-loader"><p>Could not load article: ${escapeHtml(error.message)}. <a href="/">Return to feed</a></p></div>`;
  }
}

function stopAnalysisPolling() {
  if (analysisPollTimer) {
    clearTimeout(analysisPollTimer);
    analysisPollTimer = null;
  }
  analysisPollAttempts = 0;
}

function isDeepAnalysisPending(data) {
  return Boolean(data?.backgroundPending) || ["generating", "queued", "refreshing", "upgrading"].includes(data?.analysisStatus);
}

function analysisBanner(data) {
  const provider = String(data.provider || "");
  const model = String(data.model || "");
  if (isDeepAnalysisPending(data)) {
    const label = data.analysisStatus === "refreshing" ? "Refreshing deep analysis" : "Deep analysis preparing";
    return `
      <div class="analysis-status is-pending" id="analysisStatus">
        <span>${escapeHtml(label)}</span>
        <strong>Fast MBA brief is ready. Gemma 2 9B is upgrading this article in the background.</strong>
      </div>
    `;
  }
  if (provider === "ollama") {
    return `
      <div class="analysis-status is-ready" id="analysisStatus">
        <span>Deep analysis ready</span>
        <strong>${escapeHtml(model || "Gemma 2 9B")}</strong>
      </div>
    `;
  }
  return `
    <div class="analysis-status" id="analysisStatus">
      <span>Fast MBA brief</span>
      <strong>Deep model will upgrade uncached stories automatically.</strong>
    </div>
  `;
}

function setAnalysisStatus(message) {
  const status = document.getElementById("analysisStatus");
  const strong = status?.querySelector("strong");
  if (strong) strong.textContent = message;
}

function scheduleAnalysisPolling(articleId) {
  if (analysisPollAttempts >= ANALYSIS_MAX_POLLS) {
    setAnalysisStatus("The fast brief remains usable. Deep analysis is still taking longer than expected.");
    return;
  }
  analysisPollTimer = setTimeout(async () => {
    analysisPollAttempts += 1;
    try {
      const response = await fetch(`/api/article/${encodeURIComponent(articleId)}`, { cache: "no-store" });
      if (!response.ok) throw new Error(`Server returned ${response.status}`);
      const payload = await response.json();
      if (payload.error) throw new Error(payload.error);
      if (!isDeepAnalysisPending(payload)) {
        renderArticle(normalizeArticleForView(payload));
        observeSections();
        window.dispatchEvent(new CustomEvent("mbaintel:article-rendered"));
        return;
      }
      setAnalysisStatus("Gemma 2 9B is still building the deeper analysis. You can keep reading this page.");
      scheduleAnalysisPolling(articleId);
    } catch {
      setAnalysisStatus("Still preparing the deep analysis. The current brief remains available.");
      scheduleAnalysisPolling(articleId);
    }
  }, ANALYSIS_POLL_INTERVAL_MS);
}

function normalizeArticleForView(article) {
  const mba = safeObj(article.mbaThinkingLayer);
  const interview = safeObj(article.interviewGdpiLayer);
  const stakeholders = safeList(article.sectorStakeholderImpact);
  const stakeholderPerspective = safeList(article.stakeholderPerspectiveAnalysis || article.sectorStakeholderImpact);
  const frameworks = safeList(mba.frameworks || article.frameworks);

  return {
    ...article,
    coreBusinessTension: article.coreBusinessTension || mba.managerialDilemma || "The managerial dilemma is whether to act early on an emerging signal or wait for stronger evidence.",
    stakeholderPerspectiveAnalysis: stakeholderPerspective,
    sourceSnippet: article.sourceSnippet || article.summary,
    aiSummary: {
      whatHappened: article.aiSummary?.whatHappened || article.contextSnapshot || article.summary,
      whoIsAffected: article.aiSummary?.whoIsAffected || stakeholders.map((item) => item.stakeholder).join(", ") || "Consumers, companies, investors, employees, and policy makers.",
      whyNow: article.aiSummary?.whyNow || "The timing matters because market conditions, capital allocation, policy pressure, and competitive behavior are shifting together.",
      shortContext: article.aiSummary?.shortContext || article.contextSnapshot || "This is a business signal that needs strategic interpretation, not just factual recall.",
    },
    whyItMatters: article.whyItMatters || article.whyThisMatters,
    whyItMattersTable: article.whyItMattersTable || stakeholders.slice(0, 4).map((entry) => ({
      event: entry.stakeholder,
      impact: entry.impact,
    })),
    mbaInsights: {
      businessImpact: article.mbaInsights?.businessImpact || article.whyThisMatters,
      strategicImpact: article.mbaInsights?.strategicImpact || article.strategicInterpretation,
      financialImpact: article.mbaInsights?.financialImpact || "Managers and investors will reassess margins, risk, capital intensity, valuation assumptions, or funding priorities.",
      operationalImpact: article.mbaInsights?.operationalImpact || "The operational question is whether teams need to change execution rhythm, cost structure, technology adoption, or supply-chain choices.",
      marketImpact: article.mbaInsights?.marketImpact || "The market impact depends on whether competitors, customers, regulators, and investors treat this as a durable signal or a short-term event.",
    },
    frameworks,
    frameworkMapping: article.frameworkMapping || frameworks.map((framework) => ({
      framework,
      relevance: `Use ${framework} to convert the headline into a structured managerial decision, not a generic observation.`,
    })),
    strategicQuestions: article.strategicQuestions || [
      mba.managerialDilemma || "What is the real managerial dilemma behind this news?",
      "Which stakeholder gains power, and which stakeholder absorbs new pressure?",
      "Is this a temporary shock or an early signal of a structural shift?",
      "What evidence would prove the current interpretation wrong?",
    ],
    interviewQuestions: article.interviewQuestions || safeList(interview.piQuestions),
    gdDebate: article.gdDebate || {
      topic: safeList(interview.gdTopics)[0] || "Should businesses prioritize resilience over efficiency in volatile markets?",
      forPoints: [
        "A faster response can create first-mover advantage when industry conditions are changing.",
        "Strategic investment during uncertainty can strengthen long-term positioning.",
        "Clear leadership action can improve stakeholder confidence.",
      ],
      againstPoints: [
        "Overreaction can waste capital if the signal turns out to be temporary.",
        "Execution risk rises when leaders move faster than evidence supports.",
        "Short-term pressures may distract from core operating discipline.",
      ],
    },
    counterArguments: article.counterArguments || safeList(interview.counterarguments),
    factualBrief: article.factualBrief || [
      article.title,
      article.summary,
      `Source: ${article.source}`,
      `Published: ${article.publishedLabel}`,
    ],
    futureOutlook: article.futureOutlook,
    sixtySecondAnswer: article.sixtySecondAnswer,
  };
}

function renderArticle(data) {
  const ai = safeObj(data.aiSummary);
  const mba = safeObj(data.mbaInsights);
  const gd = safeObj(data.gdDebate);
  const saved = Boolean(data.saved);
  currentArticleData = data;

  articlePage.innerHTML = `
    <section class="art-hero">
      <canvas class="strategy-scene" id="strategyScene" aria-hidden="true"></canvas>
      <div class="art-hero-content">
        <div class="art-hero-meta">
          <span class="art-badge art-badge--category">${escapeHtml(data.category)}</span>
          <span class="art-badge art-badge--score">MBA ${escapeHtml(data.score)} - ${escapeHtml(relevanceLabel(data.score))}</span>
          <span class="art-badge art-badge--route">${escapeHtml(routeLabel(data.route))}</span>
          <span class="art-meta-text">${escapeHtml(data.source)}</span>
          <span class="art-meta-text">- ${escapeHtml(data.publishedLabel)}</span>
        </div>
        <h1>${escapeHtml(data.title)}</h1>
        <div class="art-hero-sub">
          <a class="art-action art-btn-primary" href="${escapeHtml(data.url)}" target="_blank" rel="noopener">Read Original Source ↗</a>
          <button class="art-action art-btn-outline" type="button" id="saveBtn">${saved ? "★ Saved" : "☆ Save for Prep"}</button>
          <button class="art-action art-btn-accent" type="button" id="regenBtn">↻ Regenerate Analysis</button>
        </div>
        ${analysisBanner(data)}
      </div>
    </section>

    ${contentSection("1", "Core News Information", "What's the Story", `
      <div class="art-news-content"><p>${escapeHtml(data.summary)}</p></div>
      <div class="art-ai-grid" style="margin-top:16px">
        <div class="art-ai-card"><h4>Source</h4><p>${escapeHtml(data.source)}</p></div>
        <div class="art-ai-card"><h4>Published</h4><p>${escapeHtml(data.publishedLabel)}</p></div>
        <div class="art-ai-card"><h4>Category</h4><p>${escapeHtml(data.category)}</p></div>
        <div class="art-ai-card"><h4>Relevance</h4><p>MBA ${escapeHtml(data.score)} - ${escapeHtml(relevanceLabel(data.score))}</p></div>
      </div>
    `)}

    ${contentSection("2", "Source Snippet", "Key Extract", `
      <blockquote class="art-snippet">"${escapeHtml(data.sourceSnippet || data.summary)}"</blockquote>
    `)}

    ${contentSection("3", "AI Summary Layer", "Quick Intelligence Breakdown", `
      <div class="art-ai-grid">
        <div class="art-ai-card"><h4>What Happened</h4><p>${escapeHtml(ai.whatHappened)}</p></div>
        <div class="art-ai-card"><h4>Who Is Affected</h4><p>${escapeHtml(ai.whoIsAffected)}</p></div>
        <div class="art-ai-card"><h4>Why Now</h4><p>${escapeHtml(ai.whyNow)}</p></div>
        <div class="art-ai-card"><h4>Context</h4><p>${escapeHtml(ai.shortContext)}</p></div>
      </div>
    `)}

    ${contentSection("4", "Core Business Tension", "The Real Managerial Dilemma", `
      <div class="art-sixty"><p>${escapeHtml(data.coreBusinessTension)}</p></div>
    `)}

    ${contentSection("5", "Why It Matters", "Impact Analysis", `
      <p>${escapeHtml(data.whyItMatters)}</p>
      <table class="art-impact-table">
        <thead><tr><th>Event / Signal</th><th>Business Impact</th></tr></thead>
        <tbody>${safeList(data.whyItMattersTable).map((row) => `<tr><td>${escapeHtml(row.event)}</td><td>${escapeHtml(row.impact)}</td></tr>`).join("")}</tbody>
      </table>
    `)}

    ${contentSection("6", "MBA Insight Engine - Core USP", "Multi-Dimensional Business Impact", `
      <div class="art-insights-grid">
        <div class="art-insight-card art-insight--business"><h4>Business Impact</h4><p>${escapeHtml(mba.businessImpact)}</p></div>
        <div class="art-insight-card art-insight--strategic"><h4>Strategic Impact</h4><p>${escapeHtml(mba.strategicImpact)}</p></div>
        <div class="art-insight-card art-insight--financial"><h4>Financial Impact</h4><p>${escapeHtml(mba.financialImpact)}</p></div>
        <div class="art-insight-card art-insight--operational"><h4>Operational Impact</h4><p>${escapeHtml(mba.operationalImpact)}</p></div>
        <div class="art-insight-card art-insight--market"><h4>Market Impact</h4><p>${escapeHtml(mba.marketImpact)}</p></div>
      </div>
    `)}

    ${contentSection("7", "MBA Framework Mapping", "Applicable Frameworks", `
      <div class="art-fw-list">
        ${safeList(data.frameworkMapping).map((item) => `
          <div class="art-fw-item">
            <span class="art-fw-name">${escapeHtml(item.framework || item.event)}</span>
            <span class="art-fw-relevance">${escapeHtml(item.relevance || item.impact)}</span>
          </div>
        `).join("")}
      </div>
    `)}

    ${contentSection("8", "Strategic Thinking Layer", "Questions That Differentiate Thinkers", `
      <div class="art-sq-list">
        ${safeList(data.strategicQuestions).map((question) => `<div class="art-sq-item"><span>${escapeHtml(question)}</span></div>`).join("")}
      </div>
    `)}

    ${contentSection("9", "Stakeholder Perspective Analysis", "Who Gains, Who Absorbs Pressure", `
      <table class="art-impact-table">
        <thead><tr><th>Stakeholder</th><th>Likely Perspective</th></tr></thead>
        <tbody>${safeList(data.stakeholderPerspectiveAnalysis).map((row) => `<tr><td>${escapeHtml(row.stakeholder)}</td><td>${escapeHtml(row.impact)}</td></tr>`).join("")}</tbody>
      </table>
    `)}

    ${contentSection("10", "Interview Preparation", "Possible PI Questions", `
      <div class="art-iq-grid">
        ${safeList(data.interviewQuestions).map((question) => `<div class="art-iq-card">${escapeHtml(question)}</div>`).join("")}
      </div>
    `)}

    ${mentorSection()}

    ${contentSection("12", "GD / Debate Angles", "Group Discussion Framework", `
      <div class="art-gd-topic"><h3>${escapeHtml(gd.topic)}</h3></div>
      <div class="art-gd-columns">
        <div class="art-gd-col art-gd-col--for">
          <h4>Arguments For</h4>
          <ul>${safeList(gd.forPoints).map((point) => `<li>${escapeHtml(point)}</li>`).join("")}</ul>
        </div>
        <div class="art-gd-col art-gd-col--against">
          <h4>Arguments Against</h4>
          <ul>${safeList(gd.againstPoints).map((point) => `<li>${escapeHtml(point)}</li>`).join("")}</ul>
        </div>
      </div>
    `)}

    ${contentSection("13", "Future Outlook", "What Could Happen Next", `
      <p>${escapeHtml(data.futureOutlook)}</p>
    `)}

    ${contentSection("14", "60-Second Answer Framework", "Your Interview Hook", `
      <div class="art-sixty"><p>${escapeHtml(data.sixtySecondAnswer)}</p></div>
    `)}

    ${contentSection("15", "Deep Dive", "Strategic Analysis", `
      <p>${escapeHtml(data.strategicAnalysis)}</p>
    `)}

    ${contentSection("16", "Critical Thinking", "Counterarguments to Consider", `
      <div class="art-counter-list">
        ${safeList(data.counterArguments).map((item) => `<div class="art-counter-item"><span>${escapeHtml(item)}</span></div>`).join("")}
      </div>
    `)}

    ${contentSection("17", "Factual Brief", "Key Facts at a Glance", `
      <ul>${safeList(data.factualBrief).map((fact) => `<li>${escapeHtml(fact)}</li>`).join("")}</ul>
    `)}
  `;

  document.getElementById("saveBtn").addEventListener("click", async () => {
    const nextSaved = !saved;
    const response = await fetch(`/api/news/${encodeURIComponent(data.id)}/save`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ saved: nextSaved }),
    });
    if (response.ok) {
      data.saved = nextSaved;
      renderArticle(data);
      observeSections();
      window.dispatchEvent(new CustomEvent("mbaintel:article-rendered"));
    }
  });

  document.getElementById("regenBtn").addEventListener("click", () => loadArticle({ refresh: true }));
  initMentorLayer(data);
}

function contentSection(number, label, title, content) {
  return `
    <section class="art-section" data-reveal>
      <span class="art-section-number">${escapeHtml(number)}</span>
      <span class="art-section-label">${escapeHtml(label)}</span>
      <h2>${escapeHtml(title)}</h2>
      ${content}
    </section>
  `;
}

function mentorSection() {
  const prompts = [
    "What is the real business tension here?",
    "How would a consultant analyze this?",
    "What would an IIMA interviewer cross-question?",
    "What are the long-term implications?",
  ];
  return `
    <section class="art-section mentor-section" data-reveal>
      <span class="art-section-number">11</span>
      <span class="art-section-label">Intelligent MBA Mentor</span>
      <h2>Think Deeper</h2>
      <div class="mentor-shell">
        <div class="mentor-intro">
          <span class="mentor-mark">M</span>
          <div>
            <h3>Strategic Discussion Layer</h3>
            <p>Ask a sharper question, test an assumption, or turn this article into interview-grade reasoning.</p>
          </div>
        </div>
        <div class="mentor-messages" id="mentorMessages" aria-live="polite">
          <div class="mentor-empty">
            <strong>Start with the tension.</strong>
            <p>Good discussion usually begins where the answer feels least obvious.</p>
          </div>
        </div>
        <div class="mentor-prompts" id="mentorPrompts">
          ${prompts.map((prompt) => `<button type="button" data-mentor-prompt="${escapeHtml(prompt)}">${escapeHtml(prompt)}</button>`).join("")}
        </div>
        <form class="mentor-form" id="mentorForm">
          <label for="mentorQuestion">Explore the implication</label>
          <textarea id="mentorQuestion" name="question" rows="3" maxlength="900" placeholder="Ask about strategy, operations, finance, interviews, or the hidden tradeoff..."></textarea>
          <button type="submit" id="mentorSubmit">Discuss with Mentor</button>
        </form>
      </div>
    </section>
  `;
}

function renderMentorText(value) {
  const chunks = String(value || "")
    .split(/\n+/)
    .map((item) => item.trim())
    .filter(Boolean);
  if (!chunks.length) return "<p>That thread needs a little more context.</p>";
  return chunks.map((chunk) => `<p>${escapeHtml(chunk)}</p>`).join("");
}

function renderMentorMessages(history) {
  const box = document.getElementById("mentorMessages");
  if (!box) return;
  const items = safeList(history);
  if (!items.length) {
    box.innerHTML = `
      <div class="mentor-empty">
        <strong>Start with the tension.</strong>
        <p>Good discussion usually begins where the answer feels least obvious.</p>
      </div>
    `;
    return;
  }
  box.innerHTML = items
    .map((item) => {
      const metadata = safeObj(item.metadata);
      const isUser = item.role === "user";
      return `
        <article class="mentor-message ${isUser ? "is-user" : "is-mentor"}">
          <span class="mentor-role">${isUser ? "You" : "MBA Mentor"}</span>
          <div class="mentor-text">${renderMentorText(item.content)}</div>
          ${
            !isUser && (metadata.interviewerLens || metadata.followUpQuestion)
              ? `<div class="mentor-lens">
                  ${metadata.interviewerLens ? `<p><strong>Interviewer lens:</strong> ${escapeHtml(metadata.interviewerLens)}</p>` : ""}
                  ${metadata.followUpQuestion ? `<p><strong>Think next:</strong> ${escapeHtml(metadata.followUpQuestion)}</p>` : ""}
                </div>`
              : ""
          }
        </article>
      `;
    })
    .join("");
  box.scrollTop = box.scrollHeight;
}

function renderMentorPrompts(prompts) {
  const promptBox = document.getElementById("mentorPrompts");
  if (!promptBox) return;
  const items = safeList(prompts).length
    ? safeList(prompts)
    : [
        "What is the real business tension here?",
        "How would a consultant analyze this?",
        "What would an IIMA interviewer cross-question?",
      ];
  promptBox.innerHTML = items
    .slice(0, 4)
    .map((prompt) => `<button type="button" data-mentor-prompt="${escapeHtml(prompt)}">${escapeHtml(prompt)}</button>`)
    .join("");
  promptBox.querySelectorAll("[data-mentor-prompt]").forEach((button) => {
    button.addEventListener("click", () => {
      const input = document.getElementById("mentorQuestion");
      if (input) {
        input.value = button.dataset.mentorPrompt || "";
        input.focus();
      }
    });
  });
}

function setMentorStatus(message, busy = false) {
  const submit = document.getElementById("mentorSubmit");
  if (submit) {
    submit.disabled = busy;
    submit.textContent = busy ? "Thinking..." : "Discuss with Mentor";
  }
  const box = document.getElementById("mentorMessages");
  if (message && box) {
    const status = document.createElement("div");
    status.className = "mentor-status";
    status.textContent = message;
    box.appendChild(status);
    box.scrollTop = box.scrollHeight;
  }
}

async function loadMentorThread(articleId) {
  try {
    const response = await fetch(`/api/article/${encodeURIComponent(articleId)}/mentor`);
    if (response.status === 401) {
      window.location.href = "/login";
      return;
    }
    if (!response.ok) return;
    const payload = await response.json();
    renderMentorMessages(payload.history || []);
    renderMentorPrompts(payload.suggestedPrompts || []);
  } catch {
    /* Keep the article usable even if the discussion layer is unavailable. */
  }
}

async function submitMentorQuestion(event) {
  event.preventDefault();
  if (!currentArticleData) return;
  const input = document.getElementById("mentorQuestion");
  const question = String(input?.value || "").trim();
  if (question.length < 3) return;
  const existingMessages = document.querySelectorAll(".mentor-message");
  if (!existingMessages.length) renderMentorMessages([{ role: "user", content: question, metadata: {} }]);
  setMentorStatus("The mentor is weighing the tradeoff...", true);
  try {
    const response = await fetch(`/api/article/${encodeURIComponent(currentArticleData.id)}/mentor`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ question }),
    });
    if (response.status === 401) {
      window.location.href = "/login";
      return;
    }
    const payload = await response.json().catch(() => ({}));
    if (!response.ok) throw new Error(payload.error || "The mentor layer is unavailable");
    if (input) input.value = "";
    renderMentorMessages(payload.history || []);
    renderMentorPrompts(payload.suggestedPrompts || payload.mentor?.suggestedAngles || []);
  } catch (error) {
    setMentorStatus(error.message || "The mentor layer is unavailable.", false);
    return;
  }
  setMentorStatus("", false);
}

function initMentorLayer(data) {
  const form = document.getElementById("mentorForm");
  if (form) form.addEventListener("submit", submitMentorQuestion);
  renderMentorPrompts([]);
  loadMentorThread(data.id);
}

function observeSections() {
  if (currentObserver) {
    currentObserver.disconnect();
    currentObserver = null;
  }
  const sections = document.querySelectorAll("[data-reveal]");
  if (!("IntersectionObserver" in window)) {
    sections.forEach((section) => section.classList.add("is-visible"));
    return;
  }
  currentObserver = new IntersectionObserver(
    (entries) => {
      entries.forEach((entry) => {
        if (entry.isIntersecting) {
          entry.target.classList.add("is-visible");
          currentObserver.unobserve(entry.target);
        }
      });
    },
    { threshold: 0.08, rootMargin: "0px 0px -40px 0px" },
  );
  sections.forEach((section) => currentObserver.observe(section));
}

loadArticle();

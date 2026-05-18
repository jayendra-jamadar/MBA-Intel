# MBAIntel Elite Intelligence Orchestration

This document explains the upgraded analysis philosophy implemented in the official MBAIntel AI build.

## Goal

MBAIntel should not behave like a summarizer. Each article should become an MBA-level business interpretation with:

- context and timing
- central business tension
- strategic interpretation
- stakeholder conflict
- managerial implications
- interview and GDPI readiness
- probabilistic future outlook
- human editorial flow

## Generation Flow

```mermaid
flowchart TD
  Feed["News feed item"] --> Clean["Sanitize untrusted text"]
  Clean --> Context["Bounded source context fetch"]
  Context --> Prompt["Elite intelligence prompt"]
  Prompt --> LLM["Local LLM generation"]
  LLM --> Normalize["Schema normalization"]
  Normalize --> Fallback["Fill gaps with sector-aware fallback"]
  Fallback --> Cache["Save analysis cache"]
  Cache --> UI["Article intelligence page"]
```

## Analysis Contract

The backend now asks for and normalizes a richer contract:

- `contextSnapshot`
- `coreBusinessTension`
- `whyThisMatters`
- `strategicInterpretation`
- `strategicAnalysis`
- `aiSummary`
- `whyItMattersTable`
- `mbaInsights`
- `mbaThinkingLayer`
- `frameworkMapping`
- `strategicQuestions`
- `sectorStakeholderImpact`
- `stakeholderPerspectiveAnalysis`
- `interviewGdpiLayer`
- `gdDebate`
- `counterArguments`
- `futureOutlook`
- `sixtySecondAnswer`

The UI now surfaces the core business tension and stakeholder perspective layer directly.

## Intelligent MBA Mentor Layer

Every article now has a contextual discussion endpoint and embedded UI layer:

- `GET /api/article/{id}/mentor`
- `POST /api/article/{id}/mentor`

The mentor receives:

- the current article
- normalized MBA analysis
- user interests and learning preference
- previous user/mentor turns for that article

The mentor is designed to answer like a strategic MBA guide, not a generic chatbot. It should clarify concepts, challenge assumptions, connect to interview expectations, and suggest deeper angles for continued thinking.

Conversation memory is stored in `mentor_messages`, scoped by `user_id` and `article_id`.

## Editorial Rules

The prompt now explicitly rejects:

- mechanical summaries
- shallow framework dumping
- repetitive AI transitions
- fake certainty
- generic consulting language
- obvious insights dressed up as analysis

The system is instructed to reason through:

- why now
- who gains leverage
- who loses leverage
- first-order effects
- second-order effects
- operational consequences
- managerial dilemmas
- interview cross-question risks

## Personalization Logic

The fallback engine now adapts by category:

| Category | Lens |
| --- | --- |
| Startups | runway, burn, CAC, scalability, valuation discipline |
| AI | automation economics, governance, adoption friction, data advantage |
| Macroeconomics | inflation, rates, liquidity, demand, capital allocation |
| Geopolitics | supply-chain resilience, commodity risk, trade exposure |
| Corporate | pricing power, margins, execution, investor confidence |

This means the system has a stronger baseline even when the LLM is unavailable.

## Safety Layer

The AI path still uses the security hardening already added:

- article text is treated as untrusted
- prompt-injection phrases are redacted
- source HTML fetches are size-bounded
- non-local LLM endpoints are blocked unless explicitly allowed
- output is normalized into a fixed schema before reaching the frontend

## Remaining Quality Work

Next upgrades should include:

- scoring outputs against a quality rubric before saving
- regenerating weak sections only instead of the whole article
- using article clusters to add trend context
- personalization based on saved articles and reading behavior
- separate model routes for fast brief, deep analysis, and editorial polish
- human-style variation checks to prevent repetitive structure

# MBAIntel Intelligence Pipeline

1. Ingest high-signal business news from monitored RSS search routes.
2. Deduplicate by normalized headline and persist in SQLite.
3. Score by MBA relevance, source quality, category, and strategic signal density.
4. Route into one of three processing modes:
   - `deep-reasoning` for macro, AI, policy, and structural shifts.
   - `strategic-editorial` for corporate and geopolitics stories.
   - `fast-mba-brief` for useful but narrower current-affairs items.
5. Inject category-specific managerial lenses.
6. Generate the seven-layer intelligence card.
7. Normalize and validate every AI response against deterministic fallback structures.
8. Cache analysis for low latency and allow manual regeneration.

The core principle: the AI must not merely summarize. It must transform news into business judgment, interview articulation, and managerial interpretation.

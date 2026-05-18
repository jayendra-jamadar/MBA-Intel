from __future__ import annotations


SOURCE_TIER_ONE = [
    "reuters",
    "bloomberg",
    "financial times",
    "business standard",
    "livemint",
    "moneycontrol",
    "economic times",
    "hindu businessline",
]

HIGH_SIGNAL_TERMS = [
    "rbi",
    "inflation",
    "gdp",
    "funding",
    "earnings",
    "ai",
    "trade",
    "oil",
    "market",
    "policy",
    "merger",
    "acquisition",
    "tariff",
    "valuation",
    "jobs",
    "exports",
    "interest rate",
]


def source_quality(source: str) -> str:
    source_lower = source.lower()
    return "Tier-1 business source" if any(name in source_lower for name in SOURCE_TIER_ONE) else "Standard monitored source"


def score_story(title: str, summary: str, category: str, source: str) -> int:
    text = f"{title} {summary} {category}".lower()
    score = 54
    score += sum(5 for term in HIGH_SIGNAL_TERMS if term in text)
    if category in {"Macroeconomics", "AI", "Corporate"}:
        score += 8
    if category in {"Geopolitics", "Startups"}:
        score += 5
    if source_quality(source).startswith("Tier-1"):
        score += 6
    if any(term in text for term in ["why", "impact", "strategy", "policy", "profit", "loss"]):
        score += 3
    return min(score, 98)


def route_for_story(title: str, summary: str, category: str) -> str:
    text = f"{title} {summary} {category}".lower()
    if category in {"Macroeconomics", "AI"} or any(term in text for term in ["rbi", "policy", "inflation", "automation"]):
        return "deep-reasoning"
    if category in {"Corporate", "Geopolitics"}:
        return "strategic-editorial"
    return "fast-mba-brief"


def prep_reason(title: str, summary: str, category: str) -> str:
    text = f"{title} {summary}".lower()
    if category == "Macroeconomics" or any(term in text for term in ["rbi", "inflation", "gdp", "policy"]):
        return "Useful for macro, policy, and business-cycle interviews."
    if category == "Startups" or any(term in text for term in ["funding", "startup", "venture"]):
        return "Useful for startup strategy, valuation, and unit-economics discussion."
    if category == "AI" or any(term in text for term in ["ai", "artificial intelligence", "automation"]):
        return "Useful for technology disruption, productivity, and labor-market questions."
    if category == "Geopolitics":
        return "Useful for GD topics, risk analysis, supply chains, and trade strategy."
    if category == "Corporate":
        return "Useful for company strategy, capital allocation, and case discussion."
    return "Useful for current affairs context and managerial interpretation."

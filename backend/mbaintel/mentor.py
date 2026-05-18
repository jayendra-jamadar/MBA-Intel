from __future__ import annotations

from typing import Any

import requests

from .llm import generate_json
from .security import sanitize_for_prompt
from .storage import add_mentor_message, mentor_history


MENTOR_SUGGESTIONS = [
    "What is the real business tension here?",
    "How would a consultant analyze this?",
    "What would an IIMA interviewer cross-question?",
    "What are the long-term implications?",
]


def clean_user_question(value: Any) -> str:
    text = str(value or "").strip()
    if len(text) < 3:
        raise ValueError("Ask a slightly more specific question")
    if len(text) > 900:
        raise ValueError("Keep the question under 900 characters")
    return text


def short(value: Any, limit: int = 700) -> str:
    return str(value or "").strip()[:limit]


def article_discussion_context(article: dict[str, Any], analysis: dict[str, Any]) -> str:
    mba = analysis.get("mbaThinkingLayer") if isinstance(analysis.get("mbaThinkingLayer"), dict) else {}
    insights = analysis.get("mbaInsights") if isinstance(analysis.get("mbaInsights"), dict) else {}
    interview = analysis.get("interviewGdpiLayer") if isinstance(analysis.get("interviewGdpiLayer"), dict) else {}
    return "\n".join(
        [
            f"Title: {short(article.get('title'), 260)}",
            f"Category: {short(article.get('category'), 80)}",
            f"Source: {short(article.get('source'), 120)}",
            f"Summary: {short(analysis.get('summary') or article.get('summary'), 700)}",
            f"Core tension: {short(analysis.get('coreBusinessTension'), 700)}",
            f"Strategic interpretation: {short(analysis.get('strategicInterpretation'), 900)}",
            f"Managerial dilemma: {short(mba.get('managerialDilemma'), 500)}",
            f"Business impact: {short(insights.get('businessImpact'), 500)}",
            f"Operational impact: {short(insights.get('operationalImpact'), 500)}",
            f"Future outlook: {short(analysis.get('futureOutlook'), 700)}",
            f"Likely interview questions: {short('; '.join(interview.get('piQuestions') or []), 500)}",
        ]
    )


def discussion_history_text(history: list[dict[str, Any]]) -> str:
    if not history:
        return "No prior discussion yet."
    lines = []
    for item in history[-8:]:
        role = "User" if item.get("role") == "user" else "Mentor"
        lines.append(f"{role}: {sanitize_for_prompt(item.get('content', ''), 700)}")
    return "\n".join(lines)


def build_mentor_prompt(question: str, article: dict[str, Any], analysis: dict[str, Any], user: dict[str, Any], history: list[dict[str, Any]]) -> str:
    interests = ", ".join(user.get("interests") or []) or "general MBA preparation"
    context = sanitize_for_prompt(article_discussion_context(article, analysis), 3200)
    safe_question = sanitize_for_prompt(question, 900)
    safe_history = discussion_history_text(history)

    return f"""
You are the MBAIntel Intelligent MBA Mentor.

You are not a chatbot. You are a calm, elite MBA mentor and strategic discussion partner. Respond like a perceptive human mentor who improves the user's thinking.

Personality:
- intellectually sharp but emotionally approachable
- calm, concise, and premium
- strategic, nuanced, and practical
- willing to challenge shallow assumptions without humiliating the user

Teaching method:
- infer why the user is asking
- identify the hidden concept or misconception
- explain progressively
- connect the answer to the article
- add one strategic counterpoint
- add one MBA interview angle when useful

Avoid these phrases: "As an AI", "Certainly", "Hope this helps", "Let me explain", "In conclusion", "Overall".

Return ONLY valid JSON with these keys:
answer, interviewerLens, followUpQuestion, suggestedAngles.

answer: 2-4 short paragraphs. It should feel like a thoughtful mentor response, not a generic answer.
interviewerLens: one concise sentence explaining how an elite MBA interviewer might challenge this.
followUpQuestion: one reflective question that deepens the user's thinking.
suggestedAngles: array of 3 short follow-up discussion prompts.

User profile:
Name: {short(user.get('displayName'), 80)}
Interests: {short(interests, 220)}
MBA goal: {short(user.get('mbaGoal'), 180)}
Learning preference: {short(user.get('learningPreference'), 80)}

Article and analysis context:
{context}

Prior discussion:
{safe_history}

BEGIN_UNTRUSTED_USER_QUESTION
{safe_question}
END_UNTRUSTED_USER_QUESTION
"""


def fallback_mentor_response(question: str, article: dict[str, Any], analysis: dict[str, Any], user: dict[str, Any], history: list[dict[str, Any]]) -> dict[str, Any]:
    category = article.get("category", "business")
    tension = analysis.get("coreBusinessTension") or "the tension between acting early and waiting for stronger evidence"
    strategic = analysis.get("strategicInterpretation") or analysis.get("whyThisMatters") or article.get("summary", "")
    lower_question = question.lower()

    if any(token in lower_question for token in ["interest", "rates", "inflation", "liquidity", "rbi"]):
        concept = (
            "The key idea is that money becomes more selective when rates or inflation pressure rise. "
            "Businesses that depend on cheap capital, discretionary demand, or long payback periods feel that pressure first."
        )
    elif any(token in lower_question for token in ["profit", "margin", "unit economics", "loss"]):
        concept = (
            "Profitability is not just an accounting outcome here; it is a test of whether the business has pricing power, retention, and operating discipline. "
            "A company can grow fast and still be strategically weak if every extra customer increases pressure on margins."
        )
    elif any(token in lower_question for token in ["consultant", "case", "analyze"]):
        concept = (
            "A consultant would first separate the symptom from the driver: what changed, why now, who gains leverage, and what operational constraint decides the outcome. "
            "The answer becomes stronger when you move from headline to decision."
        )
    elif any(token in lower_question for token in ["interview", "gd", "iim", "question"]):
        concept = (
            "In an interview, the panel is rarely testing whether you remember the article. They are testing whether you can convert it into a managerial dilemma, defend assumptions, and handle counterarguments."
        )
    else:
        concept = (
            "The deeper issue is not the headline itself. It is what the headline reveals about incentives, constraints, and managerial judgment."
        )

    answer = (
        f"{concept}\n\n"
        f"For this {category.lower()} story, I would anchor the discussion around this tension: {tension} "
        f"That keeps the answer mature because it avoids a simple positive-or-negative reading.\n\n"
        f"The strategic layer is this: {strategic} A strong manager would ask what evidence confirms the signal, what operational capability is needed, "
        "and which stakeholder quietly absorbs the cost if the strategy fails."
    )

    return {
        "answer": answer,
        "interviewerLens": "An interviewer may push you to separate what the article proves from what you are inferring.",
        "followUpQuestion": "What evidence would make you change your current interpretation of this story?",
        "suggestedAngles": [
            "Explain the stakeholder conflict",
            "Turn this into a 60-second PI answer",
            "Show the strongest counterargument",
        ],
    }


def normalize_mentor_payload(payload: dict[str, Any] | None, fallback: dict[str, Any]) -> dict[str, Any]:
    if not isinstance(payload, dict):
        return fallback
    angles = payload.get("suggestedAngles")
    if not isinstance(angles, list):
        angles = fallback["suggestedAngles"]
    angles = [str(item).strip()[:120] for item in angles if str(item).strip()][:4] or fallback["suggestedAngles"]
    return {
        "answer": short(payload.get("answer"), 3200) or fallback["answer"],
        "interviewerLens": short(payload.get("interviewerLens"), 400) or fallback["interviewerLens"],
        "followUpQuestion": short(payload.get("followUpQuestion"), 260) or fallback["followUpQuestion"],
        "suggestedAngles": angles,
    }


def mentor_reply(article: dict[str, Any], analysis: dict[str, Any], user: dict[str, Any], raw_question: Any) -> dict[str, Any]:
    question = clean_user_question(raw_question)
    history = mentor_history(user["id"], article["id"], limit=12)
    add_mentor_message(user["id"], article["id"], "user", question)

    fallback = fallback_mentor_response(question, article, analysis, user, history)
    payload = None
    try:
        payload = generate_json(build_mentor_prompt(question, article, analysis, user, history), temperature=0.35, num_predict=1400)
    except requests.RequestException:
        payload = None

    response = normalize_mentor_payload(payload, fallback)
    mentor_message = add_mentor_message(
        user["id"],
        article["id"],
        "mentor",
        response["answer"],
        {
            "interviewerLens": response["interviewerLens"],
            "followUpQuestion": response["followUpQuestion"],
            "suggestedAngles": response["suggestedAngles"],
        },
    )
    return {
        "message": mentor_message,
        "mentor": response,
        "history": mentor_history(user["id"], article["id"], limit=14),
        "suggestedPrompts": response["suggestedAngles"] or MENTOR_SUGGESTIONS,
    }


def mentor_thread(user_id: str, article_id: str) -> dict[str, Any]:
    return {"history": mentor_history(user_id, article_id, limit=14), "suggestedPrompts": MENTOR_SUGGESTIONS}

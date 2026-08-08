"""Draft-answer agent: RAG over the UK guidance knowledge base.

This never sends anything to a client directly — it only ever produces
a draft for the bookkeeper to review, edit, and approve. That's the
actual safety mechanism the client asked for, so this agent's job is
to draft well and cite its sources, not to decide when it's "confident
enough" to bypass review (there is no bypass).

Low-confidence retrieval still produces a draft, but is flagged in the
admin panel so the bookkeeper knows to read that one more carefully.
"""
from __future__ import annotations

import os

from .kb import kb

# Below this, flag the draft as "weak knowledge-base match" in the admin
# panel — it still gets drafted, but the reviewer's attention is a real
# safeguard when the retrieval itself is shaky.
LOW_CONFIDENCE_THRESHOLD = 0.16

SYSTEM = (
    "You are drafting a first-pass answer for a UK bookkeeper to review "
    "before it reaches a self-employed client. Answer ONLY using the "
    "provided guidance excerpts. Never state a specific number, rate, "
    "threshold, or deadline as fact unless it appears in the excerpts — "
    "if the excerpts don't cover the specific figure asked about, say "
    "so and suggest the bookkeeper confirm the current figure on "
    "gov.uk before sending. Keep the draft under 150 words, plain "
    "language suitable for a sole trader, not a tax lawyer. This is a "
    "DRAFT for human review, not a final answer — do not claim "
    "certainty you don't have."
)


def draft(question: str) -> dict:
    matches = kb.search(question, top_k=3)
    if not matches:
        return {
            "draft": "No relevant guidance found in the knowledge base for this question. Please answer manually.",
            "confidence": 0.0,
            "low_confidence": True,
            "sources": [],
            "engine": "none",
        }

    top_score = matches[0][1]
    sources = [{"id": a.id, "title": a.title, "score": round(s, 4)} for a, s in matches]
    text = _generate(question, matches)

    return {
        "draft": text,
        "confidence": round(top_score, 4),
        "low_confidence": top_score < LOW_CONFIDENCE_THRESHOLD,
        "sources": sources,
        "engine": "llm" if _has_key() else "extractive",
    }


def _has_key() -> bool:
    return bool(os.environ.get("ANTHROPIC_API_KEY") or os.environ.get("OPENAI_API_KEY"))


def _generate(question: str, matches: list) -> str:
    excerpts = "\n\n---\n\n".join(f"# {a.title}\n{a.text}" for a, _ in matches)
    if os.environ.get("ANTHROPIC_API_KEY"):
        try:
            return _anthropic(question, excerpts)
        except Exception:
            pass
    if os.environ.get("OPENAI_API_KEY"):
        try:
            return _openai(question, excerpts)
        except Exception:
            pass
    return _extractive(matches)


def _anthropic(question: str, excerpts: str) -> str:
    import anthropic

    client = anthropic.Anthropic(api_key=os.environ["ANTHROPIC_API_KEY"])
    resp = client.messages.create(
        model=os.environ.get("ANTHROPIC_MODEL", "claude-3-5-haiku-latest"),
        max_tokens=350,
        system=SYSTEM,
        messages=[{"role": "user", "content": f"Client question: {question}\n\nGuidance excerpts:\n{excerpts}"}],
    )
    return resp.content[0].text.strip() if resp.content else _extractive([])


def _openai(question: str, excerpts: str) -> str:
    from openai import OpenAI

    client = OpenAI(api_key=os.environ["OPENAI_API_KEY"])
    resp = client.chat.completions.create(
        model=os.environ.get("OPENAI_MODEL", "gpt-4o-mini"),
        temperature=0.2,
        messages=[
            {"role": "system", "content": SYSTEM},
            {"role": "user", "content": f"Client question: {question}\n\nGuidance excerpts:\n{excerpts}"},
        ],
    )
    return (resp.choices[0].message.content or "").strip()


def _extractive(matches: list) -> str:
    """No LLM key: return the top article directly rather than inventing prose."""
    if not matches:
        return "No matching guidance article was found."
    top_article, _ = matches[0]
    body_lines = [ln for ln in top_article.text.splitlines() if ln.strip() and not ln.startswith("#")]
    excerpt = " ".join(body_lines)[:450]
    return f"From “{top_article.title}”: {excerpt}\n\n(Draft only — please review against current gov.uk guidance before sending.)"

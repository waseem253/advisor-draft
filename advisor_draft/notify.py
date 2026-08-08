"""Client email notification — sent only after the bookkeeper approves an answer.

Dry-runs (logs, returns "dry-run") without RESEND_API_KEY set, so the
demo and the review flow work end-to-end with zero setup.
"""
from __future__ import annotations

import os

import httpx


def send_answer_email(to: str, question: str, answer: str) -> str:
    subject = "Your bookkeeping question — answer ready"
    body = (
        f"Hi,\n\nYour question has been reviewed and answered:\n\n"
        f"\"{question}\"\n\n{answer}\n\n"
        f"— This answer was drafted with AI assistance and personally reviewed and "
        f"approved before being sent to you."
    )
    key = os.environ.get("RESEND_API_KEY")
    from_addr = os.environ.get("NOTIFY_FROM_EMAIL", "consultations@advisordraft.example")
    if not key:
        print(f"[email:dry-run] -> {to}\n{subject}\n{body}")
        return "dry-run"
    try:
        r = httpx.post(
            "https://api.resend.com/emails",
            headers={"Authorization": f"Bearer {key}"},
            json={"from": from_addr, "to": to, "subject": subject, "text": body},
            timeout=15,
        )
        return "sent" if r.is_success else f"err:{r.status_code}"
    except Exception:
        return "error"

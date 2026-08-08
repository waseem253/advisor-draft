"""Consultation store.

In-process store so the live demo needs zero infra. Production swaps
in Postgres by implementing this same `ConsultationStore` interface —
no call-site changes.

Lifecycle: awaiting_payment -> paid -> drafted -> approved_sent

Recommended production schema:
  consultations(id pk, created_at, name, email, question, amount_pence,
    status, draft text, confidence float, low_confidence bool,
    sources jsonb, final_answer text, email_result text,
    paid_at, drafted_at, sent_at)
"""
from __future__ import annotations

import time
import uuid
from dataclasses import dataclass, field
from typing import Protocol


@dataclass
class Consultation:
    id: str
    name: str
    email: str
    question: str
    amount_pence: int = 2500
    status: str = "awaiting_payment"  # awaiting_payment -> paid -> drafted -> approved_sent
    draft: str | None = None
    confidence: float | None = None
    low_confidence: bool = False
    sources: list = field(default_factory=list)
    engine: str | None = None
    final_answer: str | None = None
    email_result: str | None = None
    created_at: float = field(default_factory=time.time)
    paid_at: float | None = None
    drafted_at: float | None = None
    sent_at: float | None = None

    @staticmethod
    def new_id() -> str:
        return f"C-{uuid.uuid4().hex[:6].upper()}"


class ConsultationStore(Protocol):
    def add(self, c: Consultation) -> None: ...
    def all(self) -> list[Consultation]: ...
    def get(self, cid: str) -> Consultation | None: ...


class InMemoryStore:
    def __init__(self) -> None:
        self._d: dict[str, Consultation] = {}

    def add(self, c: Consultation) -> None:
        self._d[c.id] = c

    def all(self) -> list[Consultation]:
        return sorted(self._d.values(), key=lambda c: c.created_at, reverse=True)

    def get(self, cid: str) -> Consultation | None:
        return self._d.get(cid)


# Swap this line for PostgresStore(...) in production.
store: ConsultationStore = InMemoryStore()

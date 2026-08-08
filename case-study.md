# AdvisorDraft — AI-Assisted Bookkeeping Consultations, Human-Approved

**Live demo:** https://advisor-draft.vercel.app · **Admin panel:** https://advisor-draft.vercel.app/admin

## The problem

A UK bookkeeper wants to offer paid AI-assisted consultations to sole traders and the self-employed — a client asks a bookkeeping or tax question, pays a fixed fee, and gets an answer grounded in public UK government guidance. The catch, stated explicitly in the brief, is the one that matters most: nothing AI-generated should ever reach a client without the bookkeeper personally reviewing and approving it first. That review step isn't a feature to bolt on later — it has to be the actual architecture.

## The build

A FastAPI service with four stages, each a plain, swappable module: a public consultation flow (landing page → question form → Stripe Checkout, real test-mode or a clickable mock when no keys are set); a RAG drafting agent that retrieves from a markdown knowledge base via TF-IDF and drafts an answer under a system prompt that explicitly forbids stating any number, rate, or deadline not present in the retrieved excerpts; an admin review queue where every draft sits — editable, with its sources and confidence score visible, and a **"weak KB match"** flag on low-confidence drafts so the bookkeeper knows exactly which ones need extra scrutiny; and a notification step that emails the client only after a human clicks Approve & send. There is no code path where an AI draft reaches a client unreviewed.

## Architecture

```
Client → /ask → consultation created (awaiting_payment)
   → Stripe Checkout (real test-mode, or mock if unconfigured)
   → payment confirmed (webhook or mock)
   → RAG agent retrieves + drafts (TF-IDF over gov.uk/HMRC-style markdown)
        → confidence surfaced; weak matches flagged, not hidden
   → draft sits in /admin — bookkeeper edits, approves
   → approval → email sent to client (dry-run without a Resend key)
```

Every external dependency — the LLM, Stripe, the email provider — sits behind an interface with a working fallback, so the entire flow above is clickable today with zero configuration: submit a question, pay through the mock checkout, watch a draft appear with its sources, edit it, approve it, and see the "email" logged. Wiring real credentials for any one of the three doesn't change any other part of the flow.

## Why it matters

- **The review gate is structural, not a policy note** — the system prompt can't assert figures it wasn't given, and the confidence score is a first-class signal in the UI, not buried in logs. This mirrors how I build every AI system that touches money or compliance: the model drafts, a human or deterministic check decides.
- **Honest about a synthetic knowledge base** — 18 representative articles stand in for a real gov.uk/HMRC export; the retrieval layer is behind one `search()` method specifically so scaling to the real ~hundreds of source pages, or swapping in pgvector, is a contained change.
- **Zero-setup, not zero-substance** — no keys still yields real retrieval, a real (extractive) draft, a real payment flow, and a real review-and-approve cycle. It's not a static mockup wearing a live-demo label.

## Stack

Python · FastAPI · TF-IDF retrieval · Anthropic / OpenAI (optional) · Stripe Checkout (test-mode + mock) · Resend (optional) · Vercel (Python runtime)

---

**Waseem Ahmad** — Principal Software Engineer / Generative AI Solution Architect

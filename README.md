# AdvisorDraft — AI-assisted bookkeeping consultations, human-approved

> A sole trader submits a bookkeeping/tax question and pays a fixed fee → an AI drafts an answer from UK gov.uk/HMRC-style guidance → a bookkeeper reviews, edits, and approves it in a review queue → only then does the client get an email. The AI never speaks to the client directly — that's not a limitation, it's the entire point.

**Live demo:** https://advisor-draft.vercel.app · **Admin/review panel:** https://advisor-draft.vercel.app/admin
**Stack:** Python · FastAPI · TF-IDF RAG · Anthropic/OpenAI (optional) · Stripe Checkout (test-mode + mock) · Resend (optional)

## Brief → implementation

| What was asked for | Where |
|---|---|
| Simple landing page + consultation request flow | `/` and `/ask` |
| Form submission (text question) | `POST /consultations` |
| AI draft from a public-UK-sources knowledge base | `advisor_draft/rag.py` + `advisor_draft/kb.py` — 18 representative articles as a stand-in for a real gov.uk/HMRC scrape; drop real scraped `.md` files into `kb/`, no code changes |
| Admin/review panel — view, edit, approve before sending | `/admin` — every draft sits here until a human approves it; nothing reaches a client unreviewed |
| Email notification once approved | `advisor_draft/notify.py` — sent only on approval, never before |
| Stripe (or similar) payment integration | `advisor_draft/payments.py` — real test-mode Stripe Checkout + webhook when keys are set; a clickable mock checkout when they're not, so the whole flow demos with zero configuration |
| RAG preferred over fine-tuning | TF-IDF retrieval today, behind one `search()` method so swapping in pgvector/embeddings at real scale is a contained change |
| Cost-efficient, maintainable MVP | No vector DB, no queue, no separate frontend build — one FastAPI service, in-memory store swappable for Postgres via one interface |

## Why the AI never sends anything itself

This was the most important design decision in the brief, so it's enforced in code, not just policy: `rag.py`'s system prompt explicitly forbids stating a number, rate, or deadline that isn't in the retrieved excerpts, and the confidence score from retrieval is surfaced in the admin panel as a **"weak KB match"** flag — a low-confidence draft still gets generated (so the bookkeeper has a starting point), but it's visibly flagged as needing extra scrutiny rather than looking identical to a well-grounded one. There is no path in this codebase where a draft reaches a client without a human clicking "Approve & send."

## How it works

1. Client submits a question at `/ask` → a consultation record is created (`awaiting_payment`) and they're sent to Stripe Checkout (or the mock equivalent).
2. On payment confirmation (real webhook or mock), the RAG agent retrieves the top matching guidance articles and drafts an answer, citing its sources and its own confidence.
3. The draft appears in `/admin`, editable, with sources and confidence visible.
4. The bookkeeper edits if needed and clicks **Approve & send** — only then does the client receive an email with the final answer.

No API keys? The extractive drafter (returns the best-matching article directly, clearly labeled "draft only"), the mock Stripe checkout, and dry-run email all run with zero setup — the entire flow above is clickable right now. Add `ANTHROPIC_API_KEY`/`OPENAI_API_KEY` for LLM-composed drafts, `STRIPE_SECRET_KEY` + `STRIPE_WEBHOOK_SECRET` for real payments, and `RESEND_API_KEY` to actually email clients — same code path.

## Run locally

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
uvicorn advisor_draft.main:app --reload   # http://localhost:8000
```

## Endpoints

- `GET  /`                        — landing page
- `GET  /ask`                     — consultation request form
- `POST /consultations`           — creates the record, redirects to checkout
- `GET  /mock-pay/{id}`           — demo checkout (only used without Stripe keys)
- `POST /webhook/stripe`          — real Stripe webhook (signature-verified)
- `GET  /admin`                   — review queue
- `POST /admin/{id}/approve`      — save edited answer + send email
- `GET  /api/consultations`       — JSON feed behind the admin panel
- `GET  /health`                  — status

## Swapping in your real knowledge base

Drop your exported gov.uk/HMRC markdown (or plain text saved as `.md`) into `kb/` — no code changes. For real production use at ~hundreds of articles, swap `kb.py`'s TF-IDF index for pgvector or a hosted embedding index behind the same `search()` method; nothing else in the pipeline needs to change.

## Built by

**Waseem Ahmad** — Principal Software Engineer / Generative AI Solution Architect. Portfolio at https://waseem-ahmad-portfolio.vercel.app

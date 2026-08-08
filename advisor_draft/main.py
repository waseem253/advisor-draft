"""FastAPI app: landing page + consultation flow + Stripe checkout + admin review panel."""
from __future__ import annotations

from fastapi import FastAPI, Form, Request
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse

from . import payments, rag
from .notify import send_answer_email
from .store import Consultation, store

app = FastAPI(title="AdvisorDraft", version="1.0.0")

FEE_PENCE = 2500  # £25.00 demo consultation fee


@app.get("/health")
def health() -> dict:
    return {"ok": True, "consultations": len(store.all())}


def _run_draft(c: Consultation) -> None:
    result = rag.draft(c.question)
    c.draft = result["draft"]
    c.confidence = result["confidence"]
    c.low_confidence = result["low_confidence"]
    c.sources = result["sources"]
    c.engine = result["engine"]
    c.status = "drafted"
    import time
    c.drafted_at = time.time()


# ---------------------------------------------------------------- public site

@app.get("/", response_class=HTMLResponse)
def landing() -> str:
    return _LANDING_HTML


@app.get("/ask", response_class=HTMLResponse)
def ask_form() -> str:
    return _ASK_HTML


@app.post("/consultations")
async def create_consultation(request: Request, name: str = Form(...), email: str = Form(...), question: str = Form(...)):
    c = Consultation(id=Consultation.new_id(), name=name, email=email, question=question, amount_pence=FEE_PENCE)
    store.add(c)
    base_url = str(request.base_url).rstrip("/")
    session = payments.create_checkout_session(c.id, FEE_PENCE, base_url)
    return RedirectResponse(session["checkout_url"], status_code=303)


@app.get("/mock-pay/{consultation_id}", response_class=HTMLResponse)
def mock_pay(consultation_id: str) -> str:
    c = store.get(consultation_id)
    if not c:
        return HTMLResponse("Not found", status_code=404)
    return _MOCK_PAY_HTML.replace("{{ID}}", c.id).replace("{{AMOUNT}}", f"{c.amount_pence/100:.2f}").replace("{{QUESTION}}", c.question)


@app.post("/mock-pay/{consultation_id}/confirm")
def mock_pay_confirm(consultation_id: str):
    c = store.get(consultation_id)
    if not c:
        return HTMLResponse("Not found", status_code=404)
    import time
    c.status = "paid"
    c.paid_at = time.time()
    _run_draft(c)
    return RedirectResponse(f"/pay/success?consultation_id={c.id}", status_code=303)


@app.post("/webhook/stripe")
async def stripe_webhook(request: Request):
    payload = await request.body()
    sig = request.headers.get("stripe-signature")
    try:
        event = payments.verify_webhook(payload, sig)
    except Exception:
        return JSONResponse({"error": "invalid signature"}, status_code=400)

    if event["type"] == "checkout.session.completed":
        session = event["data"]["object"]
        cid = session.get("metadata", {}).get("consultation_id")
        c = store.get(cid) if cid else None
        if c and c.status == "awaiting_payment":
            import time
            c.status = "paid"
            c.paid_at = time.time()
            _run_draft(c)
    return JSONResponse({"received": True})


@app.get("/pay/success", response_class=HTMLResponse)
def pay_success(consultation_id: str = "") -> str:
    return _SUCCESS_HTML.replace("{{ID}}", consultation_id)


@app.get("/pay/cancelled", response_class=HTMLResponse)
def pay_cancelled() -> str:
    return _CANCELLED_HTML


# ---------------------------------------------------------------- admin panel

def _c_dict(c: Consultation) -> dict:
    return {
        "id": c.id, "name": c.name, "email": c.email, "question": c.question,
        "amount_pence": c.amount_pence, "status": c.status,
        "draft": c.draft, "confidence": c.confidence, "low_confidence": c.low_confidence,
        "sources": c.sources, "engine": c.engine, "final_answer": c.final_answer,
        "email_result": c.email_result, "created_at": c.created_at,
    }


@app.get("/api/consultations")
def api_consultations() -> dict:
    rows = [_c_dict(c) for c in store.all()]
    total = len(rows)
    pending_review = sum(1 for r in rows if r["status"] == "drafted")
    sent = sum(1 for r in rows if r["status"] == "approved_sent")
    return {"consultations": rows, "agg": {"total": total, "pending_review": pending_review, "sent": sent}}


class ApproveBody:
    pass


@app.post("/admin/{consultation_id}/approve")
async def approve(consultation_id: str, request: Request):
    body = await request.json()
    c = store.get(consultation_id)
    if not c or c.status != "drafted":
        return JSONResponse({"error": "not found or not in drafted state"}, status_code=400)
    final_answer = (body or {}).get("answer", c.draft)
    c.final_answer = final_answer
    c.email_result = send_answer_email(c.email, c.question, final_answer)
    c.status = "approved_sent"
    import time
    c.sent_at = time.time()
    return {"status": "ok", "email_result": c.email_result}


@app.get("/admin", response_class=HTMLResponse)
def admin() -> str:
    return _ADMIN_HTML


# ---------------------------------------------------------------- templates

_BRAND_CSS = """
 :root{--ink:#16211f;--mut:#5c6b66;--paper:#f7f5ef;--card:#ffffff;--line:#e2ddd0;
       --accent:#1f6f5c;--accent-dark:#154f42;--warn:#b6752b;--bad:#a4432f}
 *{box-sizing:border-box;margin:0;padding:0}
 body{font-family:-apple-system,"Segoe UI",Roboto,Arial,sans-serif;background:var(--paper);color:var(--ink)}
"""

_LANDING_HTML = f"""<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>ClearLedger — AI-Assisted Bookkeeping Consultations</title>
<style>{_BRAND_CSS}
 .hero{{max-width:760px;margin:0 auto;padding:80px 24px 60px;text-align:center}}
 .tag{{font-size:.8rem;letter-spacing:.08em;text-transform:uppercase;color:var(--accent);font-weight:600}}
 h1{{font-size:2.6rem;line-height:1.15;margin:14px 0 18px;letter-spacing:-.01em}}
 .sub{{color:var(--mut);font-size:1.1rem;max-width:52ch;margin:0 auto 32px}}
 .btn{{display:inline-block;background:var(--accent);color:#fff;text-decoration:none;font-weight:600;
   padding:14px 30px;border-radius:8px;font-size:1rem}}
 .btn:hover{{background:var(--accent-dark)}}
 .strip{{background:var(--card);border-top:1px solid var(--line);border-bottom:1px solid var(--line);padding:50px 24px}}
 .cards{{max-width:900px;margin:0 auto;display:grid;grid-template-columns:1fr 1fr 1fr;gap:24px}}
 @media(max-width:760px){{.cards{{grid-template-columns:1fr}}}}
 .card{{padding:6px}} .card b{{display:block;font-size:1.5rem;color:var(--accent);margin-bottom:6px}}
 .card p{{color:var(--mut);font-size:.92rem}}
 footer{{text-align:center;color:var(--mut);font-size:.82rem;padding:34px}}
</style></head><body>
 <div class="hero">
   <div class="tag">For UK sole traders &amp; the self-employed</div>
   <h1>Get a bookkeeping or tax question answered — reviewed by a real bookkeeper, drafted with AI.</h1>
   <p class="sub">Ask your question, pay a small fixed fee, and get a clear answer grounded in gov.uk / HMRC guidance — an AI drafts it, a qualified bookkeeper reviews and approves every word before it reaches you.</p>
   <a class="btn" href="/ask">Ask a question — £{FEE_PENCE/100:.2f}</a>
 </div>
 <div class="strip">
   <div class="cards">
     <div class="card"><b>1. Ask</b><p>Submit your question in plain English — expenses, VAT, deadlines, whatever's on your mind.</p></div>
     <div class="card"><b>2. Reviewed</b><p>An AI drafts an answer from official guidance; a real bookkeeper reads, edits, and approves it.</p></div>
     <div class="card"><b>3. Answered</b><p>You get a clear, human-approved answer by email — never an unreviewed AI response.</p></div>
   </div>
 </div>
 <footer>ClearLedger is a demo brand for this build — swap in your real name, colors and logo with no code changes.</footer>
</body></html>"""

_ASK_HTML = f"""<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Ask a question — ClearLedger</title>
<style>{_BRAND_CSS}
 .wrap{{max-width:560px;margin:0 auto;padding:60px 24px}}
 h1{{font-size:1.7rem;margin-bottom:8px}} .sub{{color:var(--mut);margin-bottom:28px}}
 label{{display:block;font-size:.85rem;font-weight:600;margin:16px 0 6px}}
 input,textarea{{width:100%;border:1px solid var(--line);border-radius:8px;padding:11px 13px;
   font-size:.95rem;font-family:inherit;background:var(--card);color:var(--ink)}}
 textarea{{min-height:120px;resize:vertical}}
 .btn{{margin-top:22px;width:100%;background:var(--accent);color:#fff;border:0;border-radius:8px;
   padding:14px;font-size:1rem;font-weight:600;cursor:pointer}}
 .btn:hover{{background:var(--accent-dark)}}
 .fee{{color:var(--mut);font-size:.85rem;margin-top:10px;text-align:center}}
 a.back{{color:var(--mut);text-decoration:none;font-size:.85rem}}
</style></head><body>
 <div class="wrap">
   <a class="back" href="/">&larr; Back</a>
   <h1>Ask your question</h1>
   <p class="sub">Answered within 1 business day, reviewed and approved by a real bookkeeper before you see it.</p>
   <form method="post" action="/consultations">
     <label>Your name</label>
     <input name="name" required>
     <label>Email address</label>
     <input type="email" name="email" required>
     <label>Your question</label>
     <textarea name="question" required placeholder="e.g. Can I claim my home broadband bill as a business expense?"></textarea>
     <button class="btn" type="submit">Continue to payment — £{FEE_PENCE/100:.2f}</button>
     <p class="fee">Secure payment via Stripe. You'll receive your answer by email once reviewed.</p>
   </form>
 </div>
</body></html>"""

_MOCK_PAY_HTML = f"""<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Demo payment — ClearLedger</title>
<style>{_BRAND_CSS}
 .wrap{{max-width:440px;margin:80px auto;padding:32px;background:var(--card);border:1px solid var(--line);border-radius:12px;text-align:center}}
 h1{{font-size:1.3rem;margin-bottom:6px}} .amt{{font-size:2rem;font-weight:700;color:var(--accent);margin:16px 0}}
 .q{{color:var(--mut);font-size:.88rem;margin-bottom:20px;font-style:italic}}
 .btn{{width:100%;background:var(--accent);color:#fff;border:0;border-radius:8px;padding:14px;
   font-size:1rem;font-weight:600;cursor:pointer}}
 .note{{color:var(--mut);font-size:.78rem;margin-top:14px}}
</style></head><body>
 <div class="wrap">
   <h1>Demo checkout</h1>
   <p class="note">No STRIPE_SECRET_KEY configured — this simulates a successful Stripe Checkout payment for the demo. With live keys, this becomes a real Stripe Checkout session.</p>
   <div class="amt">£{{{{AMOUNT}}}}</div>
   <p class="q">"{{{{QUESTION}}}}"</p>
   <form method="post" action="/mock-pay/{{{{ID}}}}/confirm">
     <button class="btn" type="submit">Pay £{{{{AMOUNT}}}} (demo)</button>
   </form>
 </div>
</body></html>"""

_SUCCESS_HTML = """<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Thank you — ClearLedger</title>
<style>{css}
 .wrap{{max-width:480px;margin:100px auto;padding:32px;text-align:center}}
 h1{{font-size:1.6rem;margin-bottom:10px}} p{{color:var(--mut)}}
 .id{{font-family:ui-monospace,monospace;font-size:.8rem;color:var(--mut);margin-top:18px}}
</style></head><body>
 <div class="wrap">
   <h1>Payment received</h1>
   <p>Your question is being drafted and will be reviewed by a bookkeeper shortly. You'll get an email once it's approved.</p>
   <p class="id">Reference: {{ID}}</p>
 </div>
</body></html>""".format(css=_BRAND_CSS)

_CANCELLED_HTML = """<!doctype html><html lang="en"><head><meta charset="utf-8">
<title>Payment cancelled — ClearLedger</title>
<style>{css}
 .wrap{{max-width:480px;margin:100px auto;padding:32px;text-align:center}}
</style></head><body><div class="wrap"><h1>Payment cancelled</h1><p><a href="/ask">Try again</a></p></div></body></html>""".format(css=_BRAND_CSS)

_ADMIN_HTML = """<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Review queue — ClearLedger Admin</title>
<style>
 :root{--ink:#16211f;--mut:#5c6b66;--paper:#f7f5ef;--card:#ffffff;--line:#e2ddd0;
       --accent:#1f6f5c;--accent-dark:#154f42;--warn:#b6752b;--bad:#a4432f}
 *{box-sizing:border-box;margin:0;padding:0}
 body{font-family:-apple-system,"Segoe UI",Roboto,Arial,sans-serif;background:var(--paper);color:var(--ink);padding:28px}
 .wrap{max-width:980px;margin:0 auto}
 h1{font-size:1.4rem} .sub{color:var(--mut);font-size:.88rem;margin:4px 0 22px}
 .grid{display:grid;grid-template-columns:1fr 1fr 1fr;gap:14px;margin-bottom:22px}
 .kpi{background:var(--card);border:1px solid var(--line);border-radius:10px;padding:16px 18px}
 .kpi b{display:block;font-size:22px} .kpi span{color:var(--mut);font-size:12px}
 .item{background:var(--card);border:1px solid var(--line);border-radius:10px;padding:18px 20px;margin-bottom:14px}
 .item .top{display:flex;justify-content:space-between;align-items:baseline;gap:10px;flex-wrap:wrap}
 .item .top b{font-size:.95rem} .item .top span{font-size:.78rem;color:var(--mut)}
 .pill{display:inline-block;padding:2px 9px;border-radius:999px;font-size:11px;font-weight:600}
 .pill.awaiting_payment{background:#5c6b6622;color:#5c6b66}
 .pill.paid{background:#1f6f5c22;color:#1f6f5c}
 .pill.drafted{background:#b6752b22;color:#b6752b}
 .pill.approved_sent{background:#1f6f5c22;color:#1f6f5c}
 .pill.weak{background:#a4432f22;color:#a4432f;margin-left:6px}
 .q{color:var(--mut);font-size:.88rem;margin:8px 0;font-style:italic}
 textarea{width:100%;min-height:110px;margin-top:8px;border:1px solid var(--line);border-radius:8px;
   padding:10px 12px;font-size:.9rem;font-family:inherit;background:var(--paper);color:var(--ink)}
 .src{display:inline-block;background:var(--paper);border:1px solid var(--line);border-radius:5px;
   padding:2px 7px;margin:2px;font-size:11px;color:var(--mut)}
 .row{display:flex;gap:10px;margin-top:10px;align-items:center}
 button{background:var(--accent);color:#fff;border:0;border-radius:7px;padding:9px 16px;
   font-size:.85rem;font-weight:600;cursor:pointer}
 button:hover{background:var(--accent-dark)}
 .sent{color:var(--mut);font-size:.85rem}
 .empty{color:var(--mut);text-align:center;padding:30px 0}
</style></head>
<body><div class="wrap">
 <h1>Review queue</h1>
 <p class="sub">Every AI draft below is unsent until you approve it. Edit freely before sending.</p>
 <div class="grid" id="kpis"></div>
 <div id="items"></div>
 <div id="empty" class="empty" style="display:none">No consultations yet.</div>
</div>
<script>
function pill(cls, text){ return `<span class="pill ${cls}">${text}</span>`; }
function fmtTime(ts){ return new Date(ts*1000).toLocaleString(); }

async function approve(id, btn){
  const ta = document.getElementById('answer-'+id);
  btn.disabled = true; btn.textContent = 'Sending...';
  await fetch(`/admin/${id}/approve`, {method:'POST', headers:{'Content-Type':'application/json'},
    body: JSON.stringify({answer: ta.value})});
  await load();
}

function itemHTML(c){
  let srcs = (c.sources||[]).map(s => `<span class="src">${s.title} · ${s.score}</span>`).join('');
  let body = '';
  if(c.status === 'awaiting_payment'){
    body = `<p class="q">Awaiting payment — draft will be generated automatically once paid.</p>`;
  } else if(c.status === 'paid'){
    body = `<p class="q">Payment received — generating draft...</p>`;
  } else if(c.status === 'drafted'){
    body = `
      <div style="margin-top:6px">${srcs}</div>
      <textarea id="answer-${c.id}">${(c.draft||'').replace(/</g,'&lt;')}</textarea>
      <div class="row">
        <button onclick="approve('${c.id}', this)">Approve &amp; send</button>
        <span class="sent">confidence ${c.confidence} · engine ${c.engine}</span>
      </div>`;
  } else if(c.status === 'approved_sent'){
    body = `<div style="margin-top:6px">${srcs}</div>
      <p class="q" style="margin-top:8px">${(c.final_answer||'').replace(/</g,'&lt;')}</p>
      <p class="sent">Sent to ${c.email} — ${c.email_result}</p>`;
  }
  return `
    <div class="item">
      <div class="top">
        <b>${c.name} &lt;${c.email}&gt;</b>
        <span>${pill(c.status, c.status)} ${c.low_confidence && c.status !== 'awaiting_payment' && c.status !== 'paid' ? pill('weak','weak KB match') : ''} &middot; ${fmtTime(c.created_at)}</span>
      </div>
      <p class="q">"${c.question}"</p>
      ${body}
    </div>`;
}

async function load(){
  const res = await fetch('/api/consultations');
  const data = await res.json();
  document.getElementById('kpis').innerHTML = `
    <div class="kpi"><b>${data.agg.total}</b><span>Total consultations</span></div>
    <div class="kpi"><b>${data.agg.pending_review}</b><span>Awaiting your review</span></div>
    <div class="kpi"><b>${data.agg.sent}</b><span>Answered &amp; sent</span></div>`;
  const items = document.getElementById('items');
  const empty = document.getElementById('empty');
  if(data.consultations.length === 0){ items.innerHTML=''; empty.style.display='block'; return; }
  empty.style.display='none';
  items.innerHTML = data.consultations.map(itemHTML).join('');
}
load();
setInterval(load, 4000);
</script>
</body></html>"""

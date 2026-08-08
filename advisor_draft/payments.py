"""Stripe Checkout — real test-mode integration, with a mock fallback.

Without STRIPE_SECRET_KEY set, "checkout" is simulated: the demo builds
a link to our own /mock-pay endpoint that marks the consultation paid
immediately, so the full flow (submit → pay → draft → review → email)
is clickable with zero setup. With a real Stripe test key, this creates
an actual Checkout Session and the webhook does real signature
verification — same code path either way from the caller's side.
"""
from __future__ import annotations

import os


def is_live() -> bool:
    return bool(os.environ.get("STRIPE_SECRET_KEY"))


def create_checkout_session(consultation_id: str, amount_pence: int, base_url: str) -> dict:
    success_url = f"{base_url}/pay/success?consultation_id={consultation_id}"
    cancel_url = f"{base_url}/pay/cancelled?consultation_id={consultation_id}"

    if not is_live():
        return {
            "mode": "mock",
            "checkout_url": f"{base_url}/mock-pay/{consultation_id}",
        }

    import stripe

    stripe.api_key = os.environ["STRIPE_SECRET_KEY"]
    session = stripe.checkout.Session.create(
        mode="payment",
        line_items=[{
            "price_data": {
                "currency": "gbp",
                "product_data": {"name": "Bookkeeping consultation"},
                "unit_amount": amount_pence,
            },
            "quantity": 1,
        }],
        metadata={"consultation_id": consultation_id},
        success_url=success_url,
        cancel_url=cancel_url,
    )
    return {"mode": "live", "checkout_url": session.url, "session_id": session.id}


def verify_webhook(payload: bytes, sig_header: str | None) -> dict:
    """Raises on an invalid signature. Only meaningful when live."""
    import stripe

    secret = os.environ["STRIPE_WEBHOOK_SECRET"]
    event = stripe.Webhook.construct_event(payload, sig_header, secret)
    return event

"""Emails about orders. Sent after the database transaction commits, so nobody is told about something that was
rolled back. Plain text, in the same voice as the storefront."""

import logging

from django.conf import settings
from django.core.mail import send_mail
from django.db import transaction

log = logging.getLogger("veyra.orders")


def _send(subject: str, body: str, to: list[str]) -> None:
    to = [t for t in to if t]
    if not to:
        return

    def go():
        try:
            send_mail(subject, body, settings.DEFAULT_FROM_EMAIL, to)
        except Exception:  # an email failure must never undo an order change
            log.exception("could not send %r", subject)

    transaction.on_commit(go)


def _site() -> str:
    return settings.FRONTEND_URL.rstrip("/")


def new_order_for_seller(sub) -> None:
    if sub.seller_id is None:
        return
    items = "\n".join(f"- {l.quantity} × {l.product_name} ({l.colour}, {l.size})" for l in sub.lines.all())
    _send(f"New VEYRA order {sub.number}", f"Hello,\n\nA customer has paid for:\n\n{items}\n\n"
          f"Please confirm you have the stock and accept the order: {_site()}/seller/orders/{sub.number}\n\nVEYRA", [sub.seller.email])


def shipment_update(sub, action: str) -> None:
    order = sub.order
    what = {
        "dispatch": f"is on its way ({sub.courier} {sub.tracking_reference})".replace("  ", " "),
        "deliver": "has been delivered" if not order.is_collection else "has been collected",
        "delivery_failed": "couldn’t be delivered. We’ll be in touch about a new delivery",
        "ready": "is ready for collection",
    }[action]
    _send(f"Your VEYRA order {order.number}", f"Hello {order.full_name.split()[0]},\n\nThe part of your order from {sub.seller_name} "
          f"{what}.\n\nTrack it here: {_site()}/track?order={order.number}\n\nIf something isn’t right, you can report it from your order page.\n\nVEYRA",
          [order.email])


def refund_update(refund) -> None:
    order = refund.order
    if refund.status == "paid":
        body = (f"We’ve returned {refund.amount_paid} {order.currency} for order {order.number} "
                f"({refund.method}, reference {refund.reference}). It can take a few days to show.")
    else:
        body = f"We’re refunding {refund.amount} {order.currency} for order {order.number}. We’ll email you when the money has been sent."
    _send(f"Refund for VEYRA order {order.number}", f"Hello {order.full_name.split()[0]},\n\n{body}\n\nVEYRA", [order.email])


def issue_for_operations(issue) -> None:
    sub = issue.suborder
    log.warning("problem reported on %s by %s: %s", sub.number, issue.raised_by, issue.message)
    _send(f"Problem reported on {sub.number}", f"{issue.get_raised_by_display()} reported: {issue.get_kind_display()}\n\n{issue.message}\n\n"
          f"Order {sub.order.number}, seller {sub.seller_name}.", [getattr(settings, "OPERATIONS_EMAIL", "")])

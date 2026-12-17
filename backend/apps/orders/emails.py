"""What customers, sellers and VEYRA's staff are told about orders. Everything goes through the notifications app, so it
is recorded in the inbox (for people with an account) and emailed after the commit, never for a change that rolled back."""

from apps.notifications.services import backend, notify, notify_staff, notify_seller


def _first(order) -> str:
    return (order.full_name or "").split(" ")[0]


def _link(order) -> str:
    return f"/account/orders/{order.number}" if order.user_id else f"/track?order={order.number}"


def _customer(order, kind: str, title: str, body: str, action: str = "View your order"):
    return notify(kind, user=order.user, email=order.email, name=_first(order), title=title, body=body,
                  link=_link(order), action=action)


def _items(lines) -> str:
    return "\n".join(f"{l.quantity} × {l.product_name} ({l.colour}, {l.size})" for l in lines)


def placed(order, instructions: dict) -> None:
    from .models import OrderLine

    lines = OrderLine.objects.filter(suborder__order=order)
    bank = instructions.get("bank") or {}
    bank_text = "\n".join(f"{k.replace('_', ' ').capitalize()}: {v}" for k, v in bank.items())
    _customer(order, "order.placed", f"We’ve got your order {order.number}",
              f"Thank you for your order.\n\n{_items(lines)}\n\nTotal: {order.currency} {order.total}\n\n"
              f"{instructions.get('message', '')}" + (f"\n\n{bank_text}" if bank_text else ""))


def paid(order) -> None:
    _customer(order, "order.paid", f"Payment received for {order.number}",
              f"We’ve received your payment of {order.currency} {order.total}. Your order is with the "
              f"seller{'s' if order.suborders.count() > 1 else ''} now; we’ll tell you when it’s on its way.")


def cancelled(order, reason: str) -> None:
    _customer(order, "order.cancelled", f"Order {order.number} is cancelled",
              f"Your order has been cancelled ({reason.rstrip('.')}). Nothing was charged, and the pieces are back on sale.")


def expired(order) -> None:
    _customer(order, "order.expired", f"Order {order.number} has expired",
              "We didn’t receive payment in time, so the order has expired and the pieces went back on sale. "
              "If you already paid, reply with your payment reference and we’ll sort it out.", action="Shop again")


def payment_failed(payment, reason: str) -> None:
    order = payment.order
    _customer(order, "order.payment_failed", f"We couldn’t confirm your payment for {order.number}",
              f"We couldn’t confirm payment {payment.reference}: {reason.rstrip('.')}. Your order is still waiting for "
              "payment; please check with your bank or contact us.")
    notify_staff("staff.payment_failed", title=f"Payment failed: {payment.reference}",
                 body=f"Payment {payment.reference} for order {order.number} ({order.currency} {payment.amount}) was "
                      f"marked failed: {reason}", link=backend(f"/django-admin/payments/payment/{payment.pk}/change/"))


def new_order_for_seller(sub) -> None:
    if sub.seller_id is None:
        return
    notify_seller("seller.new_order", sub.seller, title=f"New VEYRA order {sub.number}",
                  body=f"A customer has paid for:\n\n{_items(sub.lines.all())}\n\nPlease confirm you have the stock and accept the order.",
                  link=f"/seller/orders/{sub.number}", action="Open the order")


def shipment_update(sub, action: str) -> None:
    order = sub.order
    kind, what = {
        "dispatch": ("order.dispatched", f"is on its way ({sub.courier} {sub.tracking_reference})".replace("  ", " ").replace("( ", "(")),
        "deliver": ("order.delivered", "has been delivered" if not order.is_collection else "has been collected"),
        "delivery_failed": ("order.delivery_failed", "couldn’t be delivered. We’ll be in touch about a new delivery"),
        "ready": ("order.ready", "is ready for collection"),
    }[action]
    title = {"order.dispatched": "is on its way", "order.delivered": "has arrived", "order.delivery_failed": "couldn’t be delivered",
             "order.ready": "is ready to collect"}[kind]
    _customer(order, kind, f"Your order {order.number} {title}",
              f"The part of your order from {sub.seller_name} {what}.\n\nIf something isn’t right, you can report it from your order page.",
              action="Track your order")


def refund_update(refund) -> None:
    order = refund.order
    if refund.status == "paid":
        body = (f"We’ve returned {refund.amount_paid} {order.currency} for order {order.number} "
                f"({refund.method}, reference {refund.reference}). It can take a few days to show.")
    else:
        body = f"We’re refunding {refund.amount} {order.currency} for order {order.number}. We’ll email you when the money has been sent."
    _customer(order, "order.refund", f"Refund for VEYRA order {order.number}", body)


def issue_reported(issue) -> None:
    """A problem with a shipment. A customer's becomes a dispute ticket that VEYRA handles; a seller's goes to staff."""
    from apps.support import services as support

    if issue.raised_by == issue.By.CUSTOMER:
        support.open_for_issue(issue)
        return
    sub = issue.suborder
    notify_staff("staff.dispute", title=f"Problem on {sub.number}: {issue.get_kind_display()}",
                 body=f"{issue.get_raised_by_display()} reported: {issue.get_kind_display()}\n\n{issue.message}\n\n"
                      f"Order {sub.order.number}, seller {sub.seller_name}. The seller’s payment for this shipment is on hold until it’s resolved.",
                 link=backend(f"/django-admin/orders/order/{sub.order_id}/change/"))

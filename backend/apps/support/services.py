"""
Support tickets: opening one, the conversation, and VEYRA's handling (assign, prioritise, resolve, close).

Who can see a ticket: the person who opened it (signed in, or a guest holding the private link we emailed them) and
staff who handle support. Internal notes are never shown outside VEYRA. Sellers don't see customers' tickets about
their store; VEYRA speaks to each side.
"""

import hashlib
import hmac
import random
import secrets

from django.db import transaction
from django.utils import timezone
from rest_framework.exceptions import APIException, ValidationError

from apps.accounts.roles import AccountType, Capability
from apps.notifications.services import backend, notify, notify_staff

from .models import (CUSTOMER_KINDS, SELLER_KINDS, Audience, Priority, Role, Ticket, TicketEvent, TicketKind, TicketMessage,
                     TicketStatus)

E = TicketEvent.Kind
MAX_MESSAGE = 5000


class SupportRuleBroken(APIException):
    status_code = 409
    default_code = "support_rule"


def _number() -> str:
    for _ in range(20):
        n = f"SP-{random.SystemRandom().randint(100000, 999999)}"
        if not Ticket.objects.filter(number=n).exists():
            return n
    raise RuntimeError("No free ticket number.")


def _hash(key: str) -> str:
    return hashlib.sha256(key.encode()).hexdigest()


def guest_ticket(number: str, key: str) -> Ticket | None:
    t = Ticket.objects.filter(number=number.upper(), requester__isnull=True).first()
    if t is None or not key or not hmac.compare_digest(t.access_key_hash, _hash(key)):
        return None
    return t


def _text(value: str, field: str, what: str, limit: int = MAX_MESSAGE) -> str:
    value = (value or "").strip()
    if not value:
        raise ValidationError({field: [what]})
    if len(value) > limit:
        raise ValidationError({field: [f"Keep it under {limit} characters."]})
    return value


def link_for(ticket: Ticket, key: str = "") -> str:
    if ticket.requester_id is None:
        return f"/support/{ticket.number}?key={key}" if key else ""
    return f"/seller/support/{ticket.number}" if ticket.audience == Audience.SELLER else f"/account/support/{ticket.number}"


def _staff_link(ticket: Ticket) -> str:
    return backend(f"/django-admin/support/ticket/{ticket.pk}/change/")


@transaction.atomic
def open_ticket(*, user, email: str, name: str, kind: str, subject: str, message: str, order=None, suborder=None,
                issue_kind: str = "", audience: str = Audience.CUSTOMER) -> tuple[Ticket, str]:
    """Open a ticket. Returns it with the guest's private key ("" for people with an account, who use their account).
    A dispute about a shipment is raised as a problem on the shipment, which holds the seller's payment, and its
    ticket is opened from there (open_for_issue)."""
    from apps.orders import services as orders
    from apps.orders.models import OrderStatus, ShipmentIssue

    # A seller can also shop, so the screen they write from says which side of VEYRA they are on.
    if audience == Audience.SELLER and (user is None or user.account_type not in {AccountType.SELLER, AccountType.STORE_STAFF}):
        raise ValidationError({"audience": ["Only sellers can write from the seller area."]})
    if audience == Audience.SELLER and kind == TicketKind.ORDER and suborder is None and order is not None:
        raise ValidationError({"order": ["Choose the shipment it’s about."]})
    allowed = SELLER_KINDS if audience == Audience.SELLER else CUSTOMER_KINDS
    if kind not in {k.value for k in allowed}:
        raise ValidationError({"kind": ["Choose what it’s about."]})
    email = (user.email if user else (email or "")).strip().lower()
    name = ((user.full_name if user else "") or (name or "").strip() or email.split("@")[0])[:120]
    if not email:
        raise ValidationError({"email": ["Enter your email address so we can reply."]})
    body = _text(message, "message", "Write your message.")
    subject = (subject or "").strip()[:150]

    if suborder is not None:
        order = suborder.order
    if audience == Audience.SELLER:
        if suborder is not None and suborder.seller_id != _store_of(user):
            raise ValidationError({"order": ["Choose one of your store’s orders."]})
    elif order is not None and (user is None or order.user_id != user.pk):
        raise ValidationError({"order": ["Choose one of your own orders."]})
    if kind in {TicketKind.REFUND, TicketKind.DISPUTE} and order is None:
        raise ValidationError({"order": ["Choose the order it’s about."]})
    if kind == TicketKind.REFUND and order.status != OrderStatus.PAID:
        raise SupportRuleBroken("Only a paid order can be refunded. An unpaid order can simply be cancelled from its page.")

    if kind == TicketKind.DISPUTE:
        if audience == Audience.SELLER:
            raise ValidationError({"kind": ["Report a problem from the order’s page in the seller area."]})
        if suborder is None:
            subs = list(order.suborders.all())
            if len(subs) != 1:
                raise ValidationError({"suborder": ["Choose which delivery it’s about."]})
            suborder = subs[0]
        issue = orders.report_issue(suborder, user, issue_kind or ShipmentIssue.Kind.OTHER, body, ShipmentIssue.By.CUSTOMER)
        ticket = issue.ticket
        if subject:
            ticket.subject = subject
            ticket.save(update_fields=["subject"])
        return ticket, ""

    key = "" if user else secrets.token_urlsafe(24)
    ticket = Ticket.objects.create(
        number=_number(), audience=audience, requester=user, email=email, name=name, kind=kind,
        subject=subject or f"{TicketKind(kind).label}{f' – {order.number}' if order else ''}",
        priority=Priority.HIGH if kind in {TicketKind.REFUND, TicketKind.COMPLAINT} else Priority.NORMAL,
        order=order, suborder=suborder, seller=suborder.seller if suborder else None,
        access_key_hash=_hash(key) if key else "", last_message_at=timezone.now())
    TicketMessage.objects.create(ticket=ticket, author=user, role=Role.SELLER if audience == Audience.SELLER else Role.CUSTOMER, body=body)
    TicketEvent.objects.create(ticket=ticket, kind=E.OPENED, by=user)
    _acknowledge(ticket, key)
    notify_staff("staff.ticket", title=f"{ticket.get_kind_display()}: {ticket.subject}"[:200],
                 body=f"{ticket.name} ({ticket.email}) wrote:\n\n{body[:1000]}", link=_staff_link(ticket), action="Open the ticket")
    return ticket, key


def _store_of(user) -> int | None:
    """The store's owner id. Not limited to open stores: a suspended seller still needs to reach us."""
    if user.account_type == AccountType.SELLER:
        return user.pk
    m = getattr(user, "store_membership", None)
    return m.store_id if m else None


def _acknowledge(ticket: Ticket, key: str = "") -> None:
    kind = "seller.support_reply" if ticket.audience == Audience.SELLER else "support.update"
    notify(kind, user=ticket.requester, email=ticket.email, name=ticket.name.split(" ")[0],
           title=f"We’ve got your message ({ticket.number})",
           body=f"Thanks for writing to VEYRA about “{ticket.subject}”. A person will reply, usually within one working day."
                + ("" if ticket.requester_id else " Keep this email: the button below is your private link to the conversation."),
           link=link_for(ticket, key), action="View the conversation")


def open_for_issue(issue) -> Ticket:
    """Called by orders.report_issue when a customer reports a problem with a shipment."""
    sub = issue.suborder
    order = sub.order
    ticket = Ticket.objects.create(
        number=_number(), audience=Audience.CUSTOMER, requester=issue.user if issue.user_id else order.user, email=order.email,
        name=order.full_name, kind=TicketKind.DISPUTE, subject=f"{issue.get_kind_display()} – {sub.number}",
        priority=Priority.HIGH, order=order, suborder=sub, issue=issue, seller=sub.seller, last_message_at=timezone.now())
    TicketMessage.objects.create(ticket=ticket, author=issue.user, role=Role.CUSTOMER, body=issue.message)
    TicketEvent.objects.create(ticket=ticket, kind=E.OPENED, by=issue.user, note="Problem reported on the shipment")
    key = ""
    if ticket.requester_id is None:
        key = secrets.token_urlsafe(24)
        ticket.access_key_hash = _hash(key)
        ticket.save(update_fields=["access_key_hash"])
    _acknowledge(ticket, key)
    notify_staff("staff.dispute", title=f"Dispute on {sub.number}: {issue.get_kind_display()}",
                 body=f"{order.full_name} reported: {issue.get_kind_display()}\n\n{issue.message}\n\nOrder {order.number}, "
                      f"seller {sub.seller_name}. The seller’s payment for this shipment is on hold until it’s resolved.",
                 link=_staff_link(ticket), action="Open the dispute")
    return ticket


def issue_resolved(issue) -> None:
    """orders.resolve_issue was used directly: resolve the dispute's ticket too."""
    t = Ticket.objects.select_for_update().filter(issue=issue).first()
    if t and t.status not in {TicketStatus.RESOLVED, TicketStatus.CLOSED}:
        _resolve(t, issue.resolved_by, issue.resolution)


def _locked(ticket: Ticket) -> Ticket:
    return Ticket.objects.select_for_update(of=("self",)).select_related("requester", "assigned_to", "issue").get(pk=ticket.pk)


def is_staff(user) -> bool:
    return user is not None and user.is_authenticated and user.has_capability(Capability.SUPPORT_HANDLE)


@transaction.atomic
def reply(ticket: Ticket, user, body: str, *, internal: bool = False, as_staff: bool = False) -> TicketMessage:
    """A message from the requester (signed in or guest: user None) or from VEYRA's staff (`as_staff`)."""
    ticket = _locked(ticket)
    body = _text(body, "body", "Write a reply.")
    now = timezone.now()
    if ticket.status == TicketStatus.CLOSED:
        raise SupportRuleBroken("This conversation is closed. Start a new one if you need more help.")
    if as_staff:
        msg = TicketMessage.objects.create(ticket=ticket, author=user, role=Role.STAFF, body=body, internal=internal)
        TicketEvent.objects.create(ticket=ticket, kind=E.NOTE if internal else E.REPLIED, by=user)
        if internal:
            return msg
        ticket.status = TicketStatus.PENDING if ticket.status != TicketStatus.RESOLVED else ticket.status
        ticket.first_response_at = ticket.first_response_at or now
        ticket.assigned_to = ticket.assigned_to or user
        ticket.last_message_at = now
        ticket.save(update_fields=["status", "first_response_at", "assigned_to", "last_message_at", "updated_at"])
        kind = "seller.support_reply" if ticket.audience == Audience.SELLER else "support.reply"
        notify(kind, user=ticket.requester, email=ticket.email, name=ticket.name.split(" ")[0],
               title=f"VEYRA replied: {ticket.subject}"[:200],
               body=f"{body}\n\n" + (f"Reply on the conversation page ({ticket.number})." if ticket.requester_id else
                                     f"To reply, use the private link in our first email about {ticket.number}."),
               link=link_for(ticket) or "/info/contact", action="Reply")
        return msg

    role = Role.SELLER if ticket.audience == Audience.SELLER else Role.CUSTOMER
    msg = TicketMessage.objects.create(ticket=ticket, author=user, role=role, body=body)
    reopened = ticket.status == TicketStatus.RESOLVED
    ticket.status, ticket.last_message_at = TicketStatus.OPEN, now
    ticket.save(update_fields=["status", "last_message_at", "updated_at"])
    TicketEvent.objects.create(ticket=ticket, kind=E.REOPENED if reopened else E.REPLIED, by=user)
    title, text = f"New reply on {ticket.number}: {ticket.subject}"[:200], f"{ticket.name} wrote:\n\n{body[:1000]}"
    if ticket.assigned_to and ticket.assigned_to.is_active:
        notify("staff.ticket_reply", user=ticket.assigned_to, title=title, body=text, link=_staff_link(ticket), action="Open the ticket")
    else:
        notify_staff("staff.ticket_reply", title=title, body=text, link=_staff_link(ticket), action="Open the ticket")
    return msg


@transaction.atomic
def assign(ticket: Ticket, to, by) -> Ticket:
    ticket = _locked(ticket)
    if to is not None and not is_staff(to):
        raise ValidationError({"assigned_to": ["Choose someone who handles support."]})
    ticket.assigned_to = to
    ticket.save(update_fields=["assigned_to", "updated_at"])
    TicketEvent.objects.create(ticket=ticket, kind=E.ASSIGNED, by=by, note=to.email if to else "Unassigned")
    if to is not None and to != by:
        notify("staff.ticket", user=to, title=f"Assigned to you: {ticket.subject}"[:200],
               body=f"{by.email} gave you ticket {ticket.number}.", link=_staff_link(ticket), action="Open the ticket")
    return ticket


@transaction.atomic
def set_priority(ticket: Ticket, priority: str, by) -> Ticket:
    if priority not in Priority.values:
        raise ValidationError({"priority": ["Choose normal or high."]})
    ticket = _locked(ticket)
    ticket.priority = priority
    ticket.save(update_fields=["priority", "updated_at"])
    TicketEvent.objects.create(ticket=ticket, kind=E.PRIORITY, by=by, note=Priority(priority).label)
    return ticket


def _resolve(ticket: Ticket, by, resolution: str) -> None:
    now = timezone.now()
    ticket.status, ticket.resolved_at, ticket.resolution = TicketStatus.RESOLVED, now, resolution
    ticket.save(update_fields=["status", "resolved_at", "resolution", "updated_at"])
    TicketEvent.objects.create(ticket=ticket, kind=E.RESOLVED, by=by, note=resolution[:300])
    kind = "seller.support_reply" if ticket.audience == Audience.SELLER else "support.update"
    notify(kind, user=ticket.requester, email=ticket.email, name=ticket.name.split(" ")[0],
           title=f"Resolved: {ticket.subject}"[:200],
           body=f"{resolution}\n\nIf this doesn’t settle it, reply on the conversation page and we’ll pick it up again.",
           link=link_for(ticket) or "/info/contact", action="View the conversation")


@transaction.atomic
def resolve(ticket: Ticket, by, resolution: str) -> Ticket:
    """Settle it. For a dispute this also resolves the shipment's problem, which releases the seller's payment
    unless something else holds it."""
    from apps.orders import services as orders

    ticket = _locked(ticket)
    resolution = _text(resolution, "resolution", "Say how it was resolved; the customer will see this.", 1000)
    if ticket.status in {TicketStatus.RESOLVED, TicketStatus.CLOSED}:
        raise SupportRuleBroken(f"This ticket is already {ticket.get_status_display().lower()}.")
    _resolve(ticket, by, resolution)
    if ticket.issue_id and ticket.issue.resolved_at is None:
        orders.resolve_issue(ticket.issue, by, resolution[:500])
    return ticket


@transaction.atomic
def close(ticket: Ticket, by) -> Ticket:
    ticket = _locked(ticket)
    if ticket.status == TicketStatus.CLOSED:
        raise SupportRuleBroken("This conversation is already closed.")
    if ticket.issue_id and ticket.issue.resolved_at is None:
        raise SupportRuleBroken("Resolve the dispute first, so the seller’s payment isn’t held for ever.")
    ticket.status, ticket.closed_at = TicketStatus.CLOSED, timezone.now()
    ticket.save(update_fields=["status", "closed_at", "updated_at"])
    TicketEvent.objects.create(ticket=ticket, kind=E.CLOSED, by=by)
    return ticket

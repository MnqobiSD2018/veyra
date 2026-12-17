"""Support tickets from customers (with or without an account) and sellers, with their messages and history.

A dispute is a ticket linked to a ShipmentIssue (apps/orders): while the issue is open the seller's payment for that
shipment is held, and resolving the ticket resolves the issue."""

from django.conf import settings
from django.db import models


class Audience(models.TextChoices):
    CUSTOMER = "customer", "Customer"
    SELLER = "seller", "Seller"


class TicketKind(models.TextChoices):
    QUESTION = "question", "A question"
    ORDER = "order", "Help with an order"
    DISPUTE = "dispute", "A problem with a delivery"
    REFUND = "refund", "A refund request"
    COMPLAINT = "complaint", "A complaint"
    ACCOUNT = "account", "My account"
    SELLING = "selling", "Selling on VEYRA"
    PAYOUTS = "payouts", "Payouts"
    OTHER = "other", "Something else"


CUSTOMER_KINDS = [TicketKind.QUESTION, TicketKind.ORDER, TicketKind.DISPUTE, TicketKind.REFUND, TicketKind.COMPLAINT,
                  TicketKind.ACCOUNT, TicketKind.OTHER]
SELLER_KINDS = [TicketKind.SELLING, TicketKind.ORDER, TicketKind.PAYOUTS, TicketKind.ACCOUNT, TicketKind.COMPLAINT, TicketKind.OTHER]


class TicketStatus(models.TextChoices):
    OPEN = "open", "Waiting for VEYRA"
    PENDING = "pending", "Waiting for your reply"
    RESOLVED = "resolved", "Resolved"
    CLOSED = "closed", "Closed"


class Priority(models.TextChoices):
    NORMAL = "normal", "Normal"
    HIGH = "high", "High"


class Ticket(models.Model):
    number = models.CharField(max_length=12, unique=True)
    audience = models.CharField(max_length=10, choices=Audience.choices, default=Audience.CUSTOMER)
    requester = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="tickets")
    email = models.EmailField()
    name = models.CharField(max_length=120)
    kind = models.CharField(max_length=10, choices=TicketKind.choices)
    subject = models.CharField(max_length=150)
    status = models.CharField(max_length=10, choices=TicketStatus.choices, default=TicketStatus.OPEN, db_index=True)
    priority = models.CharField(max_length=8, choices=Priority.choices, default=Priority.NORMAL)
    order = models.ForeignKey("orders.Order", null=True, blank=True, on_delete=models.SET_NULL, related_name="tickets")
    suborder = models.ForeignKey("orders.SellerOrder", null=True, blank=True, on_delete=models.SET_NULL, related_name="tickets")
    issue = models.OneToOneField("orders.ShipmentIssue", null=True, blank=True, on_delete=models.SET_NULL, related_name="ticket")
    seller = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+",
                               help_text="The store the ticket is about, for complaints and disputes.")
    assigned_to = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="assigned_tickets")
    access_key_hash = models.CharField(max_length=64, blank=True, help_text="For guests: the hash of the key in their private link.")
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)
    updated_at = models.DateTimeField(auto_now=True)
    last_message_at = models.DateTimeField(null=True, blank=True)
    first_response_at = models.DateTimeField(null=True, blank=True)
    resolved_at = models.DateTimeField(null=True, blank=True)
    closed_at = models.DateTimeField(null=True, blank=True)
    resolution = models.TextField(blank=True)

    class Meta:
        ordering = ["-last_message_at", "-id"]
        indexes = [models.Index(fields=["status", "priority"])]

    def __str__(self):
        return f"{self.number}: {self.subject}"


class Role(models.TextChoices):
    CUSTOMER = "customer", "Customer"
    SELLER = "seller", "Seller"
    STAFF = "staff", "VEYRA"


class TicketMessage(models.Model):
    ticket = models.ForeignKey(Ticket, on_delete=models.CASCADE, related_name="messages")
    author = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    role = models.CharField(max_length=10, choices=Role.choices)
    body = models.TextField()
    internal = models.BooleanField(default=False, help_text="A note for VEYRA's staff only.")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["created_at", "id"]


class TicketEvent(models.Model):
    """The ticket's history: who did what, when. Never edited."""

    class Kind(models.TextChoices):
        OPENED = "opened", "Opened"
        REPLIED = "replied", "Replied"
        NOTE = "note", "Internal note"
        ASSIGNED = "assigned", "Assigned"
        PRIORITY = "priority", "Priority changed"
        RESOLVED = "resolved", "Resolved"
        REOPENED = "reopened", "Reopened"
        CLOSED = "closed", "Closed"

    ticket = models.ForeignKey(Ticket, on_delete=models.CASCADE, related_name="events")
    kind = models.CharField(max_length=10, choices=Kind.choices)
    by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    note = models.CharField(max_length=300, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["created_at", "id"]

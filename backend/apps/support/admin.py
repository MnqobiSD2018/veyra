from django.contrib import admin

from .models import Ticket, TicketEvent, TicketMessage


class MessageInline(admin.TabularInline):
    model = TicketMessage
    extra = 0
    fields = ["created_at", "role", "author", "internal", "body"]
    readonly_fields = fields
    can_delete = False


class EventInline(admin.TabularInline):
    model = TicketEvent
    extra = 0
    fields = ["created_at", "kind", "by", "note"]
    readonly_fields = fields
    can_delete = False


@admin.register(Ticket)
class TicketAdmin(admin.ModelAdmin):
    """Read-only. Replies, assignment and resolution go through the API (and the staff dashboard in Step 14), so every
    action is recorded and the customer is told."""

    list_display = ["number", "subject", "kind", "audience", "status", "priority", "email", "assigned_to", "last_message_at"]
    list_filter = ["status", "kind", "audience", "priority"]
    search_fields = ["number", "email", "subject", "order__number"]
    readonly_fields = [f.name for f in Ticket._meta.fields if f.name != "access_key_hash"]
    exclude = ["access_key_hash"]
    inlines = [MessageInline, EventInline]

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

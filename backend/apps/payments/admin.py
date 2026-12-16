from django.contrib import admin

from .models import Payment, WebhookEvent


class ReadOnly(admin.ModelAdmin):
    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(Payment)
class PaymentAdmin(ReadOnly):
    list_display = ["reference", "order", "provider", "status", "amount", "verified_at"]
    list_filter = ["status", "provider"]
    search_fields = ["reference", "order__number", "provider_reference"]


@admin.register(WebhookEvent)
class WebhookEventAdmin(ReadOnly):
    list_display = ["received_at", "provider", "dedupe_key", "outcome"]

from django.contrib import admin

from .models import Payout, PayoutAccount, Settlement, SettlementPolicy


class ReadOnly(admin.ModelAdmin):
    """Emergency viewing only: money moves through the finance API, which checks every rule."""

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(Settlement)
class SettlementAdmin(ReadOnly):
    list_display = ["suborder", "seller", "kind", "amount", "status", "payout", "created_at"]
    list_filter = ["status", "kind"]
    search_fields = ["suborder__number", "seller__email"]


@admin.register(Payout)
class PayoutAdmin(ReadOnly):
    list_display = ["number", "seller", "amount", "status", "reference", "paid_on"]
    list_filter = ["status"]
    search_fields = ["number", "seller__email", "reference"]


@admin.register(PayoutAccount)
class PayoutAccountAdmin(ReadOnly):
    list_display = ["seller", "method", "account_name", "masked", "status", "created_at"]
    list_filter = ["status", "method"]
    exclude = ["number_sealed"]


@admin.register(SettlementPolicy)
class SettlementPolicyAdmin(ReadOnly):
    list_display = ["release_after", "require_verified_payout_details", "sellers_can_request_payouts", "minimum_payout", "updated_at"]

from django.contrib import admin

from .models import PaymentMethod, Sale, SaleLine


@admin.register(PaymentMethod)
class PaymentMethodAdmin(admin.ModelAdmin):
    """VEYRA approves the payment methods sellers can record at their tills."""

    list_display = ["name", "code", "is_cash", "asks_reference", "is_active", "position"]
    list_editable = ["is_active", "position"]


class LineInline(admin.TabularInline):
    model = SaleLine
    fields = ["product_name", "sku", "colour", "size", "quantity", "unit_price", "line_total"]
    readonly_fields = fields
    can_delete = False

    def has_add_permission(self, request, obj=None):
        return False


@admin.register(Sale)
class SaleAdmin(admin.ModelAdmin):
    """Read-only: sales are corrected by reversing them at the till, which keeps the record."""

    list_display = ["number", "store", "cashier", "total", "payment_method_name", "status", "created_at"]
    list_filter = ["status", "payment_method"]
    search_fields = ["number", "store__email", "cashier__email"]
    inlines = [LineInline]

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False

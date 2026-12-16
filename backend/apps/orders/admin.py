from django.contrib import admin

from .models import Order, OrderEvent, OrderLine, SellerOrder


class ReadOnly:
    def has_add_permission(self, request, obj=None):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


class LineInline(ReadOnly, admin.TabularInline):
    model = OrderLine
    fields = ["product_name", "sku", "quantity", "unit_supplier_price", "unit_retail_price", "line_total", "seller_payable"]
    readonly_fields = fields


class SubOrderInline(ReadOnly, admin.TabularInline):
    model = SellerOrder
    fields = ["number", "seller_name", "status", "subtotal", "delivery_fee", "seller_payable", "markup_total", "tracking_reference"]
    readonly_fields = fields
    show_change_link = True


class EventInline(ReadOnly, admin.TabularInline):
    model = OrderEvent
    fields = ["created_at", "kind", "suborder", "message", "internal", "by"]
    readonly_fields = fields


@admin.register(Order)
class OrderAdmin(ReadOnly, admin.ModelAdmin):
    """Orders change only through checkout, payments and fulfilment, which keep the timeline and the ledger right."""

    list_display = ["number", "full_name", "status", "total", "created_at"]
    list_filter = ["status"]
    search_fields = ["number", "email", "full_name"]
    inlines = [SubOrderInline, EventInline]


@admin.register(SellerOrder)
class SellerOrderAdmin(ReadOnly, admin.ModelAdmin):
    list_display = ["number", "seller_name", "status", "subtotal", "seller_payable"]
    list_filter = ["status"]
    inlines = [LineInline]

    def get_model_perms(self, request):
        return {}

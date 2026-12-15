from django.contrib import admin

from .models import MarkupRule, PriceHistory, PriceRequest, ProductPricing


@admin.register(MarkupRule)
class MarkupRuleAdmin(admin.ModelAdmin):
    list_display = ["name", "category", "markup_type", "value", "is_active"]


class ReadOnlyAdmin(admin.ModelAdmin):
    """Prices are approved through the pricing API, which checks the rules and keeps the history. Here you can only look."""

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(ProductPricing)
class ProductPricingAdmin(ReadOnlyAdmin):
    list_display = ["product", "status", "supplier_price", "markup_amount", "retail_price", "margin_percent", "effective_from"]
    list_filter = ["status"]
    list_select_related = ["product"]
    search_fields = ["product__name", "product__style_code"]


@admin.register(PriceRequest)
class PriceRequestAdmin(ReadOnlyAdmin):
    list_display = ["product", "supplier_price", "status", "final_retail", "created_at", "reviewed_at"]
    list_filter = ["status"]
    list_select_related = ["product"]


@admin.register(PriceHistory)
class PriceHistoryAdmin(ReadOnlyAdmin):
    list_display = ["product", "event", "supplier_price", "retail_price", "effective_from", "user"]
    list_filter = ["event"]
    list_select_related = ["product", "user"]

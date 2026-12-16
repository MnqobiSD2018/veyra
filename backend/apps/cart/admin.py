from django.contrib import admin

from .models import Cart, CartItem


class ItemInline(admin.TabularInline):
    model = CartItem
    extra = 0
    readonly_fields = ["variant", "quantity", "price_seen", "added_at"]
    can_delete = False

    def has_add_permission(self, request, obj=None):
        return False


@admin.register(Cart)
class CartAdmin(admin.ModelAdmin):
    """For support: see what a shopper has in their bag. Shoppers change it themselves."""

    list_display = ["__str__", "updated_at"]
    readonly_fields = ["user", "guest_token", "created_at", "updated_at"]
    inlines = [ItemInline]
    search_fields = ["user__email"]

    def has_add_permission(self, request):
        return False

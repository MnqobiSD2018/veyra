from django.contrib import admin

from .models import ProductPhoto


@admin.register(ProductPhoto)
class ProductPhotoAdmin(admin.ModelAdmin):
    """Read-only. Reviewing photos goes through the API (and the admin dashboard in Step 14)."""

    list_display = ["id", "product", "colour", "status", "provider", "version", "created_at"]
    list_filter = ["status", "provider"]
    search_fields = ["product__name", "product__style_code"]

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False

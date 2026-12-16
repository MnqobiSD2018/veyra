from django.contrib import admin

from .models import StoreMember


@admin.register(StoreMember)
class StoreMemberAdmin(admin.ModelAdmin):
    """Sellers add their own staff from the store tools; this is for support."""

    list_display = ["user", "store", "role", "is_active", "created_at"]
    list_filter = ["role", "is_active"]
    search_fields = ["user__email", "store__email"]
    raw_id_fields = ["user", "store", "added_by"]

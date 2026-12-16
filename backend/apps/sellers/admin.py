from django.contrib import admin

from .models import SellerEvent, SellerProfile


class EventInline(admin.TabularInline):
    model = SellerEvent
    extra = 0
    can_delete = False
    readonly_fields = ["kind", "note", "user", "at"]


@admin.register(SellerProfile)
class SellerProfileAdmin(admin.ModelAdmin):
    """Read-only: decisions go through the API (and, in Step 14, the admin dashboard) so they are recorded and emailed."""

    list_display = ["store_name", "user", "status", "submitted_at", "approved_at"]
    list_filter = ["status", "business_type"]
    search_fields = ["store_name", "user__email"]
    inlines = [EventInline]

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False

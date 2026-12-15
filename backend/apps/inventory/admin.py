from django.contrib import admin

from .models import InventoryLocation, InventoryMovement, InventoryRecord, StockReservation, StockReturn


@admin.register(InventoryLocation)
class LocationAdmin(admin.ModelAdmin):
    list_display = ["name", "owner", "is_default", "is_active"]


class ReadOnlyAdmin(admin.ModelAdmin):
    """Quantities change only through the inventory services, which keep the ledger. The admin can look, not touch."""

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(InventoryRecord)
class RecordAdmin(ReadOnlyAdmin):
    list_display = ["variant", "location", "on_hand", "reserved", "available", "damaged", "awaiting_inspection", "last_movement_at"]
    list_select_related = ["variant", "location"]
    search_fields = ["variant__sku", "variant__product__name"]


@admin.register(InventoryMovement)
class MovementAdmin(ReadOnlyAdmin):
    list_display = ["created_at", "movement_type", "variant", "bucket", "quantity_change", "previous_quantity", "new_quantity", "reference", "user"]
    list_filter = ["movement_type", "bucket"]
    list_select_related = ["variant", "user"]
    search_fields = ["variant__sku", "reference"]


@admin.register(StockReservation)
class ReservationAdmin(ReadOnlyAdmin):
    list_display = ["reference", "record", "quantity", "status", "expires_at"]
    list_filter = ["status"]


@admin.register(StockReturn)
class ReturnAdmin(ReadOnlyAdmin):
    list_display = ["created_at", "record", "quantity", "source", "condition", "inspected_quantity"]
    list_filter = ["condition", "source"]

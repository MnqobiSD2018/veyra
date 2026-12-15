from rest_framework import serializers

from ..models import AdjustmentReason, InventoryLocation, InventoryMovement, InventoryRecord, ReturnCondition, StockReturn


class LocationSerializer(serializers.ModelSerializer):
    class Meta:
        model = InventoryLocation
        fields = ["id", "name", "address", "is_default", "is_active"]
        read_only_fields = ["is_default"]

    def validate_name(self, name):
        taken = InventoryLocation.objects.filter(owner=None, name__iexact=name.strip())
        if self.instance:
            taken = taken.exclude(pk=self.instance.pk)
        if taken.exists():
            raise serializers.ValidationError("You already have a location with that name.")
        return name.strip()


class RecordSerializer(serializers.ModelSerializer):
    product = serializers.CharField(source="variant.product.name", read_only=True)
    product_id = serializers.IntegerField(source="variant.product_id", read_only=True)
    style_code = serializers.CharField(source="variant.product.style_code", read_only=True)
    sku = serializers.CharField(source="variant.sku", read_only=True)
    colour = serializers.CharField(source="variant.colour.name", read_only=True)
    size = serializers.CharField(source="variant.size", read_only=True)
    location = serializers.CharField(source="location.name", read_only=True)
    available = serializers.IntegerField(read_only=True)
    low_stock = serializers.BooleanField(source="is_low", read_only=True)

    class Meta:
        model = InventoryRecord
        fields = ["id", "product", "product_id", "style_code", "sku", "colour", "size", "location", "on_hand", "reserved",
                  "available", "damaged", "awaiting_inspection", "incoming", "reorder_threshold", "low_stock", "last_movement_at"]
        # Quantities change only through restocks, adjustments, sales and returns, each with a ledger line.
        read_only_fields = ["on_hand", "reserved", "damaged", "awaiting_inspection", "last_movement_at"]


class MovementSerializer(serializers.ModelSerializer):
    type = serializers.CharField(source="movement_type")
    type_label = serializers.CharField(source="get_movement_type_display")
    sku = serializers.CharField(source="variant.sku")
    product = serializers.CharField(source="product.name")
    location = serializers.CharField(source="location.name")
    user = serializers.CharField(source="user.email", default=None)

    class Meta:
        model = InventoryMovement
        fields = ["id", "created_at", "type", "type_label", "bucket", "product", "sku", "location", "quantity_change",
                  "previous_quantity", "new_quantity", "reason", "reference", "user"]


class RestockSerializer(serializers.Serializer):
    quantity = serializers.IntegerField(min_value=1, max_value=100000)
    reference = serializers.CharField(required=False, allow_blank=True, max_length=60, help_text="Supplier delivery note or invoice.")
    note = serializers.CharField(required=False, allow_blank=True, max_length=200)


class AdjustSerializer(serializers.Serializer):
    quantity_change = serializers.IntegerField(min_value=-100000, max_value=100000, help_text="Negative to remove units.")
    reason = serializers.ChoiceField(choices=AdjustmentReason.choices)
    note = serializers.CharField(required=False, allow_blank=True, max_length=200)


class ReturnSerializer(serializers.Serializer):
    quantity = serializers.IntegerField(min_value=1, max_value=1000)
    condition = serializers.ChoiceField(choices=ReturnCondition.choices)
    source = serializers.ChoiceField(choices=StockReturn.Source.choices)
    reference = serializers.CharField(required=False, allow_blank=True, max_length=60)
    note = serializers.CharField(required=False, allow_blank=True, max_length=200)


class StockReturnSerializer(serializers.ModelSerializer):
    sku = serializers.CharField(source="record.variant.sku")
    product = serializers.CharField(source="record.variant.product.name")
    left_to_inspect = serializers.SerializerMethodField()

    class Meta:
        model = StockReturn
        fields = ["id", "created_at", "product", "sku", "quantity", "source", "condition", "reference", "note",
                  "inspected_quantity", "left_to_inspect"]

    def get_left_to_inspect(self, r) -> int:
        return r.quantity - r.inspected_quantity if r.condition == ReturnCondition.AWAITING_INSPECTION else 0


class InspectSerializer(serializers.Serializer):
    quantity = serializers.IntegerField(min_value=1, max_value=1000)
    outcome = serializers.ChoiceField(choices=[(c, l) for c, l in ReturnCondition.choices if c != ReturnCondition.AWAITING_INSPECTION])

from rest_framework import serializers, viewsets

from apps.accounts.permissions import HasCapability
from apps.accounts.roles import Capability


from .models import DeliveryMethod, DeliveryRate, DeliveryZone

MANAGE = [HasCapability(Capability.DELIVERY_MANAGE)]


class ZoneSerializer(serializers.ModelSerializer):
    class Meta:
        model = DeliveryZone
        fields = ["id", "name", "cities", "position"]

    def validate_cities(self, cities):
        if not isinstance(cities, list) or not all(isinstance(c, str) and c.strip() for c in cities):
            raise serializers.ValidationError("List the cities and towns by name.")
        return sorted({c.strip() for c in cities}, key=cities.index)


class MethodSerializer(serializers.ModelSerializer):
    fee = serializers.DecimalField(max_digits=8, decimal_places=2, min_value=0, coerce_to_string=False)
    free_from = serializers.DecimalField(max_digits=10, decimal_places=2, min_value=0, coerce_to_string=False, allow_null=True,
                                         required=False)

    class Meta:
        model = DeliveryMethod
        fields = ["id", "code", "name", "detail", "kind", "zone", "fee", "free_from", "min_days", "max_days", "is_active", "position"]

    def validate(self, data):
        lo = data.get("min_days", getattr(self.instance, "min_days", 0))
        hi = data.get("max_days", getattr(self.instance, "max_days", 0))
        if lo > hi:
            raise serializers.ValidationError({"max_days": "The longest time can’t be shorter than the shortest."})
        return data


class RateSerializer(serializers.ModelSerializer):
    fee = serializers.DecimalField(max_digits=8, decimal_places=2, min_value=0, coerce_to_string=False)

    class Meta:
        model = DeliveryRate
        fields = ["id", "method", "zone", "seller", "fee"]

    def validate(self, data):
        if not data.get("zone") and not data.get("seller"):
            raise serializers.ValidationError("A rate needs a zone, a seller, or both.")
        return data


class ZoneViewSet(viewsets.ModelViewSet):
    """Delivery zones. Checkout offers only cities in a zone."""

    permission_classes = MANAGE
    serializer_class = ZoneSerializer
    queryset = DeliveryZone.objects.all()
    pagination_class = None


class MethodViewSet(viewsets.ModelViewSet):
    """Delivery methods with their default fee, free-delivery threshold and delivery times. Orders keep their own copy."""

    permission_classes = MANAGE
    serializer_class = MethodSerializer
    queryset = DeliveryMethod.objects.all()
    pagination_class = None
    http_method_names = ["get", "post", "patch"]  # switch a method off rather than deleting it


class RateViewSet(viewsets.ModelViewSet):
    """Fees that replace a method's own for a zone, a seller, or a seller in a zone."""

    permission_classes = MANAGE
    serializer_class = RateSerializer
    queryset = DeliveryRate.objects.select_related("method", "zone", "seller")
    pagination_class = None



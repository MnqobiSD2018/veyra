"""Staff inventory tools. Sellers get the same actions on their own stock in Step 10, through the same services."""

from django.db.models import F, Q
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import mixins, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import PermissionDenied
from rest_framework.response import Response

from apps.accounts.permissions import HasCapability
from apps.accounts.roles import Capability

from .. import services
from ..models import InventoryLocation, InventoryMovement, InventoryRecord, MovementType, ReturnCondition, StockReturn
from .serializers import (AdjustSerializer, InspectSerializer, LocationSerializer, MovementSerializer, RecordSerializer,
                          RestockSerializer, ReturnSerializer, StockReturnSerializer)

VIEW, MANAGE = HasCapability(Capability.INVENTORY_VIEW), HasCapability(Capability.INVENTORY_MANAGE)
READ_ACTIONS = {"list", "retrieve"}


class StaffInventoryMixin:
    filter_backends = []

    def get_permissions(self):
        return [VIEW()] if self.action in READ_ACTIONS else [VIEW(), MANAGE()]

    @staticmethod
    def check_own_stock(record: InventoryRecord):
        # Staff manage VEYRA's own stock. Sellers' stock is theirs to change (Step 10); staff can only look.
        if record.variant.product.seller_id is not None:
            raise PermissionDenied("This stock belongs to a seller. Only the seller can change it.")


class RecordViewSet(StaffInventoryMixin, mixins.ListModelMixin, mixins.RetrieveModelMixin, mixins.UpdateModelMixin, viewsets.GenericViewSet):
    """Stock per variant and location: on hand, reserved, available, damaged, awaiting inspection and incoming."""

    serializer_class = RecordSerializer
    http_method_names = ["get", "patch", "post"]

    def get_queryset(self):
        qs = InventoryRecord.objects.select_related("variant__product", "variant__colour", "location")
        p = self.request.query_params
        if q := p.get("q", "").strip():
            qs = qs.filter(Q(variant__product__name__icontains=q) | Q(variant__sku__icontains=q) | Q(variant__product__style_code__iexact=q))
        if p.get("low") == "1":
            qs = qs.filter(on_hand__lte=F("reserved") + F("reorder_threshold"))
        if p.get("product", "").isdigit():
            qs = qs.filter(variant__product_id=p["product"])
        if p.get("location", "").isdigit():
            qs = qs.filter(location_id=p["location"])
        return qs

    def perform_update(self, serializer):
        self.check_own_stock(serializer.instance)
        serializer.save()

    def _act(self, request, body_class, run):
        record = self.get_object()
        self.check_own_stock(record)
        body = body_class(data=request.data)
        body.is_valid(raise_exception=True)
        run(record, body.validated_data)
        record.refresh_from_db()
        return Response(RecordSerializer(record).data)

    @extend_schema(request=RestockSerializer, responses=RecordSerializer)
    @action(detail=True, methods=["post"])
    def restock(self, request, pk=None):
        return self._act(request, RestockSerializer, lambda r, d: services.restock(
            r, d["quantity"], request.user, reference=d.get("reference", ""), note=d.get("note", "")))

    @extend_schema(request=AdjustSerializer, responses=RecordSerializer)
    @action(detail=True, methods=["post"])
    def adjust(self, request, pk=None):
        return self._act(request, AdjustSerializer, lambda r, d: services.adjust(
            r, d["quantity_change"], d["reason"], request.user, note=d.get("note", "")))

    @extend_schema(request=ReturnSerializer, responses=RecordSerializer)
    @action(detail=True, methods=["post"], url_path="returns")
    def record_return(self, request, pk=None):
        return self._act(request, ReturnSerializer, lambda r, d: services.record_return(
            r, d["quantity"], d["condition"], d["source"], request.user, reference=d.get("reference", ""), note=d.get("note", "")))


class MovementViewSet(StaffInventoryMixin, mixins.ListModelMixin, viewsets.GenericViewSet):
    """The stock ledger, newest first. Read-only: history is never edited."""

    serializer_class = MovementSerializer

    @extend_schema(parameters=[OpenApiParameter("record", int), OpenApiParameter("product", int),
                               OpenApiParameter("type", str, enum=MovementType.values), OpenApiParameter("reference", str)])
    def list(self, request, *args, **kwargs):
        return super().list(request, *args, **kwargs)

    def get_queryset(self):
        qs = InventoryMovement.objects.select_related("variant", "product", "location", "user")
        p = self.request.query_params
        for param, field in [("record", "record_id"), ("product", "product_id")]:
            if p.get(param, "").isdigit():
                qs = qs.filter(**{field: p[param]})
        if p.get("type") in MovementType.values:
            qs = qs.filter(movement_type=p["type"])
        if ref := p.get("reference", "").strip():
            qs = qs.filter(reference=ref)
        return qs


class ReturnViewSet(StaffInventoryMixin, mixins.ListModelMixin, viewsets.GenericViewSet):
    """Returned pieces. Those awaiting inspection are checked here before anything goes back on sale."""

    serializer_class = StockReturnSerializer

    def get_queryset(self):
        qs = StockReturn.objects.select_related("record__variant__product")
        if self.request.query_params.get("awaiting") == "1":
            qs = qs.filter(condition=ReturnCondition.AWAITING_INSPECTION, inspected_quantity__lt=F("quantity"))
        return qs

    @extend_schema(request=InspectSerializer, responses=StockReturnSerializer)
    @action(detail=True, methods=["post"])
    def inspect(self, request, pk=None):
        ret = self.get_object()
        self.check_own_stock(ret.record)
        body = InspectSerializer(data=request.data)
        body.is_valid(raise_exception=True)
        ret = services.inspect_return(ret, body.validated_data["quantity"], body.validated_data["outcome"], request.user)
        return Response(StockReturnSerializer(ret).data)


class LocationViewSet(StaffInventoryMixin, mixins.ListModelMixin, mixins.CreateModelMixin, mixins.UpdateModelMixin, viewsets.GenericViewSet):
    """VEYRA's own stock locations. One is the default; more are optional."""

    serializer_class = LocationSerializer
    pagination_class = None
    http_method_names = ["get", "post", "patch"]

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):  # building the API docs: no request, and nothing to create
            return InventoryLocation.objects.none()
        services.default_location(None)  # there is always one
        return InventoryLocation.objects.filter(owner=None)

    def perform_create(self, serializer):
        serializer.save(owner=None, is_default=False)

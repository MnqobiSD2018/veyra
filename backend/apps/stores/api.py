"""A seller's store: its people and its stock. Sellers and their staff reach only their own store."""

from django.db.models import F, Q
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import mixins, serializers, viewsets
from rest_framework.decorators import action
from rest_framework.response import Response

from apps.inventory import services as inventory
from apps.inventory.api.serializers import AdjustSerializer, MovementSerializer, RecordSerializer, RestockSerializer
from apps.inventory.models import InventoryMovement, InventoryRecord

from . import services
from .models import StoreMember
from .permissions import HasStoreCapability
from .roles import StoreCapability as S


class MemberSerializer(serializers.ModelSerializer):
    email = serializers.EmailField(source="user.email", read_only=True)
    first_name = serializers.CharField(source="user.first_name", read_only=True)
    last_name = serializers.CharField(source="user.last_name", read_only=True)
    role_label = serializers.CharField(source="get_role_display", read_only=True)
    has_password = serializers.SerializerMethodField()
    last_login = serializers.DateTimeField(source="user.last_login", read_only=True)

    class Meta:
        model = StoreMember
        fields = ["id", "email", "first_name", "last_name", "role", "role_label", "is_active", "has_password", "last_login", "created_at"]
        read_only_fields = ["id", "created_at"]

    def get_has_password(self, m) -> bool:
        return m.user.has_usable_password()


class InviteSerializer(serializers.Serializer):
    email = serializers.EmailField()
    first_name = serializers.CharField(max_length=150)
    last_name = serializers.CharField(max_length=150, required=False, allow_blank=True, default="")
    role = serializers.ChoiceField(choices=StoreMember.ROLE_CHOICES)


class MemberUpdateSerializer(serializers.Serializer):
    role = serializers.ChoiceField(choices=StoreMember.ROLE_CHOICES, required=False)
    is_active = serializers.BooleanField(required=False)


class StoreStaffViewSet(mixins.ListModelMixin, viewsets.GenericViewSet):
    """The store's staff. Owners manage everyone; managers manage cashiers and inventory assistants."""

    permission_classes = [HasStoreCapability(S.STAFF_MANAGE)]
    serializer_class = MemberSerializer
    queryset = StoreMember.objects.none()  # for the schema; get_queryset limits it to the store
    filter_backends = []
    pagination_class = None

    def get_queryset(self):
        return StoreMember.objects.filter(store=self.request.store.store).select_related("user")

    @extend_schema(request=InviteSerializer, responses={201: MemberSerializer})
    def create(self, request):
        body = InviteSerializer(data=request.data)
        body.is_valid(raise_exception=True)
        d = body.validated_data
        member = services.invite(request.store, d["email"], d["first_name"], d["last_name"], d["role"], request.user)
        return Response(MemberSerializer(member).data, status=201)

    @extend_schema(request=MemberUpdateSerializer, responses=MemberSerializer)
    def partial_update(self, request, pk=None):
        member = self.get_object()
        body = MemberUpdateSerializer(data=request.data)
        body.is_valid(raise_exception=True)
        member = services.update_member(request.store, member, request.user, **body.validated_data)
        return Response(MemberSerializer(member).data)


class StoreInventoryViewSet(mixins.ListModelMixin, mixins.RetrieveModelMixin, viewsets.GenericViewSet):
    """Stock at the store's own locations: the same records the online shop sells from."""

    serializer_class = RecordSerializer
    queryset = InventoryRecord.objects.none()  # for the schema
    filter_backends = []

    def get_permissions(self):
        if self.action in {"list", "retrieve", "movements"}:
            return [HasStoreCapability(S.INVENTORY_VIEW)()]
        return [HasStoreCapability(S.INVENTORY_VIEW, S.INVENTORY_MANAGE)()]

    @extend_schema(parameters=[OpenApiParameter("q", str), OpenApiParameter("low", int, enum=[1])])
    def list(self, request, *args, **kwargs):
        return super().list(request, *args, **kwargs)

    def get_queryset(self):
        store = self.request.store.store
        qs = (InventoryRecord.objects.filter(location__owner=store, variant__product__seller=store)
              .select_related("variant__product", "variant__colour", "location").order_by("variant__product__name", "variant__colour__position", "variant__size_position"))
        p = self.request.query_params
        if q := p.get("q", "").strip():
            qs = qs.filter(Q(variant__product__name__icontains=q) | Q(variant__sku__icontains=q) | Q(variant__product__style_code__iexact=q))
        if p.get("low") == "1":
            qs = qs.filter(on_hand__lte=F("reserved") + F("reorder_threshold"))
        return qs

    def _act(self, request, body_class, run):
        record = self.get_object()
        body = body_class(data=request.data)
        body.is_valid(raise_exception=True)
        run(record, body.validated_data)
        record.refresh_from_db()
        return Response(RecordSerializer(record).data)

    @extend_schema(request=RestockSerializer, responses=RecordSerializer)
    @action(detail=True, methods=["post"])
    def restock(self, request, pk=None):
        """Record a delivery of new stock (a stock receipt)."""
        return self._act(request, RestockSerializer, lambda r, d: inventory.restock(
            r, d["quantity"], request.user, reference=d.get("reference", ""), note=d.get("note", "")))

    @extend_schema(request=AdjustSerializer, responses=RecordSerializer)
    @action(detail=True, methods=["post"])
    def adjust(self, request, pk=None):
        return self._act(request, AdjustSerializer, lambda r, d: inventory.adjust(
            r, d["quantity_change"], d["reason"], request.user, note=d.get("note", "")))

    @extend_schema(responses=MovementSerializer(many=True), parameters=[OpenApiParameter("record", int)])
    @action(detail=False, methods=["get"])
    def movements(self, request):
        """Stock history for the store, newest first."""
        qs = InventoryMovement.objects.filter(location__owner=request.store.store).select_related("variant", "product", "location", "user")
        if request.query_params.get("record", "").isdigit():
            qs = qs.filter(record_id=request.query_params["record"])
        page = self.paginate_queryset(qs)
        return self.get_paginated_response(MovementSerializer(page, many=True).data)

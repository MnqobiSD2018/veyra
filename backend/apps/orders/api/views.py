from django.db.models import Prefetch, Q
from django.shortcuts import get_object_or_404
from django.utils.decorators import method_decorator
from django.views.decorators.csrf import csrf_protect
from drf_spectacular.utils import OpenApiParameter, extend_schema, inline_serializer
from rest_framework import mixins, serializers, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import NotFound
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView

from apps.accounts.permissions import HasCapability, IsSeller
from apps.accounts.roles import Capability
from apps.cart import services as cart_service
from apps.payments import providers
from apps.shipping import services as shipping
from apps.shipping.models import DeliveryMethod

from .. import services
from ..models import Order, OrderEvent, OrderLine, OrderStatus, SellerOrder
from .serializers import (AdvanceSerializer, CancelSerializer, CheckoutSerializer, CustomerOrderSerializer, OrderListSerializer,
                          CheckoutQuoteRequestSerializer, CheckoutQuoteSerializer, SellerOrderSerializer, StaffOrderSerializer, TrackSerializer)

csrf = method_decorator(csrf_protect, name="dispatch")  # guests check out too, so CSRF is checked for everyone
STEPS = ["accept", "dispatch", "deliver"]


def orders_with_details(qs):
    return qs.prefetch_related(
        Prefetch("suborders", queryset=SellerOrder.objects.select_related("seller", "order").prefetch_related(
            Prefetch("lines", queryset=OrderLine.objects.all()))),
        Prefetch("events", queryset=OrderEvent.objects.select_related("suborder")), "payments").select_related("user")


def _body(cls, request):
    body = cls(data=request.data)
    body.is_valid(raise_exception=True)
    return body.validated_data


OptionsSerializer = inline_serializer("CheckoutOptions", {
    "cities": serializers.ListField(child=serializers.CharField()),
    "delivery_methods": serializers.ListField(child=serializers.DictField()),
    "payment_methods": serializers.ListField(child=serializers.DictField()),
})


class CheckoutOptionsView(APIView):
    """Where VEYRA delivers, how, and how customers can pay: only methods that actually work are listed."""

    permission_classes = [AllowAny]

    @extend_schema(responses=OptionsSerializer)
    def get(self, request):
        methods = DeliveryMethod.objects.filter(is_active=True).select_related("zone")
        return Response({
            "cities": shipping.served_cities(),
            "delivery_methods": [{"code": m.code, "name": m.name, "detail": m.detail, "collection": m.kind == DeliveryMethod.Kind.COLLECTION,
                                  "cities": m.zone.cities if m.zone else None, "fee": m.fee, "free_from": m.free_from,
                                  "min_days": m.min_days, "max_days": m.max_days} for m in methods],
            "payment_methods": [{"code": p.code, "name": p.name, "detail": p.detail} for p in providers.available()],
        })


@csrf
class CheckoutQuoteView(APIView):
    """The order's totals for a city and delivery method, per seller, worked out on the server from the bag."""

    permission_classes = [AllowAny]

    @extend_schema(request=CheckoutQuoteRequestSerializer, responses=CheckoutQuoteSerializer)
    def post(self, request):
        d = _body(CheckoutQuoteRequestSerializer, request)
        method = services.delivery_method(d["delivery_method"], d["city"])
        summary = cart_service.check(cart_service.cart_for(request))
        q = services.quote(summary, method, d["city"])
        parts = [{"seller_name": p.seller_name, "items": sum(l.item.quantity for l in p.lines), "subtotal": p.subtotal,
                  "delivery_fee": p.delivery_fee, "free_by_threshold": p.free_by_threshold} for p in q.parts]
        return Response(CheckoutQuoteSerializer({"parts": parts, "subtotal": q.subtotal, "delivery_total": q.delivery_total,
                                         "total": q.total, "notices": summary.notices}).data)


PlacedSerializer = inline_serializer("PlacedOrder", {"order": CustomerOrderSerializer()})


@csrf
class CheckoutView(APIView):
    """Place the order. Stock is held until the payment window closes; it is sold only once payment is verified."""

    permission_classes = [AllowAny]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "checkout"

    @extend_schema(request=CheckoutSerializer, responses={201: PlacedSerializer})
    def post(self, request):
        d = _body(CheckoutSerializer, request)
        contact = services.Contact(d["email"], d["full_name"], d["phone"], d["address_line1"], d["suburb"], d["city"], d["instructions"])
        order, _ = services.place_order(request, contact, d["delivery_method"], d["payment_method"], d["expected_total"])
        order = orders_with_details(Order.objects.filter(pk=order.pk)).get()
        return Response({"order": CustomerOrderSerializer(order).data}, status=201)


@csrf
class OrderViewSet(mixins.ListModelMixin, mixins.RetrieveModelMixin, viewsets.GenericViewSet):
    """The shopper's orders: their account's, or a guest's placed in this browser session."""

    permission_classes = [AllowAny]
    queryset = Order.objects.none()  # for the schema; get_queryset decides what each shopper sees
    lookup_field = "number"
    filter_backends = []

    def get_queryset(self):
        return orders_with_details(services.visible_to(self.request))

    def get_serializer_class(self):
        return OrderListSerializer if self.action == "list" else CustomerOrderSerializer

    @extend_schema(request=CancelSerializer, responses=CustomerOrderSerializer)
    @action(detail=True, methods=["post"])
    def cancel(self, request, number=None):
        services.cancel(self.get_object(), request.user if request.user.is_authenticated else None)
        return Response(CustomerOrderSerializer(self.get_queryset().get(number=number)).data)


@csrf
class TrackOrderView(APIView):
    """Find an order by its number and the email it was placed with. Rate-limited against guessing."""

    permission_classes = [AllowAny]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "order_track"

    @extend_schema(request=TrackSerializer, responses=CustomerOrderSerializer)
    def post(self, request):
        d = _body(TrackSerializer, request)
        number = d["number"].strip().upper()
        number = number if number.startswith("VY-") else f"VY-{number}"
        order = orders_with_details(Order.objects.filter(number=number, email__iexact=d["email"].strip())).first()
        if order is None:
            raise NotFound("We can’t find an order with that number and email. Check both and try again.")
        return Response(CustomerOrderSerializer(order).data)


class ManageOrderViewSet(mixins.ListModelMixin, mixins.RetrieveModelMixin, viewsets.GenericViewSet):
    """Every order, with every seller's part, prices, payments and the full timeline."""

    lookup_field = "number"
    serializer_class = StaffOrderSerializer
    filter_backends = []

    def get_permissions(self):
        cap = Capability.ORDERS_VIEW if self.action in {"list", "retrieve"} else Capability.ORDERS_MANAGE
        return [HasCapability(cap)()]

    @extend_schema(parameters=[OpenApiParameter("status", str, enum=OrderStatus.values), OpenApiParameter("q", str)])
    def list(self, request, *args, **kwargs):
        return super().list(request, *args, **kwargs)

    def get_queryset(self):
        qs = orders_with_details(Order.objects.all())
        p = self.request.query_params
        if p.get("status") in OrderStatus.values:
            qs = qs.filter(status=p["status"])
        if q := p.get("q", "").strip():
            qs = qs.filter(Q(number__icontains=q) | Q(email__iexact=q))
        return qs

    @extend_schema(request=AdvanceSerializer, responses=StaffOrderSerializer,
                   parameters=[OpenApiParameter("shipment", str, OpenApiParameter.PATH),
                               OpenApiParameter("step", str, OpenApiParameter.PATH, enum=STEPS)])
    @action(detail=True, methods=["post"], url_path=r"shipments/(?P<shipment>[A-Z0-9-]+)/(?P<step>accept|dispatch|deliver)")
    def advance(self, request, number=None, shipment=None, step=None):
        order = self.get_object()
        sub = get_object_or_404(SellerOrder, order=order, number=shipment)
        d = _body(AdvanceSerializer, request)
        services.advance(sub, step, request.user, d["courier"], d["tracking_reference"])
        return Response(StaffOrderSerializer(self.get_queryset().get(pk=order.pk)).data)

    @extend_schema(request=CancelSerializer, responses=StaffOrderSerializer)
    @action(detail=True, methods=["post"])
    def cancel(self, request, number=None):
        reason = _body(CancelSerializer, request)["reason"] or "Cancelled by VEYRA"
        order = services.cancel(self.get_object(), request.user, reason)
        return Response(StaffOrderSerializer(self.get_queryset().get(pk=order.pk)).data)


class SellerOrderViewSet(mixins.ListModelMixin, mixins.RetrieveModelMixin, viewsets.GenericViewSet):
    """A seller's own suborders only. Accepting, confirming stock and dispatching come in Step 9."""

    permission_classes = [IsSeller]
    serializer_class = SellerOrderSerializer
    queryset = SellerOrder.objects.none()  # for the schema
    lookup_field = "number"
    filter_backends = []

    def get_queryset(self):
        return (SellerOrder.objects.filter(seller=self.request.user).exclude(order__status__in=[OrderStatus.EXPIRED])
                .select_related("order").prefetch_related("lines").order_by("-order__created_at"))

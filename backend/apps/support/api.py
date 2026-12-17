"""Support: writing to VEYRA (signed in, as a guest, or from the seller area), the conversation, and staff handling."""

from django.db.models import Count, Q
from django.shortcuts import get_object_or_404
from django.utils.decorators import method_decorator
from django.views.decorators.csrf import csrf_protect
from drf_spectacular.utils import OpenApiParameter, extend_schema, extend_schema_field, inline_serializer
from rest_framework import mixins, serializers, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import NotFound
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView

from apps.accounts.models import User
from apps.accounts.permissions import HasCapability
from apps.accounts.roles import Capability
from apps.core.pagination import StandardPagination
from apps.orders.models import Order, SellerOrder, ShipmentIssue

from . import services
from .models import CUSTOMER_KINDS, SELLER_KINDS, Audience, Priority, Ticket, TicketKind, TicketStatus

csrf = method_decorator(csrf_protect, name="dispatch")  # guests write too, so CSRF is checked for everyone


def _body(cls, request):
    body = cls(data=request.data)
    body.is_valid(raise_exception=True)
    return body.validated_data


class MessageSerializer(serializers.Serializer):
    id = serializers.IntegerField()
    role = serializers.CharField(help_text="customer, seller or staff.")
    author = serializers.SerializerMethodField()
    body = serializers.CharField()
    created_at = serializers.DateTimeField()

    def get_author(self, m) -> str:
        return "VEYRA" if m.role == "staff" else m.ticket.name


class StaffMessageSerializer(MessageSerializer):
    internal = serializers.BooleanField()

    def get_author(self, m) -> str:
        return (m.author.full_name or m.author.email) if m.author_id else m.ticket.name


class TicketListSerializer(serializers.ModelSerializer):
    kind_label = serializers.CharField(source="get_kind_display")
    status_label = serializers.CharField(source="get_status_display")
    order_number = serializers.CharField(source="order.number", default=None)
    shipment_number = serializers.CharField(source="suborder.number", default=None)

    class Meta:
        model = Ticket
        fields = ["number", "audience", "kind", "kind_label", "subject", "status", "status_label", "order_number",
                  "shipment_number", "created_at", "last_message_at", "resolved_at"]


class TicketSerializer(TicketListSerializer):
    messages = serializers.SerializerMethodField()
    can_reply = serializers.SerializerMethodField()
    is_dispute = serializers.SerializerMethodField()

    class Meta(TicketListSerializer.Meta):
        fields = TicketListSerializer.Meta.fields + ["resolution", "messages", "can_reply", "is_dispute"]

    @extend_schema_field(MessageSerializer(many=True))
    def get_messages(self, t):
        return MessageSerializer([m for m in t.messages.all() if not m.internal], many=True).data

    def get_can_reply(self, t) -> bool:
        return t.status != TicketStatus.CLOSED

    def get_is_dispute(self, t) -> bool:
        return t.issue_id is not None


class TicketEventSerializer(serializers.Serializer):
    kind = serializers.CharField()
    label = serializers.CharField(source="get_kind_display")
    by = serializers.CharField(source="by.email", default=None)
    note = serializers.CharField()
    created_at = serializers.DateTimeField()


class StaffTicketSerializer(TicketListSerializer):
    messages = serializers.SerializerMethodField()
    events = TicketEventSerializer(many=True, read_only=True)
    requester_email = serializers.EmailField(source="email")
    requester_name = serializers.CharField(source="name")
    has_account = serializers.SerializerMethodField()
    seller_email = serializers.CharField(source="seller.email", default=None)
    assigned_to = serializers.CharField(source="assigned_to.email", default=None)
    dispute_open = serializers.SerializerMethodField()

    class Meta(TicketListSerializer.Meta):
        fields = TicketListSerializer.Meta.fields + [
            "priority", "requester_email", "requester_name", "has_account", "seller_email", "assigned_to", "first_response_at",
            "closed_at", "resolution", "dispute_open", "messages", "events"]

    @extend_schema_field(StaffMessageSerializer(many=True))
    def get_messages(self, t):
        return StaffMessageSerializer(t.messages.all(), many=True).data

    def get_has_account(self, t) -> bool:
        return t.requester_id is not None

    def get_dispute_open(self, t) -> bool:
        return bool(t.issue_id and t.issue.resolved_at is None)


class OpenSerializer(serializers.Serializer):
    kind = serializers.ChoiceField(choices=TicketKind.choices)
    subject = serializers.CharField(max_length=150, required=False, allow_blank=True, default="")
    message = serializers.CharField(max_length=5000)
    order_number = serializers.CharField(required=False, allow_blank=True, default="")
    shipment_number = serializers.CharField(required=False, allow_blank=True, default="")
    problem = serializers.ChoiceField(choices=[(k.value, k.label) for k in ShipmentIssue.Kind if k != ShipmentIssue.Kind.CANNOT_FULFIL],
                                      required=False, allow_blank=True, default="", help_text="For a dispute: what went wrong.")


class ContactSerializer(OpenSerializer):
    name = serializers.CharField(max_length=120, required=False, allow_blank=True, default="")
    email = serializers.EmailField(required=False, allow_blank=True, default="")


class ReplySerializer(serializers.Serializer):
    body = serializers.CharField(max_length=5000)


class OpenedSerializer(serializers.Serializer):
    number = serializers.CharField()
    link = serializers.CharField(help_text="Where to follow the conversation. A guest's includes their private key.")


def _order_refs(d, user, *, email: str = "", seller_audience: bool = False):
    """The order (and shipment) a message is about, only if it belongs to whoever is writing."""
    number = d.get("order_number", "").strip().upper()
    ship = d.get("shipment_number", "").strip().upper()
    if not number and not ship:
        return None, None
    if ship and not number:
        number = ship.rsplit("-", 1)[0]
    number = number if number.startswith("VY-") else f"VY-{number}"
    if seller_audience:
        sub = SellerOrder.objects.filter(number=ship or "", order__number=number).select_related("order").first()
        if sub is None:
            raise serializers.ValidationError({"order_number": ["We can’t find that shipment."]})
        return sub.order, sub
    q = Q(user=user) if user else Q(email__iexact=email, user__isnull=True)
    order = Order.objects.filter(q, number=number).first()
    if order is None:
        raise serializers.ValidationError({"order_number": ["We can’t find that order for you. Check the number"
                                                            + ("." if user else " and that you used the email you ordered with.")]})
    sub = order.suborders.filter(number=ship).first() if ship else None
    if ship and sub is None:
        raise serializers.ValidationError({"shipment_number": ["That delivery isn’t part of this order."]})
    return order, sub


def _open(request, d, *, audience: str, name: str = "", email: str = "") -> dict:
    user = request.user if request.user.is_authenticated else None
    order, sub = _order_refs(d, user, email=email, seller_audience=audience == Audience.SELLER)
    ticket, key = services.open_ticket(user=user, email=email, name=name, kind=d["kind"], subject=d["subject"], message=d["message"],
                                       order=order, suborder=sub, issue_kind=d.get("problem", ""), audience=audience)
    return {"number": ticket.number, "link": services.link_for(ticket, key)}


def _detail(qs):
    return qs.select_related("order", "suborder", "issue").prefetch_related("messages")


class KindSerializer(serializers.Serializer):
    value = serializers.CharField()
    label = serializers.CharField()


class OptionsSerializer(serializers.Serializer):
    customer = KindSerializer(many=True)
    seller = KindSerializer(many=True)
    problems = KindSerializer(many=True)


class SupportOptionsView(APIView):
    permission_classes = [AllowAny]

    @extend_schema(responses=OptionsSerializer)
    def get(self, request):
        kinds = lambda ks: [{"value": k.value, "label": k.label} for k in ks]  # noqa: E731
        return Response({"customer": kinds(CUSTOMER_KINDS), "seller": kinds(SELLER_KINDS),
                         "problems": kinds([k for k in ShipmentIssue.Kind if k != ShipmentIssue.Kind.CANNOT_FULFIL])})


@csrf
class ContactView(APIView):
    """The contact form. Works signed in or not; a guest gets a private link to the conversation by email."""

    permission_classes = [AllowAny]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "support_contact"

    @extend_schema(request=ContactSerializer, responses={201: OpenedSerializer})
    def post(self, request):
        d = _body(ContactSerializer, request)
        if not request.user.is_authenticated and not d["email"]:
            raise serializers.ValidationError({"email": ["Enter your email address so we can reply."]})
        return Response(_open(request, d, audience=Audience.CUSTOMER, name=d["name"], email=d["email"]), status=201)


class MyTicketViewSet(mixins.ListModelMixin, mixins.RetrieveModelMixin, viewsets.GenericViewSet):
    """Conversations the signed-in person started. `?audience=seller` for the seller area's."""

    permission_classes = [IsAuthenticated]
    lookup_field = "number"
    pagination_class = StandardPagination

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):
            return Ticket.objects.none()
        audience = Audience.SELLER if self.request.query_params.get("audience") == "seller" else Audience.CUSTOMER
        return _detail(Ticket.objects.filter(requester=self.request.user, audience=audience))

    def get_serializer_class(self):
        return TicketListSerializer if self.action == "list" else TicketSerializer

    @extend_schema(request=OpenSerializer, responses={201: OpenedSerializer},
                   parameters=[OpenApiParameter("audience", str, enum=["customer", "seller"])])
    def create(self, request):
        audience = Audience.SELLER if request.query_params.get("audience") == "seller" else Audience.CUSTOMER
        return Response(_open(request, _body(OpenSerializer, request), audience=audience), status=201)

    @extend_schema(request=ReplySerializer, responses=TicketSerializer)
    @action(detail=True, methods=["post"])
    def reply(self, request, number=None):
        t = self.get_object()
        services.reply(t, request.user, _body(ReplySerializer, request)["body"])
        return Response(TicketSerializer(self.get_queryset().get(pk=t.pk)).data)

    @extend_schema(request=None, responses=TicketSerializer)
    @action(detail=True, methods=["post"])
    def close(self, request, number=None):
        t = services.close(self.get_object(), request.user)
        return Response(TicketSerializer(self.get_queryset().get(pk=t.pk)).data)


KEY = OpenApiParameter("key", str, required=True, description="The private key from the email.")


@csrf
class GuestTicketView(APIView):
    """A guest's conversation, opened with the private link we emailed them."""

    permission_classes = [AllowAny]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "order_track"

    def _ticket(self, request, number):
        t = services.guest_ticket(number, request.query_params.get("key", ""))
        if t is None:
            raise NotFound("We can’t open that conversation. Use the link in your email.")
        return _detail(Ticket.objects.filter(pk=t.pk)).get()

    @extend_schema(parameters=[KEY], responses=TicketSerializer)
    def get(self, request, number):
        return Response(TicketSerializer(self._ticket(request, number)).data)

    @extend_schema(parameters=[KEY], request=ReplySerializer, responses=TicketSerializer)
    def post(self, request, number):
        t = self._ticket(request, number)
        services.reply(t, None, _body(ReplySerializer, request)["body"])
        return Response(TicketSerializer(self._ticket(request, number)).data)


# ---------------------------------------------------------------- staff

class StaffReplySerializer(ReplySerializer):
    internal = serializers.BooleanField(default=False, help_text="A note for staff only; the customer never sees it.")


class AssignSerializer(serializers.Serializer):
    assigned_to = serializers.EmailField(allow_null=True, help_text="A staff member who handles support, or null to unassign.")


class PrioritySerializer(serializers.Serializer):
    priority = serializers.ChoiceField(choices=Priority.choices)


class TicketResolveSerializer(serializers.Serializer):
    resolution = serializers.CharField(max_length=1000, help_text="Shown to the customer.")


class Counts(StandardPagination):
    def get_paginated_response(self, data):
        res = super().get_paginated_response(data)
        res.data["counts"] = Ticket.objects.aggregate(**{s: Count("pk", filter=Q(status=s)) for s in TicketStatus.values})
        return res

    def get_paginated_response_schema(self, schema):
        out = super().get_paginated_response_schema(schema)
        out["properties"]["counts"] = {"type": "object", "additionalProperties": {"type": "integer"}}
        return out


@extend_schema(parameters=[OpenApiParameter("status", str), OpenApiParameter("kind", str), OpenApiParameter("audience", str),
                           OpenApiParameter("mine", bool), OpenApiParameter("q", str)])
class ManageTicketViewSet(mixins.ListModelMixin, mixins.RetrieveModelMixin, viewsets.GenericViewSet):
    permission_classes = [HasCapability(Capability.SUPPORT_HANDLE)]
    serializer_class = StaffTicketSerializer
    lookup_field = "number"
    pagination_class = Counts

    def get_queryset(self):
        p = self.request.query_params
        qs = Ticket.objects.select_related("order", "suborder", "issue", "seller", "assigned_to").prefetch_related(
            "messages__author", "events__by")
        if p.get("status"):
            qs = qs.filter(status=p["status"])
        if p.get("kind"):
            qs = qs.filter(kind=p["kind"])
        if p.get("audience"):
            qs = qs.filter(audience=p["audience"])
        if p.get("mine") in {"1", "true"}:
            qs = qs.filter(assigned_to=self.request.user)
        if p.get("q"):
            q = p["q"].strip()
            qs = qs.filter(Q(number__iexact=q) | Q(email__icontains=q) | Q(subject__icontains=q) | Q(order__number__iexact=q))
        return qs.order_by("-priority", "-last_message_at")

    def _done(self, t):
        return Response(StaffTicketSerializer(self.get_queryset().get(pk=t.pk)).data)

    @extend_schema(request=StaffReplySerializer, responses=StaffTicketSerializer)
    @action(detail=True, methods=["post"])
    def reply(self, request, number=None):
        d = _body(StaffReplySerializer, request)
        t = self.get_object()
        services.reply(t, request.user, d["body"], internal=d["internal"], as_staff=True)
        return self._done(t)

    @extend_schema(request=AssignSerializer, responses=StaffTicketSerializer)
    @action(detail=True, methods=["post"])
    def assign(self, request, number=None):
        email = _body(AssignSerializer, request)["assigned_to"]
        to = get_object_or_404(User, email__iexact=email) if email else None
        return self._done(services.assign(self.get_object(), to, request.user))

    @extend_schema(request=PrioritySerializer, responses=StaffTicketSerializer)
    @action(detail=True, methods=["post"])
    def priority(self, request, number=None):
        return self._done(services.set_priority(self.get_object(), _body(PrioritySerializer, request)["priority"], request.user))

    @extend_schema(request=TicketResolveSerializer, responses=StaffTicketSerializer)
    @action(detail=True, methods=["post"])
    def resolve(self, request, number=None):
        return self._done(services.resolve(self.get_object(), request.user, _body(TicketResolveSerializer, request)["resolution"]))

    @extend_schema(request=None, responses=StaffTicketSerializer)
    @action(detail=True, methods=["post"])
    def close(self, request, number=None):
        return self._done(services.close(self.get_object(), request.user))

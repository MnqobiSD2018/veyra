
from django.utils.decorators import method_decorator
from django.views.decorators.csrf import csrf_exempt
from drf_spectacular.utils import OpenApiParameter, extend_schema, inline_serializer
from rest_framework import mixins, serializers, viewsets
from rest_framework.decorators import action
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.permissions import HasCapability
from apps.accounts.roles import Capability

from . import providers, services
from .models import Payment


class PaymentSerializer(serializers.ModelSerializer):
    order = serializers.CharField(source="order.number")
    customer = serializers.CharField(source="order.full_name")
    email = serializers.CharField(source="order.email")
    order_status = serializers.CharField(source="order.status")
    amount = serializers.DecimalField(max_digits=12, decimal_places=2, coerce_to_string=False)
    amount_received = serializers.DecimalField(max_digits=12, decimal_places=2, coerce_to_string=False, allow_null=True)
    verified_by = serializers.CharField(source="verified_by.email", default=None)
    due = serializers.DateTimeField(source="order.payment_due_at")

    class Meta:
        model = Payment
        fields = ["id", "reference", "order", "customer", "email", "order_status", "provider", "status", "amount", "currency", "due",
                  "amount_received", "received_on", "provider_reference", "verified_at", "verified_by", "note", "created_at"]


class ConfirmSerializer(serializers.Serializer):
    amount_received = serializers.DecimalField(max_digits=12, decimal_places=2, min_value=0)
    received_on = serializers.DateField()
    bank_reference = serializers.CharField(max_length=80)
    note = serializers.CharField(max_length=300, required=False, allow_blank=True, default="")


class FailSerializer(serializers.Serializer):
    reason = serializers.CharField(max_length=300)


class ManagePaymentViewSet(mixins.ListModelMixin, mixins.RetrieveModelMixin, viewsets.GenericViewSet):
    """Payments, oldest pending first, so finance can match bank statements to orders."""

    serializer_class = PaymentSerializer
    filter_backends = []

    def get_permissions(self):
        cap = Capability.FINANCE_VIEW if self.action in {"list", "retrieve"} else Capability.PAYMENTS_VERIFY
        return [HasCapability(cap)()]

    @extend_schema(parameters=[OpenApiParameter("status", str, enum=Payment.Status.values), OpenApiParameter("reference", str)])
    def list(self, request, *args, **kwargs):
        return super().list(request, *args, **kwargs)

    def get_queryset(self):
        qs = Payment.objects.select_related("order", "verified_by").order_by("created_at", "id")
        p = self.request.query_params
        if p.get("status") in Payment.Status.values:
            qs = qs.filter(status=p["status"])
        if ref := p.get("reference", "").strip():
            qs = qs.filter(reference__iexact=ref)
        return qs

    @extend_schema(request=ConfirmSerializer, responses=PaymentSerializer)
    @action(detail=True, methods=["post"])
    def confirm(self, request, pk=None):
        """Record a bank transfer that has arrived in VEYRA's account. This is what marks the order paid."""
        body = ConfirmSerializer(data=request.data)
        body.is_valid(raise_exception=True)
        d = body.validated_data
        payment = services.confirm_received(self.get_object(), d["amount_received"], d["received_on"], d["bank_reference"],
                                            request.user, d["note"])
        return Response(PaymentSerializer(payment).data)

    @extend_schema(request=FailSerializer, responses=PaymentSerializer)
    @action(detail=True, methods=["post"])
    def fail(self, request, pk=None):
        body = FailSerializer(data=request.data)
        body.is_valid(raise_exception=True)
        return Response(PaymentSerializer(services.mark_failed(self.get_object(), request.user, body.validated_data["reason"])).data)

    @extend_schema(responses=inline_serializer("PaymentProviders", {"providers": serializers.ListField(child=serializers.DictField())}))
    @action(detail=False, methods=["get"])
    def providers(self, request):
        """Every payment provider and whether it works yet."""
        return Response({"providers": [{"code": p.code, "name": p.name, "configured": p.is_configured(), "manual": p.manual,
                                        "note": p.status_note()} for p in providers.REGISTRY.values()]})


@method_decorator(csrf_exempt, name="dispatch")
class WebhookView(APIView):
    """Notifications from payment providers. Each provider authenticates its own; replays are recorded once and ignored."""

    permission_classes = [AllowAny]
    authentication_classes = []

    @extend_schema(request=None, responses=inline_serializer("WebhookResult", {"outcome": serializers.CharField()}))
    def post(self, request, provider):
        return Response({"outcome": services.handle_notification(provider, request)})



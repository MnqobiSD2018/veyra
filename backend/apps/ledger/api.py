from drf_spectacular.utils import OpenApiParameter, extend_schema, inline_serializer
from rest_framework import mixins, serializers, viewsets
from rest_framework.decorators import action
from rest_framework.response import Response

from apps.accounts.permissions import HasCapability
from apps.accounts.roles import Capability

from . import services
from .models import Account, LedgerEntry, LedgerTransaction


class EntrySerializer(serializers.ModelSerializer):
    account_label = serializers.CharField(source="get_account_display")
    debit = serializers.DecimalField(max_digits=12, decimal_places=2, coerce_to_string=False)
    credit = serializers.DecimalField(max_digits=12, decimal_places=2, coerce_to_string=False)
    seller = serializers.CharField(source="seller.email", default=None)
    suborder = serializers.CharField(source="suborder.number", default=None)

    class Meta:
        model = LedgerEntry
        fields = ["account", "account_label", "debit", "credit", "seller", "suborder"]


class TransactionSerializer(serializers.ModelSerializer):
    order = serializers.CharField(source="order.number", default=None)
    payment = serializers.CharField(source="payment.reference", default=None)
    created_by = serializers.CharField(source="created_by.email", default=None)
    entries = EntrySerializer(many=True)

    class Meta:
        model = LedgerTransaction
        fields = ["id", "kind", "memo", "order", "payment", "reverses", "created_by", "created_at", "entries"]


class LedgerViewSet(mixins.ListModelMixin, mixins.RetrieveModelMixin, viewsets.GenericViewSet):
    """The financial ledger, newest first. Read-only: corrections are posted as reversing transactions."""

    permission_classes = [HasCapability(Capability.FINANCE_VIEW)]
    serializer_class = TransactionSerializer
    filter_backends = []

    @extend_schema(parameters=[OpenApiParameter("order", str)])
    def list(self, request, *args, **kwargs):
        return super().list(request, *args, **kwargs)

    def get_queryset(self):
        qs = LedgerTransaction.objects.select_related("order", "payment", "created_by").prefetch_related(
            "entries__seller", "entries__suborder")
        if order := self.request.query_params.get("order", "").strip():
            qs = qs.filter(order__number=order)
        return qs

    @extend_schema(responses=inline_serializer("LedgerBalances", {"balances": serializers.DictField()}))
    @action(detail=False, methods=["get"])
    def balances(self, request):
        """Each account's balance: cash held, owed to sellers, markup earned, delivery fees, refunds owed."""
        b = services.balances()
        return Response({"balances": {a.value: {"label": a.label, "amount": b.get(a.value, services.ZERO)} for a in Account}})

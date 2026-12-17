"""Settlements and payouts: the finance desk (/manage/) and the seller's own view (/seller/finance/)."""

import logging

from django.contrib.auth import get_user_model
from django.db.models import Q
from django.shortcuts import get_object_or_404
from drf_spectacular.utils import OpenApiParameter, extend_schema, inline_serializer
from rest_framework import mixins, serializers, viewsets
from rest_framework.decorators import action
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.permissions import HasCapability
from apps.accounts.roles import AccountType, Capability
from apps.stores.permissions import HasStoreCapability
from apps.stores.roles import StoreCapability
from apps.notifications import alerts

from . import services
from .models import Payout, PayoutAccount, PayoutMethod, ReleasePoint, Settlement, SettlementPolicy, SettlementStatus

audit = logging.getLogger("veyra.audit")
User = get_user_model()


def money(**kw):
    return serializers.DecimalField(max_digits=12, decimal_places=2, coerce_to_string=False, **kw)


def _body(cls, request):
    body = cls(data=request.data)
    body.is_valid(raise_exception=True)
    return body.validated_data


# ------------------------------------------------------------------ serializers

class CheckSerializer(serializers.Serializer):
    key = serializers.CharField()
    label = serializers.CharField()
    ok = serializers.BooleanField()


class SettlementSerializer(serializers.ModelSerializer):
    """What spec 29.4 asks the settlements desk to show."""

    seller = serializers.CharField(source="seller.email")
    seller_name = serializers.CharField(source="suborder.seller_name")
    order = serializers.CharField(source="suborder.order.number")
    shipment = serializers.CharField(source="suborder.number")
    customer_payment = serializers.CharField(source="suborder.order.get_status_display")
    supplier_total = money(source="suborder.seller_payable")
    quantity = serializers.SerializerMethodField()
    markup = money(source="suborder.markup_total")
    payment_fees = serializers.SerializerMethodField()
    amount = money()
    status_label = serializers.CharField(source="get_status_display")
    payout_number = serializers.CharField(source="payout.number", default=None)
    payout_method = serializers.CharField(source="payout.get_method_display", default=None)
    payout_reference = serializers.CharField(source="payout.reference", default=None)
    paid_on = serializers.DateField(source="payout.paid_on", default=None)
    approved_by = serializers.CharField(source="approved_by.email", default=None)

    class Meta:
        model = Settlement
        fields = ["id", "kind", "seller", "seller_name", "order", "shipment", "customer_payment", "supplier_total", "quantity",
                  "markup", "payment_fees", "amount", "status", "status_label", "status_note", "approved_by", "approved_at",
                  "payout_number", "payout_method", "payout_reference", "paid_on", "created_at"]

    def get_quantity(self, st) -> int:
        return sum(l.quantity for l in st.suborder.lines.all())

    def get_payment_fees(self, st) -> float:
        return 0.0  # bank transfers carry no processing fee; card and mobile money fees arrive with Paynow


class SettlementDetailSerializer(SettlementSerializer):
    checks = serializers.SerializerMethodField()

    class Meta(SettlementSerializer.Meta):
        fields = SettlementSerializer.Meta.fields + ["checks"]

    def get_checks(self, st) -> list[dict]:
        return CheckSerializer(services.checks(st), many=True).data


class SellerSettlementSerializer(serializers.ModelSerializer):
    """The seller's view: what they're owed for each shipment and where it stands. No VEYRA markup."""

    order = serializers.CharField(source="suborder.order.number")
    shipment = serializers.CharField(source="suborder.number")
    amount = money()
    status_label = serializers.CharField(source="get_status_display")
    payout_number = serializers.CharField(source="payout.number", default=None)
    paid_on = serializers.DateField(source="payout.paid_on", default=None)

    class Meta:
        model = Settlement
        fields = ["id", "kind", "order", "shipment", "amount", "status", "status_label", "status_note", "payout_number", "paid_on",
                  "created_at"]


class PayoutSerializer(serializers.ModelSerializer):
    seller = serializers.CharField(source="seller.email")
    amount = money()
    amount_paid = money(allow_null=True)
    status_label = serializers.CharField(source="get_status_display")
    account = serializers.SerializerMethodField()
    settlements = serializers.SerializerMethodField()
    approved_by = serializers.CharField(source="approved_by.email", default=None)
    paid_by = serializers.CharField(source="paid_by.email", default=None)

    class Meta:
        model = Payout
        fields = ["id", "number", "seller", "amount", "status", "status_label", "account", "settlements", "created_at", "approved_by",
                  "approved_at", "amount_paid", "method", "reference", "paid_on", "paid_by", "paid_at", "notes", "reason"]

    def get_account(self, p) -> str | None:
        return p.account.summary() if p.account else None

    def get_settlements(self, p) -> list[str]:
        return [s.suborder.number for s in p.settlements.all()]


class SellerPayoutSerializer(PayoutSerializer):
    class Meta(PayoutSerializer.Meta):
        fields = ["number", "amount", "status", "status_label", "account", "settlements", "created_at", "amount_paid", "method",
                  "reference", "paid_on", "reason"]


class AccountSerializer(serializers.ModelSerializer):
    """Payout details, masked. The full number is only ever shown to finance through `reveal`."""

    number = serializers.CharField(source="masked")
    method_label = serializers.CharField(source="get_method_display")
    status_label = serializers.CharField(source="get_status_display")

    class Meta:
        model = PayoutAccount
        fields = ["id", "method", "method_label", "account_name", "bank_name", "branch", "mobile_provider", "number", "status",
                  "status_label", "review_note", "created_at", "reviewed_at"]


class StaffAccountSerializer(AccountSerializer):
    seller = serializers.CharField(source="seller.email")
    submitted_by = serializers.CharField(source="submitted_by.email", default=None)

    class Meta(AccountSerializer.Meta):
        fields = AccountSerializer.Meta.fields + ["seller", "submitted_by"]


class AccountInSerializer(serializers.Serializer):
    method = serializers.ChoiceField(choices=PayoutMethod.choices)
    account_name = serializers.CharField(max_length=120)
    number = serializers.CharField(max_length=30)
    bank_name = serializers.CharField(max_length=80, required=False, allow_blank=True, default="")
    branch = serializers.CharField(max_length=80, required=False, allow_blank=True, default="")
    mobile_provider = serializers.CharField(max_length=40, required=False, allow_blank=True, default="")


class PolicySerializer(serializers.ModelSerializer):
    minimum_payout = money()
    release_after_label = serializers.CharField(source="get_release_after_display", read_only=True)

    class Meta:
        model = SettlementPolicy
        fields = ["release_after", "release_after_label", "require_verified_payout_details", "sellers_can_request_payouts",
                  "minimum_payout", "updated_at"]
        read_only_fields = ["updated_at"]


class SettlementReasonSerializer(serializers.Serializer):
    reason = serializers.CharField(max_length=300)


class NewPayoutSerializer(serializers.Serializer):
    seller = serializers.EmailField()
    settlement_ids = serializers.ListField(child=serializers.IntegerField(), required=False, allow_null=True, default=None,
                                           help_text="Leave out to include every approved settlement not yet in a payout.")


class PaySerializer(serializers.Serializer):
    amount = serializers.DecimalField(max_digits=12, decimal_places=2, help_text="Exactly what was sent.")
    method = serializers.ChoiceField(choices=PayoutMethod.choices)
    reference = serializers.CharField(max_length=80, help_text="The bank or mobile money transaction reference.")
    paid_on = serializers.DateField()
    notes = serializers.CharField(max_length=500, required=False, allow_blank=True, default="")


class ReviewSerializer(serializers.Serializer):
    note = serializers.CharField(max_length=300, required=False, allow_blank=True, default="")


BalancesSerializer = inline_serializer("SellerBalances", {
    "available": money(), "pending": money(), "in_payout": money(), "paid": money(),
})


# ------------------------------------------------------------------ the finance desk

class ManageSettlementViewSet(mixins.ListModelMixin, mixins.RetrieveModelMixin, viewsets.GenericViewSet):
    queryset = Settlement.objects.none()
    filter_backends = []

    def get_permissions(self):
        return [HasCapability(Capability.FINANCE_VIEW if self.action in {"list", "retrieve"} else Capability.PAYOUTS_MANAGE)()]

    def get_serializer_class(self):
        return SettlementSerializer if self.action == "list" else SettlementDetailSerializer

    def get_queryset(self):
        qs = Settlement.objects.select_related("seller", "suborder__order", "payout", "approved_by").prefetch_related("suborder__lines")
        p = self.request.query_params
        if p.get("status") in SettlementStatus.values:
            qs = qs.filter(status=p["status"])
        if seller := p.get("seller", "").strip():
            qs = qs.filter(seller__email__iexact=seller)
        if q := p.get("q", "").strip():
            qs = qs.filter(Q(suborder__number__icontains=q) | Q(seller__email__icontains=q) | Q(payout__number__iexact=q))
        return qs

    @extend_schema(parameters=[OpenApiParameter("status", str, enum=SettlementStatus.values), OpenApiParameter("seller", str),
                               OpenApiParameter("q", str)])
    def list(self, request, *args, **kwargs):
        return super().list(request, *args, **kwargs)

    def _done(self, st):
        return Response(SettlementDetailSerializer(self.get_queryset().get(pk=st.pk)).data)

    @extend_schema(request=None, responses=SettlementDetailSerializer)
    @action(detail=True, methods=["post"])
    def approve(self, request, pk=None):
        return self._done(services.approve(self.get_object(), request.user))

    @extend_schema(request=SettlementReasonSerializer, responses=SettlementDetailSerializer)
    @action(detail=True, methods=["post"])
    def hold(self, request, pk=None):
        return self._done(services.hold(self.get_object(), request.user, _body(SettlementReasonSerializer, request)["reason"]))

    @extend_schema(request=SettlementReasonSerializer, responses=SettlementDetailSerializer)
    @action(detail=True, methods=["post"])
    def reject(self, request, pk=None):
        return self._done(services.reject(self.get_object(), request.user, _body(SettlementReasonSerializer, request)["reason"]))

    @extend_schema(request=None, responses=SettlementDetailSerializer)
    @action(detail=True, methods=["post"])
    def release(self, request, pk=None):
        return self._done(services.release(self.get_object(), request.user))


class ManagePayoutViewSet(mixins.ListModelMixin, mixins.RetrieveModelMixin, viewsets.GenericViewSet):
    serializer_class = PayoutSerializer
    queryset = Payout.objects.none()
    filter_backends = []

    def get_permissions(self):
        return [HasCapability(Capability.FINANCE_VIEW if self.action in {"list", "retrieve"} else Capability.PAYOUTS_MANAGE)()]

    def get_queryset(self):
        qs = Payout.objects.select_related("seller", "account", "approved_by", "paid_by").prefetch_related("settlements__suborder")
        if (status := self.request.query_params.get("status")) in Payout.Status.values:
            qs = qs.filter(status=status)
        return qs

    @extend_schema(parameters=[OpenApiParameter("status", str, enum=Payout.Status.values)])
    def list(self, request, *args, **kwargs):
        return super().list(request, *args, **kwargs)

    def _done(self, payout, status=200):
        return Response(PayoutSerializer(self.get_queryset().get(pk=payout.pk)).data, status=status)

    @extend_schema(request=NewPayoutSerializer, responses={201: PayoutSerializer})
    def create(self, request):
        d = _body(NewPayoutSerializer, request)
        seller = get_object_or_404(User, email__iexact=d["seller"], account_type=AccountType.SELLER)
        return self._done(services.create_payout(seller, request.user, requested=False, settlement_ids=d["settlement_ids"]), 201)

    @extend_schema(request=None, responses=PayoutSerializer)
    @action(detail=True, methods=["post"])
    def approve(self, request, pk=None):
        return self._done(services.approve_payout(self.get_object(), request.user))

    @extend_schema(request=SettlementReasonSerializer, responses=PayoutSerializer)
    @action(detail=True, methods=["post"])
    def reject(self, request, pk=None):
        return self._done(services.reject_payout(self.get_object(), request.user, _body(SettlementReasonSerializer, request)["reason"]))

    @extend_schema(request=SettlementReasonSerializer, responses=PayoutSerializer)
    @action(detail=True, methods=["post"])
    def fail(self, request, pk=None):
        """The transfer for an approved payout didn't go through."""
        return self._done(services.reject_payout(self.get_object(), request.user, _body(SettlementReasonSerializer, request)["reason"], failed=True))

    @extend_schema(request=PaySerializer, responses=PayoutSerializer)
    @action(detail=True, methods=["post"])
    def pay(self, request, pk=None):
        """Record the real transfer: exact amount, method, reference and date."""
        d = _body(PaySerializer, request)
        return self._done(services.record_paid(self.get_object(), request.user, amount=d["amount"], method=d["method"],
                                               reference=d["reference"], paid_on=d["paid_on"], notes=d["notes"]))


class ManagePayoutAccountViewSet(mixins.ListModelMixin, viewsets.GenericViewSet):
    serializer_class = StaffAccountSerializer
    queryset = PayoutAccount.objects.none()
    filter_backends = []

    def get_permissions(self):
        return [HasCapability(Capability.FINANCE_VIEW if self.action == "list" else Capability.PAYOUTS_MANAGE)()]

    def get_queryset(self):
        qs = PayoutAccount.objects.select_related("seller", "submitted_by")
        if (status := self.request.query_params.get("status")) in PayoutAccount.Status.values:
            qs = qs.filter(status=status)
        return qs

    @extend_schema(parameters=[OpenApiParameter("status", str, enum=PayoutAccount.Status.values)])
    def list(self, request, *args, **kwargs):
        return super().list(request, *args, **kwargs)

    @extend_schema(request=ReviewSerializer, responses=StaffAccountSerializer)
    @action(detail=True, methods=["post"])
    def verify(self, request, pk=None):
        acct = services.review_account(get_object_or_404(self.get_queryset(), pk=pk), request.user, approve=True,
                                       note=_body(ReviewSerializer, request)["note"])
        return Response(StaffAccountSerializer(acct).data)

    @extend_schema(request=ReviewSerializer, responses=StaffAccountSerializer)
    @action(detail=True, methods=["post"])
    def reject(self, request, pk=None):
        acct = services.review_account(get_object_or_404(self.get_queryset(), pk=pk), request.user, approve=False,
                                       note=_body(ReviewSerializer, request)["note"])
        return Response(StaffAccountSerializer(acct).data)

    @extend_schema(request=None, responses=inline_serializer("RevealedNumber", {"number": serializers.CharField()}))
    @action(detail=True, methods=["post"])
    def reveal(self, request, pk=None):
        """The full account or mobile number, to check it or make the transfer. Every look is logged."""
        acct = get_object_or_404(self.get_queryset(), pk=pk)
        audit.info("payout number for account %s (seller %s) shown to %s", acct.pk, acct.seller_id, request.user.email)
        alerts.security("A full payout number was shown", f"{request.user.email} revealed the full payout number of "
                        f"{acct.seller.email}’s {acct.get_method_display().lower()} account.", key=f"reveal:{acct.pk}:{request.user.pk}")
        return Response({"number": acct.number})


class SettlementPolicyView(APIView):
    """When settlements are released. Anyone in finance can read it; changing it is a Super Admin setting."""

    def get_permissions(self):
        return [HasCapability(Capability.FINANCE_VIEW if self.request.method == "GET" else Capability.SETTINGS_MANAGE)()]

    @extend_schema(responses=PolicySerializer)
    def get(self, request):
        return Response(PolicySerializer(SettlementPolicy.current()).data)

    @extend_schema(request=PolicySerializer, responses=PolicySerializer)
    def put(self, request):
        policy = SettlementPolicy.current()
        body = PolicySerializer(policy, data=request.data, partial=True)
        body.is_valid(raise_exception=True)
        if body.validated_data.get("minimum_payout", 0) < 0:
            raise serializers.ValidationError({"minimum_payout": ["Can’t be negative."]})
        body.save(updated_by=request.user)
        moved = services.refresh_policy_wide()
        audit.info("settlement policy changed by %s: %s (%s settlements re-checked)", request.user.email, dict(request.data), moved)
        return Response(PolicySerializer(SettlementPolicy.current()).data)


# ------------------------------------------------------------------ the seller's own view

FINANCE = HasStoreCapability(StoreCapability.FINANCE_VIEW)


class SellerFinanceView(APIView):
    """What VEYRA owes the store and the rules it's paid under. Online money only; till takings are separate."""

    permission_classes = [FINANCE]

    @extend_schema(responses=inline_serializer("SellerFinance", {
        "balances": BalancesSerializer,
        "release_after": serializers.CharField(),
        "can_request": serializers.BooleanField(),
        "minimum_payout": money(),
        "account": AccountSerializer(allow_null=True),
        "pending_account": AccountSerializer(allow_null=True),
    }))
    def get(self, request):
        seller = request.store.store
        policy = SettlementPolicy.current()
        balances = services.balances(seller)
        latest = PayoutAccount.objects.filter(seller=seller).exclude(status=PayoutAccount.Status.REPLACED).first()
        current = services.verified_account(seller.pk)
        return Response({
            "balances": balances,
            "release_after": ReleasePoint(policy.release_after).label,
            "can_request": (policy.sellers_can_request_payouts and balances["available"] > 0
                            and balances["available"] >= policy.minimum_payout and current is not None),
            "minimum_payout": policy.minimum_payout,
            "account": AccountSerializer(current).data if current else None,
            "pending_account": AccountSerializer(latest).data if latest and latest != current else None,
        })


class SellerSettlementViewSet(mixins.ListModelMixin, viewsets.GenericViewSet):
    permission_classes = [FINANCE]
    serializer_class = SellerSettlementSerializer
    queryset = Settlement.objects.none()
    filter_backends = []

    def get_queryset(self):
        return (Settlement.objects.filter(seller=self.request.store.store).select_related("suborder__order", "payout")
                .exclude(status=SettlementStatus.CANCELLED))


class SellerPayoutViewSet(mixins.ListModelMixin, mixins.CreateModelMixin, viewsets.GenericViewSet):
    permission_classes = [FINANCE]
    serializer_class = SellerPayoutSerializer
    queryset = Payout.objects.none()
    filter_backends = []

    def get_queryset(self):
        return Payout.objects.filter(seller=self.request.store.store).select_related("account").prefetch_related("settlements__suborder")

    @extend_schema(request=None, responses={201: SellerPayoutSerializer})
    def create(self, request):
        """Ask VEYRA to pay out everything that's available."""
        payout = services.create_payout(request.store.store, request.user, requested=True)
        return Response(SellerPayoutSerializer(self.get_queryset().get(pk=payout.pk)).data, status=201)


class SellerPayoutAccountView(APIView):
    permission_classes = [FINANCE]

    @extend_schema(request=AccountInSerializer, responses={201: AccountSerializer})
    def post(self, request):
        """Send new payout details. They're used only after VEYRA finance verifies them."""
        d = _body(AccountInSerializer, request)
        acct = services.submit_account(request.store.store, request.user, **d)
        return Response(AccountSerializer(acct).data, status=201)

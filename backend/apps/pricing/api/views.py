from django.conf import settings
from django.db.models import DecimalField, ExpressionWrapper, F, Prefetch, Q
from django.shortcuts import get_object_or_404
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import mixins, viewsets
from rest_framework.decorators import action
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.permissions import HasCapability, IsSeller
from apps.accounts.roles import Capability
from apps.catalogue.models import Product

from .. import services
from ..models import MarkupRule, PriceHistory, PriceRequest, PricingStatus, ProductPricing
from .serializers import (ApproveSerializer, HistorySerializer, MarkupRuleSerializer, NoteSerializer, PriceRequestSerializer,
                          ProductPricingSerializer, QuoteRequestSerializer, QuoteSerializer, ReasonSerializer,
                          SellerPricingSerializer, SupplierPriceSerializer)

PRICING = [HasCapability(Capability.PRICING_MANAGE)]


def _body(cls, request):
    body = cls(data=request.data)
    body.is_valid(raise_exception=True)
    return body.validated_data


def _quote_data(q) -> dict:
    return {"supplier_price": q.supplier_price, "markup_type": q.markup_type, "markup_value": q.markup_value,
            "retail_price": q.retail_price, "markup_amount": q.markup_amount, "margin_percent": q.margin_percent}


class PriceRequestViewSet(mixins.ListModelMixin, mixins.RetrieveModelMixin, viewsets.GenericViewSet):
    """Supplier prices awaiting review, and every decision made on them. Oldest first, so nothing waits forever."""

    permission_classes = PRICING
    serializer_class = PriceRequestSerializer
    filter_backends = []

    @extend_schema(parameters=[OpenApiParameter("status", str, enum=PriceRequest.Status.values), OpenApiParameter("product", int)])
    def list(self, request, *args, **kwargs):
        return super().list(request, *args, **kwargs)

    def get_queryset(self):
        qs = PriceRequest.objects.select_related("product__seller", "product__category__parent", "submitted_by", "reviewed_by")
        p = self.request.query_params
        if p.get("status") in PriceRequest.Status.values:
            qs = qs.filter(status=p["status"])
        if p.get("product", "").isdigit():
            qs = qs.filter(product_id=p["product"])
        return qs

    @extend_schema(request=ApproveSerializer, responses=PriceRequestSerializer)
    @action(detail=True, methods=["post"])
    def approve(self, request, pk=None):
        d = _body(ApproveSerializer, request)
        req = services.approve(self.get_object(), request.user, d["markup_type"], d["markup_value"], d.get("final_retail"),
                               d.get("override_reason", ""), d.get("compare_at_price"), d.get("effective_at"), d.get("note", ""))
        return Response(PriceRequestSerializer(req).data)

    @extend_schema(request=NoteSerializer, responses=PriceRequestSerializer)
    @action(detail=True, methods=["post"])
    def reject(self, request, pk=None):
        req = services.reject(self.get_object(), request.user, _body(NoteSerializer, request)["note"])
        return Response(PriceRequestSerializer(req).data)

    @extend_schema(request=QuoteRequestSerializer, responses=QuoteSerializer)
    @action(detail=False, methods=["post"])
    def preview(self, request):
        """Work out a retail price without saving anything, so the reviewer can try markups."""
        d = _body(QuoteRequestSerializer, request)
        return Response(QuoteSerializer(_quote_data(services.calculate(d["supplier_price"], d["markup_type"], d["markup_value"]))).data)


class ProductPricingViewSet(mixins.ListModelMixin, mixins.RetrieveModelMixin, viewsets.GenericViewSet):
    """The price in force for each product, with VEYRA's margin. Looked up by product id."""

    permission_classes = PRICING
    serializer_class = ProductPricingSerializer
    lookup_field = "product_id"
    filter_backends = []

    @extend_schema(parameters=[OpenApiParameter("status", str, enum=PricingStatus.values), OpenApiParameter("q", str),
                               OpenApiParameter("margin", str, enum=["low", "high"], description="Unusually low or high margins")])
    def list(self, request, *args, **kwargs):
        return super().list(request, *args, **kwargs)

    def get_queryset(self):
        qs = (ProductPricing.objects.select_related("product__seller", "approved_by")
              .prefetch_related(Prefetch("product__price_requests", queryset=PriceRequest.objects.filter(status=PriceRequest.Status.PENDING))))
        p = self.request.query_params
        if p.get("status") in PricingStatus.values:
            qs = qs.filter(status=p["status"])
        if q := p.get("q", "").strip():
            qs = qs.filter(Q(product__name__icontains=q) | Q(product__style_code__iexact=q))
        if p.get("margin") in {"low", "high"}:
            qs = qs.filter(retail_price__gt=0).annotate(margin=ExpressionWrapper(
                F("markup_amount") * 100 / F("retail_price"), output_field=DecimalField(max_digits=8, decimal_places=2)))
            qs = (qs.filter(margin__lt=settings.PRICING_LOW_MARGIN_PERCENT) if p["margin"] == "low"
                  else qs.filter(margin__gt=settings.PRICING_HIGH_MARGIN_PERCENT))
        return qs

    def _product(self):
        return get_object_or_404(Product, pk=self.kwargs["product_id"])

    @extend_schema(request=SupplierPriceSerializer, responses=PriceRequestSerializer)
    @action(detail=True, methods=["post"], url_path="supplier-price")
    def supplier_price(self, request, product_id=None):
        """Record a supplier price on behalf of VEYRA's own stock or a seller who sent it in another way."""
        d = _body(SupplierPriceSerializer, request)
        req = services.submit_supplier_price(self._product(), d["supplier_price"], request.user, d["currency"], d.get("note", ""))
        return Response(PriceRequestSerializer(req).data, status=201)

    @extend_schema(request=NoteSerializer, responses=ProductPricingSerializer)
    @action(detail=True, methods=["post"])
    def suspend(self, request, product_id=None):
        services.suspend(self._product(), request.user, _body(NoteSerializer, request)["note"])
        return Response(self.get_serializer(self.get_object()).data)

    @extend_schema(request=ReasonSerializer, responses=ProductPricingSerializer)
    @action(detail=True, methods=["post"])
    def reinstate(self, request, product_id=None):
        services.reinstate(self._product(), request.user, _body(ReasonSerializer, request).get("reason", ""))
        return Response(self.get_serializer(self.get_object()).data)

    @extend_schema(responses=HistorySerializer(many=True))
    @action(detail=True, methods=["get"])
    def history(self, request, product_id=None):
        rows = PriceHistory.objects.filter(product=self._product()).select_related("user")
        page = self.paginate_queryset(rows)
        return self.get_paginated_response(HistorySerializer(page, many=True).data)


class MarkupRuleViewSet(viewsets.ModelViewSet):
    """Default markups: one fallback rule and optional rules per category. They only propose; each price is still approved."""

    permission_classes = PRICING
    serializer_class = MarkupRuleSerializer
    queryset = MarkupRule.objects.select_related("category")
    pagination_class = None
    filter_backends = []


class SellerProductPricingView(APIView):
    """A seller's view of one of their products' pricing, and where they submit a new supplier price."""

    permission_classes = [IsSeller]

    def _product(self, request, pk):
        return get_object_or_404(Product, pk=pk, seller=request.user)

    @staticmethod
    def _data(product):
        pricing = ProductPricing.objects.filter(product=product).first()
        approved = pricing and pricing.status != PricingStatus.AWAITING
        last = product.price_requests.order_by("-created_at", "-id").first()
        return SellerPricingSerializer({
            "status": pricing.status if pricing else PricingStatus.AWAITING,
            "currency": pricing.currency if pricing else "USD",
            "supplier_price": pricing.supplier_price if approved else None,
            "payable_per_unit": pricing.supplier_price if approved else None,
            "retail_price": pricing.retail_price if approved else None,
            "pending_supplier_price": last.supplier_price if last and last.status == PriceRequest.Status.PENDING else None,
            "last_request": {"status": last.status, "supplier_price": last.supplier_price, "submitted_at": last.created_at,
                             "review_note": last.review_note} if last else None,
        }).data

    @extend_schema(responses=SellerPricingSerializer)
    def get(self, request, pk):
        return Response(self._data(self._product(request, pk)))

    @extend_schema(request=SupplierPriceSerializer, responses=SellerPricingSerializer)
    def post(self, request, pk):
        product = self._product(request, pk)
        d = _body(SupplierPriceSerializer, request)
        services.submit_supplier_price(product, d["supplier_price"], request.user, d["currency"], d.get("note", ""))
        return Response(self._data(product), status=201)

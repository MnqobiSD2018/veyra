from django.db.models import ProtectedError, Q
from django.http import Http404
from django.shortcuts import get_object_or_404
from drf_spectacular.utils import OpenApiParameter, extend_schema, inline_serializer
from rest_framework import mixins, serializers, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import APIException
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.permissions import HasCapability
from apps.accounts.roles import Capability
from apps.core.pagination import StandardPagination

from .. import services
from ..models import Category, Collection, CollectionItem, Product, ProductStatus, SizeChart
from .serializers import (CategorySerializer, CollectionSerializer, ManageCollectionSerializer, ManagedProductDetailSerializer,
                          ManagedProductSerializer, ProductCardSerializer,
                          ProductDetailSerializer, SizeChartSerializer, TransitionSerializer)


class InUse(APIException):
    status_code = 409
    default_code = "in_use"


def cards(ids: list[int], request) -> list[dict]:
    """Serialise products in the order of `ids`, skipping any no longer on sale."""
    found = {p.pk: p for p in services.with_details(services.storefront_products().filter(pk__in=ids))}
    return ProductCardSerializer([found[i] for i in ids if i in found], many=True, context={"request": request}).data


LIST_PARAMS = [OpenApiParameter(n, str, description=d) for n, d in [
    ("department", "women, men or unisex"), ("group", "clothing, shoes, bags, watches, jewellery, accessories (repeatable)"),
    ("category", "category slug, includes its children"), ("collection", "collection slug"), ("q", "search words"),
    ("new", "1 for new arrivals"), ("sale", "1 for reduced pieces"), ("best_seller", "1"), ("featured", "1"),
    ("ids", "comma-separated product ids"), ("type", "repeatable"), ("size", "repeatable; in stock in that size"),
    ("colour", "repeatable"), ("brand", "repeatable"), ("min_price", "number"), ("max_price", "number"), ("in_stock", "1"),
    ("sort", "recommended, newest, price-asc, price-desc, best-selling, relevance"), ("facets", "1 to include filter options"),
]]


class ProductListView(APIView):
    """Published products for a shop page, search or lookup, with the filter options for that page."""

    permission_classes = [AllowAny]

    @extend_schema(parameters=LIST_PARAMS, responses=ProductCardSerializer(many=True))
    def get(self, request):
        found = services.listing(request.query_params)
        pager = StandardPagination()
        if found.ordered_ids is not None:
            page_ids = pager.paginate_queryset(found.ordered_ids, request, view=self)
            data = cards(page_ids, request)
        else:
            page = pager.paginate_queryset(services.with_details(found.results), request, view=self)
            data = ProductCardSerializer(page, many=True, context={"request": request}).data
        response = pager.get_paginated_response(data)
        response.data["sort"] = found.sort
        if request.query_params.get("facets") in {"1", "true"}:
            response.data["facets"] = services.facets(found.scope)
        return response


def visible_product(request, slug) -> Product:
    """Shoppers see published products; reviewers can also preview the rest."""
    u = request.user
    preview = u.is_authenticated and u.has_capability(Capability.PRODUCTS_MODERATE)
    qs = Product.objects.all() if preview else services.storefront_products()
    return get_object_or_404(services.with_details(qs).prefetch_related("measurements").select_related("size_chart", "category__size_chart"), slug=slug)


class ProductDetailView(APIView):
    permission_classes = [AllowAny]

    @extend_schema(responses=ProductDetailSerializer)
    def get(self, request, slug):
        product = visible_product(request, slug)
        u = request.user
        if product.status == ProductStatus.PUBLISHED and getattr(u, "account_type", None) != "staff" and not (u.is_authenticated and u.pk == product.seller_id):
            from ..models import ProductViewDay

            ProductViewDay.count(product.pk)
        return Response(ProductDetailSerializer(product, context={"request": request}).data)


class RecommendationsView(APIView):
    permission_classes = [AllowAny]

    @extend_schema(responses=inline_serializer("Recommendations", {"complete_the_look": ProductCardSerializer(many=True), "related": ProductCardSerializer(many=True)}))
    def get(self, request, slug):
        product = get_object_or_404(services.storefront_products().select_related("category"), slug=slug)
        return Response({
            "complete_the_look": cards([p.pk for p in services.complete_the_look(product)], request),
            "related": cards([p.pk for p in services.related(product)], request),
        })


class SuggestView(APIView):
    """Search-as-you-type: matching words and the best few products."""

    permission_classes = [AllowAny]

    @extend_schema(parameters=[OpenApiParameter("q", str)],
                   responses=inline_serializer("Suggestions", {"terms": serializers.ListField(child=serializers.CharField()), "products": ProductCardSerializer(many=True)}))
    def get(self, request):
        q = request.query_params.get("q", "")[:100]
        params = request.query_params.copy()
        params["q"], params["sort"] = q, "relevance"
        found = services.listing(params) if q.strip() else None
        ids = list(found.results.values_list("pk", flat=True)[:4]) if found else []
        return Response({"terms": services.suggestions(q), "products": cards(ids, request), "count": found.results.count() if found else 0})


class HomeView(APIView):
    """The homepage rows in one request."""

    permission_classes = [AllowAny]

    @extend_schema(responses=inline_serializer("HomeRows", {"trending": ProductCardSerializer(many=True), "new_arrivals": ProductCardSerializer(many=True),
                                                            "best_sellers": ProductCardSerializer(many=True)}))
    def get(self, request):
        live = services.storefront_products()
        trending = Collection.objects.filter(slug="trending-now").first()
        trending_ids = list(trending.items.values_list("product_id", flat=True)) if trending else []
        trending_cards = cards(trending_ids, request)
        shown = {int(c["id"]) for c in trending_cards}
        arrivals = live.filter(is_new=True).exclude(pk__in=shown).order_by("-published_at", "-id").values_list("pk", flat=True)[:12]
        popular = live.filter(is_best_seller=True).exclude(pk__in=shown).order_by("-units_sold", "-id").values_list("pk", flat=True)[:8]
        return Response({"trending": trending_cards, "new_arrivals": cards(list(arrivals), request), "best_sellers": cards(list(popular), request)})


class CategoryTreeView(APIView):
    permission_classes = [AllowAny]

    @extend_schema(responses=CategorySerializer(many=True))
    def get(self, request):
        everything = list(Category.objects.filter(is_active=True).select_related("size_chart", "parent"))
        roots = [c for c in everything if c.parent_id is None]
        return Response(CategorySerializer(roots, many=True, context={"all": everything}).data)


class CollectionViewSet(viewsets.ReadOnlyModelViewSet):
    permission_classes = [AllowAny]
    serializer_class = CollectionSerializer
    lookup_field = "slug"
    pagination_class = None
    filter_backends = []

    def get_queryset(self):
        qs = Collection.objects.all()
        return qs.filter(is_listed=True) if self.action == "list" else qs


# ------------------------------------------------------------------ staff

class ManageCategoryViewSet(viewsets.ModelViewSet):
    """Categories, their attributes and default size charts."""

    permission_classes = [HasCapability(Capability.CATEGORIES_MANAGE)]
    serializer_class = CategorySerializer
    queryset = Category.objects.select_related("parent", "size_chart")
    pagination_class = None
    filter_backends = []

    def get_serializer_context(self):
        return {**super().get_serializer_context(), "all": list(Category.objects.all())}

    def perform_destroy(self, instance):
        try:
            instance.delete()
        except ProtectedError:
            raise InUse("This category still has products or subcategories. Move them first, or hide the category instead.") from None


class ManageSizeChartViewSet(viewsets.ModelViewSet):
    """VEYRA's standard size charts. Sellers' own charts arrive with seller tools in Step 10."""

    permission_classes = [HasCapability(Capability.CATEGORIES_MANAGE)]
    serializer_class = SizeChartSerializer
    queryset = SizeChart.objects.filter(owner=None)
    pagination_class = None
    filter_backends = []


class ManageProductViewSet(mixins.ListModelMixin, mixins.RetrieveModelMixin, mixins.UpdateModelMixin, viewsets.GenericViewSet):
    """The review queue: every product in every status, and the actions that move it along. Staff can also feature a
    product or mark it new or a best seller (PATCH); everything else about a listing is the seller's to change."""

    permission_classes = [HasCapability(Capability.PRODUCTS_MODERATE)]
    filter_backends = []
    http_method_names = ["get", "patch", "post"]

    def get_serializer_class(self):
        return ManagedProductSerializer if self.action == "list" else ManagedProductDetailSerializer

    @extend_schema(parameters=[OpenApiParameter("status", str), OpenApiParameter("q", str), OpenApiParameter("seller", int),
                               OpenApiParameter("flag", str, enum=["featured", "new", "best_seller"])])
    def list(self, request, *args, **kwargs):
        return super().list(request, *args, **kwargs)

    def get_queryset(self):
        qs = Product.objects.select_related("brand", "category", "seller__seller_profile", "pricing").prefetch_related(
            "colours__variants", "measurements")
        p = self.request.query_params
        status = p.get("status")
        if status:
            if status not in ProductStatus.values:
                raise Http404
            qs = qs.filter(status=status)
        if q := p.get("q", "").strip():
            qs = qs.filter(Q(name__icontains=q) | Q(style_code__iexact=q) | Q(seller__seller_profile__store_name__icontains=q)
                           | Q(brand__name__icontains=q))
        if p.get("seller", "").isdigit():
            qs = qs.filter(seller_id=p["seller"])
        if flag := {"featured": "is_featured", "new": "is_new", "best_seller": "is_best_seller"}.get(p.get("flag", "")):
            qs = qs.filter(**{flag: True})
        # Oldest submissions first while reviewing; otherwise the newest.
        return qs.order_by("submitted_at", "id") if status == ProductStatus.PENDING else qs.order_by("-updated_at", "-id")

    @extend_schema(request=TransitionSerializer, responses=ManagedProductSerializer,
                   parameters=[OpenApiParameter("action_name", str, OpenApiParameter.PATH, enum=[*services.TRANSITIONS])])
    @action(detail=True, methods=["post"], url_path=r"(?P<action_name>[a-z_]+)")
    def transition(self, request, pk=None, action_name=None):
        body = TransitionSerializer(data=request.data)
        body.is_valid(raise_exception=True)
        product = services.transition(self.get_object(), action_name, request.user, body.validated_data.get("note", ""))
        return Response(ManagedProductDetailSerializer(product).data)


class CollectionItemSerializer(serializers.Serializer):
    product = serializers.IntegerField()


class ManageCollectionViewSet(viewsets.ModelViewSet):
    """Curated collections (Part 11): staff create them, order them and choose their products."""

    permission_classes = [HasCapability(Capability.PRODUCTS_MODERATE)]
    serializer_class = ManageCollectionSerializer
    queryset = Collection.objects.all()
    filter_backends = []
    pagination_class = None

    @extend_schema(request=CollectionItemSerializer, responses=ManageCollectionSerializer)
    @action(detail=True, methods=["post"])
    def items(self, request, pk=None):
        collection = self.get_object()
        body = CollectionItemSerializer(data=request.data)
        body.is_valid(raise_exception=True)
        product = get_object_or_404(Product, pk=body.validated_data["product"])
        if not collection.items.filter(product=product).exists():
            last = collection.items.order_by("-position").values_list("position", flat=True).first() or 0
            CollectionItem.objects.create(collection=collection, product=product, position=last + 1)
        return Response(self.get_serializer(collection).data)

    @extend_schema(request=None, responses=ManageCollectionSerializer, parameters=[OpenApiParameter("product", int, OpenApiParameter.PATH)])
    @action(detail=True, methods=["post"], url_path=r"items/(?P<product>\d+)/remove")
    def remove_item(self, request, pk=None, product=None):
        collection = self.get_object()
        collection.items.filter(product_id=product).delete()
        return Response(self.get_serializer(collection).data)

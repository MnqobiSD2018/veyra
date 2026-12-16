"""Reviews: reading them, writing one (verified buyers only) and moderating them."""

from django.db.models import Count
from django.shortcuts import get_object_or_404
from drf_spectacular.utils import OpenApiParameter, extend_schema, inline_serializer
from rest_framework import mixins, serializers, viewsets
from rest_framework.decorators import action
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.permissions import HasCapability
from apps.accounts.roles import Capability
from apps.catalogue.services import storefront_products

from . import services
from .models import RejectionReason, Review, ReviewStatus


def _body(cls, request):
    body = cls(data=request.data)
    body.is_valid(raise_exception=True)
    return body.validated_data


class SummarySerializer(serializers.Serializer):
    average = serializers.FloatField(allow_null=True)
    count = serializers.IntegerField()
    stars = serializers.DictField(child=serializers.IntegerField(), help_text="How many reviews gave 5, 4, 3, 2 and 1 stars.")


class PublicReviewSerializer(serializers.ModelSerializer):
    name = serializers.CharField(source="display_name")
    verified = serializers.SerializerMethodField()

    class Meta:
        model = Review
        fields = ["id", "rating", "title", "body", "name", "colour", "size", "verified", "published_at"]

    def get_verified(self, r) -> bool:
        return True  # every review comes from a delivered purchase


class ProductReviewsView(APIView):
    """A product's published reviews (newest first, up to 50) and its rating."""

    permission_classes = [AllowAny]

    @extend_schema(responses=inline_serializer("ProductReviews", {
        "summary": SummarySerializer(), "results": PublicReviewSerializer(many=True)}))
    def get(self, request, slug):
        product = get_object_or_404(storefront_products(), slug=slug)
        published = Review.objects.filter(product=product, status=ReviewStatus.PUBLISHED)
        return Response({"summary": services.product_rating(product),
                         "results": PublicReviewSerializer(published.order_by("-published_at")[:50], many=True).data})


class MyReviewSerializer(serializers.ModelSerializer):
    status_label = serializers.CharField(source="get_status_display")
    product = serializers.SerializerMethodField()

    class Meta:
        model = Review
        fields = ["id", "product", "rating", "title", "body", "status", "status_label", "created_at", "published_at"]

    def get_product(self, r) -> dict:
        return {"id": r.product_id, "name": r.product.name, "slug": r.product.slug}


class WriteSerializer(serializers.Serializer):
    product = serializers.SlugField(help_text="The product's slug.")
    rating = serializers.IntegerField(min_value=1, max_value=5)
    title = serializers.CharField(max_length=100, required=False, allow_blank=True, default="")
    body = serializers.CharField(max_length=2000)


class ReviewEligibilityView(APIView):
    """Whether the signed-in customer can review this product: only once it has been delivered to them."""

    permission_classes = [AllowAny]

    @extend_schema(parameters=[OpenApiParameter("product", str, required=True)], responses=inline_serializer("ReviewEligibility", {
        "can_review": serializers.BooleanField(), "reason": serializers.CharField(),
        "review": MyReviewSerializer(allow_null=True)}))
    def get(self, request):
        product = get_object_or_404(storefront_products(), slug=request.query_params.get("product", ""))
        e = services.eligibility(request.user, product)
        return Response({"can_review": e["can_review"], "reason": e["reason"],
                         "review": MyReviewSerializer(e["review"]).data if e.get("review") else None})


class MyReviewViewSet(mixins.ListModelMixin, viewsets.GenericViewSet):
    """The customer's own reviews, with whether each is published yet."""

    serializer_class = MyReviewSerializer
    permission_classes = [IsAuthenticated]
    pagination_class = None

    queryset = Review.objects.none()

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):
            return Review.objects.none()
        return Review.objects.filter(user=self.request.user).select_related("product").order_by("-created_at")

    @extend_schema(request=WriteSerializer, responses={201: MyReviewSerializer})
    def create(self, request):
        d = _body(WriteSerializer, request)
        product = get_object_or_404(storefront_products(), slug=d["product"])
        review = services.write(request.user, product, rating=d["rating"], title=d["title"], body=d["body"])
        return Response(MyReviewSerializer(review).data, status=201)


class StaffReviewSerializer(MyReviewSerializer):
    customer = serializers.SerializerMethodField()
    order_number = serializers.CharField(source="order_line.suborder.order.number")
    rejection_reason_label = serializers.CharField(source="get_rejection_reason_display")

    class Meta(MyReviewSerializer.Meta):
        fields = [*MyReviewSerializer.Meta.fields, "display_name", "colour", "size", "customer", "order_number",
                  "rejection_reason", "rejection_reason_label", "moderation_note", "moderated_at"]

    def get_customer(self, r) -> str:
        return r.user.email


class ModerateSerializer(serializers.Serializer):
    reason = serializers.ChoiceField(choices=RejectionReason.choices, required=False, allow_blank=True, default="")
    note = serializers.CharField(max_length=300, required=False, allow_blank=True, default="")


class ManageReviewViewSet(mixins.ListModelMixin, mixins.RetrieveModelMixin, viewsets.GenericViewSet):
    """Reviews to read before they are shown. `?status=` (default pending)."""

    serializer_class = StaffReviewSerializer
    permission_classes = [HasCapability(Capability.REVIEWS_MODERATE)]

    def get_queryset(self):
        qs = Review.objects.select_related("product", "user", "order_line__suborder__order")
        if self.action == "list":
            status = self.request.query_params.get("status", ReviewStatus.PENDING)
            qs = qs.filter(status=status if status in ReviewStatus.values else ReviewStatus.PENDING).order_by("created_at")
        return qs

    @extend_schema(parameters=[OpenApiParameter("status", str)])
    def list(self, request, *args, **kwargs):
        res = super().list(request, *args, **kwargs)
        res.data["counts"] = dict(Review.objects.values_list("status").annotate(n=Count("id")))
        return res

    def _done(self, pk):
        return Response(StaffReviewSerializer(self.get_queryset().get(pk=pk)).data)

    @extend_schema(request=None, responses=StaffReviewSerializer)
    @action(detail=True, methods=["post"])
    def publish(self, request, pk=None):
        services.publish(self.get_object(), request.user)
        return self._done(pk)

    @extend_schema(request=ModerateSerializer, responses=StaffReviewSerializer)
    @action(detail=True, methods=["post"])
    def reject(self, request, pk=None):
        d = _body(ModerateSerializer, request)
        services.reject(self.get_object(), request.user, d["reason"], d["note"])
        return self._done(pk)

    @extend_schema(request=ModerateSerializer, responses=StaffReviewSerializer)
    @action(detail=True, methods=["post"])
    def hide(self, request, pk=None):
        d = _body(ModerateSerializer, request)
        services.hide(self.get_object(), request.user, d["note"])
        return self._done(pk)

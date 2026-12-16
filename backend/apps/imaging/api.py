"""Photo APIs. Sellers manage their own products' photos; VEYRA staff review every photo and can reprocess or open
originals. Originals are private and only reachable here."""

from django.db.models import Count, Q
from django.http import FileResponse
from django.shortcuts import get_object_or_404
from drf_spectacular.utils import OpenApiParameter, extend_schema, inline_serializer
from rest_framework import mixins, serializers, viewsets
from rest_framework.decorators import action
from rest_framework.parsers import FormParser, JSONParser, MultiPartParser
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.permissions import HasCapability
from apps.accounts.roles import Capability
from apps.catalogue.models import Product, ProductColour
from apps.stores.permissions import HasStoreCapability
from apps.stores.roles import StoreCapability

from . import services
from .models import PhotoStatus, ProductPhoto, RejectionReason

S = PhotoStatus


class PhotoSerializer(serializers.ModelSerializer):
    status_label = serializers.CharField(source="get_status_display")
    rejection_label = serializers.SerializerMethodField()
    preview = serializers.SerializerMethodField(help_text="Image id of the processed version, for the photo component.")
    live = serializers.SerializerMethodField(help_text="Whether a version of this photo is in the shop now.")

    class Meta:
        model = ProductPhoto
        fields = ["id", "colour", "status", "status_label", "position", "alt", "preview", "live", "checks", "rejection_reason",
                  "rejection_label", "rejection_note", "width", "height", "original_name", "created_at", "processed_at"]

    def get_rejection_label(self, p) -> str:
        return p.get_rejection_reason_display() if p.rejection_reason else ""

    def get_preview(self, p) -> str | None:
        return p.processed_key or None

    def get_live(self, p) -> bool:
        return bool(p.published_key)


class StaffPhotoSerializer(PhotoSerializer):
    product = serializers.SerializerMethodField()
    colour_name = serializers.CharField(source="colour.name")
    store = serializers.SerializerMethodField()
    published = serializers.CharField(source="published_key")
    events = serializers.SerializerMethodField()

    class Meta(PhotoSerializer.Meta):
        fields = PhotoSerializer.Meta.fields + ["product", "colour_name", "store", "provider", "version", "metadata", "published",
                                                "size_bytes", "events"]

    @staticmethod
    def get_product(p) -> dict:
        return {"id": p.product_id, "name": p.product.name, "style_code": p.product.style_code, "status": p.product.status,
                "group": p.product.category.group}

    @staticmethod
    def get_store(p) -> str:
        from apps.sellers.services import store_name
        return store_name(p.product.seller) if p.product.seller_id else "VEYRA"

    @staticmethod
    def get_events(p) -> list[dict]:
        return [{"kind": e.kind, "label": e.get_kind_display(), "note": e.note, "at": e.at, "provider": e.provider,
                 "duration_ms": e.duration_ms} for e in p.events.all()]


class UploadSerializer(serializers.Serializer):
    colour = serializers.IntegerField()
    file = serializers.FileField()


class ReorderSerializer(serializers.Serializer):
    colour = serializers.IntegerField()
    order = serializers.ListField(child=serializers.IntegerField(), max_length=50)


class PhotoRejectSerializer(serializers.Serializer):
    reason = serializers.ChoiceField(choices=RejectionReason.choices)
    note = serializers.CharField(max_length=500, required=False, allow_blank=True, default="")


def _body(cls, request):
    body = cls(data=request.data)
    body.is_valid(raise_exception=True)
    return body.validated_data


def _colours(product) -> list[dict]:
    photos = list(product.photos.exclude(status=S.REMOVED).order_by("position", "id"))
    out = []
    for c in product.colours.all():
        mine = [p for p in photos if p.colour_id == c.pk]
        out.append({"id": c.pk, "name": c.name, "hex": c.hex, "photos": PhotoSerializer(mine, many=True).data,
                    "in_shop": c.images.count()})
    return out


ProductPhotosSerializer = inline_serializer("ProductPhotos", {
    "id": serializers.IntegerField(), "name": serializers.CharField(), "style_code": serializers.CharField(),
    "status": serializers.CharField(), "status_label": serializers.CharField(), "group": serializers.CharField(),
    "rule": serializers.CharField(), "colours": serializers.ListField(child=serializers.DictField()),
})


def _product_photos(product) -> dict:
    from .providers import rule_for
    return {"id": product.pk, "name": product.name, "style_code": product.style_code, "status": product.status,
            "status_label": product.get_status_display(), "group": product.category.group,
            "rule": rule_for(product.category.group).label, "colours": _colours(product)}


class _ProductPhotosMixin:
    """List, upload, remove and reorder the photos of one product. Subclasses say which products and who is trusted."""

    parser_classes = [MultiPartParser, FormParser, JSONParser]

    def products(self):  # pragma: no cover - interface
        raise NotImplementedError

    def trusted(self, request) -> bool:
        return False

    def product(self, pk):
        return get_object_or_404(self.products().select_related("category").prefetch_related("colours__images"), pk=pk)

    @extend_schema(responses=ProductPhotosSerializer)
    def retrieve(self, request, pk=None):
        return Response(_product_photos(self.product(pk)))

    @extend_schema(request={"multipart/form-data": UploadSerializer}, responses=PhotoSerializer)
    @action(detail=True, methods=["post"])
    def upload(self, request, pk=None):
        product = self.product(pk)
        d = _body(UploadSerializer, request)
        colour = get_object_or_404(ProductColour, pk=d["colour"], product=product)
        photo = services.upload(product, colour, d["file"], request.user, trusted=self.trusted(request))
        photo.refresh_from_db()
        return Response(PhotoSerializer(photo).data, status=201)

    @extend_schema(request=ReorderSerializer, responses=ProductPhotosSerializer)
    @action(detail=True, methods=["post"])
    def reorder(self, request, pk=None):
        product = self.product(pk)
        d = _body(ReorderSerializer, request)
        services.reorder(get_object_or_404(ProductColour, pk=d["colour"], product=product), d["order"], request.user)
        return Response(_product_photos(self.product(pk)))

    @extend_schema(request=None, responses=ProductPhotosSerializer,
                   parameters=[OpenApiParameter("photo", int, OpenApiParameter.PATH)])
    @action(detail=True, methods=["post"], url_path=r"photos/(?P<photo>\d+)/remove")
    def remove(self, request, pk=None, photo=None):
        product = self.product(pk)
        services.remove(get_object_or_404(ProductPhoto, pk=photo, product=product), request.user)
        return Response(_product_photos(self.product(pk)))


SellerProductSerializer = inline_serializer("SellerProductPhotos", many=True, fields={
    "id": serializers.IntegerField(), "name": serializers.CharField(), "style_code": serializers.CharField(),
    "status": serializers.CharField(), "status_label": serializers.CharField(), "cover": serializers.CharField(allow_null=True),
    "colours": serializers.IntegerField(), "photos_in_shop": serializers.IntegerField(), "waiting": serializers.IntegerField(),
    "rejected": serializers.IntegerField(), "colours_without_photos": serializers.IntegerField(),
})


_PRODUCT_ID = extend_schema(parameters=[OpenApiParameter("id", int, OpenApiParameter.PATH, description="Product id")])


@_PRODUCT_ID
class SellerProductPhotoViewSet(_ProductPhotosMixin, viewsets.ViewSet):
    """The store's products and their photos. Listing products themselves comes with the seller dashboard (Step 13)."""

    permission_classes = [HasStoreCapability(StoreCapability.PRODUCTS_MANAGE)]

    def products(self):
        return Product.objects.filter(seller=self.request.store.store)

    @extend_schema(responses=SellerProductSerializer, parameters=[OpenApiParameter("q", str)])
    def list(self, request):
        qs = self.products().prefetch_related("colours__images", "photos").order_by("name")
        q = request.query_params.get("q", "").strip()
        if q:
            qs = qs.filter(Q(name__icontains=q) | Q(style_code__icontains=q))
        out = []
        for p in qs:
            colours = list(p.colours.all())
            photos = [x for x in p.photos.all() if x.status != S.REMOVED]
            first = next((img for c in colours for img in c.images.all()), None)
            out.append({"id": p.pk, "name": p.name, "style_code": p.style_code, "status": p.status, "status_label": p.get_status_display(),
                        "cover": first.photo_id if first else None, "colours": len(colours),
                        "photos_in_shop": sum(len(c.images.all()) for c in colours),
                        "waiting": sum(x.status in {S.PENDING_PROCESSING, S.PROCESSING, S.PROCESSED, S.PENDING_MODERATION, S.FAILED} for x in photos),
                        "rejected": sum(x.status == S.REJECTED for x in photos),
                        "colours_without_photos": sum(not c.images.all() for c in colours)})
        return Response(out)


@_PRODUCT_ID
class ManageProductPhotoViewSet(_ProductPhotosMixin, viewsets.ViewSet):
    """Photos for any product, including VEYRA's own stock. Staff with image rights skip review unless flagged."""

    permission_classes = [HasCapability(Capability.PRODUCTS_MODERATE)]

    def products(self):
        return Product.objects.all()

    def trusted(self, request) -> bool:
        return services.trusted(request.user)


class ManagePhotoViewSet(mixins.ListModelMixin, mixins.RetrieveModelMixin, viewsets.GenericViewSet):
    """The photo review queue. `?status=waiting` (default) is photos needing a person; any status can be asked for."""

    serializer_class = StaffPhotoSerializer
    permission_classes = [HasCapability(Capability.IMAGES_MODERATE)]
    filter_backends = []

    def get_queryset(self):
        qs = ProductPhoto.objects.select_related("product__category", "product__seller__seller_profile", "colour").prefetch_related("events")
        if self.action != "list":
            return qs
        status = self.request.query_params.get("status", "waiting")
        if status == "waiting":
            qs = qs.filter(status__in=services.WAITING_FOR_PERSON)
        elif status in S.values:
            qs = qs.filter(status=status)
        if product := self.request.query_params.get("product"):
            qs = qs.filter(product_id=product)
        return qs.order_by("created_at", "id")

    @extend_schema(parameters=[OpenApiParameter("status", str, description="waiting (default) or a photo status"),
                               OpenApiParameter("product", int)])
    def list(self, request, *args, **kwargs):
        res = super().list(request, *args, **kwargs)
        res.data["counts"] = dict(ProductPhoto.objects.values_list("status").annotate(n=Count("id")))
        return res

    @extend_schema(request=None, responses=StaffPhotoSerializer)
    @action(detail=True, methods=["post"])
    def approve(self, request, pk=None):
        services.approve(self.get_object(), request.user)
        return Response(StaffPhotoSerializer(self.get_queryset().get(pk=pk)).data)

    @extend_schema(request=PhotoRejectSerializer, responses=StaffPhotoSerializer)
    @action(detail=True, methods=["post"])
    def reject(self, request, pk=None):
        d = _body(PhotoRejectSerializer, request)
        services.reject(self.get_object(), request.user, d["reason"], d["note"])
        return Response(StaffPhotoSerializer(self.get_queryset().get(pk=pk)).data)

    @extend_schema(request=None, responses=StaffPhotoSerializer)
    @action(detail=True, methods=["post"])
    def reprocess(self, request, pk=None):
        services.reprocess(self.get_object(), request.user)
        return Response(StaffPhotoSerializer(self.get_queryset().get(pk=pk)).data)

    @extend_schema(responses={(200, "image/*"): bytes})
    @action(detail=True, methods=["get"])
    def original(self, request, pk=None):
        """The untouched upload. Each opening is recorded."""
        photo = self.get_object()
        services.original_viewed(photo, request.user)
        res = FileResponse(photo.original.open("rb"), content_type=f"image/{'jpeg' if photo.extension == 'jpg' else photo.extension}")
        res["Content-Disposition"] = f'inline; filename="original-{photo.pk}.{photo.extension}"'
        res["Cache-Control"] = "private, no-store"
        res["X-Content-Type-Options"] = "nosniff"
        return res

    @extend_schema(responses=inline_serializer("PhotoUsage", {
        "month": serializers.CharField(), "provider": serializers.CharField(), "processed": serializers.IntegerField(),
        "failed": serializers.IntegerField(), "average_ms": serializers.IntegerField(allow_null=True)}, many=True))
    @action(detail=False, methods=["get"])
    def usage(self, request):
        return Response(services.usage())


class PhotoReasonsView(APIView):
    """The rejection reasons a reviewer can choose from."""

    permission_classes = [HasCapability(Capability.IMAGES_MODERATE)]

    @extend_schema(responses=inline_serializer("PhotoReason", {"value": serializers.CharField(), "label": serializers.CharField()}, many=True))
    def get(self, request):
        return Response([{"value": v, "label": l} for v, l in RejectionReason.choices])

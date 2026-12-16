"""Applying to sell (the applicant) and deciding on sellers (VEYRA staff with seller rights)."""

from django.db.models import Count, Q
from django.http import FileResponse
from django.shortcuts import get_object_or_404
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import mixins, serializers, viewsets
from rest_framework.decorators import action
from rest_framework.parsers import FormParser, JSONParser, MultiPartParser
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.permissions import HasCapability
from apps.accounts.roles import Capability

from . import services
from .models import BusinessType, DocumentKind, SellerDocument, SellerProfile, SellerStatus


class DocumentSerializer(serializers.ModelSerializer):
    kind_label = serializers.CharField(source="get_kind_display")

    class Meta:
        model = SellerDocument
        fields = ["id", "kind", "kind_label", "original_name", "content_type", "size", "uploaded_at"]


class ApplicationSerializer(serializers.ModelSerializer):
    status_label = serializers.CharField(source="get_status_display", read_only=True)
    documents = DocumentSerializer(many=True, read_only=True)
    required_documents = serializers.SerializerMethodField()
    missing = serializers.SerializerMethodField()
    editable = serializers.SerializerMethodField()

    class Meta:
        model = SellerProfile
        fields = ["status", "status_label", "store_name", "slug", "description", "phone", "business_type", "business_name",
                  "registration_number", "tax_number", "city", "address", "submitted_at", "approved_at", "decision_note",
                  "documents", "required_documents", "missing", "editable"]
        read_only_fields = ["status", "slug", "submitted_at", "approved_at", "decision_note"]

    def get_required_documents(self, p) -> list[str]:
        return services.required_documents(p)

    def get_missing(self, p) -> list[str]:
        return services.missing(p)

    def get_editable(self, p) -> bool:
        return p.status in services.EDITABLE


class ApplicationInputSerializer(serializers.Serializer):
    store_name = serializers.CharField(max_length=60, min_length=2)
    description = serializers.CharField(max_length=1000, required=False, allow_blank=True, default="")
    phone = serializers.RegexField(r"^\+?[0-9 ()-]{7,20}$", error_messages={"invalid": "Enter a phone number, e.g. 0771 234 567."})
    business_type = serializers.ChoiceField(choices=BusinessType.choices)
    business_name = serializers.CharField(max_length=120, required=False, allow_blank=True, default="")
    registration_number = serializers.CharField(max_length=40, required=False, allow_blank=True, default="")
    tax_number = serializers.CharField(max_length=40, required=False, allow_blank=True, default="")
    city = serializers.CharField(max_length=60)
    address = serializers.CharField(max_length=200)


class DocumentUploadSerializer(serializers.Serializer):
    kind = serializers.ChoiceField(choices=DocumentKind.choices)
    file = serializers.FileField()


class SellerReasonSerializer(serializers.Serializer):
    reason = serializers.CharField(max_length=1000, required=False, allow_blank=True, default="")


def _body(cls, request):
    body = cls(data=request.data)
    body.is_valid(raise_exception=True)
    return body.validated_data


class ApplicationView(APIView):
    """The signed-in person's application to sell. GET is empty (204) until they start one."""

    parser_classes = [JSONParser]

    def _mine(self, request):
        return SellerProfile.objects.filter(user=request.user).prefetch_related("documents").first()

    @extend_schema(responses={200: ApplicationSerializer, 204: None})
    def get(self, request):
        p = self._mine(request)
        return Response(ApplicationSerializer(p).data) if p else Response(status=204)

    @extend_schema(request=ApplicationInputSerializer, responses=ApplicationSerializer)
    def put(self, request):
        services.save_application(request.user, _body(ApplicationInputSerializer, request))
        return Response(ApplicationSerializer(self._mine(request)).data)


class ApplicationDocumentView(APIView):
    parser_classes = [MultiPartParser, FormParser]

    @extend_schema(request={"multipart/form-data": DocumentUploadSerializer}, responses=ApplicationSerializer)
    def post(self, request):
        d = _body(DocumentUploadSerializer, request)
        services.add_document(request.user, d["kind"], d["file"])
        return Response(ApplicationSerializer(SellerProfile.objects.get(user=request.user)).data, status=201)


class ApplicationDocumentDeleteView(APIView):
    @extend_schema(request=None, responses=ApplicationSerializer)
    def delete(self, request, pk):
        services.remove_document(request.user, pk)
        return Response(ApplicationSerializer(SellerProfile.objects.get(user=request.user)).data)


class ApplicationSubmitView(APIView):
    @extend_schema(request=None, responses=ApplicationSerializer)
    def post(self, request):
        services.submit(request.user)
        return Response(ApplicationSerializer(SellerProfile.objects.get(user=request.user)).data)


# ---------------------------------------------------------------- staff

class StaffSellerSerializer(ApplicationSerializer):
    id = serializers.IntegerField()
    name = serializers.CharField(source="user.full_name")
    email = serializers.EmailField(source="user.email")
    email_verified = serializers.BooleanField(source="user.email_verified")
    reviewed_by = serializers.SerializerMethodField()
    events = serializers.SerializerMethodField()
    products = serializers.SerializerMethodField()

    class Meta(ApplicationSerializer.Meta):
        fields = ["id", "name", "email", "email_verified", *ApplicationSerializer.Meta.fields, "reviewed_at", "reviewed_by",
                  "events", "products", "created_at"]

    def get_reviewed_by(self, p) -> str:
        return p.reviewed_by.full_name or p.reviewed_by.email if p.reviewed_by else ""

    def get_events(self, p) -> list[dict]:
        return [{"kind": e.kind, "label": e.get_kind_display(), "note": e.note, "at": e.at,
                 "by": (e.user.full_name or e.user.email) if e.user else ""} for e in p.events.all()]

    def get_products(self, p) -> int:
        return p.user.products.count()


class ManageSellerViewSet(mixins.ListModelMixin, mixins.RetrieveModelMixin, viewsets.GenericViewSet):
    """Seller applications and stores. `?status=` filters (default: everything), `?q=` searches name, store and email."""

    serializer_class = StaffSellerSerializer
    permission_classes = [HasCapability(Capability.SELLERS_MANAGE)]
    filter_backends = []

    def get_queryset(self):
        qs = SellerProfile.objects.select_related("user", "reviewed_by").prefetch_related("documents", "events__user")
        if self.action == "list":
            if (status := self.request.query_params.get("status")) in SellerStatus.values:
                qs = qs.filter(status=status)
            if q := self.request.query_params.get("q", "").strip():
                qs = qs.filter(Q(store_name__icontains=q) | Q(user__email__icontains=q) | Q(user__first_name__icontains=q)
                               | Q(user__last_name__icontains=q))
        return qs

    @extend_schema(parameters=[OpenApiParameter("status", str), OpenApiParameter("q", str)])
    def list(self, request, *args, **kwargs):
        res = super().list(request, *args, **kwargs)
        res.data["counts"] = dict(SellerProfile.objects.values_list("status").annotate(n=Count("id")))
        return res

    def _decision(self, request, pk, fn, needs_reason=False):
        d = _body(SellerReasonSerializer, request)
        fn(self.get_object(), request.user, d["reason"]) if needs_reason or d["reason"] else fn(self.get_object(), request.user)
        return Response(StaffSellerSerializer(self.get_queryset().get(pk=pk)).data)

    @extend_schema(request=SellerReasonSerializer, responses=StaffSellerSerializer)
    @action(detail=True, methods=["post"])
    def approve(self, request, pk=None):
        return self._decision(request, pk, services.approve)

    @extend_schema(request=SellerReasonSerializer, responses=StaffSellerSerializer)
    @action(detail=True, methods=["post"])
    def reject(self, request, pk=None):
        return self._decision(request, pk, services.reject, needs_reason=True)

    @extend_schema(request=SellerReasonSerializer, responses=StaffSellerSerializer)
    @action(detail=True, methods=["post"])
    def suspend(self, request, pk=None):
        return self._decision(request, pk, services.suspend, needs_reason=True)

    @extend_schema(request=SellerReasonSerializer, responses=StaffSellerSerializer)
    @action(detail=True, methods=["post"])
    def reinstate(self, request, pk=None):
        return self._decision(request, pk, services.reinstate)

    @extend_schema(responses={(200, "application/octet-stream"): bytes}, parameters=[OpenApiParameter("doc", int, OpenApiParameter.PATH)])
    @action(detail=True, methods=["get"], url_path=r"documents/(?P<doc>\d+)")
    def document(self, request, pk=None, doc=None):
        """Open a verification document. Each opening is recorded against the seller."""
        d = get_object_or_404(SellerDocument, pk=doc, profile=self.get_object())
        services.record_document_view(d, request.user)
        res = FileResponse(d.file.open("rb"), content_type=d.content_type)
        res["Content-Disposition"] = f'inline; filename="{d.kind}.{d.extension}"'
        res["Cache-Control"] = "private, no-store"
        res["X-Content-Type-Options"] = "nosniff"
        return res


class ApplicantDocumentView(APIView):
    """The applicant opening one of their own documents."""

    @extend_schema(responses={(200, "application/octet-stream"): bytes})
    def get(self, request, pk):
        d = get_object_or_404(SellerDocument, pk=pk, profile__user=request.user)
        res = FileResponse(d.file.open("rb"), content_type=d.content_type)
        res["Content-Disposition"] = f'inline; filename="{d.kind}.{d.extension}"'
        res["Cache-Control"] = "private, no-store"
        res["X-Content-Type-Options"] = "nosniff"
        return res

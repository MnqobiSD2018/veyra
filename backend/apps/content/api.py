"""Public content for the site, the newsletter sign-up, and the staff API for changing content (content.manage)."""

from django.shortcuts import get_object_or_404
from django.utils.decorators import method_decorator
from django.views.decorators.csrf import csrf_protect
from drf_spectacular.utils import extend_schema, inline_serializer
from rest_framework import serializers, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import NotFound
from rest_framework.parsers import FormParser, MultiPartParser
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView

from apps.accounts.permissions import HasCapability
from apps.accounts.roles import Capability

from . import images, services
from .models import Announcement, Banner, CategoryTile, ContactDetails, ContentImage, Faq, Hero, Page, PageVersion

csrf = method_decorator(csrf_protect, name="dispatch")


def _body(cls, request):
    body = cls(data=request.data)
    body.is_valid(raise_exception=True)
    return body.validated_data


# ---------------------------------------------------------------- public

Link = inline_serializer("ContentLink", {"label": serializers.CharField(), "link": serializers.CharField()})


class SiteSerializer(serializers.Serializer):
    announcements = inline_serializer("Announcement", {"text": serializers.CharField(), "link": serializers.CharField()}, many=True)
    hero = inline_serializer("HeroContent", {
        "headline": serializers.ListField(child=serializers.CharField()), "subheading": serializers.CharField(),
        "photo": serializers.CharField(), "photo_alt": serializers.CharField(), "focus": serializers.CharField(),
        "primary": Link, "secondary": inline_serializer("ContentLink2", {"label": serializers.CharField(), "link": serializers.CharField()},
                                                         allow_null=True)}, allow_null=True)
    banners = inline_serializer("BannerContent", {
        "placement": serializers.CharField(), "headline": serializers.ListField(child=serializers.CharField()),
        "text": serializers.CharField(), "photo": serializers.CharField(), "photo_alt": serializers.CharField(),
        "focus": serializers.CharField(), "link_label": serializers.CharField(), "link": serializers.CharField(),
        "tone": serializers.CharField()}, many=True)
    tiles = inline_serializer("TileContent", {"title": serializers.CharField(), "link": serializers.CharField(),
                                              "photo": serializers.CharField(), "focus": serializers.CharField()}, many=True)
    pages = inline_serializer("PageLink", {"slug": serializers.CharField(), "title": serializers.CharField()}, many=True)


class SiteContentView(APIView):
    permission_classes = [AllowAny]

    @extend_schema(responses=SiteSerializer)
    def get(self, request):
        return Response(services.site())


class SectionSerializer(serializers.Serializer):
    heading = serializers.CharField()
    text = serializers.CharField()


class PublicPageSerializer(serializers.Serializer):
    slug = serializers.CharField()
    title = serializers.CharField()
    intro = serializers.CharField()
    layout = serializers.CharField()
    sections = SectionSerializer(many=True)
    faqs = inline_serializer("PageFaq", {"question": serializers.CharField(), "answer": serializers.CharField(),
                                         "topic": serializers.CharField()}, many=True)
    photo = serializers.CharField()
    photo_alt = serializers.CharField()
    contact_form = serializers.BooleanField()
    contact = inline_serializer("ContactInfo", {k: serializers.CharField() for k in ["email", "phone", "whatsapp", "address", "hours"]},
                                allow_null=True)
    version = serializers.IntegerField()
    updated_at = serializers.DateTimeField()


class PageView(APIView):
    permission_classes = [AllowAny]

    @extend_schema(responses=PublicPageSerializer)
    def get(self, request, slug):
        data = services.page(slug)
        if data is None:
            raise NotFound("There’s no page here.")
        return Response(data)


class SubscribeSerializer(serializers.Serializer):
    email = serializers.EmailField()
    source = serializers.CharField(max_length=20, required=False, default="footer")


class NewsletterConfirmSerializer(serializers.Serializer):
    email = serializers.EmailField()
    token = serializers.CharField()
    unsubscribe = serializers.BooleanField(default=False)


Ok = inline_serializer("Ok", {"ok": serializers.BooleanField()})


@csrf
class NewsletterView(APIView):
    """Sign up. Nothing is added until the person confirms from the email."""

    permission_classes = [AllowAny]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "newsletter"

    @extend_schema(request=SubscribeSerializer, responses={202: Ok})
    def post(self, request):
        d = _body(SubscribeSerializer, request)
        services.subscribe(d["email"], d["source"])
        return Response({"ok": True}, status=202)


@csrf
class NewsletterConfirmView(NewsletterView):
    @extend_schema(request=NewsletterConfirmSerializer, responses=Ok)
    def post(self, request):
        d = _body(NewsletterConfirmSerializer, request)
        if not services.confirm(d["email"], d["token"], unsubscribe=d["unsubscribe"]):
            raise NotFound("That link has expired or was already replaced. Sign up again to get a new one.")
        return Response({"ok": True})


# ---------------------------------------------------------------- staff

class Editable(viewsets.ModelViewSet):
    permission_classes = [HasCapability(Capability.CONTENT_MANAGE)]
    http_method_names = ["get", "post", "patch", "delete"]

    def perform_create(self, s):
        self._saved(s.save(**self._by()))

    def perform_update(self, s):
        self._saved(s.save(**self._by()))

    def perform_destroy(self, obj):
        obj.delete()
        services.clear()

    def _by(self):
        return {"updated_by": self.request.user} if hasattr(self.get_serializer_class().Meta.model, "updated_by") else {}

    def _saved(self, obj):
        services.clear()


def _serializer(model_, exclude=("updated_by",)):
    return type(f"{model_.__name__}EditSerializer", (serializers.ModelSerializer,),
                {"Meta": type("Meta", (), {"model": model_, "exclude": exclude})})


class AnnouncementViewSet(Editable):
    queryset = Announcement.objects.all()
    serializer_class = _serializer(Announcement)


class HeroViewSet(Editable):
    queryset = Hero.objects.all()
    serializer_class = _serializer(Hero)


class BannerViewSet(Editable):
    queryset = Banner.objects.all()
    serializer_class = _serializer(Banner)


class TileViewSet(Editable):
    queryset = CategoryTile.objects.all()
    serializer_class = _serializer(CategoryTile, exclude=())


class FaqViewSet(Editable):
    queryset = Faq.objects.all()
    serializer_class = _serializer(Faq, exclude=())


class PageEditSerializer(serializers.ModelSerializer):
    sections = SectionSerializer(many=True)

    class Meta:
        model = Page
        exclude = ["updated_by"]
        read_only_fields = ["version"]


class PageVersionSerializer(serializers.ModelSerializer):
    sections = SectionSerializer(many=True)
    saved_by = serializers.CharField(source="saved_by.email", default=None)

    class Meta:
        model = PageVersion
        fields = ["version", "title", "intro", "sections", "saved_by", "saved_at"]


class PageViewSet(Editable):
    """Saving a page makes a new version; earlier versions are kept and listed under `versions`."""

    queryset = Page.objects.all()
    serializer_class = PageEditSerializer
    lookup_field = "slug"

    def perform_create(self, s):
        services.save_page(Page(**s.validated_data), self.request.user)

    def perform_update(self, s):
        p = s.instance
        for k, v in s.validated_data.items():
            setattr(p, k, v)
        services.save_page(p, self.request.user)

    @extend_schema(responses=PageVersionSerializer(many=True))
    @action(detail=True, methods=["get"])
    def versions(self, request, slug=None):
        return Response(PageVersionSerializer(self.get_object().versions.all(), many=True).data)


ContactSerializer = _serializer(ContactDetails, exclude=("id",))


class ContactDetailsView(APIView):
    permission_classes = [HasCapability(Capability.CONTENT_MANAGE)]

    @extend_schema(responses=ContactSerializer)
    def get(self, request):
        return Response(ContactSerializer(ContactDetails.current()).data)

    @extend_schema(request=ContactSerializer, responses=ContactSerializer)
    def put(self, request):
        s = ContactSerializer(ContactDetails.current(), data=request.data, partial=True)
        s.is_valid(raise_exception=True)
        s.save()
        services.clear()
        return Response(s.data)


class ContentImageSerializer(serializers.ModelSerializer):
    class Meta:
        model = ContentImage
        fields = ["key", "alt", "width", "height", "created_at"]


class ContentUploadSerializer(serializers.Serializer):
    image = serializers.FileField()
    alt = serializers.CharField(max_length=200, required=False, allow_blank=True, default="")


class ImageViewSet(viewsets.ReadOnlyModelViewSet):
    """Upload a photograph, then put its `key` in a hero, banner, tile or page."""

    permission_classes = [HasCapability(Capability.CONTENT_MANAGE)]
    queryset = ContentImage.objects.all()
    serializer_class = ContentImageSerializer
    parser_classes = [MultiPartParser, FormParser]

    @extend_schema(request={"multipart/form-data": ContentUploadSerializer}, responses={201: ContentImageSerializer})
    def create(self, request):
        d = _body(ContentUploadSerializer, request)
        return Response(ContentImageSerializer(images.save(d["image"], request.user, d["alt"])).data, status=201)

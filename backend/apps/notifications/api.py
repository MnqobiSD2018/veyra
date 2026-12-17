"""The signed-in person's notifications and their email preferences."""

from drf_spectacular.utils import extend_schema, inline_serializer
from rest_framework import mixins, serializers, viewsets
from rest_framework.decorators import action
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.core.pagination import StandardPagination

from . import services
from .models import Notification


class NotificationSerializer(serializers.ModelSerializer):
    read = serializers.SerializerMethodField()

    class Meta:
        model = Notification
        fields = ["id", "kind", "category", "title", "body", "link", "created_at", "read"]

    def get_read(self, n) -> bool:
        return n.read_at is not None


class Page(StandardPagination):
    page_size = 20

    def get_paginated_response(self, data):
        res = super().get_paginated_response(data)
        res.data["unread"] = services.unread_count(self.request.user)
        return res

    def get_paginated_response_schema(self, schema):
        out = super().get_paginated_response_schema(schema)
        out["properties"]["unread"] = {"type": "integer"}
        return out


class ReadSerializer(serializers.Serializer):
    ids = serializers.ListField(child=serializers.IntegerField(), required=False, help_text="Leave out to mark everything read.")


UnreadSerializer = inline_serializer("Unread", {"unread": serializers.IntegerField()})


class NotificationViewSet(mixins.ListModelMixin, viewsets.GenericViewSet):
    serializer_class = NotificationSerializer
    permission_classes = [IsAuthenticated]
    pagination_class = Page

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):
            return Notification.objects.none()
        qs = Notification.objects.filter(user=self.request.user)
        if self.request.query_params.get("unread") in {"1", "true"}:
            qs = qs.filter(read_at__isnull=True)
        return qs

    @extend_schema(responses=UnreadSerializer)
    @action(detail=False, methods=["get"])
    def unread(self, request):
        return Response({"unread": services.unread_count(request.user)})

    @extend_schema(request=ReadSerializer, responses=UnreadSerializer)
    @action(detail=False, methods=["post"])
    def read(self, request):
        body = ReadSerializer(data=request.data)
        body.is_valid(raise_exception=True)
        services.mark_read(request.user, body.validated_data.get("ids"))
        return Response({"unread": services.unread_count(request.user)})


class PreferenceSerializer(serializers.Serializer):
    category = serializers.CharField()
    label = serializers.CharField()
    help = serializers.CharField()
    audience = serializers.CharField(help_text="customer, seller or staff.")
    optional = serializers.BooleanField(help_text="False for emails that always go (orders, payments, account, payouts, support).")
    email = serializers.BooleanField()


class PreferenceChangeSerializer(serializers.Serializer):
    changes = serializers.DictField(child=serializers.BooleanField(), help_text="Category → email on or off.")


class PreferencesView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(responses=PreferenceSerializer(many=True))
    def get(self, request):
        return Response(services.preferences(request.user))

    @extend_schema(request=PreferenceChangeSerializer, responses=PreferenceSerializer(many=True))
    def put(self, request):
        body = PreferenceChangeSerializer(data=request.data)
        body.is_valid(raise_exception=True)
        return Response(services.set_preferences(request.user, body.validated_data["changes"]))

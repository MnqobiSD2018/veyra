"""Sign-up, sign-in, profile and address endpoints under /api/v1/auth/ and /api/v1/account/.

Every state-changing auth endpoint is CSRF-protected, including the anonymous ones (login, register),
so another website can't sign a visitor in or out behind their back.
"""

import logging

from django.conf import settings
from django.contrib.auth import authenticate, get_user_model, login, logout, update_session_auth_hash
from django.utils.decorators import method_decorator
from django.views.decorators.csrf import csrf_protect, ensure_csrf_cookie
from drf_spectacular.utils import extend_schema, inline_serializer
from rest_framework import exceptions, mixins, serializers, status, viewsets
from rest_framework.decorators import action
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView

from apps.audit import services as audit
from apps.audit.models import Category as AuditCategory
from apps.notifications import alerts

from .. import emails, services
from ..models import Address
from ..roles import AccountType
from ..tokens import decode_uid, email_verification_token, password_reset_token
from .serializers import (
    AddressSerializer,
    GoogleLoginSerializer,
    LoginSerializer,
    PasswordChangeSerializer,
    PasswordResetConfirmSerializer,
    PasswordResetRequestSerializer,
    ProfileSerializer,
    RegisterSerializer,
    UidTokenSerializer,
    UserSerializer,
)

User = get_user_model()
security_log = logging.getLogger("veyra.security")

csrf = method_decorator(csrf_protect, name="dispatch")
UserEnvelope = inline_serializer("UserEnvelope", {"user": UserSerializer(allow_null=True)})


def _envelope(user):
    return {"user": UserSerializer(user).data if user and user.is_authenticated else None}


def _start_session(request, user, remember: bool):
    login(request, user, backend="django.contrib.auth.backends.ModelBackend")  # also rotates the session key
    request.session.set_expiry(settings.SESSION_COOKIE_AGE if remember else 0)


class _Throttled(APIView):
    throttle_classes = [ScopedRateThrottle]

    def throttled(self, request, wait):
        if self.throttle_scope == "auth_login":
            ip = request.META.get("REMOTE_ADDR", "unknown")
            alerts.security("Sign-in attempts blocked", f"Too many sign-in attempts came from {ip}, so it was paused "
                            f"for about {int(wait or 60)} seconds.", key=f"throttle:{ip}")
        super().throttled(request, wait)


class AuthConfigView(APIView):
    """Public sign-in options, so the app shows only what is actually configured."""

    permission_classes = [AllowAny]

    @extend_schema(responses=inline_serializer("AuthConfig", {"google_client_id": serializers.CharField(allow_null=True)}))
    def get(self, request):
        return Response({"google_client_id": settings.GOOGLE_OAUTH_CLIENT_ID or None})


@method_decorator(ensure_csrf_cookie, name="dispatch")
class MeView(APIView):
    """GET answers `{"user": null}` when signed out (and sets the CSRF cookie the app needs); PATCH edits the profile."""

    def get_permissions(self):
        return [AllowAny()] if self.request.method == "GET" else [IsAuthenticated()]

    @extend_schema(responses=UserEnvelope)
    def get(self, request):
        return Response(_envelope(request.user))

    @extend_schema(request=ProfileSerializer, responses=UserEnvelope)
    def patch(self, request):
        s = ProfileSerializer(request.user, data=request.data, partial=True)
        s.is_valid(raise_exception=True)
        user = s.save()
        # Checking the current password may have upgraded its stored hash; keep this session valid.
        update_session_auth_hash(request, user)
        if s.email_changed:
            emails.send_verification_email(user)
            security_log.info("email changed user=%s", user.pk)
        return Response(_envelope(user))


@csrf
class RegisterView(_Throttled):
    permission_classes = [AllowAny]
    throttle_scope = "auth_register"

    @extend_schema(request=RegisterSerializer, responses={201: UserEnvelope})
    def post(self, request):
        s = RegisterSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        user = s.save()
        emails.send_verification_email(user)
        emails.send_welcome(user)
        _start_session(request, user, remember=True)
        security_log.info("register user=%s", user.pk)
        return Response(_envelope(user), status=status.HTTP_201_CREATED)


@csrf
class LoginView(_Throttled):
    permission_classes = [AllowAny]
    throttle_scope = "auth_login"

    @extend_schema(request=LoginSerializer, responses=UserEnvelope)
    def post(self, request):
        s = LoginSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        email, password = s.validated_data["email"].strip().lower(), s.validated_data["password"]
        user = authenticate(request, email=email, password=password)
        if user is None:
            # Django refuses inactive users; only say "suspended" to someone who knows the password.
            candidate = User.objects.filter(email__iexact=email, is_active=False).first()
            if candidate and candidate.check_password(password):
                security_log.warning("login refused (suspended) user=%s", candidate.pk)
                audit.record(None, "auth.login_suspended", f"Suspended account {candidate.email} tried to sign in",
                             category=AuditCategory.SECURITY, target_type="user", target_id=candidate.pk, request=request,
                             actor_email=candidate.email)
                alerts.security("A suspended account tried to sign in", f"{candidate.email} signed in with the right password "
                                "but the account is suspended, so it was refused.", key=f"suspended:{candidate.pk}")
                raise services.AccountSuspended()
            security_log.warning("login failed email=%s", email)
            audit.record(None, "auth.login_failed", f"Wrong password for {email}", category=AuditCategory.SECURITY,
                         target_type="email", target_id=email[:60], request=request, actor_email=email)
            alerts.failed_login(email)
            raise exceptions.AuthenticationFailed("That email and password don't match an account.", code="invalid_credentials")
        _start_session(request, user, s.validated_data["remember"])
        if user.account_type == AccountType.STAFF:
            audit.record(user, "auth.login", "Signed in", category=AuditCategory.SECURITY, target_type="user", target_id=user.pk, request=request)
        return Response(_envelope(user))


@csrf
class LogoutView(APIView):
    permission_classes = [AllowAny]

    @extend_schema(request=None, responses={204: None})
    def post(self, request):
        logout(request)  # deletes the server-side session
        return Response(status=status.HTTP_204_NO_CONTENT)


@csrf
class GoogleLoginView(_Throttled):
    permission_classes = [AllowAny]
    throttle_scope = "auth_login"

    @extend_schema(request=GoogleLoginSerializer, responses=UserEnvelope)
    def post(self, request):
        s = GoogleLoginSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        info = services.verify_google_credential(s.validated_data["credential"])
        user, created = services.user_from_google(info)
        _start_session(request, user, remember=True)
        security_log.info("google %s user=%s", "register" if created else "login", user.pk)
        if user.account_type == AccountType.STAFF:
            audit.record(user, "auth.login", "Signed in with Google", category=AuditCategory.SECURITY, target_type="user",
                         target_id=user.pk, request=request)
        if created:
            emails.send_welcome(user)
        return Response(_envelope(user), status=status.HTTP_201_CREATED if created else status.HTTP_200_OK)


@csrf
class PasswordChangeView(APIView):
    @extend_schema(request=PasswordChangeSerializer, responses={204: None})
    def post(self, request):
        s = PasswordChangeSerializer(data=request.data, context={"request": request})
        s.is_valid(raise_exception=True)
        request.user.set_password(s.validated_data["new_password"])
        request.user.save(update_fields=["password"])
        update_session_auth_hash(request, request.user)  # stay signed in here; other devices are signed out
        security_log.info("password changed user=%s", request.user.pk)
        if request.user.account_type == AccountType.STAFF:
            audit.record(request.user, "auth.password_change", "Changed their password", category=AuditCategory.SECURITY,
                         target_type="user", target_id=request.user.pk, request=request)
        return Response(status=status.HTTP_204_NO_CONTENT)


@csrf
class PasswordResetRequestView(_Throttled):
    """Always answers the same way, so it can't be used to discover which emails have accounts."""

    permission_classes = [AllowAny]
    throttle_scope = "auth_email"

    @extend_schema(request=PasswordResetRequestSerializer, responses={202: None})
    def post(self, request):
        s = PasswordResetRequestSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        user = User.objects.filter(email__iexact=s.validated_data["email"].strip(), is_active=True).first()
        if user:
            emails.send_password_reset_email(user)
            security_log.info("password reset requested user=%s", user.pk)
        return Response(status=status.HTTP_202_ACCEPTED)


def _user_from_link(data, generator):
    pk = decode_uid(data["uid"])
    user = User.objects.filter(pk=pk).first() if pk else None
    if not user or not generator.check_token(user, data["token"]):
        raise exceptions.ValidationError(
            {"token": ["This link is invalid or has expired. Please request a new one."]}, code="invalid_link"
        )
    return user


@csrf
class PasswordResetConfirmView(_Throttled):
    permission_classes = [AllowAny]
    throttle_scope = "auth_login"

    @extend_schema(request=PasswordResetConfirmSerializer, responses={204: None})
    def post(self, request):
        # Check the link first, so nobody is asked to fix a password for a link that is dead anyway.
        link = {"uid": str(request.data.get("uid", "")), "token": str(request.data.get("token", ""))}
        user = _user_from_link(link, password_reset_token)
        s = PasswordResetConfirmSerializer(data=request.data, context={"user": user})
        s.is_valid(raise_exception=True)
        if not user.is_active:
            raise services.AccountSuspended()
        user.set_password(s.validated_data["password"])
        user.save(update_fields=["password"])  # invalidates this link and every existing session
        user.mark_email_verified()  # opening the emailed link proves they own the address
        security_log.info("password reset completed user=%s", user.pk)
        if user.account_type == AccountType.STAFF:
            audit.record(user, "auth.password_reset", "Set a new password from an emailed link", category=AuditCategory.SECURITY,
                         target_type="user", target_id=user.pk, request=request)
        return Response(status=status.HTTP_204_NO_CONTENT)


@csrf
class EmailVerifyView(APIView):
    permission_classes = [AllowAny]

    @extend_schema(request=UidTokenSerializer, responses=UserEnvelope)
    def post(self, request):
        s = UidTokenSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        user = _user_from_link(s.validated_data, email_verification_token)
        user.mark_email_verified()
        if request.user.is_authenticated:
            request.user.refresh_from_db()
        return Response(_envelope(request.user))


@csrf
class EmailVerifyResendView(_Throttled):
    throttle_scope = "auth_email"

    @extend_schema(request=None, responses={202: None})
    def post(self, request):
        if not request.user.email_verified:
            emails.send_verification_email(request.user)
        return Response(status=status.HTTP_202_ACCEPTED)


class AddressViewSet(mixins.ListModelMixin, mixins.CreateModelMixin, mixins.UpdateModelMixin,
                     mixins.DestroyModelMixin, viewsets.GenericViewSet):
    """A customer's own delivery addresses. Other people's addresses simply don't exist here (404)."""

    serializer_class = AddressSerializer
    permission_classes = [IsAuthenticated]
    pagination_class = None
    filter_backends = []

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):  # schema generation has no signed-in user
            return Address.objects.none()
        return Address.objects.filter(user=self.request.user)

    def perform_create(self, serializer):
        services.save_address(serializer, self.request.user)

    def perform_update(self, serializer):
        services.save_address(serializer, self.request.user)

    def perform_destroy(self, instance):
        services.delete_address(instance)

    @extend_schema(request=None, responses=AddressSerializer)
    @action(detail=True, methods=["post"], url_path="make-default")
    def make_default(self, request, pk=None):
        return Response(AddressSerializer(services.make_default_address(self.get_object())).data)

from django.contrib.auth import get_user_model
from django.contrib.auth.password_validation import validate_password
from django.db import transaction
from drf_spectacular.utils import extend_schema_field, inline_serializer
from rest_framework import serializers

from ..models import Address
from ..validators import normalise_phone, normalise_zim_mobile

User = get_user_model()


class UserSerializer(serializers.ModelSerializer):
    """What the app knows about the signed-in user. Never includes secrets or other people's data."""

    full_name = serializers.CharField(read_only=True)
    email_verified = serializers.BooleanField(read_only=True)
    capabilities = serializers.SerializerMethodField()
    has_password = serializers.SerializerMethodField()
    store = serializers.SerializerMethodField()
    seller = serializers.SerializerMethodField()

    class Meta:
        model = User
        fields = [
            "id", "email", "first_name", "last_name", "full_name", "phone", "account_type", "staff_roles",
            "capabilities", "email_verified", "has_password", "date_joined", "store", "seller",
        ]
        read_only_fields = fields

    def get_capabilities(self, user) -> list[str]:
        return sorted(user.capabilities)

    def get_has_password(self, user) -> bool:
        return user.has_usable_password()

    @extend_schema_field(inline_serializer("UserStore", {"name": serializers.CharField(), "role": serializers.CharField(),
                                                         "capabilities": serializers.ListField(child=serializers.CharField())}, allow_null=True))
    def get_store(self, user):
        """For sellers and their staff: the store they work in and what they may do there."""
        from apps.stores.services import access_for

        access = access_for(user)
        return access and {"name": access.store_name, "role": access.role, "capabilities": sorted(access.capabilities)}


    @extend_schema_field(inline_serializer("UserSellerApplication", {"status": serializers.CharField(), "status_label": serializers.CharField(),
                                                                     "store_name": serializers.CharField(), "note": serializers.CharField()}, allow_null=True))
    def get_seller(self, user):
        """Their application to sell, or their store's standing with VEYRA. None if they never applied."""
        p = getattr(user, "seller_profile", None)
        return p and {"status": p.status, "status_label": p.get_status_display(), "store_name": p.store_name,
                      "note": p.decision_note if p.status in {"rejected", "suspended"} else ""}


class _PasswordPair(serializers.Serializer):
    password = serializers.CharField(write_only=True, trim_whitespace=False, max_length=128)
    password_confirm = serializers.CharField(write_only=True, trim_whitespace=False, max_length=128)

    def _check_pair(self, attrs, user):
        if attrs["password"] != attrs["password_confirm"]:
            raise serializers.ValidationError({"password_confirm": ["The passwords don't match."]})
        try:
            validate_password(attrs["password"], user=user)
        except Exception as exc:  # django.core.exceptions.ValidationError
            raise serializers.ValidationError({"password": list(getattr(exc, "messages", [str(exc)]))}) from exc


class RegisterSerializer(_PasswordPair):
    """Public sign-up. Creates customers only: there is no way to ask for another account type or a staff role."""

    first_name = serializers.CharField(max_length=150)
    last_name = serializers.CharField(max_length=150)
    email = serializers.EmailField(max_length=254)
    phone = serializers.CharField(max_length=32)
    accept_terms = serializers.BooleanField()

    def validate_email(self, value):
        value = value.strip().lower()
        if User.objects.filter(email__iexact=value).exists():
            raise serializers.ValidationError("An account with this email already exists. Log in instead.")
        return value

    def validate_phone(self, value):
        return normalise_phone(value)

    def validate_accept_terms(self, value):
        if not value:
            raise serializers.ValidationError("Please accept the terms and privacy policy to continue.")
        return value

    def validate(self, attrs):
        probe = User(email=attrs["email"], first_name=attrs["first_name"], last_name=attrs["last_name"])
        self._check_pair(attrs, probe)
        return attrs

    @transaction.atomic
    def create(self, data):
        from django.utils import timezone

        return User.objects.create_user(
            email=data["email"],
            password=data["password"],
            first_name=data["first_name"].strip(),
            last_name=data["last_name"].strip(),
            phone=data["phone"],
            terms_accepted_at=timezone.now(),
        )


class LoginSerializer(serializers.Serializer):
    email = serializers.EmailField()
    password = serializers.CharField(trim_whitespace=False, max_length=128)
    remember = serializers.BooleanField(default=False)


class GoogleLoginSerializer(serializers.Serializer):
    credential = serializers.CharField(max_length=4096)


class ProfileSerializer(serializers.ModelSerializer):
    """Profile edits. Changing the email needs the current password and sends a new verification link."""

    current_password = serializers.CharField(write_only=True, required=False, allow_blank=True, trim_whitespace=False)

    class Meta:
        model = User
        fields = ["first_name", "last_name", "email", "phone", "current_password"]
        extra_kwargs = {"first_name": {"required": False}, "email": {"required": False}}

    def validate_first_name(self, value):
        if not value.strip():
            raise serializers.ValidationError("Enter your first name.")
        return value.strip()

    def validate_phone(self, value):
        return normalise_phone(value)

    def validate_email(self, value):
        value = value.strip().lower()
        if User.objects.filter(email__iexact=value).exclude(pk=self.instance.pk).exists():
            raise serializers.ValidationError("Another account already uses this email.")
        return value

    def validate(self, attrs):
        user = self.instance
        if "email" in attrs and attrs["email"] != user.email and user.has_usable_password():
            if not user.check_password(attrs.get("current_password") or ""):
                raise serializers.ValidationError({"current_password": ["Enter your current password to change your email."]})
        attrs.pop("current_password", None)
        return attrs

    def update(self, user, data):
        email_changed = "email" in data and data["email"] != user.email
        for k, v in data.items():
            setattr(user, k, v)
        if email_changed:
            user.email_verified_at = None
        user.save()
        self.email_changed = email_changed
        return user


class PasswordChangeSerializer(serializers.Serializer):
    current_password = serializers.CharField(required=False, allow_blank=True, trim_whitespace=False)
    new_password = serializers.CharField(trim_whitespace=False, max_length=128)

    def validate(self, attrs):
        user = self.context["request"].user
        if user.has_usable_password() and not user.check_password(attrs.get("current_password") or ""):
            raise serializers.ValidationError({"current_password": ["Your current password is incorrect."]})
        try:
            validate_password(attrs["new_password"], user=user)
        except Exception as exc:
            raise serializers.ValidationError({"new_password": list(getattr(exc, "messages", [str(exc)]))}) from exc
        return attrs


class PasswordResetRequestSerializer(serializers.Serializer):
    email = serializers.EmailField()


class UidTokenSerializer(serializers.Serializer):
    uid = serializers.CharField(max_length=64)
    token = serializers.CharField(max_length=128)


class PasswordResetConfirmSerializer(UidTokenSerializer, _PasswordPair):
    def validate(self, attrs):
        self._check_pair(attrs, self.context.get("user"))
        return attrs


class AddressSerializer(serializers.ModelSerializer):
    class Meta:
        model = Address
        fields = ["id", "label", "full_name", "phone", "line1", "suburb", "city", "is_default"]
        read_only_fields = ["id"]

    def validate_phone(self, value):
        return normalise_zim_mobile(value)

    def validate(self, attrs):
        for f in ("label", "full_name", "line1", "suburb", "city"):
            if f in attrs:
                attrs[f] = attrs[f].strip()
                if not attrs[f]:
                    raise serializers.ValidationError({f: ["This field is required."]})
        return attrs

"""Until the staff dashboard (Step 14), content is edited here. Photo fields take an uploaded image's key or a sample
photograph's id; the "Upload a new photo" field fills the key in for you."""

from django import forms
from django.contrib import admin
from django.core.exceptions import ValidationError as DjangoValidationError
from rest_framework.exceptions import ValidationError

from . import images, services
from .models import Announcement, Banner, CategoryTile, ContactDetails, ContentImage, Faq, Hero, Page, PageVersion, Subscriber


class PhotoForm(forms.ModelForm):
    upload = forms.ImageField(required=False, label="Upload a new photo",
                              help_text="JPEG, PNG or WebP, at least 1200 pixels wide. Replaces the photo above when you save.")

    def clean(self):
        data = super().clean()
        f = data.get("upload")
        if f:
            try:
                data["photo"] = images.save(f, getattr(self, "user", None), data.get("photo_alt", "")).key
            except ValidationError as e:
                raise DjangoValidationError({"upload": e.detail.get("image", ["That photo can’t be used."])})
            self.instance.photo = data["photo"]
        elif not data.get("photo") and "photo" in self.fields and self.fields["photo"].required:
            raise DjangoValidationError({"photo": "Choose a photo or upload one."})
        return data


class ContentAdmin(admin.ModelAdmin):
    def get_form(self, request, obj=None, **kwargs):
        form = super().get_form(request, obj, **kwargs)
        form.user = request.user
        return form

    def save_model(self, request, obj, form, change):
        if hasattr(obj, "updated_by_id"):
            obj.updated_by = request.user
        super().save_model(request, obj, form, change)
        services.clear()

    def delete_model(self, request, obj):
        super().delete_model(request, obj)
        services.clear()


class PhotoAdmin(ContentAdmin):
    form = PhotoForm

    def get_form(self, request, obj=None, **kwargs):
        form = super().get_form(request, obj, **kwargs)
        if "photo" in form.base_fields:
            form.base_fields["photo"].required = False
        return form


@admin.register(Announcement)
class AnnouncementAdmin(ContentAdmin):
    list_display = ["text", "link", "position", "is_active", "starts_at", "ends_at"]
    list_editable = ["position", "is_active"]
    exclude = ["updated_by"]


@admin.register(Hero)
class HeroAdmin(PhotoAdmin):
    list_display = ["name", "headline", "is_active", "starts_at", "ends_at", "updated_at"]
    exclude = ["updated_by"]


@admin.register(Banner)
class BannerAdmin(PhotoAdmin):
    list_display = ["headline", "placement", "tone", "is_active", "starts_at", "ends_at"]
    list_filter = ["placement", "is_active"]
    exclude = ["updated_by"]


@admin.register(CategoryTile)
class TileAdmin(PhotoAdmin):
    list_display = ["position", "title", "link"]


@admin.register(Faq)
class FaqAdmin(ContentAdmin):
    list_display = ["question", "topic", "position", "is_published", "on_support_page"]
    list_filter = ["topic", "is_published", "on_support_page"]
    list_editable = ["position", "is_published", "on_support_page"]


class VersionInline(admin.TabularInline):
    model = PageVersion
    extra = 0
    fields = ["version", "title", "saved_by", "saved_at"]
    readonly_fields = fields
    can_delete = False

    def has_add_permission(self, request, obj=None):
        return False


class PageForm(PhotoForm):
    def clean_sections(self):
        try:
            return services.check_sections(self.cleaned_data.get("sections"))
        except ValidationError as e:
            raise DjangoValidationError(e.detail["sections"][0])


@admin.register(Page)
class PageAdmin(PhotoAdmin):
    form = PageForm
    list_display = ["title", "slug", "layout", "is_published", "version", "updated_at"]
    readonly_fields = ["version", "updated_by"]
    inlines = [VersionInline]

    def save_model(self, request, obj, form, change):
        services.save_page(obj, request.user)


@admin.register(ContactDetails)
class ContactAdmin(ContentAdmin):
    list_display = ["email", "phone", "whatsapp", "hours"]


@admin.register(ContentImage)
class ImageAdmin(admin.ModelAdmin):
    list_display = ["key", "alt", "width", "height", "created_at"]
    readonly_fields = ["key", "width", "height", "uploaded_by", "created_at"]

    def has_add_permission(self, request):
        return False


@admin.register(Subscriber)
class SubscriberAdmin(admin.ModelAdmin):
    list_display = ["email", "source", "created_at", "confirmed_at", "unsubscribed_at"]
    list_filter = ["source"]
    exclude = ["token_hash"]
    readonly_fields = ["email", "source", "created_at", "confirmed_at", "unsubscribed_at"]

    def has_add_permission(self, request):
        return False

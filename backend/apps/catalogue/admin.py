from django import forms
from django.contrib import admin, messages
from rest_framework.exceptions import APIException

from . import services
from .models import (Brand, ListingRules, LowRiskChange, Category, Collection, CollectionItem, Product, ProductColour, ProductImage, ProductMeasurement,
                     ProductVariant, SizeChart)


@admin.register(SizeChart)
class SizeChartAdmin(admin.ModelAdmin):
    list_display = ["name", "slug", "owner"]
    prepopulated_fields = {"slug": ["name"]}


@admin.register(Category)
class CategoryAdmin(admin.ModelAdmin):
    list_display = ["__str__", "group", "size_chart", "position", "is_active"]
    list_filter = ["group", "is_active"]
    prepopulated_fields = {"slug": ["name"]}


@admin.register(Brand)
class BrandAdmin(admin.ModelAdmin):
    list_display = ["name", "is_seed"]
    prepopulated_fields = {"slug": ["name"]}


class ColourInline(admin.TabularInline):
    model = ProductColour
    extra = 0
    show_change_link = True


class VariantInline(admin.TabularInline):
    model = ProductVariant
    extra = 0
    fields = ["colour", "size", "size_position", "sku", "stock_summary"]
    readonly_fields = ["stock_summary"]

    @admin.display(description="Available")
    def stock_summary(self, obj):
        return obj.available if obj.pk else "Set in Inventory after saving"

    def formfield_for_foreignkey(self, db_field, request, **kwargs):
        if db_field.name == "colour" and (obj_id := request.resolver_match.kwargs.get("object_id")):
            kwargs["queryset"] = ProductColour.objects.filter(product_id=obj_id)
        return super().formfield_for_foreignkey(db_field, request, **kwargs)


class MeasurementInline(admin.TabularInline):
    model = ProductMeasurement
    extra = 0


def _transition_action(name):
    def run(modeladmin, request, queryset):
        done = 0
        for product in queryset:
            try:
                services.transition(product, name, request.user, "Rejected from the admin." if name == "reject" else "")
                done += 1
            except APIException as e:
                modeladmin.message_user(request, f"{product}: {e.detail}", messages.WARNING)
        if done:
            modeladmin.message_user(request, f"{done} product(s) {services._past(name)}.")
    run.__name__ = f"{name}_selected"
    run.short_description = f"{name.replace('_', ' ').capitalize()} selected products"
    return run


@admin.register(Product)
class ProductAdmin(admin.ModelAdmin):
    list_display = ["name", "style_code", "brand", "category", "price", "status", "is_seed"]
    list_filter = ["status", "is_seed", "department", "category__group", "brand"]
    search_fields = ["name", "style_code", "slug"]
    # Prices change only through Pricing, which keeps the approval and the history.
    readonly_fields = ["price", "compare_at_price", "status", "submitted_at", "reviewed_at", "reviewed_by", "published_at", "archived_at"]
    prepopulated_fields = {"slug": ["name"]}
    inlines = [ColourInline, VariantInline, MeasurementInline]
    actions = [_transition_action(a) for a in services.TRANSITIONS if a != "reject"]

    def save_related(self, request, form, formsets, change):
        super().save_related(request, form, formsets, change)
        services.refresh_search_vector(form.instance)


@admin.register(ProductColour)
class ProductColourAdmin(admin.ModelAdmin):
    list_display = ["product", "name", "hex"]
    inlines = [type("ImageInline", (admin.TabularInline,), {"model": ProductImage, "extra": 0})]

    def get_model_perms(self, request):
        return {}  # reached from a product's colour list, not the menu


class CollectionItemInline(admin.TabularInline):
    model = CollectionItem
    extra = 0
    autocomplete_fields = ["product"]


@admin.register(Collection)
class CollectionAdmin(admin.ModelAdmin):
    list_display = ["title", "slug", "is_listed", "position", "is_seed"]
    prepopulated_fields = {"slug": ["title"]}
    inlines = [CollectionItemInline]


class ListingRulesForm(forms.ModelForm):
    review_low_risk = forms.MultipleChoiceField(choices=LowRiskChange.choices, required=False, widget=forms.CheckboxSelectMultiple,
                                                label="These low-risk edits send a live product back for review",
                                                help_text="Changes to the name, brand, category, department, type or colours always do.")

    class Meta:
        model = ListingRules
        fields = ["review_low_risk"]


@admin.register(ListingRules)
class ListingRulesAdmin(admin.ModelAdmin):
    form = ListingRulesForm

    def has_add_permission(self, request):
        return not ListingRules.objects.exists()

    def has_delete_permission(self, request, obj=None):
        return False

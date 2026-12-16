from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.urls import include, path, re_path
from drf_spectacular.views import SpectacularAPIView, SpectacularSwaggerView

from apps.accounts.api.urls import account_urls, auth_urls
from apps.catalogue.api.urls import catalogue_urls, manage_urls as catalogue_manage_urls
from apps.core.views import api_not_found
from apps.inventory.api.urls import manage_urls as inventory_manage_urls
from apps.pricing.api.urls import manage_urls as pricing_manage_urls, seller_urls as pricing_seller_urls

api_v1 = [
    path("", include("apps.core.urls")),
    path("auth/", include(auth_urls)),
    path("account/", include(account_urls)),
    path("catalogue/", include(catalogue_urls)),
    path("manage/catalogue/", include(catalogue_manage_urls)),
    path("manage/inventory/", include(inventory_manage_urls)),
    path("manage/pricing/", include(pricing_manage_urls)),
    path("cart/", include("apps.cart.api.urls")),
    path("wishlist/", include("apps.wishlist.api.urls")),
    path("seller/", include(pricing_seller_urls)),
    path("schema/", SpectacularAPIView.as_view(), name="schema"),
    path("docs/", SpectacularSwaggerView.as_view(url_name="schema"), name="docs"),
]

urlpatterns = [
    # Django's built-in admin is kept for emergency maintenance only; staff use the React dashboard.
    path("django-admin/", admin.site.urls),
    path("api/v1/", include(api_v1)),
    re_path(r"^api/", api_not_found),
]

if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)

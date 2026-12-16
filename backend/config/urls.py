from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.urls import include, path, re_path
from drf_spectacular.views import SpectacularAPIView, SpectacularSwaggerView

from apps.accounts.api.urls import account_urls, auth_urls
from apps.catalogue.api.urls import catalogue_urls, manage_urls as catalogue_manage_urls
from apps.core.views import api_not_found
from apps.inventory.api.urls import manage_urls as inventory_manage_urls
from apps.ledger import api as ledger_api
from apps.orders.api import urls as orders_urls
from apps.payments import api as payments_api
from apps.pos import api as pos_api
from apps.settlements import api as settlements_api
from apps.stores import api as stores_api
from apps.shipping import api as shipping_api
from rest_framework.routers import SimpleRouter

from apps.pricing.api.urls import manage_urls as pricing_manage_urls, seller_urls as pricing_seller_urls

# Staff finance and delivery settings, under /api/v1/manage/.
staff_finance = SimpleRouter()
staff_finance.register("payments", payments_api.ManagePaymentViewSet, basename="manage-payment")
staff_finance.register("ledger", ledger_api.LedgerViewSet, basename="ledger")
staff_finance.register("delivery/zones", shipping_api.ZoneViewSet, basename="delivery-zone")
staff_finance.register("delivery/methods", shipping_api.MethodViewSet, basename="delivery-method")
staff_finance.register("delivery/rates", shipping_api.RateViewSet, basename="delivery-rate")
staff_finance.register("settlements", settlements_api.ManageSettlementViewSet, basename="manage-settlement")
staff_finance.register("payouts", settlements_api.ManagePayoutViewSet, basename="manage-payout")
staff_finance.register("payout-accounts", settlements_api.ManagePayoutAccountViewSet, basename="manage-payout-account")

# A seller's store and till, under /api/v1/seller/.
store_router = SimpleRouter()
store_router.register("staff", stores_api.StoreStaffViewSet, basename="store-staff")
store_router.register("inventory", stores_api.StoreInventoryViewSet, basename="store-inventory")
pos_router = SimpleRouter()
pos_router.register("transactions", pos_api.SaleViewSet, basename="pos-sale")
finance_router = SimpleRouter()
finance_router.register("settlements", settlements_api.SellerSettlementViewSet, basename="seller-settlement")
finance_router.register("payouts", settlements_api.SellerPayoutViewSet, basename="seller-payout")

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
    path("checkout/", include(orders_urls.checkout_urls)),
    path("orders/", include(orders_urls.order_urls)),
    path("manage/orders/", include(orders_urls.manage_urls)),
    path("manage/settlement-policy/", settlements_api.SettlementPolicyView.as_view(), name="settlement-policy"),
    path("manage/", include(orders_urls.manage_extra_urls)),
    path("manage/", include(staff_finance.urls)),
    path("seller/", include(orders_urls.seller_urls)),
    path("seller/store/", include(store_router.urls)),
    path("seller/finance/", settlements_api.SellerFinanceView.as_view(), name="seller-finance"),
    path("seller/finance/account/", settlements_api.SellerPayoutAccountView.as_view(), name="seller-payout-account"),
    path("seller/finance/", include(finance_router.urls)),
    path("seller/pos/setup/", pos_api.TillSetupView.as_view(), name="pos-setup"),
    path("seller/pos/products/", pos_api.TillProductsView.as_view(), name="pos-products"),
    path("seller/pos/summary/", pos_api.SummaryView.as_view(), name="pos-summary"),
    path("seller/pos/", include(pos_router.urls)),
    path("payments/webhooks/<slug:provider>/", payments_api.WebhookView.as_view(), name="payment-webhook"),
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

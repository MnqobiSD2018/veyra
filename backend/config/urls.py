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
from apps.sellers import api as sellers_api
from apps.sellers import dashboard_api as seller_dashboard
from apps.imaging import api as imaging_api
from apps.dollar_deals import api as deals_api
from apps.promotions import api as promotions_api
from apps.reviews import api as reviews_api
from apps.notifications import api as notifications_api
from apps.support import api as support_api
from apps.content import api as content_api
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
staff_finance.register("sellers", sellers_api.ManageSellerViewSet, basename="manage-seller")
staff_finance.register("photos", imaging_api.ManagePhotoViewSet, basename="manage-photo")
staff_finance.register("product-photos", imaging_api.ManageProductPhotoViewSet, basename="manage-product-photos")
staff_finance.register("deals", deals_api.ManageDealViewSet, basename="manage-deal")
staff_finance.register("campaigns", promotions_api.ManageCampaignViewSet, basename="manage-campaign")
staff_finance.register("coupons", promotions_api.ManageCouponViewSet, basename="manage-coupon")
staff_finance.register("reviews", reviews_api.ManageReviewViewSet, basename="manage-review")
staff_finance.register("support/tickets", support_api.ManageTicketViewSet, basename="manage-ticket")
staff_finance.register("content/announcements", content_api.AnnouncementViewSet, basename="content-announcement")
staff_finance.register("content/heroes", content_api.HeroViewSet, basename="content-hero")
staff_finance.register("content/banners", content_api.BannerViewSet, basename="content-banner")
staff_finance.register("content/tiles", content_api.TileViewSet, basename="content-tile")
staff_finance.register("content/faqs", content_api.FaqViewSet, basename="content-faq")
staff_finance.register("content/pages", content_api.PageViewSet, basename="content-page")
staff_finance.register("content/images", content_api.ImageViewSet, basename="content-image")

# A seller's store and till, under /api/v1/seller/.
store_router = SimpleRouter()
store_router.register("staff", stores_api.StoreStaffViewSet, basename="store-staff")
store_router.register("inventory", stores_api.StoreInventoryViewSet, basename="store-inventory")
pos_router = SimpleRouter()
pos_router.register("transactions", pos_api.SaleViewSet, basename="pos-sale")
finance_router = SimpleRouter()
finance_router.register("settlements", settlements_api.SellerSettlementViewSet, basename="seller-settlement")
finance_router.register("payouts", settlements_api.SellerPayoutViewSet, basename="seller-payout")
photo_router = SimpleRouter()
photo_router.register("products", imaging_api.SellerProductPhotoViewSet, basename="seller-product-photos")
photo_router.register("listings", seller_dashboard.ListingViewSet, basename="seller-listing")
photo_router.register("deals", deals_api.SellerDealViewSet, basename="seller-deal")
review_router = SimpleRouter()
review_router.register("reviews", reviews_api.MyReviewViewSet, basename="my-review")
review_router.register("notifications", notifications_api.NotificationViewSet, basename="notification")
support_router = SimpleRouter()
support_router.register("tickets", support_api.MyTicketViewSet, basename="my-ticket")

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
    path("manage/photo-reasons/", imaging_api.PhotoReasonsView.as_view(), name="photo-reasons"),
    path("manage/deal-settings/", deals_api.DealSettingsView.as_view(), name="deal-settings"),
    path("promotions/live/", promotions_api.LivePromotionsView.as_view(), name="live-promotions"),
    path("catalogue/products/<slug:slug>/reviews/", reviews_api.ProductReviewsView.as_view(), name="product-reviews"),
    path("account/review-eligibility/", reviews_api.ReviewEligibilityView.as_view(), name="review-eligibility"),
    path("account/notification-preferences/", notifications_api.PreferencesView.as_view(), name="notification-preferences"),
    path("account/", include(review_router.urls)),
    path("support/options/", support_api.SupportOptionsView.as_view(), name="support-options"),
    path("support/contact/", support_api.ContactView.as_view(), name="support-contact"),
    path("support/guest/<str:number>/", support_api.GuestTicketView.as_view(), name="support-guest"),
    path("support/", include(support_router.urls)),
    path("content/site/", content_api.SiteContentView.as_view(), name="content-site"),
    path("content/pages/<slug:slug>/", content_api.PageView.as_view(), name="content-page-public"),
    path("newsletter/", content_api.NewsletterView.as_view(), name="newsletter"),
    path("newsletter/confirm/", content_api.NewsletterConfirmView.as_view(), name="newsletter-confirm"),
    path("manage/content/contact/", content_api.ContactDetailsView.as_view(), name="content-contact"),
    path("manage/", include("apps.backoffice.urls")),
    path("manage/", include(staff_finance.urls)),
    path("seller-application/", sellers_api.ApplicationView.as_view(), name="seller-application"),
    path("seller-application/submit/", sellers_api.ApplicationSubmitView.as_view(), name="seller-application-submit"),
    path("seller-application/documents/", sellers_api.ApplicationDocumentView.as_view(), name="seller-application-documents"),
    path("seller-application/documents/<int:pk>/", sellers_api.ApplicationDocumentDeleteView.as_view(), name="seller-application-document"),
    path("seller-application/documents/<int:pk>/file/", sellers_api.ApplicantDocumentView.as_view(), name="seller-application-document-file"),
    path("seller/overview/", seller_dashboard.OverviewView.as_view(), name="seller-overview"),
    path("seller/analytics/", seller_dashboard.AnalyticsView.as_view(), name="seller-analytics"),
    path("seller/earnings/", seller_dashboard.EarningsView.as_view(), name="seller-earnings"),
    path("seller/reviews/", seller_dashboard.ReviewsView.as_view(), name="seller-reviews"),
    path("seller/promotions/", seller_dashboard.PromotionsView.as_view(), name="seller-promotions"),
    path("seller/settings/", seller_dashboard.StoreSettingsView.as_view(), name="seller-settings"),
    path("seller/", include(photo_router.urls)),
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

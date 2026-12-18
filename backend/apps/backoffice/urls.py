from django.urls import path
from rest_framework.routers import SimpleRouter

from . import api

router = SimpleRouter()
router.register("customers", api.CustomerViewSet, basename="manage-customer")
router.register("staff", api.StaffViewSet, basename="manage-staff")
router.register("audit", api.AuditViewSet, basename="manage-audit")

urlpatterns = [
    path("overview/", api.OverviewView.as_view(), name="admin-overview"),
    path("fulfilment/", api.FulfilmentView.as_view(), name="admin-fulfilment"),
    path("pos-overview/", api.PosOverviewView.as_view(), name="admin-pos"),
    path("inventory-overview/", api.InventoryOverviewView.as_view(), name="admin-inventory"),
    path("finance-summary/", api.FinanceView.as_view(), name="admin-finance"),
    path("seller-summary/<int:pk>/", api.SellerSummaryView.as_view(), name="admin-seller-summary"),
    path("roles/", api.RolesView.as_view(), name="admin-roles"),
    path("listing-rules/", api.ListingRulesView.as_view(), name="admin-listing-rules"),
    path("order-statuses/", api.OrderStatusesView.as_view(), name="admin-order-statuses"),
    path("analytics/options/", api.AnalyticsOptionsView.as_view(), name="admin-analytics-options"),
    path("analytics/<slug:section>/", api.AnalyticsView.as_view(), name="admin-analytics"),
    path("reports/<slug:key>/", api.ReportView.as_view(), name="admin-report"),
    *router.urls,
]

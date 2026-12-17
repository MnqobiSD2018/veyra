from django.urls import path
from rest_framework.routers import SimpleRouter

from . import views

router = SimpleRouter()
router.register("collections", views.CollectionViewSet, basename="collection")

manage = SimpleRouter()
manage.register("categories", views.ManageCategoryViewSet, basename="manage-category")
manage.register("size-charts", views.ManageSizeChartViewSet, basename="manage-size-chart")
manage.register("products", views.ManageProductViewSet, basename="manage-product")
manage.register("collections", views.ManageCollectionViewSet, basename="manage-collection")

catalogue_urls = [
    path("products/", views.ProductListView.as_view(), name="product-list"),
    path("products/<slug:slug>/", views.ProductDetailView.as_view(), name="product-detail"),
    path("products/<slug:slug>/recommendations/", views.RecommendationsView.as_view(), name="product-recommendations"),
    path("search/suggest/", views.SuggestView.as_view(), name="search-suggest"),
    path("home/", views.HomeView.as_view(), name="home"),
    path("categories/", views.CategoryTreeView.as_view(), name="category-tree"),
    *router.urls,
]

#: Staff tools, mounted at /api/v1/manage/catalogue/.
manage_urls = manage.urls

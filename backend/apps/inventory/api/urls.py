from rest_framework.routers import SimpleRouter

from . import views

router = SimpleRouter()
router.register("movements", views.MovementViewSet, basename="inventory-movement")
router.register("returns", views.ReturnViewSet, basename="inventory-return")
router.register("locations", views.LocationViewSet, basename="inventory-location")
router.register("", views.RecordViewSet, basename="inventory-record")

#: Staff tools, mounted at /api/v1/manage/inventory/.
manage_urls = router.urls

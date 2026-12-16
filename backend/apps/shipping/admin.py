from django.contrib import admin

from .models import DeliveryMethod, DeliveryRate, DeliveryZone

admin.site.register(DeliveryZone, list_display=["name", "position"])
admin.site.register(DeliveryMethod, list_display=["name", "code", "kind", "zone", "fee", "free_from", "is_active"])
admin.site.register(DeliveryRate, list_display=["method", "zone", "seller", "fee"])

from dataclasses import dataclass
from decimal import Decimal

from .models import DeliveryMethod, DeliveryRate, DeliveryZone


def served_cities() -> list[str]:
    """Every city in any zone, in zone order. Checkout offers only these."""
    seen: list[str] = []
    for zone in DeliveryZone.objects.all():
        seen += [c for c in zone.cities if c not in seen]
    return seen


def zone_for(city: str) -> DeliveryZone | None:
    """The most specific zone containing the city: the one with the fewest cities."""
    zones = [z for z in DeliveryZone.objects.all() if city in z.cities]
    return min(zones, key=lambda z: len(z.cities)) if zones else None


def offered(method: DeliveryMethod, city: str) -> bool:
    return method.is_active and city in served_cities() and (method.zone is None or city in method.zone.cities)


@dataclass(frozen=True)
class Fee:
    amount: Decimal
    free_by_threshold: bool


def fee_for(method: DeliveryMethod, city: str, seller_id: int | None, subtotal: Decimal) -> Fee:
    """The delivery fee for one seller's part of an order."""
    if method.free_from is not None and subtotal >= method.free_from:
        return Fee(Decimal("0.00"), True)
    zone = zone_for(city)
    rates = {(r.zone_id, r.seller_id): r.fee for r in DeliveryRate.objects.filter(method=method)}
    for key in [(zone and zone.pk, seller_id), (None, seller_id), (zone and zone.pk, None)]:
        if key[0] is None and key[1] is None:
            continue
        if key in rates and (key[1] is None or seller_id is not None):
            return Fee(rates[key], False)
    return Fee(method.fee, False)

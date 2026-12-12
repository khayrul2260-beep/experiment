"""Delivery charge resolution with documented priority. Server-authoritative.

Priority: locality rate > upazila rate > district rate >
inside/outside-Dhaka default (DeliveryRate scope, else SiteSettings fields) >
legacy DeliveryZone by district name / default zone.
"""
from decimal import Decimal

from .models import DeliveryRate, DeliveryZone, SiteSettings


def resolve_delivery_charge(*, district_name="", district=None, upazila=None, locality=None):
    """Return (charge: Decimal, snapshot_label: str, estimated_days: str, zone_or_None)."""
    base = DeliveryRate.objects.filter(is_active=True)
    if locality is not None:
        rate = base.filter(scope=DeliveryRate.Scope.LOCALITY, locality=locality).first()
        if rate:
            return rate.charge, f"locality:{locality.name}", rate.estimated_days, None
    if upazila is not None:
        rate = base.filter(scope=DeliveryRate.Scope.UPAZILA, upazila=upazila).first()
        if rate:
            return rate.charge, f"upazila:{upazila.name}", rate.estimated_days, None
    if district is not None:
        rate = base.filter(scope=DeliveryRate.Scope.DISTRICT, district=district).first()
        if rate:
            return rate.charge, f"district:{district.name}", rate.estimated_days, None
    is_dhaka = (district_name or "").strip().lower() == "dhaka" or (district is not None and district.name.strip().lower() == "dhaka")
    scope = DeliveryRate.Scope.INSIDE_DHAKA if is_dhaka else DeliveryRate.Scope.OUTSIDE_DHAKA
    rate = base.filter(scope=scope).first()
    if rate:
        return rate.charge, f"default:{'inside_dhaka' if is_dhaka else 'outside_dhaka'}", rate.estimated_days, None
    site = SiteSettings.load()
    site_charge = site.inside_dhaka_charge if is_dhaka else site.outside_dhaka_charge
    if site_charge is not None:
        return site_charge, f"site_default:{'inside_dhaka' if is_dhaka else 'outside_dhaka'}", "", None
    zone = DeliveryZone.charge_for(district_name or (district.name if district else ""))
    if zone:
        return zone.charge, f"legacy_zone:{zone.name}", zone.estimated_days, zone
    return Decimal("0"), "fallback:0 (no rule configured)", "", None

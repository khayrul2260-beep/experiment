import json

from django.http import HttpResponseNotAllowed, JsonResponse
from django.views.decorators.http import require_GET

from .models import DhakaLocality, District, Upazila


@require_GET
def districts_for_division(request):
    division_id = request.GET.get("division", "")
    if not division_id.isdigit():
        return JsonResponse({"districts": []})
    rows = District.objects.filter(division_id=int(division_id), is_active=True).order_by("name")
    return JsonResponse({"districts": [{"id": d.pk, "name": d.name} for d in rows]})


@require_GET
def upazilas_for_district(request):
    district_id = request.GET.get("district", "")
    if not district_id.isdigit():
        # Accept a district name (checkout district select values are names).
        name = request.GET.get("district_name", "").strip()
        if not name:
            return JsonResponse({"upazilas": []})
        norm = name.replace(" ", "").lower()
        match = None
        for cand in District.objects.all():
            if cand.name.replace(" ", "").lower() == norm:
                match = cand
                break
        if match is None:
            return JsonResponse({"upazilas": []})
        district_id = match.pk
    rows = Upazila.objects.filter(district_id=int(district_id), is_active=True).order_by("name").select_related("district")
    return JsonResponse({"upazilas": [{"id": u.pk, "name": u.name} for u in rows]})


@require_GET
def localities(request):
    rows = DhakaLocality.objects.filter(is_active=True).order_by("area_group", "sort_order", "name")
    return JsonResponse({"localities": [{"id": x.pk, "name": x.name, "group": x.area_group} for x in rows]})


@require_GET
def areas_for_district(request):
    """Combined upazilas + delivery localities for a district, with explicit types.

    Each item: { id: "u:<pk>" | "l:<pk>", name, type: "upazila"|"locality", district_id }.
    The id prefix lets the checkout form submit stable, typed references.
    """
    district_id = request.GET.get("district", "")
    if not district_id.isdigit():
        return JsonResponse({"areas": []})
    district_id = int(district_id)
    upazilas = Upazila.objects.filter(district_id=district_id, is_active=True).order_by("name")
    localities_qs = DhakaLocality.objects.filter(district_id=district_id, is_active=True).order_by("area_group", "sort_order", "name")
    areas = []
    for u in upazilas:
        areas.append({"id": "u:%d" % u.pk, "name": u.name, "type": "upazila", "district_id": district_id})
    for l in localities_qs:
        areas.append({"id": "l:%d" % l.pk, "name": l.name, "type": "locality", "district_id": district_id})
    areas.sort(key=lambda a: (0 if a["type"] == "upazila" else 1, a["name"]))
    return JsonResponse({"areas": areas})

"""Seed Bangladesh divisions/districts/upazilas + Dhaka localities. Idempotent.

Dataset: store_settings/data/bangladesh_locations.json
Source: bdapis.com v1.2 division endpoints, fetched 2026-12-12
(8 divisions, 64 districts, 491 upazilas). Re-run `seed_locations` after
verifying against an authoritative source if corrections are needed; admin
edits afterwards are preserved (get_or_create by name).
"""
import json
from pathlib import Path

from django.core.management.base import BaseCommand

from store_settings.models import DhakaLocality, District, Division, Upazila

DATA_PATH = Path(__file__).resolve().parents[2] / "data" / "bangladesh_locations.json"

# Prompt-suggested Dhaka operational localities (NOT upazilas). Uttara
# sectors 1-18 are created individually as "Uttara Sector N".
DHAKA_LOCALITIES = {
    "Gulshan and nearby": ["Gulshan 1", "Gulshan 2", "Banani", "Baridhara", "Bashundhara Residential Area", "Niketan", "Mohakhali"],
    "Dhanmondi and nearby": ["Dhanmondi", "Kalabagan", "Jigatola", "Satmasjid Road", "Lalmatia", "Mohammadpur", "Adabor"],
    "Mirpur": ["Mirpur 1", "Mirpur 2", "Mirpur 6", "Mirpur 10", "Mirpur 11", "Mirpur 12", "Pallabi", "Kafrul", "Kazipara", "Shewrapara"],
    "Uttara and Airport": [f"Uttara Sector {n}" for n in range(1, 19)] + ["Airport Area", "Khilkhet", "Nikunja", "Dakshinkhan", "Uttarkhan"],
    "Badda and eastern Dhaka": ["Badda", "Merul Badda", "Middle Badda", "North Badda", "Rampura", "Banasree", "Aftabnagar", "Khilgaon", "Goran"],
    "Central Dhaka": ["Tejgaon", "Farmgate", "Kawran Bazar", "Panthapath", "Green Road", "Hatirpool", "Shahbagh", "Ramna", "New Market"],
    "Old Dhaka and southern areas": ["Motijheel", "Paltan", "Shantinagar", "Malibagh", "Moghbazar", "Wari", "Lalbagh", "Chawkbazar", "Bangshal", "Sutrapur", "Jatrabari", "Shonir Akhra", "Demra"],
}


class Command(BaseCommand):
    help = "Seed BD divisions/districts/upazilas + Dhaka delivery localities (idempotent)."

    def handle(self, *args, **opts):
        data = json.loads(DATA_PATH.read_text(encoding="utf-8"))
        created = {"divisions": 0, "districts": 0, "upazilas": 0, "localities": 0}
        dhaka_district = None
        for di, div_data in enumerate(data["divisions"]):
            division, was_new = Division.objects.get_or_create(
                name=div_data["name"], defaults={"sort_order": di})
            created["divisions"] += int(was_new)
            for dist_data in div_data["districts"]:
                district, was_new = District.objects.get_or_create(
                    division=division, name=dist_data["name"])
                created["districts"] += int(was_new)
                if district.name == "Dhaka":
                    dhaka_district = district
                for up_name in dist_data["upazilas"]:
                    _, was_new = Upazila.objects.get_or_create(district=district, name=up_name)
                    created["upazilas"] += int(was_new)
        for group, names in DHAKA_LOCALITIES.items():
            for i, name in enumerate(names):
                _, was_new = DhakaLocality.objects.get_or_create(
                    name=name, defaults={"area_group": group, "district": dhaka_district, "sort_order": i})
                created["localities"] += int(was_new)
        self.stdout.write(self.style.SUCCESS(
            f"Divisions: {Division.objects.count()} | Districts: {District.objects.count()} | "
            f"Upazilas: {Upazila.objects.count()} | Dhaka localities: {DhakaLocality.objects.count()} | "
            f"new: {created}"))

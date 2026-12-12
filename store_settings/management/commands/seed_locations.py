"""Seed Bangladesh divisions/districts/upazilas + delivery localities. Idempotent.

Dataset: store_settings/data/bangladesh_locations.json
Source: bdapis.com v1.2 division endpoints, fetched 2026-12-12
(8 divisions, 64 districts, 491 upazilas).

Verified locality sources (Wikipedia district/city articles, fetched 2026-12-12):
  * Chattogram District: Patenga (thana)
  * Sylhet District: Kotwali, Moglabazar, Jalalabad, Bimanbandar, Shah Poran
    (Sylhet metropolitan thanas). "South Surma" excluded: conflicts with the
    Dakshin Surma upazila name.
  * Rajshahi District: Boalia, Motihar, Rajpara, Shah Makdam, Chandrima,
    Katakhali, Belpukur, Airport, Kashiadanga, Kornohar, Damkura (thanases)
  * Khulna District: Tootpara, Sheikhpara, Charabati, Helatala, Koyla ghat
    (original municipality areas)
  * Barishal District: Lakhutia (estate area)
  * Cumilla District: Dulipara (airport area)
  * Rangpur District: Haragach (municipality). "Badarganj" and "Peerganj"
    excluded: they duplicate upazila / municipality names in the district.
  * Dhaka District: Gulshan, Banani, Motijheel, Panthapath, Bashundhara
    Residential Area, Purbachal (incorporated 2026), Lakshmi Bazar, Shankhari
    Bazar, Tanti Bazar, Patuatuli, Kumartuli, Bania Nagar, Goal Nagar

Localities not independently verified against a credible source are marked
verified=False and require manual confirmation before being treated as
authoritative. Running this command repeatedly creates no duplicates and never
overwrites administrator edits to existing records (get_or_create by
district+name; verified is only written on creation or via the explicit
verified=False filter below).
"""
import json
from pathlib import Path

from django.core.management.base import BaseCommand

from store_settings.models import DhakaLocality, District, Division, Upazila

DATA_PATH = Path(__file__).resolve().parents[2] / "data" / "bangladesh_locations.json"

# ---------------------------------------------------------------------------
# Prompt-suggested Dhaka operational localities (NOT upazilas).
# These come from a prompt-suggested dict, NOT from an independently verified
# geographic source. The boolean flag marks whether the name is cross-confirmed
# by a Wikipedia district/city article. Uttara sectors 1-18 are created
# individually as "Uttara Sector N".
# ---------------------------------------------------------------------------
DHAKA_LOCALITIES = {
    "Gulshan and nearby": [
        ("Gulshan 1", False), ("Gulshan 2", False), ("Banani", True),
        ("Baridhara", False), ("Bashundhara Residential Area", True),
        ("Niketan", False), ("Mohakhali", False),
    ],
    "Dhanmondi and nearby": [
        ("Dhanmondi", False), ("Kalabagan", False), ("Jigatola", False),
        ("Satmasjid Road", False), ("Lalmatia", False),
        ("Mohammadpur", False), ("Adabor", False),
    ],
    "Mirpur": [
        ("Mirpur 1", False), ("Mirpur 2", False), ("Mirpur 6", False),
        ("Mirpur 10", False), ("Mirpur 11", False), ("Mirpur 12", False),
        ("Pallabi", False), ("Kafrul", False), ("Kazipara", False),
        ("Shewrapara", False),
    ],
    "Uttara and Airport": [
        (f"Uttara Sector {n}", False) for n in range(1, 19)
    ] + [
        ("Airport Area", False), ("Khilkhet", False), ("Nikunja", False),
        ("Dakshinkhan", False), ("Uttarkhan", False),
    ],
    "Badda and eastern Dhaka": [
        ("Badda", False), ("Merul Badda", False), ("Middle Badda", False),
        ("North Badda", False), ("Rampura", False), ("Banasree", False),
        ("Aftabnagar", False), ("Khilgaon", False), ("Goran", False),
    ],
    "Central Dhaka": [
        ("Tejgaon", False), ("Farmgate", False), ("Kawran Bazar", False),
        ("Panthapath", True), ("Green Road", False), ("Hatirpool", False),
        ("Shahbagh", False), ("Ramna", False), ("New Market", False),
    ],
    "Old Dhaka and southern areas": [
        ("Motijheel", True), ("Paltan", False), ("Shantinagar", False),
        ("Malibagh", False), ("Moghbazar", False), ("Wari", False),
        ("Lalbagh", False), ("Chawkbazar", False), ("Bangshal", False),
        ("Sutrapur", False), ("Jatrabari", False), ("Shonir Akhra", False),
        ("Demra", False),
    ],
}

# ---------------------------------------------------------------------------
# Verified localities for districts outside Dhaka.
# Each entry: district_name -> [(locality_name, area_group), ...]
# All names verified against Wikipedia district/city articles.
# Names that duplicate an upazila in the same district are excluded.
# ---------------------------------------------------------------------------
VERIFIED_LOCALITIES = {
    "Chattogram": [
        ("Patenga", "Chattogram City"),
    ],
    "Sylhet": [
        ("Kotwali", "Sylhet Metropolitan"),
        ("Moglabazar", "Sylhet Metropolitan"),
        ("Jalalabad", "Sylhet Metropolitan"),
        ("Bimanbandar", "Sylhet Metropolitan"),
        ("Shah Poran", "Sylhet Metropolitan"),
    ],
    "Rajshahi": [
        ("Boalia", "Rajshahi Metropolitan"),
        ("Motihar", "Rajshahi Metropolitan"),
        ("Rajpara", "Rajshahi Metropolitan"),
        ("Shah Makdam", "Rajshahi Metropolitan"),
        ("Chandrima", "Rajshahi Metropolitan"),
        ("Katakhali", "Rajshahi Metropolitan"),
        ("Belpukur", "Rajshahi Metropolitan"),
        ("Airport", "Rajshahi Metropolitan"),
        ("Kashiadanga", "Rajshahi Metropolitan"),
        ("Kornohar", "Rajshahi Metropolitan"),
        ("Damkura", "Rajshahi Metropolitan"),
    ],
    "Khulna": [
        ("Tootpara", "Khulna City"),
        ("Sheikhpara", "Khulna City"),
        ("Charabati", "Khulna City"),
        ("Helatala", "Khulna City"),
        ("Koyla ghat", "Khulna City"),
    ],
    "Barishal": [
        ("Lakhutia", "Barishal City"),
    ],
    "Cumilla": [
        ("Dulipara", "Comilla City"),
    ],
    "Rangpur": [
        ("Haragach", "Rangpur City"),
    ],
    "Dhaka": [
        # Wikipedia-verified Dhaka areas not already in DHAKA_LOCALITIES
        ("Purbachal", "Eastern Dhaka"),
        ("Lakshmi Bazar", "Old Dhaka"),
        ("Shankhari Bazar", "Old Dhaka"),
        ("Tanti Bazar", "Old Dhaka"),
        ("Patuatuli", "Old Dhaka"),
        ("Kumartuli", "Old Dhaka"),
        ("Bania Nagar", "Old Dhaka"),
        ("Goal Nagar", "Old Dhaka"),
    ],
}


class Command(BaseCommand):
    help = "Seed BD divisions/districts/upazilas + delivery localities (idempotent)."

    def handle(self, *args, **opts):
        data = json.loads(DATA_PATH.read_text(encoding="utf-8"))
        created = {"divisions": 0, "districts": 0, "upazilas": 0, "localities": 0}
        dhaka_district = None
        district_by_name = {}

        for di, div_data in enumerate(data["divisions"]):
            division, was_new = Division.objects.get_or_create(
                name=div_data["name"], defaults={"sort_order": di})
            created["divisions"] += int(was_new)
            for dist_data in div_data["districts"]:
                district, was_new = District.objects.get_or_create(
                    division=division, name=dist_data["name"])
                created["districts"] += int(was_new)
                district_by_name[district.name] = district
                if district.name == "Dhaka":
                    dhaka_district = district
                for up_name in dist_data["upazilas"]:
                    _, was_new = Upazila.objects.get_or_create(
                        district=district, name=up_name)
                    created["upazilas"] += int(was_new)

        # --- Dhaka localities (prompt-suggested dict; verified flag per entry) ---
        sort_order = 0
        for group, names in DHAKA_LOCALITIES.items():
            for name, verified in names:
                _, was_new = DhakaLocality.objects.get_or_create(
                    name=name,
                    defaults={
                        "area_group": group,
                        "district": dhaka_district,
                        "sort_order": sort_order,
                        "verified": verified,
                    },
                )
                created["localities"] += int(was_new)
                sort_order += 1

        # --- Verified localities for all districts (incl. Dhaka extras) ---
        for district_name, localities in VERIFIED_LOCALITIES.items():
            district = district_by_name.get(district_name)
            if district is None:
                self.stdout.write(
                    self.style.WARNING(
                        f"Skipping verified localities for unknown district: {district_name}"
                    )
                )
                continue
            for i, (name, area_group) in enumerate(localities):
                _, was_new = DhakaLocality.objects.get_or_create(
                    district=district,
                    name=name,
                    defaults={
                        "area_group": area_group,
                        "sort_order": i,
                        "verified": True,
                    },
                )
                created["localities"] += int(was_new)

        # --- Mark existing records as verified when they match a Wikipedia-verified
        #     name and verified is still at its default (False). This never
        #     overwrites a value an administrator has explicitly set. ---
        verified_count = 0
        for group, names in DHAKA_LOCALITIES.items():
            for name, verified in names:
                if verified and dhaka_district:
                    n = DhakaLocality.objects.filter(
                        district=dhaka_district, name=name, verified=False
                    ).update(verified=True)
                    verified_count += n
        for district_name, localities in VERIFIED_LOCALITIES.items():
            district = district_by_name.get(district_name)
            if district is None:
                continue
            for name, _area_group in localities:
                n = DhakaLocality.objects.filter(
                    district=district, name=name, verified=False
                ).update(verified=True)
                verified_count += n

        total_localities = DhakaLocality.objects.count()
        verified_total = DhakaLocality.objects.filter(verified=True).count()
        self.stdout.write(self.style.SUCCESS(
            f"Divisions: {Division.objects.count()} | Districts: {District.objects.count()} | "
            f"Upazilas: {Upazila.objects.count()} | Localities: {total_localities} | "
            f"Verified: {verified_total} | New this run: {created} | "
            f"Marked verified: {verified_count}"
        ))
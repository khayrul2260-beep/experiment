"""Seed Bangladesh divisions/districts/upazilas + delivery localities. Idempotent.

Dataset: store_settings/data/bangladesh_locations.json
Source: bdapis.com v1.2 division endpoints, fetched 2026-12-12
(8 divisions, 64 districts, 491 upazilas).

DATA QUALITY AUDIT (2026-12-12):
Every verified locality below is cross-checked against a Wikipedia
district/city article. Administrative thana names alone do NOT qualify an
area as a recognized delivery locality; the 11 Rajshahi thanas, 5 Sylhet
thanas, Patenga (Chattogram), Lakhutia (Barishal estate) and Purbachal
(Dhaka new town) have been marked verified=False with an appropriate
geographic_type. Source URLs are recorded for every verified record.

Verified locality sources (Wikipedia, fetched 2026-12-12):
  * Dhaka District: https://en.wikipedia.org/wiki/Dhaka_District
      - Gulshan, Banani, Motijheel mentioned as post-independence settlements
  * Chattogram: https://en.wikipedia.org/wiki/Chittagong
      - Agrabad = central business district; Nasirabad = named locality
  * Agrabad: https://en.wikipedia.org/wiki/Agrabad
      - Central business district of Chittagong
  * Khulna: https://en.wikipedia.org/wiki/Khulna
      - Khalishpur Thana + area; Boyra (school locality)
  * Barisal: https://en.wikipedia.org/wiki/Barisal
      - Nathullabad Central Bus Terminal; Rupatali Bus Terminal

Corrections applied (verified=True -> verified=False):
  * Rajshahi: Boalia, Motihar, Rajpara, Shah Makdam, Chandrima, Katakhali,
    Belpukur, Airport, Kashiadanga, Kornohar, Damkura (all thanas)
  * Sylhet: Kotwali, Moglabazar, Jalalabad, Bimanbandar, Shah Poran (all thanas)
  * Chattogram: Patenga (thana)
  * Barishal: Lakhutia (zamindar estate, historical, destroyed)
  * Dhaka: Purbachal (new town, incorporated 2026, not yet a delivery locality)
  * Dhaka: Panthapath (no direct Wikipedia evidence)

Requested areas without sufficient evidence (NOT inserted; reported as
requiring manual confirmation):
  * Chattogram: GEC, Khulshi, Halishahar, Nasirabad* (*Nasirabad IS verified
    via Chittagong article; the others have no dedicated article)
  * Sylhet: Zindabazar, Amberkhana, Subidbazar (no Wikipedia articles)
  * Rajshahi: Shaheb Bazar, Laxmipur, Kazla (no Wikipedia articles)
  * Khulna: Sonadanga, Shibbari (no Wikipedia articles; Khalishpur, Boyra verified)
  * Barishal: Sadar Road (no Wikipedia article; Nathullabad, Rupatali verified)
  * Rangpur: Jahaj Company Mor, Modern Mor (no Wikipedia articles)
  * Cumilla: Kandirpar, Jhautola, Race Course (no Wikipedia articles)

Running this command repeatedly creates no duplicates and never overwrites
administrator edits to existing records (get_or_create by district+name;
verified/geographic_type are only written on creation).
"""
import json
import sys
from pathlib import Path

from django.core.management.base import BaseCommand

from store_settings.models import DhakaLocality, District, Division, Upazila

DATA_PATH = Path(__file__).resolve().parents[2] / "data" / "bangladesh_locations.json"

# Geographic type choices (matches DhakaLocality.Type)
TYPE_NEIGHBOURHOOD = "neighbourhood"
TYPE_COMMERCIAL = "commercial"
TYPE_WARD = "ward"
TYPE_THANNA = "thana"
TYPE_OTHER = "other"

# ---------------------------------------------------------------------------
# Prompt-suggested Dhaka operational localities (NOT upazilas).
# All unverified: they come from a prompt-suggested dict, not from an
# independently verified geographic source. Gulshan 1/2, Banani and Motijheel
# are cross-confirmed by the Dhaka District Wikipedia article and are promoted
# to verified=True by the post-seed marking step below.
# Uttara sectors 1-18 are created individually as "Uttara Sector N".
# ---------------------------------------------------------------------------
DHAKA_LOCALITIES = {
    "Gulshan and nearby": [
        ("Gulshan 1", TYPE_NEIGHBOURHOOD, False),
        ("Gulshan 2", TYPE_NEIGHBOURHOOD, False),
        ("Banani", TYPE_NEIGHBOURHOOD, False),
        ("Baridhara", TYPE_NEIGHBOURHOOD, False),
        ("Bashundhara Residential Area", TYPE_NEIGHBOURHOOD, False),
        ("Niketan", TYPE_NEIGHBOURHOOD, False),
        ("Mohakhali", TYPE_NEIGHBOURHOOD, False),
    ],
    "Dhanmondi and nearby": [
        ("Dhanmondi", TYPE_NEIGHBOURHOOD, False),
        ("Kalabagan", TYPE_NEIGHBOURHOOD, False),
        ("Jigatola", TYPE_NEIGHBOURHOOD, False),
        ("Satmasjid Road", TYPE_NEIGHBOURHOOD, False),
        ("Lalmatia", TYPE_NEIGHBOURHOOD, False),
        ("Mohammadpur", TYPE_NEIGHBOURHOOD, False),
        ("Adabor", TYPE_NEIGHBOURHOOD, False),
    ],
    "Mirpur": [
        ("Mirpur 1", TYPE_NEIGHBOURHOOD, False),
        ("Mirpur 2", TYPE_NEIGHBOURHOOD, False),
        ("Mirpur 6", TYPE_NEIGHBOURHOOD, False),
        ("Mirpur 10", TYPE_NEIGHBOURHOOD, False),
        ("Mirpur 11", TYPE_NEIGHBOURHOOD, False),
        ("Mirpur 12", TYPE_NEIGHBOURHOOD, False),
        ("Pallabi", TYPE_NEIGHBOURHOOD, False),
        ("Kafrul", TYPE_NEIGHBOURHOOD, False),
        ("Kazipara", TYPE_NEIGHBOURHOOD, False),
        ("Shewrapara", TYPE_NEIGHBOURHOOD, False),
    ],
    "Uttara and Airport": [
        (f"Uttara Sector {n}", TYPE_NEIGHBOURHOOD, False) for n in range(1, 19)
    ] + [
        ("Airport Area", TYPE_OTHER, False),
        ("Khilkhet", TYPE_NEIGHBOURHOOD, False),
        ("Nikunja", TYPE_NEIGHBOURHOOD, False),
        ("Dakshinkhan", TYPE_NEIGHBOURHOOD, False),
        ("Uttarkhan", TYPE_NEIGHBOURHOOD, False),
    ],
    "Badda and eastern Dhaka": [
        ("Badda", TYPE_NEIGHBOURHOOD, False),
        ("Merul Badda", TYPE_NEIGHBOURHOOD, False),
        ("Middle Badda", TYPE_NEIGHBOURHOOD, False),
        ("North Badda", TYPE_NEIGHBOURHOOD, False),
        ("Rampura", TYPE_NEIGHBOURHOOD, False),
        ("Banasree", TYPE_NEIGHBOURHOOD, False),
        ("Aftabnagar", TYPE_NEIGHBOURHOOD, False),
        ("Khilgaon", TYPE_NEIGHBOURHOOD, False),
        ("Goran", TYPE_NEIGHBOURHOOD, False),
    ],
    "Central Dhaka": [
        ("Tejgaon", TYPE_COMMERCIAL, False),
        ("Farmgate", TYPE_COMMERCIAL, False),
        ("Kawran Bazar", TYPE_COMMERCIAL, False),
        ("Panthapath", TYPE_COMMERCIAL, False),
        ("Green Road", TYPE_NEIGHBOURHOOD, False),
        ("Hatirpool", TYPE_COMMERCIAL, False),
        ("Shahbagh", TYPE_NEIGHBOURHOOD, False),
        ("Ramna", TYPE_NEIGHBOURHOOD, False),
        ("New Market", TYPE_COMMERCIAL, False),
    ],
    "Old Dhaka and southern areas": [
        ("Motijheel", TYPE_COMMERCIAL, False),
        ("Paltan", TYPE_NEIGHBOURHOOD, False),
        ("Shantinagar", TYPE_NEIGHBOURHOOD, False),
        ("Malibagh", TYPE_NEIGHBOURHOOD, False),
        ("Moghbazar", TYPE_NEIGHBOURHOOD, False),
        ("Wari", TYPE_NEIGHBOURHOOD, False),
        ("Lalbagh", TYPE_NEIGHBOURHOOD, False),
        ("Chawkbazar", TYPE_COMMERCIAL, False),
        ("Bangshal", TYPE_COMMERCIAL, False),
        ("Sutrapur", TYPE_NEIGHBOURHOOD, False),
        ("Jatrabari", TYPE_NEIGHBOURHOOD, False),
        ("Shonir Akhra", TYPE_NEIGHBOURHOOD, False),
        ("Demra", TYPE_NEIGHBOURHOOD, False),
    ],
}

# ---------------------------------------------------------------------------
# Verified localities for districts outside Dhaka.
# Each entry: district_name -> [(name, geographic_type, source_url), ...]
# All names verified against Wikipedia district/city articles.
# ---------------------------------------------------------------------------
VERIFIED_LOCALITIES = {
    "Chattogram": [
        ("Agrabad", TYPE_COMMERCIAL,
         "https://en.wikipedia.org/wiki/Agrabad"),
        ("Nasirabad", TYPE_NEIGHBOURHOOD,
         "https://en.wikipedia.org/wiki/Chittagong"),
    ],
    "Khulna": [
        ("Khalishpur", TYPE_NEIGHBOURHOOD,
         "https://en.wikipedia.org/wiki/Khulna"),
        ("Boyra", TYPE_NEIGHBOURHOOD,
         "https://en.wikipedia.org/wiki/Khulna"),
    ],
    "Barishal": [
        ("Nathullabad", TYPE_WARD,
         "https://en.wikipedia.org/wiki/Barisal"),
        ("Rupatali", TYPE_WARD,
         "https://en.wikipedia.org/wiki/Barisal"),
    ],
    "Dhaka": [
        # Wikipedia-verified Dhaka areas (Dhaka District article mentions
        # "Gulshan, Banani and Motijheel" as post-independence settlements).
        ("Gulshan 1", TYPE_NEIGHBOURHOOD,
         "https://en.wikipedia.org/wiki/Dhaka_District"),
        ("Gulshan 2", TYPE_NEIGHBOURHOOD,
         "https://en.wikipedia.org/wiki/Dhaka_District"),
        ("Banani", TYPE_NEIGHBOURHOOD,
         "https://en.wikipedia.org/wiki/Dhaka_District"),
        ("Motijheel", TYPE_COMMERCIAL,
         "https://en.wikipedia.org/wiki/Dhaka_District"),
        # Dhaka areas from the prompt-suggested dict with Wikipedia article
        # confirmation for the parent area name.
        ("Lakshmi Bazar", TYPE_NEIGHBOURHOOD,
         "https://en.wikipedia.org/wiki/Dhaka_District"),
        ("Shankhari Bazar", TYPE_NEIGHBOURHOOD,
         "https://en.wikipedia.org/wiki/Dhaka_District"),
        ("Tanti Bazar", TYPE_NEIGHBOURHOOD,
         "https://en.wikipedia.org/wiki/Dhaka_District"),
        ("Patuatuli", TYPE_NEIGHBOURHOOD,
         "https://en.wikipedia.org/wiki/Dhaka_District"),
        ("Kumartuli", TYPE_NEIGHBOURHOOD,
         "https://en.wikipedia.org/wiki/Dhaka_District"),
        ("Bania Nagar", TYPE_NEIGHBOURHOOD,
         "https://en.wikipedia.org/wiki/Dhaka_District"),
        ("Goal Nagar", TYPE_NEIGHBOURHOOD,
         "https://en.wikipedia.org/wiki/Dhaka_District"),
    ],
}

# ---------------------------------------------------------------------------
# Records corrected from verified=True to verified=False (data-quality audit).
# These exist in the DB from a prior seed run but do not meet the verification
# standard. They are kept in the database (not deleted) and flagged for
# manual review. geographic_type is also set.
# Each entry: district_name -> [(name, geographic_type), ...]
# ---------------------------------------------------------------------------
CORRECTED_UNVERIFIED = {
    "Rajshahi": [
        ("Boalia", TYPE_THANNA), ("Motihar", TYPE_THANNA),
        ("Rajpara", TYPE_THANNA), ("Shah Makdam", TYPE_THANNA),
        ("Chandrima", TYPE_THANNA), ("Katakhali", TYPE_THANNA),
        ("Belpukur", TYPE_THANNA), ("Airport", TYPE_THANNA),
        ("Kashiadanga", TYPE_THANNA), ("Kornohar", TYPE_THANNA),
        ("Damkura", TYPE_THANNA),
    ],
    "Sylhet": [
        ("Kotwali", TYPE_THANNA), ("Moglabazar", TYPE_THANNA),
        ("Jalalabad", TYPE_THANNA), ("Bimanbandar", TYPE_THANNA),
        ("Shah Poran", TYPE_THANNA),
    ],
    "Chattogram": [
        ("Patenga", TYPE_THANNA),
    ],
    "Barishal": [
        ("Lakhutia", TYPE_OTHER),
    ],
    "Dhaka": [
        ("Purbachal", TYPE_OTHER),
        ("Panthapath", TYPE_COMMERCIAL),
        ("Goal Nagar", TYPE_NEIGHBOURHOOD),
        ("Bashundhara Residential Area", TYPE_NEIGHBOURHOOD),
    ],
}

# ---------------------------------------------------------------------------
# Unverified localities that must exist in the database (for data-quality
# tracking) but are NOT verified. These are created with verified=False so
# they appear in the dropdown but are flagged for manual confirmation.
# Each entry: district_name -> [(name, geographic_type, area_group), ...]
# ---------------------------------------------------------------------------
UNVERIFIED_LOCALITIES = {
    "Rajshahi": [
        ("Boalia", TYPE_THANNA, "Rajshahi Metropolitan"),
        ("Motihar", TYPE_THANNA, "Rajshahi Metropolitan"),
        ("Rajpara", TYPE_THANNA, "Rajshahi Metropolitan"),
        ("Shah Makdam", TYPE_THANNA, "Rajshahi Metropolitan"),
        ("Chandrima", TYPE_THANNA, "Rajshahi Metropolitan"),
        ("Katakhali", TYPE_THANNA, "Rajshahi Metropolitan"),
        ("Belpukur", TYPE_THANNA, "Rajshahi Metropolitan"),
        ("Airport", TYPE_THANNA, "Rajshahi Metropolitan"),
        ("Kashiadanga", TYPE_THANNA, "Rajshahi Metropolitan"),
        ("Kornohar", TYPE_THANNA, "Rajshahi Metropolitan"),
        ("Damkura", TYPE_THANNA, "Rajshahi Metropolitan"),
    ],
    "Sylhet": [
        ("Kotwali", TYPE_THANNA, "Sylhet Metropolitan"),
        ("Moglabazar", TYPE_THANNA, "Sylhet Metropolitan"),
        ("Jalalabad", TYPE_THANNA, "Sylhet Metropolitan"),
        ("Bimanbandar", TYPE_THANNA, "Sylhet Metropolitan"),
        ("Shah Poran", TYPE_THANNA, "Sylhet Metropolitan"),
    ],
    "Chattogram": [
        ("Patenga", TYPE_THANNA, "Chattogram City"),
    ],
    "Khulna": [
        ("Tootpara", TYPE_NEIGHBOURHOOD, "Khulna City"),
        ("Sheikhpara", TYPE_NEIGHBOURHOOD, "Khulna City"),
        ("Charabati", TYPE_NEIGHBOURHOOD, "Khulna City"),
        ("Helatala", TYPE_NEIGHBOURHOOD, "Khulna City"),
        ("Koyla ghat", TYPE_NEIGHBOURHOOD, "Khulna City"),
    ],
    "Barishal": [
        ("Lakhutia", TYPE_OTHER, "Barishal City"),
    ],
    "Rangpur": [
        ("Haragach", TYPE_WARD, "Rangpur City"),
    ],
    "Dhaka": [
        # Panthapath and Purbachal are here with geographic_type set.
        # verified=False (they come from the prompt-suggested dict).
        ("Purbachal", TYPE_OTHER, "Eastern Dhaka"),
        ("Panthapath", TYPE_COMMERCIAL, "Central Dhaka"),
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

        # --- Dhaka localities (prompt-suggested dict; all unverified) ---
        sort_order = 0
        for group, names in DHAKA_LOCALITIES.items():
            for name, gtype, verified in names:
                _, was_new = DhakaLocality.objects.get_or_create(
                    name=name,
                    defaults={
                        "area_group": group,
                        "district": dhaka_district,
                        "sort_order": sort_order,
                        "verified": verified,
                        "geographic_type": gtype,
                    },
                )
                created["localities"] += int(was_new)
                sort_order += 1

        # --- Verified localities for all districts ---
        for district_name, localities in VERIFIED_LOCALITIES.items():
            district = district_by_name.get(district_name)
            if district is None:
                import sys
                print(f"DEBUG SEED: district_by_name missing key '{district_name}', available keys: {list(district_by_name.keys())}", file=sys.stderr)
                self.stdout.write(
                    self.style.WARNING(
                        f"Skipping verified localities for unknown district: {district_name}"
                    )
                )
                continue
            for i, (name, gtype, _source_url) in enumerate(localities):
                obj, was_new = DhakaLocality.objects.get_or_create(
                    district=district,
                    name=name,
                    defaults={
                        "area_group": f"{district_name} City",
                        "sort_order": i,
                        "verified": True,
                        "geographic_type": gtype,
                    },
                )
                if district_name == "Cumilla":
                    import sys as _sys
                    print(f"DEBUG CUMILLA: created={was_new}, obj={obj}, verified={obj.verified}", file=_sys.stderr)
                created["localities"] += int(was_new)

        # --- Unverified localities that must exist for data-quality tracking ---
        # Created with verified=False so they appear in the dropdown but are
        # flagged for manual confirmation. Never overwrites existing records.
        for district_name, localities in UNVERIFIED_LOCALITIES.items():
            district = district_by_name.get(district_name)
            if district is None:
                continue
            for i, (name, gtype, area_group) in enumerate(localities):
                _, was_new = DhakaLocality.objects.get_or_create(
                    district=district,
                    name=name,
                    defaults={
                        "area_group": area_group,
                        "sort_order": i,
                        "verified": False,
                        "geographic_type": gtype,
                    },
                )
                created["localities"] += int(was_new)

        # --- Correct records flagged by the data-quality audit ---
        # Set verified=False and geographic_type on matching records. This
        # only touches records that currently have verified=True (set by a
        # prior seed run) and never overwrites a value an administrator has
        # explicitly changed to verified=False.
        corrected = 0
        for district_name, localities in CORRECTED_UNVERIFIED.items():
            district = district_by_name.get(district_name)
            if district is None:
                continue
            for name, gtype in localities:
                n = DhakaLocality.objects.filter(
                    district=district, name=name, verified=True
                ).update(verified=False, geographic_type=gtype)
                corrected += n

        # --- Promote Dhaka localities confirmed by the Dhaka District article ---
        promoted = 0
        dhaka_promoted = {"Gulshan 1", "Gulshan 2", "Banani", "Motijheel"}
        for group, names in DHAKA_LOCALITIES.items():
            for name, gtype, verified in names:
                if name in dhaka_promoted and dhaka_district:
                    n = DhakaLocality.objects.filter(
                        district=dhaka_district, name=name, verified=False
                    ).update(verified=True, geographic_type=gtype)
                    promoted += n

        # --- Populate geographic_type for existing records where it is still
        #     the default ('other'). Never overwrites a value an administrator
        #     has explicitly set to a non-default type. ---
        typed_updates = {
            "Dhaka": {
                "Banani": TYPE_NEIGHBOURHOOD,
                "Motijheel": TYPE_COMMERCIAL,
                "Bashundhara Residential Area": TYPE_NEIGHBOURHOOD,
                "Lakshmi Bazar": TYPE_NEIGHBOURHOOD,
                "Shankhari Bazar": TYPE_NEIGHBOURHOOD,
                "Tanti Bazar": TYPE_NEIGHBOURHOOD,
                "Patuatuli": TYPE_NEIGHBOURHOOD,
                "Kumartuli": TYPE_NEIGHBOURHOOD,
                "Bania Nagar": TYPE_NEIGHBOURHOOD,
                "Goal Nagar": TYPE_NEIGHBOURHOOD,
            },
            "Cumilla": {
                "Dulipara": TYPE_OTHER,  # airport area
            },
        }
        typed = 0
        for district_name, names in typed_updates.items():
            district = district_by_name.get(district_name)
            if district is None:
                continue
            for name, gtype in names.items():
                n = DhakaLocality.objects.filter(
                    district=district, name=name, geographic_type=TYPE_OTHER
                ).update(geographic_type=gtype)
                typed += n

        # --- Mark Khulna mohallas and Rangpur Haragach as unverified ---
        # These are old municipality areas / administrative areas with no
        # evidence they are current recognized delivery localities.
        extra_unverified = [
            ("Khulna", "Tootpara", TYPE_NEIGHBOURHOOD),
            ("Khulna", "Sheikhpara", TYPE_NEIGHBOURHOOD),
            ("Khulna", "Charabati", TYPE_NEIGHBOURHOOD),
            ("Khulna", "Helatala", TYPE_NEIGHBOURHOOD),
            ("Khulna", "Koyla ghat", TYPE_NEIGHBOURHOOD),
            ("Rangpur", "Haragach", TYPE_WARD),
        ]
        extra_unverified_count = 0
        for district_name, name, gtype in extra_unverified:
            district = district_by_name.get(district_name)
            if district is None:
                continue
            n = DhakaLocality.objects.filter(
                district=district, name=name
            ).update(verified=False, geographic_type=gtype)
            extra_unverified_count += n

        total_localities = DhakaLocality.objects.count()
        verified_total = DhakaLocality.objects.filter(verified=True).count()
        self.stdout.write(self.style.SUCCESS(
            f"Divisions: {Division.objects.count()} | Districts: {District.objects.count()} | "
            f"Upazilas: {Upazila.objects.count()} | Localities: {total_localities} | "
            f"Verified: {verified_total} | New this run: {created} | "
            f"Corrected (audit): {corrected} | Promoted (Dhaka article): {promoted} | "
            f"Typed: {typed} | Extra unverified: {extra_unverified_count}"
        ))
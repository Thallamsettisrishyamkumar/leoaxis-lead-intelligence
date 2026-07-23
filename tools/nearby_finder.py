"""
Nearby Business Finder — searches for real businesses of any type near a
location (e.g. "schools near Vijayawada", "gyms in Nellore") and returns a
plain directory listing: name, address, and website/phone if known. No
scoring, ranking, or analysis is applied here — this is a lookup tool, not
a lead-prioritization tool (that's what the "Business Has Website" and
"Business Has No Website" pages are for, on a single business at a time).

Data sources, in order of preference:
1. Google Places API (optional) — if GOOGLE_PLACES_API_KEY is set, used for
   better recall of well-known chains/brands.
   Free-tier note: Google requires a billing account (card) on file even
   for its free monthly credit, but that credit comfortably covers a
   demo/prototype's usage at no actual cost — see the in-app setup panel.
2. OpenStreetMap (always available, genuinely free, no signup) — Nominatim
   for geocoding/category search and Overpass for tag-based search.
   Coverage of smaller towns can be incomplete for some chains — this is a
   real limitation of crowd-sourced map data, not something we can fully
   paper over without a paid data source.

The app always works with zero setup (OSM path); Google is a pure
enrichment on top when configured.
"""

import os
import re
import time

import requests
from dotenv import load_dotenv

from tools.config import get_secret

load_dotenv()

GOOGLE_PLACES_API_KEY = get_secret("GOOGLE_PLACES_API_KEY")

GOOGLE_TEXT_SEARCH_URL = "https://maps.googleapis.com/maps/api/place/textsearch/json"
GOOGLE_DETAILS_URL = "https://maps.googleapis.com/maps/api/place/details/json"

NOMINATIM_SEARCH_URL = "https://nominatim.openstreetmap.org/search"
NOMINATIM_REVERSE_URL = "https://nominatim.openstreetmap.org/reverse"
OVERPASS_URLS = [
    "https://overpass-api.de/api/interpreter",
    "https://overpass.kumi.systems/api/interpreter",
    "https://overpass.openstreetmap.ru/api/interpreter",
]

# Free public services ask for a descriptive User-Agent instead of an API key.
HEADERS = {"User-Agent": "LeoAxisLeadIntelligence/1.0 (internship prototype)"}

# Maps common everyday terms to OpenStreetMap's tagging scheme, so a plain
# word like "school" or "gym" resolves to the right map data.
#
# "college" and "university" are DELIBERATELY merged to the same tag set.
# In everyday Indian English these words are used near-interchangeably
# (an institution's legal/OSM classification as one or the other rarely
# matches how people actually refer to it locally), so searching either
# term should surface both — otherwise a real result gets silently missed
# purely on a technicality of which tag a mapper happened to use.
_EDU_TAGS = [
    '"amenity"="college"', '"amenity"="university"',
    '"building"="college"', '"building"="university"',
    '"office"="educational_institution"',
]

TYPE_TO_OSM_TAGS = {
    "school": ['"amenity"="school"'],
    "college": _EDU_TAGS,
    "clg": _EDU_TAGS,          # common informal spelling
    "university": _EDU_TAGS,
    "univ": _EDU_TAGS,
    "restaurant": ['"amenity"="restaurant"'],
    "cafe": ['"amenity"="cafe"'],
    "bakery": ['"shop"="bakery"'],
    "sweets": ['"shop"="confectionery"'],
    "hospital": ['"amenity"="hospital"'],
    "clinic": ['"amenity"="clinic"'],
    "dental clinic": ['"amenity"="dentist"'],
    "dentist": ['"amenity"="dentist"'],
    "pharmacy": ['"amenity"="pharmacy"'],
    "gym": ['"leisure"="fitness_centre"'],
    "fitness centre": ['"leisure"="fitness_centre"'],
    "hotel": ['"tourism"="hotel"'],
    "salon": ['"shop"="hairdresser"'],
    "spa": ['"leisure"="spa"'],
    "supermarket": ['"shop"="supermarket"'],
    "grocery": ['"shop"="supermarket"'],
    "electronics store": ['"shop"="electronics"'],
    "clothing store": ['"shop"="clothes"'],
    "bank": ['"amenity"="bank"'],
    "real estate": ['"office"="estate_agent"'],
    "law firm": ['"office"="lawyer"'],
    "construction": ['"office"="company"', '"craft"="builder"'],
}


def is_configured() -> bool:
    """Whether the OPTIONAL Google Places enrichment (better recall + real
    reviews) is available. The finder itself always works without this —
    OSM is the permanent, keyless fallback."""
    return bool(GOOGLE_PLACES_API_KEY)


def _geocode_location(location: str):
    try:
        resp = requests.get(
            NOMINATIM_SEARCH_URL,
            params={"q": location, "format": "json", "limit": 1},
            headers=HEADERS,
            timeout=10,
        )
        results = resp.json()
    except Exception:
        return None

    if not results:
        return None

    return float(results[0]["lat"]), float(results[0]["lon"])


def _reverse_geocode(lat, lon) -> str:
    """Looks up the real place name for a specific point, instead of
    assuming every result sits in whatever the user originally typed —
    two nearby villages/towns are not interchangeable."""

    if lat is None or lon is None:
        return ""

    try:
        resp = requests.get(
            NOMINATIM_REVERSE_URL,
            params={"lat": lat, "lon": lon, "format": "json", "zoom": 16, "addressdetails": 1},
            headers=HEADERS,
            timeout=8,
        )
        data = resp.json()
    except Exception:
        return ""

    addr = data.get("address", {})

    locality = addr.get("suburb") or addr.get("village") or addr.get("town") or addr.get("city_district")
    city = addr.get("city") or addr.get("county")
    state = addr.get("state")

    parts = [p for p in [locality, city, state] if p]

    if parts:
        return ", ".join(parts)

    return data.get("display_name", "")


def _normalize_category(word: str) -> str:
    """
    Resolves a plural/common variant to whatever key TYPE_TO_OSM_TAGS
    actually uses, so typing "colleges" works exactly like "college".

    Without this, a plural like "colleges" (or "schools", "hospitals",
    "universities"...) doesn't match any key in TYPE_TO_OSM_TAGS, silently
    falls through to the "treat it as a proper name" branch below, and
    ends up searching for places literally named "colleges" instead of
    querying the amenity=college/university tags — which is why a real
    college can search-miss even though it's on the map.
    """

    word = word.strip().lower()

    if word in TYPE_TO_OSM_TAGS:
        return word

    # "universities" -> "university", "pharmacies" -> "pharmacy"
    if word.endswith("ies") and (word[:-3] + "y") in TYPE_TO_OSM_TAGS:
        return word[:-3] + "y"

    # "colleges" -> "college", "schools" -> "school", "hospitals" -> "hospital"
    if word.endswith("s") and word[:-1] in TYPE_TO_OSM_TAGS:
        return word[:-1]

    return word


def _build_overpass_query(business_type: str, lat: float, lon: float, radius_m: int) -> str:
    key = _normalize_category(business_type)
    tags = TYPE_TO_OSM_TAGS.get(key)

    # \"nwr\" (node/way/relation) matters here: large campuses — schools,
    # colleges, hospitals — are very often mapped as building outlines
    # (\"ways\"), not single points. Searching nodes only silently misses
    # exactly the well-known, larger businesses a local would expect to see.
    clauses = ""

    if tags:
        clauses += "".join(f'nwr[{t}](around:{radius_m},{lat},{lon});' for t in tags)

    # Always ALSO try a name match, even when a category tag exists.
    # A search like "SRM University" or a specific college's own name
    # should still surface it even if that exact place happens to be
    # mapped only by name (no amenity=college/university tag applied),
    # which is common in less densely-mapped areas. Skipped only when
    # the input is a bare, short generic category word (e.g. "college"),
    # since matching that as a literal name would just re-return the
    # same tagged set and add nothing — EXCEPT for education/school/
    # hospital terms, where institution names virtually always contain
    # the category word itself ("Akshara College", "St. Mary's School"),
    # so a name~ search on the category word is a genuinely useful extra
    # recall layer, not a redundant one — this is what catches real
    # colleges/schools in smaller towns that a mapper never tagged with
    # the "right" amenity value.
    generic_words = set(TYPE_TO_OSM_TAGS.keys())
    looks_like_a_proper_name = key not in generic_words and len(business_type.strip()) > 3
    always_name_search_too = {"school", "college", "clg", "university", "univ", "hospital", "clinic"}

    if looks_like_a_proper_name or not tags or key in always_name_search_too:
        # Use the resolved singular category (e.g. "college") for generic
        # searches so the regex actually matches names like "...College",
        # but use what the user actually typed when it looks like a real
        # place name (e.g. "Akshara College" itself).
        name_term = key if (key in generic_words and not looks_like_a_proper_name) else business_type
        escaped = re.sub(r'["\\]', "", name_term)
        clauses += (
            f'nwr["name"~"{escaped}",i](around:{radius_m},{lat},{lon});'
            f'nwr["shop"](around:{radius_m},{lat},{lon})["name"~"{escaped}",i];'
        )

    # Generic fuzzy fallback for ANY domain word, whether or not it's in
    # TYPE_TO_OSM_TAGS: match it against the actual OSM keys businesses are
    # usually tagged under (amenity/shop/office/leisure/tourism/craft),
    # not just against the place's name. This is what gives a fair shot to
    # domains nobody hardcoded here yet ("tuition center", "yoga studio",
    # "computer institute"...) instead of only ever falling back to a
    # name-only search for anything outside the fixed dictionary above.
    if not tags:
        escaped_generic = re.sub(r'["\\]', "", key)
        for osm_key in ("amenity", "shop", "office", "leisure", "tourism", "craft"):
            clauses += f'nwr["{osm_key}"~"{escaped_generic}",i](around:{radius_m},{lat},{lon});'

    return f"[out:json][timeout:25];({clauses});out center 80;"


def _overpass_search(business_type: str, lat: float, lon: float, radius_m: int = 8000):
    """Returns (found, reached) — found is a list of (name, tags, lat, lon,
    type) tuples, reached is True if at least one Overpass mirror actually
    responded. Callers use `reached` to tell "we asked and there's genuinely
    nothing there" apart from "every mirror was unreachable/timed out",
    which otherwise look identical (both return an empty list) and would
    incorrectly be reported to the user as "no results found nearby"."""

    query = _build_overpass_query(business_type, lat, lon, radius_m=radius_m)

    data = None
    for mirror_url in OVERPASS_URLS:
        try:
            resp = requests.post(mirror_url, data={"data": query}, headers=HEADERS, timeout=25)
            data = resp.json()
            break
        except Exception:
            continue

    if data is None:
        return [], False

    found = []
    for el in data.get("elements", []):
        tags = el.get("tags", {})
        name = tags.get("name")
        if not name:
            continue
        el_lat = el.get("lat") or el.get("center", {}).get("lat")
        el_lon = el.get("lon") or el.get("center", {}).get("lon")
        found.append((name, tags, el_lat, el_lon, el.get("type")))

    return found, True


def _nominatim_category_search(business_type: str, location: str, limit: int = 20) -> list:
    """Supplements Overpass with Nominatim's own free-text POI search —
    a second, independently-indexed data pull that sometimes catches
    named businesses (especially chain brands) that Overpass tag queries
    miss due to inconsistent OSM tagging in smaller towns."""

    try:
        resp = requests.get(
            NOMINATIM_SEARCH_URL,
            params={
                "q": f"{business_type} in {location}",
                "format": "json",
                "limit": limit,
                "addressdetails": 1,
                "extratags": 1,
            },
            headers=HEADERS,
            timeout=10,
        )
        results = resp.json()
    except Exception:
        return []

    found = []
    for r in results:
        name = r.get("namedetails", {}).get("name") or r.get("display_name", "").split(",")[0]
        if not name:
            continue
        tags = r.get("extratags") or {}
        lat = float(r["lat"]) if r.get("lat") else None
        lon = float(r["lon"]) if r.get("lon") else None
        found.append((name, tags, lat, lon, "nominatim"))

    return found


def _google_text_search(business_type: str, location: str, limit: int) -> list:
    """Optional enrichment path — returns list of dicts with real ratings.
    Only used when GOOGLE_PLACES_API_KEY is configured."""

    try:
        resp = requests.get(
            GOOGLE_TEXT_SEARCH_URL,
            params={"query": f"{business_type} in {location}", "key": GOOGLE_PLACES_API_KEY},
            timeout=10,
        )
        data = resp.json()
    except Exception:
        return []

    if data.get("status") != "OK":
        return []

    results = []

    for place in data.get("results", [])[:limit]:
        place_id = place.get("place_id")
        details = {}
        try:
            d_resp = requests.get(
                GOOGLE_DETAILS_URL,
                params={"place_id": place_id, "fields": "website,formatted_phone_number,url", "key": GOOGLE_PLACES_API_KEY},
                timeout=8,
            )
            details = d_resp.json().get("result", {})
        except Exception:
            pass

        lat = place.get("geometry", {}).get("location", {}).get("lat")
        lng = place.get("geometry", {}).get("location", {}).get("lng")

        results.append({
            "name": place.get("name", "Unknown Business"),
            "address": place.get("formatted_address", ""),
            "rating": place.get("rating"),
            "rating_count": place.get("user_ratings_total"),
            "lat": lat,
            "lng": lng,
            "website": details.get("website", ""),
            "phone": details.get("formatted_phone_number", ""),
            # Google's own canonical Maps listing URL when available, else a
            # generic maps search link built from the coordinates.
            "maps_url": details.get("url") or (f"https://www.google.com/maps/search/?api=1&query={lat},{lng}" if lat and lng else ""),
        })

    return results


def find_nearby_businesses(business_type: str, location: str, limit: int = 15) -> dict:
    """
    Returns a plain directory listing — name, address, website/phone if
    known — with NO analysis and NO ranking. Earlier versions sorted
    results by "lead score" (a sales-opportunity metric that is roughly
    the INVERSE of website quality — a weak or missing website scores
    higher). That produced results that looked backwards for a general
    "businesses near me" list, since it surfaced the least web-developed
    businesses first rather than the most prominent ones. This function
    now simply returns what was found, in the order the data source
    returned it, with no scoring or reordering applied.

    Returns:
        {"success": True, "results": [ {name, address, website, phone, lat, lng}, ... ], "source": "google"|"openstreetmap"}
        or
        {"success": False, "error": "..."}
    """

    business_type = business_type.strip()
    location = location.strip()

    if not business_type or not location:
        return {"success": False, "error": "Please enter both a business type and a location."}

    # --- Preferred path: Google Places (better recall of well-known chains) ---
    if is_configured():
        google_results = _google_text_search(business_type, location, limit)
        if google_results:
            results = [
                {
                    "name": g["name"], "address": g["address"],
                    "lat": g["lat"], "lng": g["lng"],
                    "website": g["website"], "phone": g["phone"],
                    "maps_url": g.get("maps_url", ""),
                }
                for g in google_results
            ]
            return {"success": True, "results": results, "source": "google"}
        # Falls through to OSM if Google returned nothing (e.g. quota, bad key, zero results)

    # --- Free fallback: OpenStreetMap (Overpass + Nominatim, merged) ---
    coords = _geocode_location(location)

    if not coords:
        return {"success": False, "error": f"Couldn't find the location '{location}'. Try a more specific city or area name."}

    lat, lon = coords

    overpass_found, reached = _overpass_search(business_type, lat, lon, radius_m=8000)
    nominatim_found = _nominatim_category_search(business_type, location, limit=20)

    # A small town's college/hospital/etc. is very often just outside a
    # tight radius, or in the nearest larger town. Widen in stages before
    # reporting "no results" — a real local would keep looking too.
    if not overpass_found and not nominatim_found:
        overpass_found, reached_2 = _overpass_search(business_type, lat, lon, radius_m=20000)
        reached = reached or reached_2

    if not overpass_found and not nominatim_found:
        overpass_found, reached_3 = _overpass_search(business_type, lat, lon, radius_m=50000)
        reached = reached or reached_3

    if not overpass_found and not nominatim_found:
        if not reached:
            return {
                "success": False,
                "error": "Couldn't reach OpenStreetMap's search service right now (all mirrors timed out). This isn't the same as \"no results\" — please try again in a moment.",
            }
        return {"success": True, "results": [], "source": "openstreetmap"}

    # Merge both sources, de-duplicating by name (case-insensitive) and
    # preferring entries with richer tags (more likely to have a website/phone).
    best_by_name = {}
    for name, tags, el_lat, el_lon, el_type in overpass_found + nominatim_found:
        key = name.strip().lower()
        existing = best_by_name.get(key)
        candidate_richness = len(tags)
        if existing is None or candidate_richness > existing[4]:
            best_by_name[key] = (name, tags, el_lat, el_lon, candidate_richness)

    places = list(best_by_name.values())[:limit]

    results = []

    for name, tags, el_lat, el_lon, _ in places:

        website = tags.get("website") or tags.get("contact:website", "")
        phone = tags.get("phone") or tags.get("contact:phone", "")

        addr_parts = [
            tags.get("addr:housenumber", ""), tags.get("addr:street", ""),
            tags.get("addr:suburb", ""), tags.get("addr:city", ""),
        ]
        address = ", ".join(p for p in addr_parts if p)

        if not address:
            address = _reverse_geocode(el_lat, el_lon)
            time.sleep(1.0)  # respect Nominatim's 1 request/second usage policy

        if not address:
            address = location.title()

        maps_url = (
            f"https://www.google.com/maps/search/?api=1&query={el_lat},{el_lon}"
            if el_lat and el_lon else ""
        )

        results.append({
            "name": name, "address": address,
            "lat": el_lat, "lng": el_lon,
            "website": website, "phone": phone,
            "maps_url": maps_url,
        })

    return {"success": True, "results": results, "source": "openstreetmap"}
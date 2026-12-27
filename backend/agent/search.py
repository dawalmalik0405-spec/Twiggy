"""Translate model-generated food filters to the existing MCP contract."""

import re
from uuid import uuid4

from langchain_core.messages import AIMessage

from .meals import meal_filters

FAVOURITE = re.compile(r"\b(?:favou?rite|favurite|fav)s?\b", re.IGNORECASE)
CHEAPEST = re.compile(r"\b(?:cheapest|lowest[- ]price[d]?)\b", re.IGNORECASE)


def direct_search(text: str) -> AIMessage | None:
    """Resolve fully understood requests without guessing literal search terms."""
    request = text.strip().rstrip("!?.").strip()
    args = {}
    normalized = FAVOURITE.sub("favourites", request)
    if re.fullmatch(
        r"(?:please\s+)?(?:(?:order|show|see|open|list|find|check|refresh)(?: me)?\s+)?"
        r"(?:from\s+)?(?:all\s+)?(?:(?:my|the)\s+)?(?:(?:saved|latest|current|updated)\s+)?favourites(?:\s+(?:foods?|dishes|restaurants?))?",
        normalized,
        re.IGNORECASE,
    ) or re.search(r"\bsee (?:my )?favourites$", normalized, re.IGNORECASE):
        args = {"favourites_only": True}
        if not re.search(r"\border\b", request, re.IGNORECASE):
            args["include_saved_list"] = True
    elif CHEAPEST.search(request):
        match = re.fullmatch(
            r"(?:(?:find|show|order|get)\s+)?(?:me\s+)?(?:the\s+)?"
            r"(?:(?:cheapest|lowest[- ]priced)\s+(?P<prefix>.+)|"
            r"(?P<suffix>.+?)\s+(?:with|at|for)\s+(?:the\s+)?lowest price)",
            request,
            re.IGNORECASE,
        )
        if not match:
            return None
        dish = match.group("prefix") or match.group("suffix")
        if (
            not re.fullmatch(r"[\w '()&-]{1,120}", dish)
            or re.search(
                r"\b(?:under|within|below|above|without|no|avoid|in|from|near|and|or|my|it|that|one|these|those)\b|\d",
                dish,
                re.IGNORECASE,
            )
            or FAVOURITE.search(dish)
        ):
            return None
        args = {"query": dish, "sort": "price_asc", "page_size": 1}
    else:
        args = meal_filters(text)
        if args is None:
            return None
    return AIMessage(
        content="",
        tool_calls=[
            {
                "name": "search_restaurants",
                "args": args,
                "id": uuid4().hex,
            }
        ],
    )


DIET_WORD = re.compile(r"\b(non[\s-]*)?veg(?:etarian)?\b", re.IGNORECASE)
GENERIC = re.compile(
    r"(?:food|dishes|options|items|meals?|restaurants?)", re.IGNORECASE
)


def search_filters(args: dict, text: str, required: list[str]) -> dict:
    # Some model responses spell JSON null as a string, even for numeric filters.
    filters = {
        key: value
        for key, value in args.items()
        if key in required
        or not (
            value is None
            or isinstance(value, str)
            and value.strip().lower() in {"", "none", "null"}
        )
    }
    # A false veg flag permits every diet. Non-veg requires an explicit diet.
    diet = str(filters.get("diet", "")).strip()
    query = str(filters.get("query", "")).strip()
    marker = DIET_WORD.search(query) or DIET_WORD.fullmatch(diet)
    words = list(DIET_WORD.finditer(text))
    if len(words) == 1:
        word = words[0]
        negated = re.search(
            r"\b(no|not|avoid|without|exclude)\s*$", text[: word.start()], re.IGNORECASE
        )
        if not negated:
            marker = word
        elif word.group(1):
            # "No non-veg" must never be turned into a request for meat.
            marker = DIET_WORD.fullmatch("veg")
    if marker and diet.lower() not in {"jain", "eggetarian"}:
        filters["diet"] = "nonveg" if marker.group(1) else "veg"
        filters["veg"] = filters["diet"] == "veg"
    if query:
        query = DIET_WORD.sub("", query).strip()
        filters["query"] = "" if GENERIC.fullmatch(query) else query
    if marker and DIET_WORD.fullmatch(str(filters.get("cuisine", ""))):
        filters.pop("cuisine")
    return filters


def saved_list(items: dict) -> str:
    """Show only direct saves, keeping a dish's source distinct from a saved restaurant."""
    restaurants = items["restaurants"]
    dishes = items["dishes"]
    lines = [f"Saved restaurants ({len(restaurants)})"]
    for restaurant in restaurants:
        status = "" if restaurant["is_open"] else " · Closed"
        lines.append(
            f"- {restaurant['name']} ({restaurant['id']}) · {restaurant['city']}{status}"
        )
    lines.append(f"Saved dishes ({len(dishes)})")
    for dish in dishes:
        source = dish["restaurant"]
        status = (
            f" · Unavailable: {dish['blocked_reason']}"
            if dish["blocked_reason"]
            else f" · {dish['eta_minutes']} min"
        )
        lines.append(
            f"- {dish['name']} ({dish['id']}, {dish['veg_type']}) — ₹{dish['price']}"
            f" · From {source['name']} ({source['id']}){status}"
        )
    if items["unavailable_ids"]:
        lines.append("Unavailable items: " + ", ".join(items["unavailable_ids"]))
    return "\n".join(lines)


def food_results(data: dict) -> str:
    """Render verified catalogue fields directly so IDs and prices stay intact."""
    if data.get("saved_items") is not None:
        return saved_list(data["saved_items"])
    lines = []
    favourites = data.get("favourites_only", False)
    saved = set(data.get("saved_dish_ids", []))
    dishes = data["dishes"]
    if favourites and saved:
        dishes = [d for d in dishes if d["id"] in saved]
    for dish in dishes:
        restaurant = dish["restaurant"]
        if dish["blocked_reason"] or not restaurant["is_open"]:
            continue
        lines.append(
            f"{len(lines) + 1}. {dish['name']} ({dish['id']}, {dish['veg_type']})"
            f" — ₹{dish['price']} at {restaurant['name']} ({restaurant['id']})"
            f" · {dish['eta_minutes']} min"
        )
        # Limit suggestions only. Every directly saved dish is a separate item,
        # even when two catalogue entries have the same display name.
        if len(lines) == 3 and not (favourites and saved):
            break
    if favourites:
        restaurants = [
            f"{r['name']} ({r['id']})"
            for r in data["restaurants"]
            if r["id"] in data["saved_restaurant_ids"]
        ]
        sections = []
        if restaurants:
            sections.append(
                f"Saved restaurants ({len(restaurants)}): " + ", ".join(restaurants)
            )
        if lines:
            title = (
                f"Saved dishes ({len(lines)})"
                if saved
                else "Options from saved restaurants"
            )
            sections.append(f"{title} in {data['city']}:\n" + "\n".join(lines))
        return "\n".join(sections) or (
            f"No available favourites match in {data['city']}. Check your saved items, "
            "restaurant hours, budget and food preferences."
        )
    if lines:
        return f"Matching dishes in {data['city']}:\n" + "\n".join(lines)
    if data["dish_total"]:
        return (
            "No available dishes on this page. Try another page or an open restaurant."
        )
    return (
        f"No dishes in {data['city']} match these filters and your saved preferences. "
        "I kept your diet, allergens and budget in place. Would you like a different dish?"
    )

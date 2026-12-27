"""Recognize plain meal requests only when every meaningful word is understood."""

import re

from app.services.meal_time import requested_period

PRICE = re.compile(
    r"\b(?P<kind>budget(?: is| of)?|under|below|up to|at most|less than|max(?:imum)?(?: price)?)"
    r"\s*(?:₹|rs\.?|inr)?\s*(?P<amount>\d+(?:,\d+)*)\b(?!\s*(?:min|hr|hour|km))",
    re.IGNORECASE,
)


def price_limit(match: re.Match) -> int:
    """Both MCP price fields are inclusive and in whole rupees."""
    exclusive = match["kind"].lower() in {"under", "below", "less than"}
    return max(0, int(match["amount"].replace(",", "")) - int(exclusive))


ALLERGEN = r"(?:peanuts?|tree[ _-]nuts?|eggs?|dairy|gluten|soy|shellfish)"
EXCLUSIONS = re.compile(
    rf"\b(?:no|without|avoid|exclude|allergic to|allergy to|free of)\s+"
    rf"({ALLERGEN}(?:(?:\s*,\s*(?:and\s+)?|\s+(?:and|or)\s+){ALLERGEN})*)\b"
    rf"|\b({ALLERGEN})[ -](?:free|allergy)\b"
)


def remember_constraints(context: dict, text: str) -> None:
    """Only customer words can tighten the active conversation's food policy."""
    text = normalized(text)
    excluded = set(context.get("allergens", []))
    for match in EXCLUSIONS.finditer(text):
        for word in re.findall(ALLERGEN, match[1] or match[2]):
            excluded.add(re.sub(r"[ -]", "_", word.removesuffix("s")))
    if excluded:
        context["allergens"] = sorted(excluded)
    # A request for meat cannot silently remove a previous restriction.
    text = re.sub(
        r"\b(?:no|without|avoid|exclude)\s+non[ -]?veg(?:etarian)?\b", "veg", text
    )
    text = re.sub(r"\bnon[ -]?veg(?:etarian)?\b", "", text)
    for diet, pattern in (
        ("jain", r"\bjain\b"),
        ("veg", r"\bveg(?:etarian)?\b"),
        ("eggetarian", r"\beggetarian\b"),
    ):
        if context.get("diet") == diet or re.search(pattern, text):
            context["diet"] = diet
            break


VAGUE = re.compile(
    r"(?:(?:i want|i need|find|order|suggest|recommend|get|show|give)(?: me)? )?"
    r"(?:something|anything|some food|a meal)(?: (?:nice|good|tasty|delicious|yummy|to eat))?"
)


def normalized(text: str) -> str:
    return (
        " ".join(text.casefold().split())
        .strip(" !?.")
        .removeprefix("please ")
        .removesuffix(" please")
    )


def meal_filters(text: str) -> dict | None:
    """Avoid sending generic meal descriptors as literal dish names."""
    rest = normalized(text)
    filters = {}
    period = requested_period(rest)
    if period:
        filters["meal_period"] = period
        rest = re.sub(
            r"\b(?:what should i eat|what can i eat|what to eat|right now|now|at this time|snacks|late night)\b",
            " ",
            rest,
        )
    if re.search(r"\b(?:not|except|or|but|instead|less|more)\b", rest):
        return None
    # The catalogue indexes sweets by restaurant cuisine, not a dish named "sweet".
    desserts = r"\b(?:sweet dish(?:es)?|sweets?|desserts?)\b"
    if re.search(desserts, rest):
        filters["cuisine"] = "Desserts"
        rest = re.sub(desserts, " ", rest)
        rest = re.sub(
            r"^what (?:is there in|do you have (?:in|for)|is available in)\b", " ", rest
        )
    price = PRICE.search(rest)
    if price:
        filters["max_price"] = price_limit(price)
        rest = rest[: price.start()] + " " + rest[price.end() :]
    eta = re.search(r"\b(?:in|within|under)\s*(\d+)\s*(?:mins?|minutes?)\b", rest)
    if eta:
        filters["max_eta_minutes"] = int(eta[1])
        filters["sort"] = "eta"
        rest = rest[: eta.start()] + " " + rest[eta.end() :]
    excluded = []
    for match in re.finditer(
        r"\b(?:no|without|avoid|allergic to)\s+(peanuts?|tree nuts?|eggs?|dairy|gluten|soy|shellfish)\b",
        rest,
    ):
        excluded.append(match[1].removesuffix("s").replace(" ", "_"))
        rest = rest.replace(match[0], " ")
    if excluded:
        filters["allergens"] = sorted(set(excluded))
    if re.search(r"\bspicy\b", rest):
        filters["spice_level"] = 4
        rest = re.sub(r"\bspicy\b", " ", rest)
    diets = re.findall(r"\b(?:jain|non[ -]?veg(?:etarian)?|veg(?:etarian)?)\b", rest)
    if len(diets) > 1:
        return None
    if diets:
        diet = diets[0]
        filters["diet"] = (
            "nonveg" if diet.startswith("non") else "jain" if diet == "jain" else "veg"
        )
        rest = rest.replace(diet, " ")
    if re.search(r"\b(?:fast|quick|fastest|quickest)\b", rest):
        filters["sort"] = "eta"
        rest = re.sub(r"\b(?:fast|quick|fastest|quickest)\b", " ", rest)
    # Unknown names, quantities and unsupported constraints stay with the planner.
    rest = re.sub(
        r"\b(?:i am|i'm|i’m|want|need|please|order|get|find|give|show|suggest|recommend|me|a|an|some|something|anything|light|breakfast|lunch|dinner|food|meals?|dishes|options|that|arrives?|delivered|delivery|and|with|for|within my budget)\b",
        " ",
        rest,
    )
    if rest.strip(" ,") or not filters:
        return None
    return filters
